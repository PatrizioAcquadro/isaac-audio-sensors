from __future__ import annotations

import numpy as np

from isaac_audio_sensors.core.backends._analytic.signals import (
    _file_source_content,
)


def test_file_source_content_plays_once_by_default() -> None:
    content = _file_source_content(
        np.array([1.0, 2.0, 3.0]),
        elapsed_samples=0,
        content_samples=8,
        loop_count=0,
    )

    assert content.tolist() == [1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def test_file_source_content_honors_finite_additional_loops() -> None:
    content = _file_source_content(
        np.array([1.0, 2.0, 3.0]),
        elapsed_samples=2,
        content_samples=8,
        loop_count=1,
    )

    assert content.tolist() == [3.0, 1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 0.0]


def test_file_source_content_honors_infinite_loop_at_elapsed_offset() -> None:
    content = _file_source_content(
        np.array([1.0, 2.0, 3.0]),
        elapsed_samples=4,
        content_samples=7,
        loop_count=-1,
    )

    assert content.tolist() == [2.0, 3.0, 1.0, 2.0, 3.0, 1.0, 2.0]


def test_batched_file_reads_keep_independent_clocks_and_refresh_after_batch(
    monkeypatch,
):
    from isaac_audio_sensors.core.backends._analytic import signals
    from tests.helpers import source, time_window

    loads = []

    def load(path, *, sample_rate_hz):
        loads.append((path, sample_rate_hz))
        return np.arange(10.0) + len(loads), str(path)

    monkeypatch.setattr(signals, "_load_public_waveform", load)
    emitter = source("tone", audio_asset_path="probe.wav")

    def read(start):
        return signals._scheduled_window_signal(
            emitter,
            sample_rate_hz=16000,
            time_window=time_window(
                start_time_s=start / 16000, end_time_s=(start + 2) / 16000
            ),
        ).signal

    with signals.waveform_batch():
        np.testing.assert_array_equal(read(0), [1, 2])
        np.testing.assert_array_equal(read(4), [5, 6])
    assert len(loads) == 1
    np.testing.assert_array_equal(read(0), [2, 3])
