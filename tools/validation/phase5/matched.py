"""Compare Phase 5E repeats with the earlier build and the lower-rate arm."""

import argparse
import csv
from pathlib import Path

import numpy as np

from tools.validation.phase5.common import read
from tools.validation.phase5.deadlines import (
    STEADY,
    joined,
    same_fields,
    validate,
)
from tools.validation.phase5.paced import design, lower_rate

# These arrays stay on the 60 Hz acquisition clock even with a 20 Hz reader.
ACQUISITION = (
    "truth",
    "pcm",
    "start_sample",
    "end_sample",
    "valid_samples",
    "lost_samples",
    "episode_id",
    "discontinuity",
    "channel_validity",
)


def paired_rates(fast, slow):
    """Compare both systems on the same 20 Hz poses and the same two budgets."""
    a, b = fast[2], slow[2]
    inputs = [{k: t[k] for k in ACQUISITION} for t in (a, b)]
    different = same_fields(*inputs, a["pcm"].shape[1])
    if different:
        raise ValueError(f"Acquisition mismatch across rates: {different}")
    # The 20 Hz window spans three acquisition chunks. Its start differs by
    # design, and both boundaries are validated separately by read_trial.
    observations = [
        {
            k: v[step - 1 :: step]
            for k, v in data.items()
            if k not in ACQUISITION and k != "observation_start_sample"
        }
        for data, step in ((a, 3), (b, 1))
    ]
    changes = same_fields(*observations, a["pcm"].shape[1])
    row = dict(
        acquisition_fields=len(inputs[0]),
        observation_fields=len(observations[0]),
        changed_observations=" ".join(changes),
    )
    hits = []
    for name, run, stride in (("fast", fast, 1), ("slow", slow, 3)):
        # The common poses are at physics ticks 63, 66, ..., 480 for eight seconds.
        selected = np.arange(STEADY + 3, len(run[4]) + 1, 3) // stride - 1
        values = run[3][selected, :4]
        hits.append(values)
        delays = run[5][selected]
        row[name + "_complete"] = int(values.sum())
        for suffix, budget in (("1tick", 1), ("3ticks", 3)):
            counts = joined(values, delays, budget)
            for stage in ("ready", "copied", "done"):
                row[f"{name}_{stage}_{suffix}"] = counts["correct_" + stage]
    row["sets"] = hits[0].size
    row["gained"] = int((hits[1] & ~hits[0]).sum())
    row["lost"] = int((hits[0] & ~hits[1]).sum())
    return row


def paired_builds(old, new):
    from tools.validation.listener_parity import compare_fields

    comparison = compare_fields(old[2], new[2])
    delta = comparison["differences"]
    if set(delta).intersection(ACQUISITION):
        raise ValueError(f"Acquisition changed across builds: {delta}")
    row = dict(
        changed_fields=" ".join(delta),
        beyond_tolerance=" ".join(comparison["failed"]),
        bearing_max_deg=delta.get("bearing_deg", 0),
        changed_sets=int((old[3] != new[3]).sum()),
    )
    for name, run in (("prior", old), ("repeat", new)):
        counts = joined(run[3][STEADY:, :4], run[5][STEADY:], 1)
        for field in (
            "sets",
            "complete",
            "correct_ready",
            "correct_copied",
            "correct_done",
        ):
            row[name + "_" + field] = counts[field]
        row[name + "_ready_p95"] = run[1]["scheduled"]["p95"]
    return row


def trial(root, index, case, sidecars=True):
    path = root / f"{index:03}"
    attempt = read(path / "attempt.json")
    if attempt["status"] == "contaminated":
        path = root / f"{index:03}-repeat"
        attempt = read(path / "attempt.json")
    if attempt["status"] not in ("measured", "gate_failed") or any(
        attempt[k] != v for k, v in case.items()
    ):
        raise ValueError(f"Unusable attempt: {path}")
    return path.name, validate(path, case, sidecars=sidecars)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("elab1", type=Path)
    p.add_argument("elab3", type=Path)
    p.add_argument("lower", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--prior", type=Path, nargs=2, metavar=("ELAB1", "ELAB3"))
    args = p.parse_args()
    builds, rates = [], []
    for host, root in (("elab1", args.elab1), ("elab3", args.elab3)):
        plan = read(root / "plan.json")
        if not plan or plan != list(design(host, len(plan) // 8, plan[0]["seconds"])):
            raise ValueError("Wrong development plan")
        if host == "elab3":
            low = lower_rate(plan)
            if low != read(args.lower / "plan.json"):
                raise ValueError("Unmatched lower-rate inputs")
        if args.prior:
            old = args.prior[0 if host == "elab1" else 1]
            if read(old / "plan.json") != plan:
                raise ValueError("Unmatched prior build")
        elif host == "elab1":
            continue
        for i, case in enumerate(plan):
            name, run = trial(root, i, case)
            meta = dict(**case, order=i, attempt=name)
            if host == "elab3":
                other, slow = trial(args.lower, i, low[i])
                rates.append(
                    dict(**meta, lower_attempt=other, **paired_rates(run, slow))
                )
            if args.prior:
                other, control = trial(old, i, case, sidecars=False)
                builds.append(
                    dict(**meta, prior_attempt=other, **paired_builds(control, run))
                )
    args.out.mkdir(parents=True)
    for name, rows in (("rates", rates), ("builds", builds)):
        if rows:
            with (args.out / (name + ".csv")).open("x", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            print(name, len(rows))


if __name__ == "__main__":
    main()
