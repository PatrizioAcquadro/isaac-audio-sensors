"""Continuity checks and a synchronous SDK waveform sink for the Lab benchmark."""

from __future__ import annotations

import math
import time


def check_timeline(measurement, *, mode, camera_hz, depth, observation_hz=10):
    """Reconcile independent live counters on the episode's 60 Hz grid."""
    origin = measurement["physics_start"]
    frame = measurement["frame_start"]
    render = measurement["render_start"]
    for i, row in enumerate(measurement["rows"], 1):
        if (
            row["tick"] != i - 1
            or row["physics_step"] != origin + i
            or not math.isclose(
                row["simulated_s"], (origin + i) / 60, rel_tol=0, abs_tol=1e-9
            )
        ):
            raise ValueError(f"Physics clock mismatch at step {i}")
        due = bool(camera_hz and i % (60 // camera_hz) == 0)
        if due != ("camera_frame" in row):
            raise ValueError(f"Camera cadence mismatch at step {i}")
        if due:
            frame += 1
            render += 1
            if row["camera_frame"] != frame or row["render_generation"] != render:
                raise ValueError(f"Stale camera or render counter at step {i}")
            if not (
                row["rgb_mean"] >= 30
                and row["rgb_variance"] >= 15
                and (not depth or row["valid_depth_fraction"] >= 0.1)
            ):
                raise ValueError(f"Invalid camera data at step {i}")
        observed = mode in ("full", "record") and i % (60 // observation_hz) == 0
        if observed != ("sdk_ready_ms" in row):
            raise ValueError(f"Observation cadence mismatch at step {i}")
        if mode == "off":
            if "sample_count" in row:
                raise ValueError(f"Unexpected audio at step {i}")
            continue
        end = i * 16000 // 60
        start = (i - 1) * 16000 // 60
        if (
            row["sample_count"] != end - start
            or row["acquired_samples"] != end
            or not math.isclose(row["sensor_s"], i / 60, rel_tol=0, abs_tol=1e-9)
        ):
            raise ValueError(f"Sample clock mismatch at step {i}")
        if observed and (
            row["processed_samples"] != end
            or not math.isclose(row["observation_s"], i / 60, rel_tol=0, abs_tol=1e-9)
        ):
            raise ValueError(f"Stale observation at step {i}")
        if mode == "record" and row["written_samples"] != end:
            raise ValueError(f"Recording clock mismatch at step {i}")


def check_observation_fields(outputs, shape):
    """Validate the saved policy tensors without requiring Lab or CUDA."""
    import numpy as np

    expected = {
        "observation_mask": shape,
        "doa_mask": shape,
        "ambiguity_mask": shape,
        "observations_truncated": shape[:2],
        "candidate_bearings_truncated": shape,
        "candidate_elevations_truncated": shape,
    }
    for name in (
        "detection_score",
        "bearing_deg",
        "elevation_deg",
        "bearing_confidence",
        "candidate_bearing_deg",
        "candidate_elevation_deg",
    ):
        expected[name] = expected[name + "_mask"] = (
            shape + (2,) if name.startswith("candidate") else shape
        )
    if outputs.keys() != expected.keys():
        raise ValueError("Missing or unexpected Lab observation fields")
    for name, dims in expected.items():
        values = outputs[name]
        dtype = (
            bool
            if name.endswith("_mask")
            else np.int64
            if name.endswith("_truncated")
            else np.float32
        )
        if (
            values.shape != dims
            or values.dtype != dtype
            or (dtype is np.int64 and (values < 0).any())
            or (dtype is np.float32 and values[~outputs[name + "_mask"]].any())
        ):
            raise ValueError(f"Invalid Lab field or unavailable value: {name}")


class LiveWaveform:
    """Record received CUDA blocks synchronously. Finalize and read back separately."""

    def __init__(self, path, microphones):
        from isaac_audio_sensors.core.io import ContinuousWaveformWriter

        self.writer = ContinuousWaveformWriter(path)
        self.ids = tuple(m.mic_id for m in microphones)
        self.positions = tuple(m.relative_position_m for m in microphones)
        self.cursor = 0

    def append(self, row, samples):
        from isaac_audio_sensors.core.types import (
            AudioTimeWindow,
            MicrophoneSignalBlock,
        )

        copied = time.perf_counter()
        end = self.cursor + samples.shape[1]
        block = MicrophoneSignalBlock(
            samples=samples,
            microphone_ids=self.ids,
            microphone_positions_m=self.positions,
            array_id="array",
            sample_rate_hz=16000,
            time_window=AudioTimeWindow(
                start_time_s=self.cursor / 16000,
                end_time_s=end / 16000,
                frame_index=row["tick"],
            ),
            clock_domain="simulation",
            discontinuity=False,
            channel_validity=(True,) * len(self.ids),
            channel_clipping=(None,) * len(self.ids),
            producer_id="lab",
            provenance="received mixture",
        )
        prepared = time.perf_counter()
        receipt = self.writer.write_signal_block(frame_id=str(row["tick"]), block=block)
        done = time.perf_counter()
        if (
            receipt.diagnostics["start_sample"] != self.cursor
            or receipt.diagnostics["end_sample"] != end
        ):
            raise ValueError(f"Noncontiguous writer receipt at sample {self.cursor}")
        self.cursor = end
        row.update(
            written_samples=end,
            writer_block_ms=(prepared - copied) * 1000,
            writer_append_ms=(done - prepared) * 1000,
        )

    def verify(self, pcm):
        import numpy as np
        import soundfile as sf

        samples, rate = sf.read(self.writer.path, dtype="float32", always_2d=True)
        if (
            rate != 16000
            or self.cursor != samples.shape[0]
            or not np.array_equal(samples.T, pcm)
        ):
            raise ValueError("Reopened WAV differs from received audio")
        return dict(
            samples_per_channel=self.cursor,
            channels=samples.shape[1],
            bytes=self.writer.path.stat().st_size,
            exact=True,
        )
