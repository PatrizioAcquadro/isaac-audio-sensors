"""Compare saved development decisions with another installed SDK and scorer."""

import argparse
import csv
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tools.validation import indoor_runtime_quality as indoor
from tools.validation import lab_perception as scoring
from tools.validation.listener_scaling import quality
from tools.validation.phase5.analysis import summary
from tools.validation.phase5.common import read
from tools.validation.phase5.motion import evaluate


def check_rows(old, new):
    changes = 0
    for a, b in zip(old, new, strict=True):
        for key in (
            "matched_source_indices",
            "truth",
            "activity",
            "misses",
            "extras",
            "available",
        ):
            if a[key] != b[key]:
                raise ValueError(f"{key} changed at {a['time_s']} s")
        if a["directions"] != b["directions"]:
            comparison = scoring.score(a["directions"], b["directions"])
            largest = max(comparison["errors"], default=0)
            print("Direction difference", a["time_s"], largest, "degrees")
            if not comparison["count"] or largest > 0.1:
                raise ValueError(
                    f"Replay exceeds indoor parity tolerance at {a['time_s']} s"
                )
        if a["exact"] != b["exact"]:
            if (
                a["received_count"]
                or not b.get("unresolved_observation_count")
                or b["exact"]
            ):
                raise ValueError(f"Set decision changed at {a['time_s']} s")
            changes += 1
    return changes


def rescore(row, data, i, db=0):
    if hasattr(scoring, "rescore_row"):
        return scoring.rescore_row(row, data, i, db)
    diag = row["diagnostic"].copy()
    if row.get("unresolved_observation_count") or row.get("observations_truncated"):
        diag["count_status"] = "uncertain"
    return scoring.assess(row["directions"], diag, data, i, db)


def sensitivities(rows, data, path):
    for db in (-3, 3):
        results = []
        for i, row in enumerate(rows):
            metrics = rescore(row, data, i, db)
            if metrics["exact"] and (
                row.get("unresolved_observation_count")
                or row.get("observations_truncated")
            ):
                raise ValueError("Unresolved estimate counted as complete")
            results.append({**row, **metrics})
        yield dict(case=str(path.parent), threshold_db=db, **summary(results[7:]))


def recheck(path, row, rerun, sensitivity=None):
    folder = path.parent
    if row["study"] == "B":
        data = scoring.load_input(folder.parents[1] / (row["condition"] + ".npz"))
        old = read(folder / "result.json")["rows"]
        if rerun:
            new = evaluate(data, row["arm"], row["condition"] == "cues")["rows"]
        else:
            new = [{**a, **rescore(a, data, i)} for i, a in enumerate(old)]
        if sensitivity is not None:
            sensitivity.extend(sensitivities(new, data, path))
        return check_rows(old, new)
    run = folder / "run"
    if row["study"] == "A":
        report = read(run / "report.json")
        data = scoring.load_input(run / "received-reference.npz")
        outputs = indoor.load_capture(run, report, data)
        old = read(run / "quality.json")["rows"]["live"]
        new = indoor.score_live(data, report, outputs)
        if sensitivity is not None:
            sensitivity.extend(sensitivities(new, data, path))
        return check_rows(old, new)
    config = SimpleNamespace(**read(run / "config.json"))
    with np.load(run / "free0/trace.npz") as trace:
        q = quality(trace, trace["truth"], config)
        if q != read(run / "free0/result.json")["quality"]:
            raise ValueError("Scaling quality changed")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--rerun-motion", action="store_true")
    p.add_argument("--sensitivity", type=Path, help="Write per-attempt ±3 dB results")
    args = p.parse_args()
    sensitivity = [] if args.sensitivity else None
    captures = {}
    print("Scorer", scoring.__file__)
    count = changes = 0
    failures = []
    for path in sorted(args.root.rglob("attempt.json")):
        row = read(path)
        if row["study"] not in ("A", "B", "D") or row["status"] not in (
            "measured",
            "gate_failed",
            "contaminated",
        ):
            continue
        try:
            changes += recheck(path, row, args.rerun_motion, sensitivity)
            if row["study"] in ("A", "D"):
                run = path.parent / "run"
                key = (
                    path.parent.parent,
                    row["rep"],
                    row["camera"],
                    row["seconds"],
                    row.get("room"),
                    row.get("envs"),
                )
                if row["study"] == "A":
                    archive = run / "received-reference.npz"
                    fields = [
                        "samples",
                        "directions",
                        "received_power",
                        "direct_power",
                        "noise_power",
                    ]
                else:
                    archive = run / "free0/trace.npz"
                    fields = ["pcm", "truth", "valid_samples", "channel_validity"]
                reference = captures.setdefault(key, archive)
                if reference != archive:
                    with np.load(reference) as x, np.load(archive) as y:
                        for field in fields:
                            if not np.array_equal(x[field], y[field]):
                                raise ValueError(
                                    f"Matched {field} differs from {reference}"
                                )
        except Exception as exc:
            failures.append(str(path))
            print(path, exc)
            continue
        count += 1
    if sensitivity:
        with args.sensitivity.open("x", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=sensitivity[0])
            writer.writeheader()
            for row in sensitivity:
                row["case"] = str(Path(row["case"]).relative_to(args.root))
                writer.writerow(row)
    if failures:
        raise ValueError(f"{len(failures)} failed rechecks, {count} passed")
    if not count:
        p.error("No completed live, motion or scaling attempts")
    print(count, "attempts checked,", changes, "quiet abstention corrections")


if __name__ == "__main__":
    main()
