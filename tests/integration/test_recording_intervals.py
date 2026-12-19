"""Sample-clock joins across shards, resets, explicit gaps and partial reads."""

from dataclasses import replace

import numpy as np
import pytest

from isaac_audio_sensors.core import AudioTimeWindow
from isaac_audio_sensors.recording import (
    LearningDataset,
    SessionDataset,
    SessionRecorder,
    collate_learning_samples,
    export_session_flac,
    replay_session,
    validate_dataset,
)
from tests.helpers import signal_block_for_frame
from tests.recording_helpers import (
    mutate_record,
    recorder_kwargs,
    recording_config,
    recording_frame,
    supervision,
)


def interval_config(aligned=False):
    config = recording_config(aligned=aligned)
    del config["window_sample_count"], config["hop_sample_count"]
    return dict(config, variable_intervals=True, sample_rate_hz=16000)


def interval(index, start, end):
    frame = replace(
        recording_frame(index, index),
        sample_rate_hz=16000,
        start_time_s=start / 16000,
        end_time_s=end / 16000,
    )
    pcm = np.arange(start, end, dtype=np.float32) / 32768
    return frame, signal_block_for_frame(frame, np.stack([pcm, -pcm]))


@pytest.mark.parametrize("aligned", [False, True])
@pytest.mark.parametrize("rate", [10, 20, 30, 60])
def test_interval_round_trip(tmp_path, aligned, rate):
    path = tmp_path / "session"
    config = dict(interval_config(aligned), shard_max_frames=4)
    session = SessionRecorder(path, config, **recorder_kwargs())
    expected = []
    for count in (7, 2, 5):
        session.begin_episode("scene", "env", "scene")
        for i in range(count):
            a, b = i * 16000 // rate, (i + 1) * 16000 // rate
            window = AudioTimeWindow.from_cadence(
                i, sample_rate_hz=16000, observation_rate_hz=rate
            )
            assert (window.start_time_s, window.end_time_s) == (a / 16000, b / 16000)
            if i == count - 1:
                b = a + 13
            frame, block = interval(i, a, b)
            truth, annotations = supervision(frame, i)
            result = session.append_frame(
                frame, block, truth=truth, annotations=annotations, is_reset=i == 0
            )
            assert result.accepted, result.reason
            expected.append((a, b, block.samples, truth, annotations))
        session.end_episode()
    session.finalize()
    assert not validate_dataset(path, deep_audio=True).error_count
    events = list(replay_session(path, with_audio=True))
    assert sum(event.kind == "reset" for event in events) == 3
    frames = [e for e in events if e.kind == "frame"]
    data = LearningDataset.open([path])
    samples = list(data.iter_samples())
    batch = collate_learning_samples(samples)["policy_inputs"]
    for j, (e, sample, (a, b, pcm, truth, labels)) in enumerate(
        zip(frames, samples, expected, strict=True)
    ):
        assert sample.context["episode_sample_range"] == (a, b)
        assert sample.truth is None and not sample.annotations
        assert e.frame.truth == truth and e.frame.annotations == labels
        assert e.timestamp_ms == round(a / 16000 * 1000)
        np.testing.assert_array_equal(e.audio, pcm)
        np.testing.assert_array_equal(batch["waveform"][j, :, : b - a], pcm)
        assert batch["audio_mask"][j, : b - a].all()
        assert not batch["audio_mask"][j, b - a :].any()


def test_measured_gaps_and_invalid_joins(tmp_path):
    path = tmp_path / "session"
    session = SessionRecorder(path, interval_config(), **recorder_kwargs())
    session.begin_episode("scene", "env", "scene")
    assert session.append_frame(*interval(0, 0, 31)).accepted
    assert not session.append_frame(*interval(1, 30, 50)).accepted
    frame, block = interval(1, 32, 50)
    assert not session.append_frame(frame, block).accepted
    assert session.append_frame(frame, replace(block, discontinuity=True)).accepted
    assert session.append_frame(*interval(2, 50, 119)).accepted
    session.end_episode()
    session.finalize()
    dataset = SessionDataset.open(path)
    frames = list(dataset.iter_records())
    assert dataset.read_signal_block(frames[1]).discontinuity
    assert frames[1].audio_start_sample == 31
    assert frames[1].episode_sample_range == (32, 50)
    assert frames[2].audio_end_sample == 118
    mutate_record(
        path,
        1,
        lambda r: r["frame"]["diagnostics"]["signal"].update(discontinuity=False),
    )
    assert validate_dataset(path).error_count


@pytest.mark.parametrize("dtype", ["int16", "int24"])
def test_variable_flac(tmp_path, dtype):
    pytest.importorskip("soundfile")
    path = tmp_path / "session"
    session = SessionRecorder(path, interval_config(), **recorder_kwargs())
    session.begin_episode("scene", "env", "scene")
    for i in range(7):
        assert session.append_frame(
            *interval(i, i * 16000 // 60, (i + 1) * 16000 // 60)
        ).accepted
    session.end_episode()
    session.finalize()
    output = export_session_flac(
        path, tmp_path / "flac", dataset_id="converted", dtype=dtype
    )
    dataset = SessionDataset.open(output)
    for item in dataset.iter_records():
        a, b = item.episode_sample_range
        restored = dataset.read_signal_block(item)
        np.testing.assert_array_equal(restored.samples, interval(0, a, b)[1].samples)
    assert not validate_dataset(output).error_count
    for a, b in zip(
        LearningDataset.open([path]).iter_samples(),
        LearningDataset.open([output]).iter_samples(),
        strict=True,
    ):
        np.testing.assert_array_equal(
            a.policy_inputs["waveform"], b.policy_inputs["waveform"]
        )


def test_same_offsets_cannot_join_another_environment(tmp_path):
    from isaac_audio_sensors.recording import DatasetLayoutError

    left, right = tmp_path / "left", tmp_path / "right"
    for path, sign in ((left, 1), (right, -1)):
        session = SessionRecorder(path, interval_config(), **recorder_kwargs())
        session.begin_episode("scene", path.name, "scene")
        frame, block = interval(0, 0, 267)
        assert session.append_frame(
            frame, replace(block, samples=block.samples * sign)
        ).accepted
        session.end_episode()
        session.finalize()

    item = next(SessionDataset.open(left).iter_records())
    # Independent handles for the same recording are allowed.
    np.testing.assert_array_equal(
        SessionDataset.open(left).read_signal_block(item).samples,
        interval(0, 0, 267)[1].samples,
    )
    with pytest.raises(DatasetLayoutError, match="different session"):
        SessionDataset.open(right).read_signal_block(item)
