"""Protect performance qualification from hidden cold costs and scheduling drift."""

import gc
import os
from copy import deepcopy

import pytest

from tools.validation.audio_runtime_performance import (
    GpuMonitor,
    defer_full_collection,
    distribution,
    onsets,
    runner_revision,
    summarize,
    window_work,
)


def test_extracted_runner_does_not_claim_caller_checkout(tmp_path):
    assert runner_revision(tmp_path) == {"branch": None, "commit": None}


def rows():
    result = []
    for tick in range(600):
        row = dict(
            simulation_ms=3, acquire_wall_ms=5, overdue_ticks=2, unprocessed_samples=0
        )
        if (tick + 1) % 6 == 0:
            row.update(
                sdk_ready_ms=130 if tick == 5 else 30,
                pcm_to_sdk_gpu_ms=25,
                acquire_wall_ms=5,
                consumer_cpu_ms=0.2,
                deadline_to_sdk_ms=35,
                window_age_wall_ms=135,
                phase="startup" if tick < 60 else "steady",
                events=1,
                simulation_ms=3,
                overdue_ticks=2,
                unprocessed_samples=0,
            )
        result.append(row)
    return result


def test_cold_cost_and_distribution_tails_are_retained():
    result = summarize(rows(), 1, 10.03)
    assert result["interactive_timing_pass"]
    assert result["steady"]["sdk_ready_ms"]["p95"] == 30
    assert result["startup_updates"][0]["sdk_ready_ms"] == 130
    assert result["updates"] == 100
    assert result["aggregate_simulated_s_per_wall_s"] == pytest.approx(10 / 10.03)
    assert distribution([1, 2, 3, 100])["maximum"] == 100
    assert distribution([]) == {"n": 0}


def test_whole_window_includes_previous_five_acquisitions_and_simulation():
    result = window_work(rows())
    assert result["sdk"]["p95"] == 55
    assert result["simulation_sdk_consumer"]["p95"] == pytest.approx(73.2)


@pytest.mark.parametrize(
    "change",
    [
        {"sdk_ready_ms": 60},
        {"deadline_to_sdk_ms": 120},
        {"skipped_windows": 1},
        {"discontinuities": 1},
        {"overdue_ticks": 100},
    ],
)
def test_bad_latency_or_backlog_does_not_qualify(change):
    values = deepcopy(rows())
    for row in values:
        if row.get("phase") == "steady":
            row.update(change)
    assert not summarize(values, 1, 10)["interactive_timing_pass"]


def test_slow_training_does_not_qualify_as_realtime():
    assert not summarize(rows(), 16, 20)["interactive_timing_pass"]
    assert not summarize(rows(), 1, 10, paced=False)["interactive_timing_pass"]


def test_missing_onset_cannot_match_a_later_speech_segment():
    import numpy as np

    pcm = np.zeros((4, 32000))
    pcm[:, 1600:3200] = 0.01
    pcm[:, 16000:17600] = 0.01
    acquisition = [
        dict(window_end_wall=10 + (i + 1) / 60, acquired_wall=10 + (i + 1) / 60 + 0.005)
        for i in range(120)
    ]
    acquisition[65].update(
        sdk_ready_ms=30, audio_s=1.1, source_correct=True, ready_wall=11.13
    )
    result = onsets(pcm, acquisition, 10)
    assert result[0]["wall_response_upper_ms"] is None
    assert result[1]["audio_response_ms"] == pytest.approx(100)
    assert result[1]["wall_response_lower_ms"] < result[1]["wall_response_upper_ms"]


@pytest.mark.parametrize("kind,sm", [("C", 0), ("G", 5)])
def test_external_activity_and_missing_monitoring_prevent_qualification(kind, sm):
    monitor = GpuMonitor()
    assert not monitor.assessment(0, 2)["clean"]
    monitor.samples = [dict(wall=1, processes=[])]
    assert not monitor.assessment(0, 2)["clean"]
    own = dict(pid=os.getpid(), kind="C+G", sm=80, framebuffer_mb=1000)
    monitor.samples = [dict(wall=1, processes=[own])]
    assert monitor.assessment(0, 2)["clean"]
    monitor.samples[0]["processes"].append(
        dict(pid=os.getpid() + 1, kind=kind, sm=sm, framebuffer_mb=100)
    )
    assert not monitor.assessment(0, 2)["clean"]


