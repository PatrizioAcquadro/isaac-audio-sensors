"""Rebuild expected reader deliveries from public 60 Hz recordings, then score."""

import argparse
import json
from collections import Counter, defaultdict, deque
from pathlib import Path

import numpy as np

from examples.isaac_lab.lag_reader import LagReader, yaw_deg
from isaac_audio_sensors.recording import SessionDataset
from tools.validation.reader_comparison import (
    BUDGETS,
    GAP,
    PARTIAL,
    RESET,
    TICKS,
    due,
    endpoint,
)


def rows(path):
    with path.open() as stream:
        return list(map(json.loads, stream))


def timeline(root, row):
    """Read only received measurements. Represent the missing tick explicitly."""
    dataset = SessionDataset.open(root / f"row-{row}")
    tick = base = 0
    for episode, records in dataset.iter_episodes():
        local = 0
        resets = {m.frame_index for m in episode.reset_markers}
        for record in records:
            block = dataset.read_signal_block(record)
            start, stop = record.episode_sample_range
            while endpoint(local) < start:
                # A jump in sample time consumes ticks but no packed PCM.
                local += 1
                tick += 1
                assert tick <= TICKS and block.discontinuity
                at = base + endpoint(local)
                yield tick, at, at, None, None
            assert (start, stop) == (endpoint(local), endpoint(local + 1))
            if tick and (local == 0 or record.dataset_frame_index in resets):
                assert block.discontinuity
            tick += 1
            local += 1
            yield (
                tick,
                base + start,
                base + stop,
                block,
                yaw_deg(record.frame.array_pose),
            )
        base += endpoint(local)
    assert tick == TICKS


def reconstruct(root):
    """Model the known schedules without loading scores, decisions or policy masks."""
    expected = {}
    for row in range(3):
        # Both capacities span integer multiples of three 60 Hz intervals.
        history = deque(maxlen=9)
        previous = defaultdict(int)
        models = {}
        episode = origin = 0
        previous_gap = False
        for tick, start, stop, block, yaw in timeline(root, row):
            if tick == 1:
                channels = len(block.microphone_ids)
                positions = block.microphone_positions_m
                rate = block.sample_rate_hz
            if block is not None and tick > 1 and block.time_window.start_time_s == 0:
                episode += 1
                origin = start
            # The cursor reports an outage once, on the first missing tick.
            new_break = block is None or (block.discontinuity and not previous_gap)
            previous_gap = block is None
            if block is None or block.discontinuity:
                history.clear()
                segment = start
            elif tick == 1:
                segment = 0
            if block is not None:
                assert (positions, rate) == (
                    block.microphone_positions_m,
                    block.sample_rate_hz,
                )
                history.append((start, block, yaw))
            for capacity in BUDGETS:
                for hz in (60, 10):
                    if not due(tick, hz):
                        continue
                    last = previous[capacity, hz]
                    left = max(segment, stop - capacity)
                    first = max(last, left)
                    broken = first > last or new_break
                    if broken or not last:
                        models[capacity, hz] = [
                            LagReader(positions, rate) for _ in range(2)
                        ]
                    if block is None:
                        estimates = [["unavailable", []]] * 2
                        mask = [False] * channels
                    else:
                        chunks = [(s, b, y) for s, b, y in history if s >= first]
                        assert chunks[0][0] == first
                        mask = list(block.channel_validity)
                        for _, chunk, angle in chunks:
                            estimates = [
                                list(
                                    m.push(
                                        chunk.samples,
                                        chunk.channel_validity,
                                        yaw=heading,
                                    )
                                )
                                for m, heading in zip(
                                    models[capacity, hz], (0.0, angle), strict=True
                                )
                            ]
                    expected[tick, row, capacity, hz] = dict(
                        tick=tick,
                        row=row,
                        hz=hz,
                        capacity=capacity,
                        episode=episode,
                        start=first - origin,
                        stream=first,
                        stop=stop,
                        lost=first - last,
                        overflow=max(0, stop - capacity - max(last, segment)),
                        overlap=first - left,
                        mask=mask,
                        boundary=broken,
                        estimates=estimates,
                    )
                    previous[capacity, hz] = stop
    return expected


