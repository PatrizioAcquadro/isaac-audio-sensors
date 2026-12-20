"""Audit the live decisions, score active image centers and replay ideal delivery."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from examples.isaac_lab.gaze import (
    FOCAL,
    HALF,
    HEIGHT,
    HZ,
    LIMITS,
    WIDTH,
    decide,
    observation,
)
from examples.isaac_lab.look_scene import CUES, MOUNT, RATE, RESETS, TICKS


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def validate(trace, events, times, meta):
    ticks = np.arange(1, TICKS + 1)[:, None]
    origin = np.array([(k or TICKS + 1) - 1 for k in RESETS])
    reset = ticks > origin
    local = ticks - origin * reset
    for key in ("start_sample", "observation_start_sample"):
        require(np.array_equal(trace[key], (local - 1) * RATE // HZ), key)
    for key in ("end_sample", "observation_end_sample"):
        require(np.array_equal(trace[key], local * RATE // HZ), key)
    require(
        np.array_equal(trace["episode_id"], meta["episodes"] + reset.astype(int)),
        "episode",
    )
    require(np.array_equal(trace["discontinuity"], reset & (local == 1)), "break")
    require(
        trace["channel_validity"].all()
        and not trace["lost_samples"].any()
        and not trace["acquisition_fault"].any(),
        "acquisition fault",
    )
    require(np.isfinite(trace["samples"]).all(), "nonfinite audio")
    require(np.any(trace["samples"], axis=(0, 2, 3)).all(), "silent stream")
    require(
        times.shape == (TICKS, 7)
        and np.isfinite(times).all()
        and (np.diff(times[:, :6], axis=1) >= 0).all()
        and (np.diff(times[:, 6]) > 0).all()
        and (times[:, 6] >= times[:, 3]).all()
        and (times[:, 0] >= ticks[:, 0] / HZ).all(),
        "clock",
    )
    require([e["tick"] for e in events] == list(range(2, TICKS + 1, 2)), "exposures")
    require(
        [e["generation"] for e in events] == list(range(1, TICKS // 2 + 1)), "renders"
    )
    require(
        (np.diff([e["frame"] for e in events], axis=0) == 1).all(), "frame sequence"
    )
    camera = np.array([e["position"] for e in events])
    quat = np.array([e["quat"] for e in events])
    robot = trace["robot"][1::2]
    require(
        np.allclose(camera, robot[:, :, :3] + MOUNT, atol=1e-5, rtol=0)
        and np.allclose(abs((quat * robot[:, :, 3:]).sum(2)), 1, atol=1e-6, rtol=0),
        "mount",
    )
    k = np.array([[FOCAL, 0, WIDTH / 2], [0, FOCAL, HEIGHT / 2], [0, 0, 1]])
    require(np.allclose(meta["intrinsics"], k, atol=1e-4, rtol=0), "intrinsics")
    for event in events:
        tick = event["tick"]
        require(
            tick / HZ
            <= event["read"]
            <= event["issued"]
            <= event["dispatch"]
            <= event["applied"]
            <= times[tick - 1, 1],
            "command time",
        )
        last = (
            tick - 1
            if meta["mode"] == "sync"
            else int(np.searchsorted(times[:, 6], tick / HZ, side="right"))
        )
        require(
            event["latest"] == (last or None)
            and last < tick
            and (not last or times[last - 1, 6] <= event["read"]),
            "causality",
        )


def target_pixels(trace, images):
    """Use geometry as truth. Check it independently against the colored objects."""
    robot = trace["robot"][1::2]
    yaw = 2 * np.arctan2(robot[:, :, 5], robot[:, :, 6])
    centers = []
    for name in ("left", "right"):
        d = trace[name][1::2] - robot
        alpha = np.arctan2(d[:, :, 1], d[:, :, 0]) - yaw
        require((np.cos(alpha) > 0).all(), "behind camera")
        centers.append(WIDTH / 2 - FOCAL * np.tan(alpha))
    pixels = np.stack(centers, axis=2)
    require((np.diff(pixels, axis=2) > 2 * HALF).all(), "target separation")
    require(
        images.shape == (TICKS // 2, len(RESETS), HEIGHT, WIDTH, 3)
        and images.dtype == np.uint8,
        "image layout",
    )
    error = 0.0
    for frames, positions in zip(images, pixels, strict=True):
        for rgb, expected in zip(frames, positions, strict=True):
            require(rgb.mean() > 30 and rgb.var() > 15, "black or flat RGB")
            band = rgb[HEIGHT // 2 - 35 : HEIGHT // 2 + 35].astype(np.int16)
            for j, u in enumerate(expected):
                y, x = np.where(
                    (band[:, :, j] > band[:, :, 1 - j] + 50)
                    & (band[:, :, j] > band[:, :, 2] + 50)
                )
                require(len(x) > 0 and 0 <= u < WIDTH, "invisible emitter")
                error = max(error, abs(x.mean() + 0.5 - u), abs(y.mean() + 0.5 - 35))
    # Allow perspective bias of the box faces and subpixel RTX edge variation.
    require(error < 4, f"misaligned RGB: {error} px")
    return pixels, error


def replay(trace, row, tick, latest, limit):
    """Only public sensor fields and receiver schedule, no scoring geometry."""
    packet = None
    if latest:
        idx = latest - 1
        data = {
            key: trace[key][idx]
            for key in (
                "observation_mask",
                "doa_mask",
                "bearing_deg_mask",
                "bearing_deg",
                "observations_truncated",
                "candidate_bearings_truncated",
                "ambiguity_mask",
            )
        }
        bearings = None if trace["discontinuity"][idx, row] else observation(data, row)
        packet = (
            latest,
            int(trace["episode_id"][idx, row]),
            int(trace["end_sample"][idx, row]),
            bearings,
        )
    return decide(tick, int(trace["episode_id"][tick - 1, row]), packet, limit)


def hits(boxes, pixels, active):
    """Each separated target and each crop may count at most once."""
    return {
        j
        for j in active
        if any(x <= pixels[j] < r and y <= HEIGHT / 2 < b for x, y, r, b in boxes)
    }


def commands(trace, frame, event, row, pixels, mode):
    """Check every logged decision and applied crop before attaching activity labels."""
    tick = event["tick"]
    ideal = replay(trace, row, tick, tick - 1, 1)
    limits = {"sync": 1} if mode == "sync" else LIMITS
    require(event["choices"].keys() == limits.keys(), "missing reader")
    actions = {}
    for name, limit in limits.items():
        action = event["choices"][name][row]
        expected = replay(trace, row, tick, event["latest"], limit)
        expected["boxes"] = list(map(list, expected["boxes"]))
        sums = [int(frame[y:b, x:r].sum()) for x, y, r, b in expected["boxes"]]
        require(
            action == dict(expected, sums=sums), f"command/crop {tick} {row} {name}"
        )
        actions[name] = action
    if mode == "wall":
        actions["ideal"] = ideal
        # Give fixed visual controls perfect object positions, no activity or audio.
        for name, indices in {
            "left": [0],
            "right": [1],
            "both": [0, 1],
            "none": [],
        }.items():
            boxes = [
                (
                    round(pixels[j]) - HALF,
                    HEIGHT // 2 - HALF,
                    round(pixels[j]) + HALF,
                    HEIGHT // 2 + HALF,
                )
                for j in indices
            ]
            actions[name] = dict(reason="visual", boxes=boxes)
    return actions, ideal


def cues(row):
    """Global tick ranges, clipped at the last query of each episode."""
    split = RESETS[row]
    for offset, last in [(0, split - 1), (split - 1, TICKS)] if split else [(0, TICKS)]:
        for j, intervals in enumerate(CUES):
            for a, b in intervals:
                if offset + a < last:
                    yield j, offset + a, min(offset + b, last + 1)


def response(rows, emitter, start, stop, live):
    """Separate covering a cue by chance from using audio acquired after onset."""
    found = [
        d for d, matched in rows if emitter in matched and start <= d["tick"] < stop
    ]
    informed = [d for d in found if d["age"] and d["tick"] - d["age"] > start]

    def latency(hits):
        if hits and live:
            return (hits[0]["tick"] - start) * 1000 / HZ + hits[0]["applied_ms"]
        return None

    wall = latency(found)
    after = latency(informed)
    duration = (stop - start) * 1000 / HZ
    return dict(
        missed=int(not found),
        first_ms=(found[0]["tick"] - start) * 1000 / HZ if found else None,
        first_applied_ms=wall,
        informed_applied_ms=after,
        before_offset=int(wall is not None and wall < duration) if live else None,
        informed=int(bool(informed))
        if live or rows[0][0]["reader"] == "ideal"
        else None,
        informed_before_offset=int(after is not None and after < duration)
        if live
        else None,
    )


def score_run(path, reference):
    meta = json.loads((path / "run.json").read_text())
    trace = dict(np.load(path / "trace.npz"))
    events = json.loads((path / "commands.json").read_text())
    times = np.loadtxt(path / "clock.csv", delimiter=",")
    images = np.load(path / "rgb.npy", mmap_mode="r")
    validate(trace, events, times, meta)
    pixels, alignment = target_pixels(trace, images)
    inputs = dict(trace, episode_id=trace["episode_id"] - trace["episode_id"][0])
    if reference is not None:
        require(inputs.keys() == reference.keys(), "field mismatch")
        for key, value in inputs.items():
            require(np.array_equal(value, reference[key]), f"unmatched {path}/{key}")

    base = dict(seed=meta["seed"], load="stress" if meta["stress"] else "normal")
    stats = dict(
        **base,
        mode=meta["mode"],
        clean=meta["gpu"]["clean"],
        elapsed_s=meta["elapsed"],
        slowdown=meta["elapsed"] * HZ / TICKS,
        alignment_px=alignment,
    )
    for name, values in {
        "ready": times[:, 2] - np.arange(1, TICKS + 1) / HZ,
        "copy": times[:, 3] - times[:, 2],
        "handoff": times[:, 6] - times[:, 3],
        **{
            key: np.array([e[key] - e["tick"] / HZ for e in events])
            for key in ("read", "issued", "dispatch", "applied")
        },
    }.items():
        for q in (50, 95, 99):
            stats[f"{name}_p{q}_ms"] = np.percentile(values, q) * 1000
    yaw = 2 * np.arctan2(trace["robot"][:, :, 5], trace["robot"][:, :, 6])
    speed = np.abs(np.degrees(np.diff(yaw, axis=0))) * HZ
    decisions = []
    cue_rows = []
    live_modes = {"sync"} if meta["mode"] == "sync" else set(LIMITS)
    for row in range(len(RESETS)):
        by_mode = {}
        intervals = list(cues(row))
        for index, event in enumerate(events):
            tick = event["tick"]
            xy = pixels[index, row]
            actions, ideal = commands(
                trace, images[index, row], event, row, xy, meta["mode"]
            )
            active = {j for j, start, stop in intervals if start <= tick < stop}
            perfect = (
                len(hits(ideal["boxes"], xy, active))
                == len(active)
                == len(ideal["boxes"])
            )
            for name, action in actions.items():
                matched = hits(action["boxes"], xy, active)
                count = len(action["boxes"])
                source = action.get("source")
                age = tick - source if source else None
                live = name in live_modes
                exact = len(matched) == len(active) == count
                decision = dict(
                    **base,
                    reader=name,
                    row=row,
                    tick=tick,
                    active=len(active),
                    active_ids="".join("LR"[j] for j in sorted(active)),
                    hit_ids="".join("LR"[j] for j in sorted(matched)),
                    regions=count,
                    hits=len(matched),
                    extras=count - len(matched),
                    exact=int(exact),
                    ideal_exact=int(perfect),
                    all_active=int(len(matched) == len(active)),
                    age=age,
                    reason=action["reason"],
                    turn_deg_s=speed[tick - 2, row],
                    issued_ms=(event["issued"] - tick / HZ) * 1000 if live else None,
                    applied_ms=(event["applied"] - tick / HZ) * 1000 if live else None,
                )
                decisions.append(decision)
                by_mode.setdefault(name, []).append((decision, matched))
        for name, rows in by_mode.items():
            for j, start, stop in intervals:
                data = response(rows, j, start, stop, name in live_modes)
                cue_rows.append(
                    dict(
                        **base,
                        reader=name,
                        row=row,
                        emitter=j,
                        start=start,
                        stop=stop,
                        **data,
                    )
                )
    return inputs, stats, decisions, cue_rows


def summarize(rows, cues):
    active = [d for d in rows if d["active"]]
    dual = [d for d in rows if d["active"] == 2]
    quiet = [d for d in rows if not d["active"]]
    stale = [d for d in rows if (d["age"] or 0) > 1]
    short = [c for c in cues if c["stop"] - c["start"] <= 6]

    def percentile(items, key, q):
        values = [r[key] for r in items if r[key] is not None]
        return np.percentile(values, q) if values else None

    def total(items, key):
        return sum(r[key] for r in items if r[key] is not None)

    live = rows[0]["issued_ms"] is not None

    # One more exposure period to dispatch or finish cropping. Exploratory.
    def timely(key):
        return sum(d["exact"] and d[key] <= 2000 / HZ for d in active) if live else None

    return dict(
        frames=len(rows),
        issued_exact=timely("issued_ms"),
        applied_exact=timely("applied_ms"),
        active=len(active),
        active_exact=total(active, "exact"),
        both=len(dual),
        both_covered=total(dual, "all_active"),
        targets=total(rows, "active"),
        covered=total(rows, "hits"),
        exact=total(rows, "exact"),
        regions=total(rows, "regions"),
        extras=total(rows, "extras"),
        quiet=len(quiet),
        false_looks=len(quiet) - total(quiet, "exact"),
        absent=sum(r["age"] is None for r in rows) if live else None,
        stale=len(stale),
        stale_errors=len(stale) - total(stale, "exact"),
        stale_harm=sum(r["ideal_exact"] and not r["exact"] for r in stale),
        stale_help=sum(not r["ideal_exact"] and r["exact"] for r in stale),
        reset_blocks=sum(r["reason"] == "reset" for r in rows),
        unresolved=sum(r["reason"] == "unresolved" for r in rows),
        age_p95=percentile(rows, "age", 95),
        cues=len(cues),
        missed=total(cues, "missed"),
        short=len(short),
        short_missed=total(short, "missed"),
        informed=total(cues, "informed") if cues[0]["informed"] is not None else None,
        in_time=total(cues, "before_offset") if live else None,
        informed_in_time=total(cues, "informed_before_offset") if live else None,
        first_ms=percentile(cues, "first_ms", 50),
        first_applied_ms=percentile(cues, "first_applied_ms", 50),
        informed_p50_ms=percentile(cues, "informed_applied_ms", 50),
        applied_p95_ms=percentile(rows, "applied_ms", 95),
    )


def analyze(block):
    reference = None
    results, decisions, cue_table, summary = [], [], [], []
    for arm in ("wall-normal", "sync-normal", "wall-stress", "sync-stress"):
        inputs, stats, choices, bursts = score_run(block / arm, reference)
        if reference is None:
            reference = inputs
        require(stats["mode"] + "-" + stats["load"] == arm, arm)
        results.append(stats)
        decisions.extend(choices)
        cue_table.extend(bursts)
        for name in sorted({r["reader"] for r in choices}):
            rows = [r for r in choices if r["reader"] == name]
            group = [r for r in bursts if r["reader"] == name]
            summary.append(
                dict(
                    seed=stats["seed"],
                    load=stats["load"],
                    reader=name,
                    **summarize(rows, group),
                )
            )
    require(len({r["seed"] for r in results}) == 1, "mixed seeds")
    clean = all(r["clean"] for r in results)
    for row in summary:
        row["clean_block"] = clean
    return dict(runs=results, decisions=decisions, cues=cue_table, summary=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("blocks", type=Path, nargs="+")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    blocks = [analyze(block) for block in args.blocks]
    require(
        len({b["runs"][0]["seed"] for b in blocks}) == len(blocks), "duplicate seed"
    )
    for name in blocks[0]:
        with (args.output / (name + ".csv")).open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=blocks[0][name][0])
            writer.writeheader()
            for block in blocks:
                writer.writerows(block[name])
    for block in blocks:
        for r in block["summary"]:
            print(
                r["seed"],
                r["load"],
                r["reader"],
                "active exact",
                r["active_exact"],
                "/",
                r["active"],
                "extras",
                r["extras"],
                "missed cues",
                r["missed"],
                "/",
                r["cues"],
                "clean",
                r["clean_block"],
            )


if __name__ == "__main__":
    main()
