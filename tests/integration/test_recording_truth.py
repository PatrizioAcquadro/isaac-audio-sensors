"""Truth stays atomic and separate across the maintained dataset lifecycle."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from isaac_audio_sensors.core import AudioObservation
from isaac_audio_sensors.recording import (
    DatasetLayoutError,
    LearningDataset,
    SessionDataset,
    SessionRecorder,
    export_session_flac,
    replay_session,
    validate_dataset,
)
from isaac_audio_sensors.recording._records import (
    build_dataset_frame_record,
    parse_dataset_frame_record,
    serialize_dataset_frame_record,
)
from isaac_audio_sensors.recording.serialization import manifest_from_dict
from tests.helpers import signal_block_for_frame
from tests.recording_helpers import (
    append_supervised,
    frame_audio,
    gap_configuration,
    gap_frame,
    recorder_kwargs,
    recording_config,
    recording_frame,
    supervision,
)


@pytest.mark.parametrize("aligned", [False, True])
@pytest.mark.parametrize("with_audio", [False, True])
def test_supervision_round_trip_across_shards_episodes_and_resets(
    tmp_path, aligned, with_audio
):
    root = tmp_path / "session"
    recorder = SessionRecorder(
        root, recording_config(aligned=aligned), **recorder_kwargs()
    )
    expected = []
    for episode, count in enumerate((2, 5)):
        recorder.begin_episode("scene", f"env{episode}", "scene")
        for local_index in range(count):
            expected.append(
                append_supervised(
                    recorder,
                    len(expected),
                    local_index=local_index,
                    with_audio=with_audio,
                    is_reset=local_index == 0,
                )
            )
        recorder.end_episode()
    manifest = recorder.finalize()
    assert manifest.schema_version == "ias.audio_dataset_manifest.v4"
    dataset = SessionDataset.open(root)
    loaded = list(dataset.iter_records())
    assert [(item.truth, item.annotations) for item in loaded] == expected
    assert all(item.frame.observations == () for item in loaded)
    assert len(manifest.shards) >= 2
    assert validate_dataset(root).status == "passed"
    replay = list(replay_session(root, with_audio=with_audio))
    assert sum(event.kind == "reset" for event in replay) == 2
    assert [
        (event.frame.truth, event.frame.annotations)
        for event in replay
        if event.kind == "frame"
    ] == expected
    for path in root.glob("shards/*/frames.jsonl"):
        for line in path.read_text().splitlines():
            payload = json.loads(line)
            assert payload["record_version"] == "ias.dataset_frame_record.v2"
            assert "truth" not in payload["frame"]
            assert "annotations" not in payload["frame"]
    assert all(
        "source_truth" not in episode
        for episode in json.loads((root / "manifest.json").read_text())["episodes"]
    )


@pytest.mark.parametrize(
    "mismatch", ["frame_id", "array_id", "window", "rate", "microphones", "annotation"]
)
def test_invalid_supervision_is_rejected_before_frame_state_advances(
    tmp_path, mismatch
):
    root = tmp_path / "invalid"
    recorder = SessionRecorder(
        root, recording_config(aligned=False), **recorder_kwargs()
    )
    recorder.begin_episode("scene", "env", "scene")
    frame = recording_frame(1, 1)
    truth, annotations = supervision(frame, 1)
    if mismatch in {"frame_id", "array_id"}:
        truth = replace(truth, **{mismatch: "wrong"})
    elif mismatch == "window":
        truth = replace(truth, time_window=replace(truth.time_window, frame_index=100))
    elif mismatch == "rate":
        truth = replace(truth, sample_rate_hz=24000)
    elif mismatch == "microphones":
        truth = replace(truth, mixture_residual_rms={"other": 0.1})
    else:
        annotations = annotations * 2
    result = recorder.append_frame(
        frame,
        signal_block_for_frame(frame, frame_audio(1)),
        truth=truth,
        annotations=annotations,
    )
    assert not result.accepted
    assert recorder.next_dataset_frame_index == 0
    append_supervised(recorder, 1)
    recorder.end_episode()
    recorder.finalize()
    assert (
        json.loads(next(root.glob("shards/*/shard.complete.json")).read_text())[
            "dropped_frames"
        ]["count"]
        == 1
    )
    assert len(list(SessionDataset.open(root).iter_records())) == 1


@pytest.mark.parametrize("aligned", [False, True])
def test_crash_resume_preserves_committed_supervision_and_replays_only_unpublished(
    tmp_path, aligned
):
    root = tmp_path / "crash"
    code = f"""