def compare(root, expected):
    for row in range(3):
        with (root / f"row-{row}.f32").open("rb") as raw:
            for tick, _, _, block, _ in timeline(root, row):
                if block is None:
                    assert row == 1 and tick == GAP
                    continue
                assert block.samples.tobytes() == raw.read(block.samples.nbytes)
                assert block.discontinuity == (
                    row == 1 and tick in (PARTIAL[0], PARTIAL[-1] + 1, GAP + 1, RESET)
                )
                assert block.channel_validity[0] == (row != 1 or tick not in PARTIAL)
                assert all(block.channel_validity[1:])
            assert not raw.read()
    actual = rows(root / "reads.jsonl")
    assert len(actual) == len(expected)
    seen = set()
    for r in actual:
        key = r["tick"], r["row"], r["capacity"], r["hz"]
        assert key not in seen and r == expected[key], (r, expected[key])
        seen.add(key)
    print("Matched", len(actual), "live polls including empty rows and both estimators")


def report(root, expected):
    # Load scoring-only directions after every estimate is fixed.
    labels = {(t, i): angle for t, i, angle in rows(root / "scoring.jsonl")}
    assert len(labels) == 3 * TICKS - 1
    ticks = rows(root / "ticks.jsonl")
    assert len(ticks) == 3 * TICKS
    for capacity in BUDGETS:
        for hz in (60, 10):
            totals = Counter()
            errors = [[], []]
            for (tick, row, b, h), r in expected.items():
                if (b, h) != (capacity, hz):
                    continue
                totals.update({k: r[k] for k in ("lost", "overflow", "overlap")})
                totals["unique"] += r["stop"] - r["stream"]
                state = r["estimates"][0][0]
                totals[state] += 1
                reference = expected[tick, row, 2400, 60]["estimates"]
                totals["false_silence"] += int(
                    state == "silent" and reference[0][0] != "silent"
                )
                totals["missed_output"] += int(
                    not r["estimates"][0][1] and bool(reference[0][1])
                )
                for result, arm in zip(r["estimates"], errors, strict=True):
                    if result[1]:
                        bearing = labels[tick, row]
                        arm.append(
                            min(abs((a - bearing + 180) % 360 - 180) for a in result[1])
                        )
            assert totals["unique"] + totals["lost"] == 2 * endpoint(TICKS) + endpoint(
                RESET - 1
            ) + endpoint(TICKS - RESET + 1)
            assert totals["false_silence"] == 0
            totals["recoverable_positions"] = totals["lost"] - (
                endpoint(GAP) - endpoint(GAP - 1)
            )
            print(
                capacity,
                hz,
                dict(totals),
                "nearest p95 deg (audio, yaw)",
                [round(float(np.percentile(a, 95)), 2) if a else None for a in errors],
            )

    for event in (PARTIAL[-1] + 1, GAP + 1, RESET):
        end = {PARTIAL[-1] + 1: GAP, GAP + 1: RESET, RESET: TICKS + 1}[event]
        valid = [r for r in ticks if r["row"] == 1 and event <= r["tick"] < end]

        def first(predicate, cohort=valid):
            return next((r["tick"] for r in cohort if predicate(r)), None)

        print(
            "First good tick",
            event,
            "first Lab direction or candidates",
            first(lambda r: r["direction"]),
            "replacement fast, irregular",
            [
                first(
                    lambda r, hz=hz: (
                        due(r["tick"], hz)
                        and expected[r["tick"], 1, 2400, hz]["estimates"][0][1]
                    )
                )
                for hz in (60, 10)
            ],
        )
    for budget, timings in json.loads((root / "cost_ns.json").read_text()).items():
        print(
            budget,
            "median/p95 us",
            {
                name: np.round(np.percentile(values, [50, 95]) / 1000, 1).tolist()
                for name, values in timings.items()
            },
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    expected = reconstruct(args.root)
    compare(args.root, expected)
    if args.score:
        report(args.root, expected)


if __name__ == "__main__":
    main()
