"""Audit a changed estimator on the development speech mixtures and control PCM."""

import argparse
import csv
from pathlib import Path

import numpy as np

from tools.validation import lab_perception as scoring
from tools.validation.paired_audio import replay
from tools.validation.phase5.analysis import complete, summary
from tools.validation.phase5.common import read, save
from tools.validation.phase5.motion import evaluate
from tools.validation.phase5.recheck import check_rows


def changes(path, out):
    meta = read(path)
    folder = path.parent
    data = scoring.load_input(folder.parents[1] / (meta["condition"] + ".npz"))
    previous = read(folder / "result.json")["rows"]
    result = evaluate(data, meta["arm"], meta["condition"] == "cues")
    save(out, result)
    current = result["rows"]
    try:
        corrections = check_rows(previous, current)
        difference = ""
    except ValueError as exc:
        difference = str(exc)
        corrections = None
    before, after = (summary(rows[7:]) for rows in (previous, current))
    paired = list(zip(previous[7:], current[7:], strict=True))
    for a, b in paired:
        if a["truth"] != b["truth"] or a["received_count"] != b["received_count"]:
            raise ValueError("Changed evaluation references")
    active = [
        (a, b) for a, b in paired if a["fully_resolvable"] and a["received_count"]
    ]
    row = dict(
        case=out.stem,
        arm=meta["arm"],
        condition=meta["condition"],
        corrections=corrections,
        first_change=difference,
        gains=sum(complete(b) and not complete(a) for a, b in active),
        losses=sum(complete(a) and not complete(b) for a, b in active),
    )
    for field in (
        "complete",
        "active",
        "paired_windows",
        "pair_rate",
        "second_recall",
        "extras",
        "quiet_events",
    ):
        row["prior_" + field] = before[field]
        row["candidate_" + field] = after[field]
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pilot", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True)
    print("Scorer", scoring.__file__)
    rows = []
    for path in sorted((args.pilot / "speech").rglob("attempt.json")):
        if read(path)["study"] == "B" and read(path)["status"] == "measured":
            name = "_".join(path.parent.relative_to(args.pilot / "speech").parts)
            rows.append(changes(path, args.out / (name + ".json")))
    with (args.out / "replay.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(
        len(rows),
        "B replays",
        sum(bool(r["first_change"]) for r in rows),
        "changed",
        sum(r["gains"] for r in rows),
        "gains",
        sum(r["losses"] for r in rows),
        "losses",
    )
    controls = 0
    for path in sorted((args.pilot / "matched").glob("*/pcm.npy")):
        old = read(path.parent / "rows.json")
        new = replay(np.load(path).T)
        for a, b in zip(old, new, strict=True):
            if any(a[k] != v for k, v in b.items()):
                raise ValueError(f"External control changed in {path}")
        controls += len(old)
    print(controls, "external blocks reproduced")


if __name__ == "__main__":
    main()
