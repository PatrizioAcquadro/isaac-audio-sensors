"""Compare two listener_scaling trial directories offline, independently of timing."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from tools.validation.indoor_capture import check_observation_fields
from tools.validation.listener_scaling import check_clock


def compare_fields(left, right):
    """Only present directions and their confidence have numerical tolerances."""
    if left.keys() != right.keys():
        raise ValueError(f"Different trace fields: {left.keys() ^ right.keys()}")
    differences = {}
    failed = []
    for key, a in left.items():
        b = right[key]
        if a.shape != b.shape or a.dtype != b.dtype:
            raise ValueError(f"Incompatible shape or dtype for {key}")
        if not np.isfinite(a).all() or not np.isfinite(b).all():
            raise ValueError(f"Nonfinite {key}")
        if np.array_equal(a, b):
            continue
        delta = a.astype(float) - b
        limit = 0
        if key in ("bearing_deg", "candidate_bearing_deg", "bearing_confidence"):
            valid = left[key + "_mask"] & right[key + "_mask"]
            if key != "bearing_confidence":
                delta[valid] = (delta[valid] + 180) % 360 - 180
            limit = np.where(valid, 1e-5 if key == "bearing_confidence" else 0.1, 0)
        differences[key] = float(np.abs(delta).max())
        if not np.issubdtype(a.dtype, np.floating) or np.any(np.abs(delta) > limit):
            failed.append(key)
    return dict(differences=differences, failed=failed)


def read_trial(path, cfg):
    with np.load(path / "trace.npz", allow_pickle=False) as data:
        trace = dict(data)
    ticks, envs, channels = 60 * cfg["seconds"], cfg["envs"], cfg["mics"]
    stride = 60 // cfg["hz"]
    # Check both artifacts independently. Matching omissions or a broadcast
    # scalar in a damaged clock column must not pass as agreement.
    blocks, reads = (ticks, envs), (ticks // stride, envs)
    shapes = {
        "pcm": (*blocks, channels, 267),
        "truth": (ticks + 1, envs, cfg["sources"]),
        "channel_validity": (*blocks, channels),
    }
    for key in (
        "start_sample",
        "end_sample",
        "valid_samples",
        "lost_samples",
        "episode_id",
        "discontinuity",
    ):
        shapes[key] = blocks
    for key in (
        "observation_start_sample",
        "observation_end_sample",
        "activity_detected",
        "acquisition_fault",
        "discontinuity_count",
    ):
        shapes[key] = reads
    check_observation_fields(
        {k: v for k, v in trace.items() if k not in shapes}, (*reads, 32)
    )
    for key, shape in shapes.items():
        if key not in trace or trace[key].shape != shape:
            raise ValueError(f"Missing or malformed {key} in {path}")
    clock = check_clock(trace, ticks, stride, np.zeros(envs, bool), cfg["native"])
    if any(clock.values()):
        raise ValueError(f"Invalid sample or observation clock in {path}: {clock}")
    if cfg["record"]:
        import soundfile as sf

        for i in range(envs):
            samples, rate = sf.read(
                path / f"mic{i}.wav", dtype="float32", always_2d=True
            )
            keep = np.arange(267) < trace["valid_samples"][:, i, None]
            pcm = trace["pcm"][:, i].transpose(0, 2, 1)[keep]
            if rate != 16000 or not np.array_equal(samples, pcm):
                raise ValueError(f"Recording differs from trace in {path}, row {i}")
    return trace


def compare_trials(left, right):
    paths = (left, right)
    configs = [json.loads((p.parent / "config.json").read_text()) for p in paths]
    for key in ("envs", "mics", "seconds", "hz", "sources", "native", "probe"):
        if configs[0][key] != configs[1][key]:
            raise ValueError(f"Unmatched {key}")
    a, b = (read_trial(p, cfg) for p, cfg in zip(paths, configs, strict=True))
    compared = compare_fields(a, b)
    return dict(
        signal_pass=not compared["failed"],
        fields=len(a),
        updates=a["observation_end_sample"].size,
        sample_values=int(a["valid_samples"].sum()) * configs[0]["mics"],
        **compared,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    result = compare_trials(args.left, args.right)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["signal_pass"] else 1)
