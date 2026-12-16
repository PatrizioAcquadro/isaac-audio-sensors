"""Black-box recorder lifecycle tests."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import textwrap
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from isaac_audio_sensors.core.types import AudioTimeWindow
from isaac_audio_sensors.recording import (
    SessionDataset,
    SessionRecorder,
    SessionRecorderError,
    validate_dataset,
)
from isaac_audio_sensors.recording._shards import serialize_shard_completion
from tests.helpers import signal_block_for_frame, tree_bytes
from tests.recording_helpers import (
    frame_audio,
    recorder_kwargs,
    recording_config,
    recording_frame,
)


def _record(root: Path, *, aligned: bool, episodes: tuple[int, ...]) -> None:
    recorder = SessionRecorder(
        root, recording_config(aligned=aligned), **recorder_kwargs()
    )
    global_index = 0
    for episode, count in enumerate(episodes):
        scene = "scene"
        recorder.begin_episode(scene, f"env_{episode}", scene)
        for local_index in range(count):
            frame = recording_frame(global_index, local_index)
            assert recorder.append_frame(
                frame,
                signal_block_for_frame(frame, frame_audio(global_index)),
                is_reset=local_index == 0,
            ).accepted
            global_index += 1
        recorder.end_episode()
    recorder.finalize()


@pytest.mark.parametrize("aligned", (False, True))
@pytest.mark.parametrize("episodes", [(2, 2, 3), (7,)])
def test_recording_is_deterministic_and_loadable(tmp_path, aligned, episodes):
    first = tmp_path / "first"
    second = tmp_path / "second"
    _record(first, aligned=aligned, episodes=episodes)
    _record(second, aligned=aligned, episodes=episodes)

    assert tree_bytes(first) == tree_bytes(second)
    assert len(list(SessionDataset.open(first).iter_records())) == sum(episodes)
    report = validate_dataset(first)
    assert report.status == "passed"
    assert report.findings == ()


def test_cancel_publishes_only_verified_shards(tmp_path):
    recorder = SessionRecorder(
        tmp_path / "cancel", recording_config(aligned=False), **recorder_kwargs()
    )
    recorder.begin_episode("scene", "env", "scene")
    for index in range(4):
        frame = recording_frame(index, index)
        assert recorder.append_frame(
            frame, signal_block_for_frame(frame, frame_audio(index))
        ).accepted
    manifest = recorder.cancel()

    assert manifest.completion_state == "incomplete"
    assert all(shard.completion_state == "complete" for shard in manifest.shards)
    assert (
        validate_dataset(tmp_path / "cancel", allow_incomplete=True).status == "passed"
    )


@pytest.mark.parametrize(
    ("mismatch", "message"),
    (
        ("array", "array_id"),
        ("producer", "producer_id"),
        ("sample_rate", "sample_rate_hz"),
        ("time_window", "time_window"),
        ("microphones", "microphone_ids"),
        ("validity", "channel_validity"),
        ("signal", "signal diagnostics"),
    ),
)
def test_recorder_rejects_signal_block_mismatches_and_accounts_drop(
    tmp_path, mismatch, message
):
    recorder = SessionRecorder(
        tmp_path / mismatch, recording_config(aligned=False), **recorder_kwargs()
    )
    recorder.begin_episode("scene", "env", "scene")
    frame = recording_frame(0, 0)
    block = signal_block_for_frame(frame, frame_audio(0))
    if mismatch == "signal":
        frame = replace(frame, diagnostics={"signal": {}})
    elif mismatch == "array":
        block = replace(block, array_id="other")
    elif mismatch == "producer":
        block = replace(block, producer_id="other")
    elif mismatch == "sample_rate":
        block = replace(
            block,
            sample_rate_hz=24_000,
            time_window=AudioTimeWindow(
                start_time_s=frame.start_time_s,
                end_time_s=frame.start_time_s + 6 / 24_000,
                frame_index=frame.frame_index,
            ),
        )
    elif mismatch == "time_window":
        block = replace(
            block,
            time_window=AudioTimeWindow(
                start_time_s=0.5,
                end_time_s=0.5 + 6 / 48_000,
                frame_index=frame.frame_index,
            ),
        )
    elif mismatch == "microphones":
        block = replace(block, microphone_ids=("rear", "front"))
    else:
        block = replace(block, channel_validity=(False, True))

    result = recorder.append_frame(frame, block)

    assert result.accepted is False
    assert message in (result.reason or "")
    assert recorder._pending_drop_count == 1


def test_recorder_allows_frame_and_block_provenance_to_differ(tmp_path):
    recorder = SessionRecorder(
        tmp_path / "provenance", recording_config(aligned=False), **recorder_kwargs()
    )
    recorder.begin_episode("scene", "env", "scene")
    frame = replace(recording_frame(0, 0), provenance="isaac_live")
    block = signal_block_for_frame(
        replace(frame, provenance="synthetic/core"), frame_audio(0)
    )

    assert recorder.append_frame(frame, block).accepted


def test_resume_after_process_crash_matches_control(tmp_path):
    crashed = tmp_path / "crashed"
    script = textwrap.dedent(
        """
        import os, sys
        from isaac_audio_sensors.recording import SessionRecorder
        from tests.recording_helpers import (
            frame_audio, recording_config, recording_frame, recorder_kwargs
        )
        from tests.helpers import signal_block_for_frame
        root = sys.argv[1]
        recorder = SessionRecorder(
            root, recording_config(aligned=False), **recorder_kwargs()
        )
        recorder.begin_episode('scene', 'env', 'scene')
        for i in range(4):
            frame = recording_frame(i, i)
            recorder.append_frame(frame, signal_block_for_frame(frame, frame_audio(i)))
        os._exit(0)
        """
    )
    completed = subprocess.run(
        [sys.executable, "-c", script, str(crashed)],
        env={"PYTHONPATH": "src"},
        check=False,
    )
    assert completed.returncode == 0

    recorder = SessionRecorder.resume(
        crashed, recording_config(aligned=False), **recorder_kwargs()
    )
    assert recorder.next_dataset_frame_index == 3
    for index in range(3, 5):
        frame = recording_frame(index, index)
        assert recorder.append_frame(
            frame, signal_block_for_frame(frame, frame_audio(index))
        ).accepted
    recorder.end_episode()
    recorder.finalize()
    assert [
        item.frame.frame_id for item in SessionDataset.open(crashed).iter_records()
    ] == [f"producer_{index}" for index in range(5)]


def test_finalization_recovery_never_exposes_false_complete(tmp_path, monkeypatch):
    root = tmp_path / "recover"
    recorder = SessionRecorder(
        root, recording_config(aligned=False), **recorder_kwargs()
    )
    recorder.begin_episode("scene", "env", "scene")
    for index in range(3):
        frame = recording_frame(index, index)
        recorder.append_frame(frame, signal_block_for_frame(frame, frame_audio(index)))
    recorder.end_episode()

    import isaac_audio_sensors.recording.recorder as recorder_module

    real_write = recorder_module.write_json_atomic

    def fail_manifest(path, payload):
        if Path(path).name == "manifest.json":
            raise OSError("simulated finalization interruption")
        return real_write(path, payload)

    monkeypatch.setattr(recorder_module, "write_json_atomic", fail_manifest)
    with pytest.raises(OSError, match="interruption"):
        recorder.finalize()
    assert not (root / "manifest.json").exists()
    monkeypatch.setattr(recorder_module, "write_json_atomic", real_write)

    manifest = SessionRecorder.recover_finalization(root)
    assert manifest.completion_state == "complete"
    assert validate_dataset(root).status == "passed"


def test_recording_preserves_common_signal_diagnostics_and_explicit_reset(tmp_path):
    from isaac_audio_sensors.core import (
        AudioPerceptionPipeline,
        MicrophoneArraySpec,
        MicrophoneSpec,
    )

    block = replace(
        signal_block_for_frame(recording_frame(0, 0), frame_audio(0)),
        discontinuity=True,
        channel_clipping=(True, None),
        clock_domain="device:take_1",
    )
    array = MicrophoneArraySpec(
        array_id=block.array_id,
        prim_path="/Array",
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        sample_rate_hz=block.sample_rate_hz,
        microphones=tuple(
            MicrophoneSpec(mic_id=mic, relative_position_m=position)
            for mic, position in zip(
                block.microphone_ids, block.microphone_positions_m, strict=True
            )
        ),
    )
    frame = AudioPerceptionPipeline().process(block, array, frame_id="common_signal")
    recorder = SessionRecorder(
        tmp_path, recording_config(aligned=True), **recorder_kwargs()
    )
    recorder.begin_episode("scene", "environment", "scene")
    assert recorder.append_frame(frame, block, is_reset=True).accepted
    recorder.end_episode()
    recorder.finalize()
    dataset = SessionDataset.open(tmp_path)
    record = next(dataset.iter_records())
    signal = record.frame.diagnostics["signal"]
    assert signal["channel_clipping"] == {"front": True, "rear": None}
    assert signal["clock_domain"] == "device:take_1"
    assert signal["discontinuity"] is True
    assert (
        record.frame.diagnostics["perception"]["reset_reason"]
        == "declared_discontinuity"
    )
    assert len(dataset.manifest.episodes[0].reset_markers) == 1
    np.testing.assert_array_equal(dataset.read_frame_audio(record), block.samples)


@pytest.mark.parametrize("cancel", [False, True])
def test_replaced_published_audio_with_updated_marker(tmp_path, cancel):
    root = tmp_path / "replaced"
    writer = SessionRecorder(root, recording_config(aligned=False), **recorder_kwargs())
    writer.begin_episode("scene", "env", "scene")
    for i in range(5):
        frame = recording_frame(i, i)
        writer.append_frame(frame, signal_block_for_frame(frame, frame_audio(i)))
    writer.end_episode()
    path = next(root.glob("shards/*/shard.complete.json"))
    audio = path.with_name("audio.wav")
    content = bytearray(audio.read_bytes())
    content[-4] ^= 1
    audio.write_bytes(content)
    marker = json.loads(path.read_text())
    entry = next(item for item in marker["files"] if item["path"] == audio.name)
    entry["sha256"] = hashlib.sha256(content).hexdigest()
    path.write_text(serialize_shard_completion(marker))
    with pytest.raises(SessionRecorderError, match="published shard inventory"):
        writer.cancel() if cancel else writer.finalize()
    assert not (root / "manifest.json").exists()


def test_missing_signal_metadata_does_not_invent_geometry():
    from isaac_audio_sensors.recording import DatasetLayoutError

    dataset = SessionDataset.open("tests/fixtures/recording/session")
    record = next(dataset.iter_records())
    with pytest.raises(DatasetLayoutError, match="signal metadata"):
        dataset.read_signal_block(record)
    assert dataset.read_frame_audio(record).shape == (4, 400)
