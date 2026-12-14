"""Matched development comparisons on archived 16 kHz Lab inputs.

Reference powers, isolated signals and directions stay on the scoring side.
Use the unmodified indoor_runtime_quality scorer to prepare each live capture.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from tools.validation import lab_perception as evaluation
from tools.validation.indoor_runtime_quality import direct_pcm, load_capture

HOP = evaluation.HOP


def channel_power(x):
    return np.square(x.astype(float)).reshape(len(x), -1, HOP).mean(-1)


def reflection_inputs(data, room, direct, *, constant_region=slice(None)):
    """Keep the room labels and residual fixed. Match clean power across channels."""
    received = data["samples"]
    if room.shape != direct.shape or room.shape != received.shape:
        raise ValueError("Room, direct and received samples must align")
    noise = received - room
    for x, key in (
        (room, "received_power"),
        (direct, "direct_power"),
        (noise, "noise_power"),
    ):
        power = channel_power(x).max(0)
        if not np.array_equal(power, data[key].reshape(-1)):
            raise ValueError(f"Saved {key} does not match the waveform")
    d, r = [channel_power(x).mean(0) for x in (direct, room)]
    if not d[constant_region].sum():
        raise ValueError("Constant gain needs a nonempty direct signal")
    constant = np.sqrt(r[constant_region].sum() / d[constant_region].sum())
    scale = np.sqrt(np.divide(r, d, out=np.ones_like(d), where=d > 0))
    matched = direct * np.repeat(scale, HOP)
    if not np.allclose(
        channel_power(matched).mean(0)[d > 0], r[d > 0], rtol=1e-6, atol=0
    ):
        raise ValueError("Pooled level match failed")
    variants = dict(
        room=received,
        direct=direct + noise,
        matched=(matched + noise).astype(np.float32),
        constant=(direct * constant + noise).astype(np.float32),
    )
    if any(
        not np.isfinite(x).all() or np.max(np.abs(x)) >= 1 for x in variants.values()
    ):
        raise ValueError("Invalid or clipped comparison PCM")
    return variants, dict(
        constant_gain=float(constant),
        gains=scale.tolist(),
        unmatched_steps=(np.flatnonzero((d == 0) & (r > 0)) + 1).tolist(),
    )


def prepare_reflections(directory: Path, *, constant_region=slice(None)):
    """Recompute the order-zero component using the saved source and poses."""
    data = evaluation.load_input(directory / "received-reference.npz")
    report = json.loads((directory / "report.json").read_text())
    load_capture(directory, report, data)
    direct = direct_pcm(directory, report)
    with np.load(directory / "source-pcm.npz") as f:
        variants, info = reflection_inputs(
            data, f["samples"], direct, constant_region=constant_region
        )
    return data, variants, info


def score_predictions(predictions, data, threshold_db=0.0):
    """Rescore predictions at their original endpoints when masks change."""
    rows = []
    for i, (p, _) in enumerate(zip(predictions, data["directions"], strict=True)):
        if p["time_s"] != (i + 1) / 10:
            raise ValueError(f"Incorrect observation timestamp at step {i + 1}")
        row = evaluation.assess(
            np.asarray(p["directions"]).reshape(-1, 3),
            p["diagnostic"],
            data,
            i,
            threshold_db,
        )
        for key in ("time_s", "activity", "ambiguity_count", "observations_truncated"):
            row[key] = p[key]
        rows.append(row)
    return rows


def metrics(rows):
    """Count extra events separately from windows containing multiple peaks."""
    valid = [r for r in rows if r["fully_resolvable"]]
    active = [r for r in valid if r["received_count"]]
    single = [r for r in active if r["received_count"] == 1]
    quiet = [r for r in valid if not r["received_count"]]
    weak = [r for r in active if 1 in r["source_indices"]]
    overlap = [r for r in weak if 0 in r["source_indices"]]
    errors = [e for r in active for e in r["errors"]]
    return dict(
        windows=len(rows),
        unavailable=sum(not r["available"] for r in rows),
        unresolved=len(rows) - len(valid),
        active=len(active),
        complete=sum(r["exact"] for r in active),
        misses=sum(r["misses"] for r in active),
        active_extras=sum(r["extras"] for r in active),
        weak=len(weak),
        weak_matches=sum(1 in r["matched_source_indices"] for r in weak),
        overlap=len(overlap),
        overlap_weak_matches=sum(1 in r["matched_source_indices"] for r in overlap),
        single=len(single),
        multiple_peak_windows=sum(r["detected"] > 1 for r in single),
        duplicate_peaks=sum(max(0, r["detected"] - 1) for r in single),
        quiet=len(quiet),
        quiet_extras=sum(r["detected"] for r in quiet),
        quiet_with_events=sum(bool(r["detected"]) for r in quiet),
        quiet_activity=sum(r["activity"] for r in quiet),
        angular_p95=float(np.percentile(errors, 95)) if errors else None,
        truncated=sum(r["observations_truncated"] for r in rows),
    )