import os, sys
from isaac_audio_sensors.recording import SessionRecorder
from tests.recording_helpers import append_supervised, recording_config, recorder_kwargs
recorder = SessionRecorder(
    sys.argv[1], recording_config(aligned={aligned}), **recorder_kwargs()
)
recorder.begin_episode(
    "scene", "env", "scene", trajectory_id="route", source_asset_ids=("tone",)
)
for index in range(4):
    append_supervised(recorder, index)
os._exit(0)
"""
    subprocess.run([sys.executable, "-c", code, str(root)], check=True)
    recorder = SessionRecorder.resume(
        root, recording_config(aligned=aligned), **recorder_kwargs()
    )
    assert recorder.next_dataset_frame_index == 3
    for index in range(3, 6):
        append_supervised(recorder, index)
    recorder.end_episode()
    manifest = recorder.finalize()
    assert manifest.session_id == manifest.dataset_id
    assert manifest.episodes[0].trajectory_id == "route"
    assert manifest.episodes[0].source_asset_ids == ("tone",)
    records = list(SessionDataset.open(root).iter_records())
    assert [(item.truth, item.annotations) for item in records] == [
        supervision(recording_frame(index, index), index) for index in range(6)
    ]
    learned = list(LearningDataset.open([root]).iter_samples(with_supervision=True))
    assert [(s.truth, s.annotations) for s in learned] == [
        (r.truth, r.annotations) for r in records
    ]
    assert validate_dataset(root).status == "passed"


def test_finalization_recovery_and_flac_preserve_supervision(tmp_path, monkeypatch):
    root = tmp_path / "session"
    recorder = SessionRecorder(
        root,
        {**recording_config(aligned=False), "session_id": "capture"},
        **recorder_kwargs(),
    )
    recorder.begin_episode(
        "scene", "env", "scene", trajectory_id="route", source_asset_ids=()
    )
    expected = [append_supervised(recorder, index) for index in range(3)]
    recorder.end_episode()
    import isaac_audio_sensors.recording.recorder as module

    real_write = module.write_json_atomic

    def interrupted(path, payload):
        if Path(path).name == "manifest.json":
            raise OSError("interrupted")
        return real_write(path, payload)

    with monkeypatch.context() as patch:
        patch.setattr(module, "write_json_atomic", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            recorder.finalize()
    assert not (root / "manifest.json").exists()
    recovered = SessionRecorder.recover_finalization(root)
    assert recovered.session_id == "capture"
    assert recovered.episodes[0].trajectory_id == "route"
    assert recovered.episodes[0].source_asset_ids == ()
    assert [
        (item.truth, item.annotations)
        for item in SessionDataset.open(root).iter_records()
    ] == expected
    pytest.importorskip("soundfile")
    exported = export_session_flac(
        root, tmp_path / "flac", dataset_id="flac_truth", creation_timestamp_ms=1
    )
    exported_manifest = SessionDataset.open(exported).manifest
    assert exported_manifest.session_id == "capture"
    assert exported_manifest.dataset_id == "flac_truth"
    assert exported_manifest.episodes == recovered.episodes
    assert [
        (item.truth, item.annotations)
        for item in SessionDataset.open(exported).iter_records()
    ] == expected
    for path in root.glob("shards/*/frames.jsonl"):
        assert path.read_bytes() == (exported / path.relative_to(root)).read_bytes()


def test_frame_record_rejects_misaligned_malformed_and_legacy_supervision():
    frame = replace(
        recording_frame(2, 2),
        observations=(
            AudioObservation(
                observation_id="obs", origin="external_system", detector_id="external"
            ),
        ),
    )
    truth, annotations = supervision(frame, 2)
    annotations = (replace(annotations[0], observation_id="obs"),)
    record = build_dataset_frame_record(
        dataset_frame_index=0,
        episode_id_value="episode_00000",
        audio_start_sample=0,
        audio_end_sample=6,
        frame=frame,
        truth=truth,
        annotations=annotations,
    )
    encoded = serialize_dataset_frame_record(record)
    assert parse_dataset_frame_record(encoded) == record
    for change in ("misaligned", "unknown", "nan", "bool", "legacy", "annotation"):
        payload = json.loads(encoded)
        if change == "misaligned":
            payload["truth"]["frame_id"] = "wrong"
        elif change == "unknown":
            payload["truth"]["truth_events"][0]["audible"] = True
        elif change in {"nan", "bool"}:
            payload["truth"]["truth_events"][0]["emission_rms"] = (
                float("nan") if change == "nan" else True
            )
        elif change == "annotation":
            payload["annotations"][0]["observation_id"] = "absent"
        else:
            payload["record_version"] = "ias.dataset_frame_record.v1"
        with pytest.raises(DatasetLayoutError):
            parse_dataset_frame_record(
                json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n"
            )
    manifest = json.loads(
        Path("examples/manifests/minimal_manifest.v4.json").read_text()
    )
    manifest["schema_version"] = "ias.audio_dataset_manifest.v1"
    with pytest.raises(ValueError):
        manifest_from_dict(manifest)
    manifest["schema_version"] = "ias.audio_dataset_manifest.v4"
    manifest["episodes"][0]["source_truth"] = []
    with pytest.raises(ValueError):
        manifest_from_dict(manifest)


def test_analytic_truth_production_to_dataset(tmp_path):
    from isaac_audio_sensors.core import AudioPerceptionPipeline
    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.core.backends.analytic import AnalyticAcoustics
    from isaac_audio_sensors.recording import simulate_dataset_frame
    from tests.analytic_helpers import scene, window

    frame, block, truth = simulate_dataset_frame(
        AnalyticAcoustics(),
        scene(free_field_environment(environment_id="free")),
        "rig",
        window(0, 0.1, 3),
        perception=AudioPerceptionPipeline(),
    )
    configuration = {
        **recording_config(aligned=True),
        "backend_id": "analytic_acoustics",
        "channel_order": list(block.microphone_ids),
        "window_sample_count": block.samples.shape[1],
        "hop_sample_count": block.samples.shape[1],
    }
    kwargs = recorder_kwargs()
    kwargs["creation"] = replace(kwargs["creation"], backend_id="analytic_acoustics")
    root = tmp_path / "analytic"
    recorder = SessionRecorder(root, configuration, **kwargs)
    recorder.begin_episode("scene", "env", "scene")
    assert recorder.append_frame(frame, block, truth=truth).accepted
    recorder.end_episode()
    recorder.finalize()
    dataset = SessionDataset.open(root)
    (item,) = dataset.iter_records()
    assert item.truth == truth
    from isaac_audio_sensors.core.io.traces import frame_to_trace_dict

    assert frame_to_trace_dict(item.frame) == frame_to_trace_dict(frame)
    np.testing.assert_array_equal(dataset.read_frame_audio(item), block.samples)


def test_gap_padding_does_not_shift_truth_time_window(tmp_path):
    root = tmp_path / "gaps"
    recorder = SessionRecorder(root, gap_configuration(), **recorder_kwargs())
    recorder.begin_episode("scene", "env", "scene")
    expected = []
    for index, timestamp in enumerate((0, 4, 12)):
        frame = gap_frame(index, timestamp)
        truth, annotations = supervision(frame, index + 1)
        assert recorder.append_frame(
            frame,
            signal_block_for_frame(frame, np.ones((1, 6), np.float32)),
            truth=truth,
            annotations=annotations,
        ).accepted
        expected.append((truth, annotations))
    recorder.end_episode()
    recorder.finalize()
    records = list(SessionDataset.open(root).iter_records())
    assert [(item.truth, item.annotations) for item in records] == expected
    assert recorder.time_gap_summary["inserted_silence_samples"] == 4
    assert records[-1].frame.start_time_s == 0.012
    assert validate_dataset(root).status == "passed"
