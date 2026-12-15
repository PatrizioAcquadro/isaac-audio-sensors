"""Owned submissions, saturation, writer failures and crash boundaries."""

import errno
import os
import shutil
import subprocess
import sys
from pathlib import Path
from queue import Full
from threading import Event

import numpy as np
import pytest

from isaac_audio_sensors.recording import (
    AsyncSessionRecorder,
    DatasetLayoutError,
    SessionDataset,
    SessionRecorder,
    SessionRecorderError,
    validate_dataset,
)
from isaac_audio_sensors.recording._writer import StreamingWavShardWriter
from tests.integration.test_recording_intervals import interval, interval_config
from tests.recording_helpers import recorder_kwargs, supervision


def inputs(i, rate=60):
    return interval(i, i * 16000 // rate, (i + 1) * 16000 // rate)


def test_backpressure_and_payload_ownership(monkeypatch, tmp_path):
    started, proceed = Event(), Event()
    append = SessionRecorder.append_frame

    def slow(*args, **kwargs):
        started.set()
        assert proceed.wait(5)
        return append(*args, **kwargs)

    monkeypatch.setattr(SessionRecorder, "append_frame", slow)
    path = tmp_path / "slow"
    with AsyncSessionRecorder(
        path, interval_config(), max_pending=2, **recorder_kwargs()
    ) as writer:
        writer.begin_episode("scene", "env", "scene")
        try:
            frame, block = inputs(0)
            assert writer.submit(frame, block) == 0
            assert started.wait(5)
            frame.diagnostics.clear()
            block.samples.setflags(write=True)
            block.samples.fill(0)
            assert writer.submit(*inputs(1)) == 1
            for delay in (0, 0.001):
                with pytest.raises(Full):
                    writer.submit(*inputs(2), timeout=delay)
            stats = writer.stats
            assert stats.rejected == stats.backpressure_count == 2
            assert stats.queued == stats.writing == 1
            assert stats.accepted == stats.peak_pending == 2
            assert not stats.committed and not stats.written
        finally:
            proceed.set()
        assert writer.submit(*inputs(2)) == 2
        stats = writer.flush()
        assert stats.written == 3 and stats.committed == 0
        writer.submit(*inputs(3))
        assert writer.flush().committed == 3
    assert writer.stats.committed == writer.stats.written == 4
    assert writer.close().completion_state == "complete"
    dataset = SessionDataset.open(path)
    first = next(dataset.iter_records())
    assert first.frame.diagnostics["index"] == 0
    np.testing.assert_array_equal(dataset.read_frame_audio(first), inputs(0)[1].samples)


@pytest.mark.parametrize("fault", ["duplicate", "disk_full", "rollover"])
def test_failure_stops_publication(tmp_path, monkeypatch, fault):
    path = tmp_path / fault
    writer = AsyncSessionRecorder(path, interval_config(), **recorder_kwargs())
    writer.begin_episode("scene", "env", "scene")
    for i in range(6):
        writer.submit(*inputs(i))
    assert writer.flush().committed == 3

    def fail(*args, **kwargs):
        raise OSError(errno.ENOSPC, "injected storage failure")

    if fault != "duplicate":
        method = "append_samples" if fault == "disk_full" else "publish"
        monkeypatch.setattr(StreamingWavShardWriter, method, fail)
    writer.submit(*inputs(5 if fault == "duplicate" else 6))
    with pytest.raises(SessionRecorderError, match="index 6"):
        writer.flush()
    with pytest.raises(SessionRecorderError, match="index 6"):
        writer.close()
    assert writer.stats.failed_index == 6
    assert writer.stats.committed == (6 if fault == "disk_full" else 3)
    assert writer.stats.discarded == 1
    assert not (path / "manifest.json").exists()
    with pytest.raises(DatasetLayoutError):
        SessionDataset.open(path)
    monkeypatch.undo()
    with AsyncSessionRecorder(
        path, interval_config(), resume=True, **recorder_kwargs()
    ) as resumed:
        for i in range(writer.stats.committed, 10):
            assert resumed.submit(*inputs(i)) == i
    assert not validate_dataset(path, deep_audio=True).error_count


def test_context_exception_cancels(tmp_path):
    path = tmp_path / "cancel"
    with (
        pytest.raises(ValueError, match="stop"),
        AsyncSessionRecorder(path, interval_config(), **recorder_kwargs()) as writer,
    ):
        writer.begin_episode("scene", "env", "scene")
        for i in range(5):
            writer.submit(*inputs(i))
        writer.flush()
        raise ValueError("stop")
    assert writer.stats.committed == 3 and writer.stats.written == 5
    assert writer.cancel().completion_state == "incomplete"
    with pytest.raises(DatasetLayoutError):
        SessionDataset.open(path)
    assert (
        len(list(SessionDataset.open(path, allow_incomplete=True).iter_records())) == 3
    )


def record(path, rate, shard, mode):
    config = dict(interval_config(), shard_max_frames=shard)
    with AsyncSessionRecorder(
        path, config, resume=mode == "resume", **recorder_kwargs()
    ) as writer:
        start = writer.next_dataset_frame_index
        if mode == "resume":
            assert start == shard
        else:
            writer.begin_episode("scene", "env", "scene")
        if mode == "interrupt":
            queued = Event()
            write = StreamingWavShardWriter._write_bytes
            count = 0

            def tear(self, payload):
                nonlocal count
                if len(payload) > 100:
                    count += 1
                    if count == shard + 2:
                        assert queued.wait(5)
                        assert writer.stats.queued >= 3
                        write(self, payload[:117])
                        self._stream.flush()
                        os.fsync(self._stream.fileno())
                        os._exit(79)
                return write(self, payload)

            StreamingWavShardWriter._write_bytes = tear
        for i in range(start, 17):
            frame, block = inputs(i, rate)
            truth, labels = supervision(frame, i)
            writer.submit(
                frame, block, is_reset=i == 0, truth=truth, annotations=labels
            )
        if mode == "interrupt":
            queued.set()


@pytest.mark.parametrize("rate", [30, 60])
@pytest.mark.parametrize("shard", [3, 4, 5])
def test_partial_write_with_queued_frames(tmp_path, rate, shard):
    record(tmp_path / "control", rate, shard, "control")
    path = tmp_path / "torn"
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            "from tests.integration.test_async_recorder import record; "
            f"record({str(path)!r},{rate},{shard},'interrupt')",
        ],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        timeout=20,
    )
    assert child.returncode == 79
    assert not (path / "manifest.json").exists()
    with pytest.raises(DatasetLayoutError):
        SessionDataset.open(path)
    copy = tmp_path / "resume"
    shutil.copytree(path, copy)
    record(copy, rate, shard, "resume")

    def contents(root: Path):
        return {
            p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()
        }

    assert contents(tmp_path / "control") == contents(copy)
    assert not validate_dataset(copy, deep_audio=True).error_count


def test_cancel_discards_waiting_jobs_and_keeps_published_prefix(tmp_path, monkeypatch):
    path = tmp_path / "queued"
    writer = AsyncSessionRecorder(path, interval_config(), **recorder_kwargs())
    writer.begin_episode("scene", "env", "scene")
    for i in range(4):
        writer.submit(*inputs(i))
    assert writer.flush().committed == 3
    started = Event()
    append = SessionRecorder.append_frame

    def slow(*args, **kwargs):
        started.set()
        assert writer._canceling.wait(5)
        return append(*args, **kwargs)

    monkeypatch.setattr(SessionRecorder, "append_frame", slow)
    for i in range(4, 8):
        writer.submit(*inputs(i))
    assert started.wait(5)
    assert writer.cancel().completion_state == "incomplete"
    stats = writer.stats
    assert (stats.accepted, stats.written, stats.committed) == (8, 5, 3)
    assert stats.discarded == 3 and stats.uncommitted == 5
    assert not stats.queued and not stats.writing
    assert not validate_dataset(path, allow_incomplete=True).error_count
