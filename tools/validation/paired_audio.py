"""Replay a pair of 16 kHz multichannel WAVs on their original 50 ms grids."""

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import welch

from examples.isaac_lab.indoor_single_voice import NOMINAL_SQUARE
from isaac_audio_sensors.core.perception import AudioPerceptionPipeline
from isaac_audio_sensors.core.plugins import AuditokActivityDetector
from isaac_audio_sensors.core.plugins.standard_doa import MaintainedDoaEstimator
from isaac_audio_sensors.core.types import (
    AudioTimeWindow,
    MicrophoneArraySpec,
    MicrophoneSignalBlock,
    MicrophoneSpec,
)
from tools.validation.capture_check import pair_delays

RATE = 16000
HOP = 800
POSITIONS = tuple(m.relative_position_m for m in NOMINAL_SQUARE)


def replay(samples, timestamps_ms=None, validity=None, positions=POSITIONS):
    """One new scalar SDK stream. Segment labels never enter perception."""
    x = np.asarray(samples, dtype=np.float32)
    m = len(positions)
    if (
        m < 2
        or x.ndim != 2
        or x.shape[1] != m
        or not len(x)
        or len(x) % HOP
        or not np.isfinite(x).all()
    ):
        raise ValueError("Expected finite, complete samples by microphone")
    n = len(x) // HOP
    times = np.arange(n) * 50 if timestamps_ms is None else np.asarray(timestamps_ms)
    if (
        times.shape != (n,)
        or times.dtype.kind not in "iu"
        or times[0] < 0
        or not np.all(np.diff(times.astype(float)) == 50)
    ):
        raise ValueError("Expected continuous integer timestamps in milliseconds")
    masks = np.ones((n, m), bool) if validity is None else np.asarray(validity)
    if masks.shape != (n, m) or masks.dtype.kind != "b":
        raise ValueError("Expected a Boolean validity mask per block and microphone")

    microphones = tuple(
        MicrophoneSpec(mic_id=str(i), relative_position_m=tuple(p))
        for i, p in enumerate(positions)
    )
    array = MicrophoneArraySpec(
        array_id="rig",
        prim_path="/Array",
        sample_rate_hz=RATE,
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        microphones=microphones,
    )
    pipeline = AudioPerceptionPipeline(
        activity_detector=AuditokActivityDetector(
            energy_threshold_dbfs=-40.5,
            analysis_window_s=0.05,
            min_activity_s=0.10,
            max_silence_s=0.10,
        ),
        doa_estimator=MaintainedDoaEstimator(),
    )
    rows = []
    for i, chunk in enumerate(x.reshape(n, HOP, m)):
        t = int(times[i])
        block = MicrophoneSignalBlock(
            samples=np.ascontiguousarray(chunk.T),
            microphone_ids=tuple(mic.mic_id for mic in microphones),
            microphone_positions_m=tuple(map(tuple, positions)),
            array_id="rig",
            sample_rate_hz=RATE,
            time_window=AudioTimeWindow(
                start_time_s=t / 1000, end_time_s=(t + 50) / 1000, frame_index=i
            ),
            clock_domain="sample_clock",
            discontinuity=i == 0,
            channel_validity=tuple(masks[i].tolist()),
            channel_clipping=(None,) * m,
            producer_id="received_pcm",
            provenance="replay/trace",
        )
        frame = pipeline.process(block, array, frame_id=f"block_{i}")
        diag = frame.diagnostics["perception"]
        margin = (diag.get("detector_diagnostics") or {}).get("margin_db")
        obs = frame.observations
        doa = obs[0].doa if obs else None
        bearing = doa.estimated_bearing_deg if doa else None
        rows.append(
            dict(
                timestamp_ms=t,
                valid=masks[i].tolist(),
                activity_mask=diag["activity_ran"],
                active=diag["activity_detected"],
                margin_db=margin,
                above=margin > 0 if margin is not None else None,
                bearing_deg=bearing,
                bearing_mask=bearing is not None,
                ambiguity=doa.ambiguity_class if doa else None,
            )
        )
    return rows


def summarize(rows, start_s, end_s, bearing_deg=None, *, edges=False):
    """Contained blocks only. None denotes scheduled silence, not unknown truth."""
    if (
        not np.isfinite([start_s, end_s]).all()
        or start_s >= end_s
        or (bearing_deg is not None and not np.isfinite(bearing_deg))
    ):
        raise ValueError("Invalid segment")
    selected = [
        r
        for r in rows
        if r["timestamp_ms"] / 1000 >= start_s
        and (r["timestamp_ms"] + 50) / 1000 <= end_s
    ]
    if (
        not selected
        or start_s < rows[0]["timestamp_ms"] / 1000
        or end_s > (rows[-1]["timestamp_ms"] + 50) / 1000
    ):
        raise ValueError("Incomplete segment or no complete blocks")
    valid = [r for r in selected if r["activity_mask"]]
    detected = [r for r in valid if r["active"]]
    found = [r["bearing_deg"] for r in valid if r["bearing_mask"]]
    errors = (
        []
        if bearing_deg is None
        else [abs((b - bearing_deg + 180) % 360 - 180) for b in found]
    )
    hits = sum(e <= 20 for e in errors)
    onset = offset = None
    if edges and detected:
        onset = detected[0]["timestamp_ms"] + 50 - start_s * 1000
        # First inactive endpoint after the scheduled stop, censored at 1 s.
        after = [
            r for r in rows if end_s < (r["timestamp_ms"] + 50) / 1000 <= end_s + 1
        ]
        for r in after:
            if not r["activity_mask"]:
                break
            if not r["active"]:
                offset = r["timestamp_ms"] + 50 - end_s * 1000
                break
    return dict(
        blocks=len(selected),
        valid=len(valid),
        active=len(detected),
        coverage=len(detected) / len(valid) if valid else None,
        crossings=sum(r["above"] for r in valid),
        margin_db=float(np.median([r["margin_db"] for r in valid])) if valid else None,
        resolved=len(found),
        error_deg=float(np.median(errors)) if errors else None,
        misses=len(valid) - hits if bearing_deg is not None else 0,
        extras=len(found) - hits,
        onset_ms=onset,
        offset_ms=offset,
    )


