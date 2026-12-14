"""Score single-source motion and stops at the original 100 ms read times.

Input is a loaded indoor run after indoor_runtime_quality.py. Optional CUDA
replay predictions must cover the same complete timeline. Scoring only.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from examples.isaac_lab.indoor_probe import TRANSIENTS_MS
from tools.validation import lab_perception as evaluation
from tools.validation.audio_runtime_performance import TURN_DURATION, TURN_STARTS
from tools.validation.indoor_comparison import metrics, score_predictions


def _correct(row):
    return row["available"] and bool(row["matched_source_indices"])


def tracking(rows):
    """Stale is a geometric candidate, not proof that the estimator used old data."""
    missing = incomplete = longest_missing = longest_incomplete = 0
    history = []
    stale = []
    eligible = []
    valid_errors = []
    for step, row in enumerate(rows, 1):
        if not row["source_indices"]:
            history.clear()
            missing = incomplete = 0
            continue
        missing = 0 if _correct(row) else missing + 1
        incomplete = 0 if row["exact"] else incomplete + 1
        longest_missing = max(longest_missing, missing)
        longest_incomplete = max(longest_incomplete, incomplete)
        if _correct(row):
            valid_errors.extend(row["errors"])
        (truth,) = row["truth"]
        # Only look back through a continuous segment of resolvable activity.
        past = [
            p for p in history[-4:] if not evaluation.score([p], [truth])["matched"]
        ]
        if past:
            eligible.append(step)
            for i, direction in enumerate(row["directions"]):
                if (
                    not evaluation.score([direction], [truth])["matched"]
                    and evaluation.score([direction], past)["matched"]
                ):
                    stale.append(dict(step=step, candidate=i, missed=not _correct(row)))
        history.append(truth)
    return dict(
        longest_missing_ms=100 * longest_missing,
        longest_incomplete_ms=100 * longest_incomplete,
        valid_p95_deg=float(np.percentile(valid_errors, 95)) if valid_errors else None,
        stale_eligible_steps=eligible,
        stale_candidates=stale,
    )


def _first(rows, start_ms, predicate):
    return next(
        (round(r["time_s"] * 1000) - start_ms for r in rows if predicate(r)), None
    )


def turn_recovery(rows):
    """Time from the end of each ramp through the same direct segment only."""
    recovery = []
    for i, start in enumerate(TURN_STARTS):
        stop = round((start + TURN_DURATION) * 1000)
        limit = (
            round(TURN_STARTS[i + 1] * 1000)
            if i + 1 < len(TURN_STARTS)
            else 100 * len(rows) + 1
        )
        segment = []
        for row in rows[(stop - 1) // 100 :]:
            if round(row["time_s"] * 1000) >= limit or not row["source_indices"]:
                break
            segment.append(row)
        recovery.append(
            dict(
                stop_ms=stop,
                endpoints=len(segment),
                correct_ms=_first(segment, stop, _correct),
                complete_ms=_first(segment, stop, lambda r: r["exact"]),
            )
        )
    return recovery


def cue_responses(rows, data, intervals=TRANSIENTS_MS):
    """Resolve short pauses with independent 10 ms reference bins.

    The first/last reads whose bins overlap a burst are eligible. A detector
    already high at restart can register activity without producing a new edge.
    Stops use only subsequent whole bins before the next received burst.
    """
    floor = np.maximum(data["noise_power_10ms"], 1e-12)
    direct = (data["direct_power_10ms"] > floor) & (data["received_power_10ms"] > floor)
    if direct.shape != (10 * len(rows),):
        raise ValueError("Expected 10 ms powers aligned with all readouts")
    spans = []
    for start, end in intervals:
        # At room scale allow up to 40 ms for propagation and binning.
        support = np.flatnonzero(direct[start // 10 : end // 10 + 4]) + start // 10
        if not len(support):
            raise ValueError(f"No direct signal for scheduled burst at {start} ms")
        spans.append((int(support[0]), int(support[-1])))
    if sum(int(direct[a : b + 1].sum()) for a, b in spans) != int(direct.sum()):
        raise ValueError("Unaccounted direct activity outside the burst schedule")

    results = []
    for i, (first, last) in enumerate(spans):
        begin, end = first // 10, last // 10 + 1
        next_begin = spans[i + 1][0] // 10 if i + 1 < len(spans) else len(rows)
        if next_begin < end:
            raise ValueError("Two bursts share a readout")
        active = rows[begin:end]
        gap = rows[end:next_begin]
        quiet = [r for r in gap if not r["received_count"]]
        tails = [r for r in gap if r["unresolved_received_count"]]
        start = first * 10
        stop = (last + 1) * 10
        results.append(
            dict(
                emission_ms=intervals[i],
                direct_ms=[start, stop],
                endpoints=len(active),
                unavailable=sum(not r["available"] for r in active),
                activity_ms=_first(active, start, lambda r: r["activity"]),
                held_at_start=bool(
                    begin and rows[begin - 1]["activity"] and active[0]["activity"]
                ),
                correct_ms=_first(active, start, _correct),
                complete_ms=_first(active, start, lambda r: r["exact"]),
                gap_reads=len(gap),
                quiet_reads=len(quiet),
                tail_reads=len(tails),
                tail_activity=sum(r["activity"] for r in tails),
                tail_events=sum(r["detected"] for r in tails),
                quiet_activity=sum(r["activity"] for r in quiet),
                quiet_events=sum(r["detected"] for r in quiet),
                first_clear_ms=_first(gap, stop, lambda r: not r["activity"]),
                first_empty_ms=_first(
                    gap, stop, lambda r: r["available"] and not r["detected"]
                ),
            )
        )
    return results


def analyze(data, predictions, *, turns=False, bursts=False):
    if data["directions"].shape[1] != 1:
        raise ValueError("Single-source motion requires one reference trajectory")
    rows = score_predictions(predictions, data)
    result = dict(
        all_windows=metrics(rows),
        common=metrics(rows[7:]),
        tracking=tracking(rows),
        lag=evaluation.direction_lag(data, rows),
        sensitivity={
            db: metrics(score_predictions(predictions, data, db)[7:]) for db in (-3, 3)
        },
    )
    for name, localization in (("activity", False), ("direction", True)):
        onsets = evaluation.onset_responses(rows, localization=localization)
        for item in onsets:
            delay = item["response_delay_ms"]
            if delay is not None:
                step = round(10 * item["onset_bin_start_s"] + delay / 100)
                item["response_delay_ms"] = round(delay)
                delivery = predictions[step - 1].get("completion_delay_ms")
                if delivery is not None:
                    item["scheduled_to_ready_ms"] = round(delay) + delivery
        result[name + "_onsets"] = onsets
    if turns:
        result["turns"] = turn_recovery(rows)
    if bursts:
        result["bursts"] = cue_responses(rows, data)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument(
        "--predictions", type=Path, help="Received-only CUDA replay JSON"
    )
    parser.add_argument(
        "--transients",
        action="store_true",
        help="Score the eight-second indoor transient probe",
    )
    args = parser.parse_args()
    data = evaluation.load_input(args.run / "received-reference.npz")
    report = json.loads((args.run / "report.json").read_text())
    if args.predictions:
        predictions = json.loads(args.predictions.read_text())
    else:
        predictions = json.loads((args.run / "quality.json").read_text())["rows"][
            "live"
        ]
    result = analyze(
        data,
        predictions,
        turns=report["args"]["motion"] == "turn",
        bursts=args.transients,
    )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