def test_clock_check_rejects_corruption_inside_a_complete_window():
    from tools.validation.indoor_capture import check_timeline

    ticks = []
    for i in range(1, 7):
        end = i * 16000 // 60
        tick = dict(
            tick=i - 1,
            physics_step=180 + i,
            simulated_s=(180 + i) / 60,
            sensor_s=i / 60,
            sample_count=end - (i - 1) * 16000 // 60,
            acquired_samples=end,
            written_samples=end,
        )
        if i % 2 == 0:
            tick.update(
                camera_frame=1 + i // 2,
                render_generation=180 + i // 2,
                rgb_mean=150,
                rgb_variance=100,
                valid_depth_fraction=0.8,
            )
        ticks.append(tick)
    ticks[-1].update(sdk_ready_ms=10, processed_samples=1600, observation_s=0.1)
    trace = dict(rows=ticks, physics_start=180, frame_start=1, render_start=180)
    check_timeline(trace, mode="record", camera_hz=30, depth=True)
    fast = deepcopy(trace)
    for tick in fast["rows"]:
        tick.update(
            sdk_ready_ms=10,
            processed_samples=tick["acquired_samples"],
            observation_s=tick["sensor_s"],
        )
    check_timeline(fast, mode="record", camera_hz=30, depth=True, observation_hz=60)
    del fast["rows"][2]["sdk_ready_ms"]
    with pytest.raises(ValueError, match="cadence mismatch at step 3"):
        check_timeline(fast, mode="record", camera_hz=30, depth=True, observation_hz=60)

    for index, key, value in (
        (0, "sample_count", 267),
        (2, "acquired_samples", 799),
        (3, "physics_step", 183),
        (5, "simulated_s", 3.10001),
        (3, "camera_frame", 2),
        (3, "render_generation", 181),
        (1, "valid_depth_fraction", 0),
        (1, "rgb_variance", 0),
        (5, "processed_samples", 1599),
        (5, "observation_s", 0),
        (1, "written_samples", 266),
        (2, "sensor_s", 0.049),
        (4, "sdk_ready_ms", 10),
    ):
        corrupt = deepcopy(trace)
        corrupt["rows"][index][key] = value
        with pytest.raises(ValueError, match=f"step {index + 1}"):
            check_timeline(corrupt, mode="record", camera_hz=30, depth=True)


def test_live_recording_reopens_fractional_blocks_exactly(tmp_path):
    import numpy as np

    sf = pytest.importorskip("soundfile")
    from examples.isaac_lab.indoor_single_voice import NOMINAL_SQUARE
    from tools.validation.indoor_capture import LiveWaveform

    path = tmp_path / "live.wav"
    recorder = LiveWaveform(path, NOMINAL_SQUARE)
    pcm = np.random.default_rng(11700).normal(size=(4, 1600)).astype("float32")
    for i in range(6):
        row = dict(tick=i)
        end = (i + 1) * 16000 // 60
        recorder.append(row, pcm[:, i * 16000 // 60 : end])
        assert row["written_samples"] == end
    recorder.writer.close()
    assert recorder.verify(pcm)["exact"]
    sf.write(path, pcm.T[:-1], 16000, subtype="FLOAT")
    with pytest.raises(ValueError, match="Reopened"):
        recorder.verify(pcm)


def test_direction_at_exclusive_end_cannot_answer_next_blocks_onset():
    import numpy as np

    pcm = np.zeros((4, 16000))
    pcm[:, 8000:11200] = 0.01
    ticks = [
        dict(window_end_wall=(i + 1) / 60, acquired_wall=(i + 1) / 60 + 0.003)
        for i in range(60)
    ]
    for index in (29, 35):
        ticks[index].update(
            sdk_ready_ms=10,
            audio_s=(index + 1) / 60,
            source_correct=True,
            ready_wall=(index + 1) / 60 + 0.01,
        )
    (response,) = onsets(pcm, ticks, 0)
    assert response["audio_response_ms"] == pytest.approx(100)
    assert response["wall_response_lower_ms"] > 0
    ticks[35]["source_correct"] = False
    assert onsets(pcm, ticks, 0)[0]["audio_response_ms"] is None


def test_trial_restores_process_collection_on_failure():
    original = gc.get_threshold()
    with (
        pytest.raises(RuntimeError, match="interrupted"),
        defer_full_collection() as timing,
    ):
        assert gc.get_threshold()[:2] == original[:2]
        raise RuntimeError("interrupted")
    assert gc.get_threshold() == original
    assert timing.keys() == {"before_ms", "after_ms"}
