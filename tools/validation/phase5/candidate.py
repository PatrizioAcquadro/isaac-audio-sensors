"""Check a new build against the two recorded endpoints of development block 0."""

import argparse
import csv
import socket
from collections import defaultdict
from pathlib import Path

from tools.validation.phase5.common import attempt, check_attempts, read, save
from tools.validation.phase5.paced import design, launch


def audit(control, out, cases, report):
    from tools.validation.listener_parity import compare_fields

    from tools.validation.phase5.deadlines import summarize, validate

    if read(out / "plan.json") != list(cases.values()):
        raise ValueError("Wrong endpoint plan")
    tables = defaultdict(list)
    for i, case in cases.items():
        folder = out / f"{i:03}"
        row = read(folder / "attempt.json")
        if row["status"] not in ("gate_failed", "measured") or any(
            row[k] != v for k, v in case.items()
        ):
            raise ValueError(f"Invalid attempt {folder}")
        original = validate(control / folder.name, case)
        new = validate(folder, case, sidecars=True)
        compared = compare_fields(original[2], new[2])
        if compared["failed"]:
            raise ValueError(f"Replay tolerance exceeded in {folder}: {compared}")
        summarize(
            tables,
            dict(
                **case,
                order=i,
                changed_fields=" ".join(compared["differences"]),
                bearing_max_deg=compared["differences"].get("bearing_deg", 0),
                changed_sets=int((original[3] != new[3]).sum()),
                status=row["status"],
            ),
            new,
        )
    with report.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=tables["runs"][0])
        writer.writeheader()
        writer.writerows(tables["runs"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path, help="Closed block 0 of the same host")
    parser.add_argument("out", type=Path)
    parser.add_argument("--audit", type=Path, help="Read only, write comparison CSV")
    args = parser.parse_args()
    host = (
        read(args.control / "plan.json")[0]["host"]
        if args.audit
        else socket.gethostname()
    )
    block = list(design(host, 1))
    if read(args.control / "plan.json")[:8] != block:
        parser.error("Expected the same host and eight-second development plan")
    cases = {i: c for i, c in enumerate(block) if c["record"] and c["rooms"] in (4, 8)}
    if args.audit:
        audit(args.control, args.out, cases, args.audit)
        return
    args.out.mkdir(parents=True)
    save(args.out / "plan.json", list(cases.values()))
    for i, case in cases.items():
        folder = args.out / f"{i:03}"
        with attempt(folder, study="E-check", **case) as row:
            launch(folder, case, row)
        if row["status"] not in ("gate_failed", "measured"):
            break
    check_attempts(args.out)


if __name__ == "__main__":
    main()