def mix_ambient(samples, ambient):
    """Repeat a simultaneous ambient recording without normalizing or shifting it."""
    if (
        samples.ndim != 2
        or ambient.ndim != 2
        or samples.shape[1] != ambient.shape[1]
        or not len(ambient)
    ):
        raise ValueError("Ambient channel mismatch or empty recording")
    return samples + ambient[np.arange(len(samples)) % len(ambient)]


def signal_summary(samples, start, end, positions=POSITIONS):
    """Measure on the sample interval, independently of detector decisions."""
    x = samples[round(start * RATE) : round(end * RATE)].astype(float)
    if len(x) < 2:
        raise ValueError("Empty signal interval")
    f, psd = welch(x, RATE, nperseg=min(1024, len(x)), axis=0)

    def db(p):
        return float(10 * np.log10(p)) if p > 0 else None

    bands = (0, 300, 1000, 3000, 6000, 8001)
    power = [
        db(psd[(f >= a) & (f < b)].sum(axis=0).mean() * f[1])
        for a, b in zip(bands[:-1], bands[1:], strict=True)
    ]
    pts = np.asarray(positions)
    extent = np.linalg.norm(pts[:, None] - pts[None, :], axis=2).max()
    limit = max(6, int(np.ceil(extent * RATE / 343)) + 1)
    if len(x) <= limit + 1:
        raise ValueError("Segment too short for array aperture")
    delays = pair_delays(x, limit)
    return dict(
        channel_dbfs=[db(p) for p in np.mean(x * x, axis=0)],
        band_dbfs=power,
        pair_samples=[float(lag) if sign else None for lag, sign in delays],
    )


def fixture(folder):
    """Deterministic synthetic pair with a three-sample front/back delay."""
    folder.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(41)
    pulse = rng.normal(0, 0.008, RATE)
    sim = np.zeros((2 * RATE, 4))
    for i, lag in enumerate((3, 3, 0, 0)):
        start = RATE // 2 + lag
        sim[start : start + RATE, i] = pulse
    real = 1.5 * sim + rng.normal(0, 0.001, sim.shape)
    for name, x in (("recorded", real), ("simulated", sim)):
        sf.write(folder / f"{name}.wav", x, RATE, subtype="FLOAT")
    spec = dict(
        recorded="recorded.wav",
        simulated="simulated.wav",
        timed_bursts=True,
        segments=[[0, 0.5, None], [0.5, 1.5, 0], [1.5, 2, None]],
    )
    (folder / "pair.json").write_text(json.dumps(spec, indent=2))


def paired(spec_path):
    spec = json.loads(spec_path.read_text())
    output = {}
    positions = spec.get("positions_m", POSITIONS)
    if not spec["segments"]:
        raise ValueError("No scoring intervals")
    for key in ("recorded", "simulated"):
        x, fs = sf.read(spec_path.parent / spec[key], dtype="float32", always_2d=True)
        if fs != RATE:
            raise ValueError("Expected 16 kHz")
        inputs = {key: x}
        if key == "simulated" and "ambient" in spec:
            noise, fs = sf.read(
                spec_path.parent / spec["ambient"], dtype="float32", always_2d=True
            )
            if fs != RATE:
                raise ValueError("Expected 16 kHz ambient")
            inputs["simulated_ambient"] = mix_ambient(x, noise)
        origin = spec.get(key + "_origin_s", 0)
        for variant, pcm in inputs.items():
            rows = replay(
                pcm,
                spec.get(key + "_timestamps_ms"),
                spec.get(key + "_validity"),
                positions,
            )
            summaries = []
            for a, b, angle in spec["segments"]:
                start, end = a + origin, b + origin
                timed = spec.get("timed_bursts", False) and angle is not None
                result = summarize(rows, start, end, angle, edges=timed)
                # Suppress acoustic measurements if any overlapping input is invalid.
                t0 = rows[0]["timestamp_ms"] / 1000
                intact = all(
                    all(r["valid"])
                    for r in rows
                    if r["timestamp_ms"] / 1000 < end
                    and (r["timestamp_ms"] + 50) / 1000 > start
                )
                result["signal"] = (
                    signal_summary(pcm, start - t0, end - t0, positions)
                    if intact
                    else None
                )
                summaries.append(result)
            output[variant] = dict(origin_s=origin, blocks=rows, segments=summaries)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    if args.fixture:
        fixture(args.path)
    else:
        print(json.dumps(paired(args.path), allow_nan=False))
