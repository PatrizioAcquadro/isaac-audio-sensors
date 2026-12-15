"""Bounded, single-producer recording with one owner for all disk state."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, replace
from queue import Full
from threading import BoundedSemaphore, Event, Lock, get_ident
from time import perf_counter

from isaac_audio_sensors.core.types import AudioSensorFrame, MicrophoneSignalBlock

from .manifest import AudioDatasetManifest
from .recorder import SessionRecorder, SessionRecorderError
from .truth import AnnotationRecord, FrameTruth


@dataclass(slots=True)
class RecordingStats:
    """Frame counts since open, including the recovered prefix in all totals."""

    accepted: int = 0
    queued: int = 0
    writing: int = 0
    written: int = 0
    committed: int = 0
    rejected: int = 0
    discarded: int = 0
    peak_pending: int = 0
    backpressure_count: int = 0
    wait_seconds: float = 0.0
    last_write_seconds: float = 0.0
    max_write_seconds: float = 0.0
    failed_index: int | None = None

    @property
    def uncommitted(self) -> int:
        """Accepted frames outside the published prefix, including discards."""
        return self.accepted - self.committed


class AsyncSessionRecorder:
    """Own a SessionRecorder on a dedicated thread. Use from one producer.

    Pass SessionRecorder arguments and optionally max_pending or resume=True.
    submit returns a reserved dataset index after copying the host payload.
    Validation, append and promotion run in order. A worker failure poisons
    the session and is raised at the next operation, including flush or close.
    Use as a context manager to close on success and cancel on exceptions.
    """

    def __init__(self, *args, max_pending: int = 32, resume: bool = False, **kwargs):
        if type(max_pending) is not int or max_pending < 1:
            raise ValueError("max_pending must be a positive integer")
        if type(resume) is not bool:
            raise TypeError("resume must be a bool")
        self._owner = get_ident()
        self._slots = BoundedSemaphore(max_pending)
        self._lock = Lock()
        self._canceling = Event()
        self._error: BaseException | None = None
        self._closed = False
        self._manifest: AudioDatasetManifest | None = None
        self._pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="audio-writer"
        )
        factory = SessionRecorder.resume if resume else SessionRecorder
        try:
            self._writer = self._pool.submit(factory, *args, **kwargs).result()
        except BaseException:
            self._pool.shutdown()
            raise
        n = self._writer.next_dataset_frame_index
        self._stats = RecordingStats(accepted=n, written=n, committed=n)
        self._episode = self._writer._current_episode is not None

    @property
    def stats(self) -> RecordingStats:
        """Snapshot. Only committed frames are covered by published markers."""
        with self._lock:
            return replace(self._stats)

    @property
    def next_dataset_frame_index(self) -> int:
        return self.stats.accepted

    def _check(self):
        if get_ident() != self._owner:
            raise RuntimeError("Use the recorder from its creating thread")
        if self._error is not None:
            raise SessionRecorderError(
                f"Recording failed at index {self.stats.failed_index}: {self._error}"
            ) from self._error
        if self._closed:
            raise RuntimeError("Recorder is closed")

    def _barrier(self, operation, *args, **kwargs):
        self.flush()
        try:
            return self._pool.submit(operation, *args, **kwargs).result()
        except BaseException as exc:
            with self._lock:
                self._error = exc
                self._stats.failed_index = self._stats.written
            raise
        finally:
            with self._lock:
                self._stats.committed = self._writer.committed_frames

    def begin_episode(self, *args, **kwargs) -> str:
        """Drain earlier work and open the next episode."""
        result = self._barrier(self._writer.begin_episode, *args, **kwargs)
        self._episode = True
        return result

    def submit(
        self,
        frame: AudioSensorFrame,
        signal_block: MicrophoneSignalBlock | None,
        *,
        is_reset: bool = False,
        truth: FrameTruth | None = None,
        annotations: Sequence[AnnotationRecord] = (),
        timeout: float | None = None,
    ) -> int:
        """Queue an owned copy. Block for capacity or raise queue.Full on timeout.

        A timeout of zero never waits. Retry the same frame on Full. Do not
        advance the producer cursor until this call returns successfully.
        """
        self._check()
        if not self._episode:
            raise RuntimeError("begin_episode() must be called first")
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must be non-negative")
        if not self._slots.acquire(blocking=False):
            start = perf_counter()
            acquired = self._slots.acquire(timeout=timeout)
            with self._lock:
                self._stats.backpressure_count += 1
                self._stats.wait_seconds += perf_counter() - start
                if not acquired:
                    self._stats.rejected += 1
            if not acquired:
                raise Full("Recording queue is full")
        try:
            # Truth owns immutable mappings. Only frame diagnostics, signal
            # storage and the caller's annotation container need isolation.
            payload = (
                deepcopy(frame),
                deepcopy(signal_block),
                is_reset,
                truth,
                tuple(annotations),
            )
            self._check()
            with self._lock:
                stats = self._stats
                index = stats.accepted
                self._pool.submit(self._write, index, *payload)
                stats.accepted += 1
                stats.queued += 1
                stats.peak_pending = max(
                    stats.peak_pending, stats.queued + stats.writing
                )
            return index
        except BaseException:
            self._slots.release()
            raise

    def _write(self, index, frame, block, reset, truth, annotations):
        try:
            with self._lock:
                stats = self._stats
                stats.queued -= 1
                if self._canceling.is_set() or self._error is not None:
                    stats.discarded += 1
                    return
                stats.writing = 1
            start = perf_counter()
            try:
                result = self._writer.append_frame(
                    frame, block, is_reset=reset, truth=truth, annotations=annotations
                )
                if not result.accepted or result.dataset_frame_index != index:
                    raise SessionRecorderError(
                        result.reason or "Unexpected frame index"
                    )
            except BaseException as exc:
                with self._lock:
                    self._error = exc
                    stats.failed_index = index
                    stats.discarded += 1
            finally:
                elapsed = perf_counter() - start
                with self._lock:
                    stats.writing = 0
                    stats.written += int(self._error is None)
                    stats.committed = self._writer.committed_frames
                    stats.last_write_seconds = elapsed
                    stats.max_write_seconds = max(stats.max_write_seconds, elapsed)
        finally:
            self._slots.release()

    def flush(self) -> RecordingStats:
        """Wait for all appends. A partial or pending shard remains unpublished."""
        self._check()
        self._pool.submit(lambda: None).result()
        self._check()
        return self.stats

    def end_episode(self) -> None:
        """Drain and end the current episode before switching streams."""
        self._barrier(self._writer.end_episode)
        self._episode = False

    def close(self) -> AudioDatasetManifest:
        """Drain, end any open episode, finalize and join the writer."""
        return self._finish(cancel=False)

    def cancel(self) -> AudioDatasetManifest:
        """Skip queued work, finish any in-flight append and mark incomplete."""
        return self._finish(cancel=True)

    def _finish(self, *, cancel):
        if self._manifest is not None:
            return self._manifest
        if get_ident() != self._owner:
            raise RuntimeError("Use the recorder from its creating thread")
        if cancel:
            self._canceling.set()
        try:
            if cancel:
                self._manifest = self._barrier(self._writer.cancel)
            else:
                if self._episode:
                    self.end_episode()
                self._manifest = self._barrier(self._writer.finalize)
            return self._manifest
        finally:
            if not self._closed:
                try:
                    if self._manifest is None:
                        self._pool.submit(self._writer._release_after_failure).result()
                finally:
                    self._closed = True
                    self._pool.shutdown()

    def __enter__(self):
        self._check()
        return self

    def __exit__(self, exc_type, exc, tb):
        self._finish(cancel=exc_type is not None)
