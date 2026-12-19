"""Join paced batch timestamps to exact bearing sets on a fixed scheduled grid."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import numpy as np

from tools.validation.phase5.common import read
from tools.validation.phase5.paced import HOSTS, WORKERS, design, lower_rate, probe

PERIOD = 1000 / 60
STEADY = 60
STAGES = ("ready", "copied", "done")


def complete(trace, index, truth):
    """Evaluate both bijections, rejecting missing, extra or ambiguous events."""
    mask = trace["bearing_deg_mask"][index]
    values = np.where(mask, trace["bearing_deg"][index], np.inf)
    angles = np.sort(values.astype(float), axis=-1)[..., :2]
    valid = (
        (mask.sum(-1) == 2)
        & (mask == trace["observation_mask"][index]).all(-1)
        & ~trace["ambiguity_mask"][index].any(-1)
        & (trace["observations_truncated"][index] == 0)
    )
    angles[~valid] = 0

    def inside(target):
        error = np.abs((angles - target + 180) % 360 - 180)
        return (error <= 20 + 1e-12).all(-1)

    return valid & (inside(truth) | inside(truth[..., ::-1]))


def latest(trace, ready, due, hz=60):
    """Read at the next scheduled tick, without looking beyond the prior batch."""
    stride = 60 // hz
    query = np.arange(hz + 1, len(due))
    last = np.minimum(query - 1, np.searchsorted(ready, due[query], side="right") - 1)
    index = last.clip(min=0)
    episode = trace["episode_id"][stride - 1 :: stride]
    present = (last[:, None] >= 0) & (episode[index] == episode[query])
    hits = complete(trace, index, trace["truth"][(query + 1) * stride]) & present
    age = np.broadcast_to((query - last)[:, None], hits.shape)
    return hits, present, age


def streak(late):
    edges = np.diff(np.r_[False, late, False].astype(int))
    return int(
        (np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)).max(initial=0)
    )


def joined(hits, delays, budget, period=PERIOD):
    """One completion time per tick. The joint denominator includes misses."""
    row = dict(sets=hits.size, complete=int(hits.sum()), batches=len(hits))
    for stage, elapsed in zip(STAGES, delays.T, strict=True):
        within = elapsed <= budget * period
        row[stage] = int(within.sum())
        row["correct_" + stage] = int(hits[within].sum())
    return row


def same_fields(a, b, width):
    if a.keys() != b.keys():
        raise ValueError("Different trace schemas")
    differences = []
    for key in a:
        x, y = a[key][:, :width], b[key][:, :width]
        if key == "episode_id":
            # Isolation selectively resets the last slot before each timed run.
            x, y = x - x[0], y - y[0]
        if x.dtype != y.dtype or not np.array_equal(x, y):
            differences.append(key)
    return differences


def schedule(case):
    """Reconstruct poses independently of estimates, in the signed atan2 convention."""
    time = np.arange(60 * case["seconds"] + 1)[:, None] / 60
    phase = np.random.default_rng([case["seed"], 2]).uniform(0, 2 * np.pi)
    phase = phase + 0.3 * np.arange(case["rooms"])
    yaw = 90 * np.sin(time + phase)
    center = 0.75j * np.sin(time / 0.75 + phase)
    angle = 35 * np.sin(time / (2.25 * np.radians(35)) + phase)
    sources = 2.25 * np.exp(1j * np.radians(angle[..., None] + [0, 100]))
    truth = np.angle(sources - center[..., None], deg=True) - yaw[..., None]
    return yaw, truth


def check_sidecars(path, case, result, ticks):
    """Verify stored yaw, render cadence and the two distinct capture clocks."""
    yaw = np.radians(schedule(case)[0][1:] / 2)
    expected = np.stack([np.cos(yaw), np.sin(yaw)], axis=2).astype("float32")
    if not np.array_equal(np.load(path / "receiver_wz.npy"), expected):
        raise ValueError("Receiver yaw differs from schedule")
    rate = case.get("camera_hz", 30)
    frames = np.arange(1, case["seconds"] * rate + 1)
    if not np.array_equal(
        np.loadtxt(path / "renders.csv", delimiter=","),
        np.column_stack([(60 // rate) * frames, frames]),
    ):
        raise ValueError("Render ticks differ from schedule")
    stride = 60 // case.get("observation_hz", 60)
    copy = ticks[STEADY + stride - 1 :: stride]
    checks = [("copied", copy, 4)]
    if case["record"]:
        checks.append(("append_all_ticks", ticks[STEADY:], 5))
    elif result["append_all_ticks"] is not None:
        raise ValueError("Unexpected WAV timing with recording disabled")
    for key, samples, col in checks:
        values = samples[:, col] - samples[:, 6]
        if result[key]["n"] != len(values) or not np.isclose(
            np.percentile(values, 95), result[key]["p95"], rtol=0, atol=1e-5
        ):
            raise ValueError(f"Incorrect {key} clock")


def validate(folder, case, *, sidecars=False):
    import soundfile as sf

    from tools.validation.listener_parity import read_trial

    run = folder / "run"
    path = run / "paced0"
    cfg = read(run / "config.json")
    result = read(path / "result.json")
    rooms, seconds = case["rooms"], case["seconds"]
    hz = case.get("observation_hz", 60)
    camera_hz = case.get("camera_hz", 30)
    stride = 60 // hz
    device = {"elab1": "RTX 4090", "elab3": "RTX 3090"}[case["host"]]
    if device not in cfg["gpu"] or Path(cfg["sdk"]).parents[1].name != "installed":
        raise ValueError("Unexpected GPU or SDK")
    expected = dict(
        envs=rooms,
        seconds=seconds,
        hz=hz,
        mics=4,
        sources=2,
        native=True,
        camera="shared",
        camera_hz=camera_hz,
        record=case["record"],
        isolate=True,
        probe="broadband",
        audio_only=False,
        unpaced=0,
        paced=1,
        disable_viewport=True,
        kit_threads=4,
        cpus=[2],
        workers=rooms,
        worker_cpus=list(WORKERS[:rooms]),
        pin_workers=True,
    )
    if any(cfg.get(k) != v for k, v in expected.items()):
        raise ValueError("Unmatched runner configuration")
    if not (
        read(run / "isolation.json")["passed"]
        and result["valid"]
        and result["gpu"]["clean"]
        and result["paced"]
        and not result["missed"]
        and not result["clock_errors"]
        and result["worker_count"] == rooms
    ):
        raise ValueError("Invalid launch, isolation, delivery or GPU measurement")
    frames = seconds * camera_hz
    camera = np.loadtxt(path / "camera0.csv", delimiter=",")
    if (
        result["renders"] != frames
        or result["camera"] != [dict(frames=frames, valid=True)]
        or camera.shape != (frames, 4)
        or not np.all(np.diff(camera[:, 0]) == 1)
        or not np.isfinite(camera).all()
        or not (camera[:, 1:] > [30, 15, 0.1]).all()
    ):
        raise ValueError("Incomplete RGB-D workload")
    for source in (0, 1):
        samples, rate = sf.read(run / f"probe{source}.wav", dtype="int16")
        expected_pcm = np.rint(probe(case["seed"], source, seconds) * 32768)
        if rate != 16000 or not np.array_equal(samples, expected_pcm):
            raise ValueError("Wrong source or block")
    if len(list(path.glob("mic*.wav"))) != rooms * case["record"]:
        raise ValueError("Wrong writer condition")
    trace = read_trial(path, cfg)
    if not all(np.isfinite(x).all() for x in trace.values()):
        raise ValueError("Nonfinite signal")
    _, truth = schedule(case)
    # Double-precision trig and different expression order only.
    if not np.allclose(trace["truth"], truth, rtol=0, atol=1e-10):
        raise ValueError("Reference disagrees with the assigned motion")
    hits = complete(trace, slice(None), trace["truth"][stride::stride])
    for cut, key in ((0, "all_complete"), (int(0.75 * hz), "complete")):
        counts = [r[key] for r in result["quality"]["rows"]]
        if not np.array_equal(hits[cut:].sum(0), counts):
            raise ValueError("Independent bearing score disagrees with runner")
    ticks = np.loadtxt(path / "ticks.csv", delimiter=",")
    validate_ticks(ticks, seconds * 60)
    if sidecars or hz != 60 or "copied" in result:
        check_sidecars(path, case, result, ticks)
    obs = ticks[stride - 1 :: stride]
    delays = obs[:, 3:6] - obs[:, 6:7]
    if (delays[hz:, 0] > 1000 / hz).sum() != result["late"]:
        raise ValueError("Late count disagrees with runner")
    for i, key in ((0, "scheduled"), (2, "full")):
        if abs(np.percentile(delays[hz:, i], 95) - result[key]["p95"]) > 1e-5:
            raise ValueError("Scheduled p95 disagrees with runner")
    return cfg, result, trace, hits, ticks, delays


def validate_ticks(ticks, n):
    if (
        ticks.shape != (n, 7)
        or not np.isfinite(ticks).all()
        or not np.allclose(ticks[:, 6], np.arange(1, n + 1) * PERIOD, rtol=0, atol=1e-6)
        or (np.diff(ticks[:, :6].ravel()) < 0).any()
        or (ticks[:, 0] < ticks[:, 6]).any()
    ):
        raise ValueError("Incomplete or nonmonotone scheduled clock")


def summarize(tables, key, validated):
    cfg, result, trace, hits, ticks, delays = validated
    hz = cfg["hz"]
    stride = 60 // hz
    period = 1000 / hz
    obs = ticks[stride - 1 :: stride]
    reads, present, age = latest(trace, obs[:, 3], obs[:, 6], hz)
    retained, copy_present, copy_age = latest(trace, obs[:, 4], obs[:, 6], hz)
    separation = np.abs(
        (np.diff(trace["truth"][stride::stride], axis=2) + 180) % 360 - 180
    )
    due = np.arange(1, len(ticks) + 1) % (60 // cfg["camera_hz"]) == 0
    camera_obs = due[stride - 1 :: stride]
    meta = dict(
        gpu=cfg["gpu"],
        frames=result["renders"],
        hz=result["hz"],
        timing_pass=result["timing_pass"],
        quality_pass=result["quality"]["all_pass"],
        joint_pass=result["realtime"],
        startup_s=cfg["startup_s"],
        close_ms=result["close_ms"],
        backlog=result["backlog"],
        drift_ms=result["drift"],
        over100=result["over100"],
        sdk_p95=result["sdk"]["p95"],
        copy_p95=result["copy"]["p95"],
        append_p95=result["record"]["p95"] if key["record"] else None,
    )
    if hz != 60:
        # Append still runs at 60 Hz. Keep its per-physics-tick check separate.
        all_done = ticks[STEADY:, 5] - ticks[STEADY:, 6]
        meta.update(
            physics_ticks=len(all_done),
            finished_1tick=int((all_done <= PERIOD).sum()),
            all_done_p95=np.percentile(all_done, 95),
        )
    for stage, elapsed in zip(STAGES, delays[hz:].T, strict=True):
        meta[stage + "_late_streak"] = streak(elapsed > period)
        for q in (50, 95, 99):
            meta[f"{stage}_p{q}"] = np.percentile(elapsed, q)
    for scope, width in (("fixed", 4), ("all", cfg["envs"])):
        values = hits[:, :width]
        steady = values[hz:]
        base = dict(**key, scope=scope)
        available = present[:, :width]
        ages = age[:, :width][available]
        host_ages = copy_age[:, :width][copy_present[:, :width]]
        core = joined(steady, delays[hz:], 1, period)
        tables["runs"].append(
            dict(
                **base,
                **meta,
                **core,
                correct_appended=core["correct_done"] if key["record"] else None,
                separation_min=separation[:, :width].min(),
                separation_max=separation[:, :width].max(),
                strict_copy_read_correct=int(
                    (retained[:, :width] & (copy_age[:, :width] == 1)).sum()
                ),
                copy_read_correct=int(retained[:, :width].sum()),
                copy_age_median=np.median(host_ages) if len(host_ages) else None,
                copy_age_p95=np.percentile(host_ages, 95) if len(host_ages) else None,
                copy_older=int(
                    ((copy_age[:, :width] > 1) & copy_present[:, :width]).sum()
                ),
                copy_absent=int((~copy_present[:, :width]).sum()),
                all_sets=values.size,
                all_complete=int(values.sum()),
                all_ready=int(values[delays[:, 0] <= period].sum()),
                read_sets=available.size,
                strict_read_correct=int(
                    (reads[:, :width] & (age[:, :width] == 1)).sum()
                ),
                read_correct=int(reads[:, :width].sum()),
                absent=int((~available).sum()),
                older=int((ages > 1).sum()),
                age_median=np.median(ages) if len(ages) else None,
                age_p95=np.percentile(ages, 95) if len(ages) else None,
                age_max=ages.max() if len(ages) else None,
            )
        )
        for phase, select in (
            ("both", np.ones(len(obs), bool)),
            ("camera", camera_obs),
            ("between", ~camera_obs),
        ):
            keep = select[hz:]
            for budget in (1, 2, 3):
                tables["sweep"].append(
                    dict(
                        **base,
                        phase=phase,
                        periods=budget,
                        **joined(steady[keep], delays[hz:][keep], budget, period),
                    )
                )
    for i, row in enumerate(ticks[:, 3:6] - ticks[:, 6:7]):
        batch = hits[i // stride] if (i + 1) % stride == 0 else None
        tables["ticks"].append(
            dict(
                **key,
                tick=i + 1,
                camera_due=bool(due[i]),
                complete_fixed=int(batch[:4].sum()) if batch is not None else None,
                complete_all=int(batch.sum()) if batch is not None else None,
                ready_ms=row[0],
                copied_ms=row[1],
                done_ms=row[2],
            )
        )


def contrasts(rows):
    lookup = {
        (r["host"], r["block"], r["record"], r["rooms"]): r
        for r in rows
        if r["scope"] == "fixed"
    }
    for (host, block, record, rooms), row in lookup.items():
        for kind, base in (
            ("load", lookup.get((host, block, record, 4)) if rooms != 4 else None),
            ("writer", lookup.get((host, block, False, rooms)) if record else None),
        ):
            if base is None:
                continue
            delta = dict(
                host=host, block=block, contrast=kind, record=record, rooms=rooms
            )
            for field in (
                "complete",
                "correct_ready",
                "correct_copied",
                "correct_done",
                "read_correct",
                "copy_read_correct",
                "strict_read_correct",
                "strict_copy_read_correct",
            ):
                denom = "read_sets" if field.endswith("read_correct") else "sets"
                delta[field + "_pp"] = 100 * (row[field] - base[field]) / row[denom]
            for field in ("ready_p95", "copied_p95", "done_p95", "hz"):
                delta[field] = row[field] - base[field]
            yield delta


def collect(roots, *, low=False, sidecars=False):
    tables = defaultdict(list)
    anchors = {}
    spec = None
    seen = set()
    for root in roots:
        plan = read(root / "plan.json")
        host, seconds = plan[0]["host"], plan[0]["seconds"]
        blocks = len(plan) // 8
        expected = list(design(host, blocks, seconds))
        if (
            host in seen
            or plan != (lower_rate(expected) if low else expected)
            or spec not in (None, (blocks, seconds))
        ):
            raise ValueError("Duplicated host or unmatched design")
        spec = blocks, seconds
        seen.add(host)
        jobs = [(i, root / f"{i:03}") for i in range(len(plan))]
        for i, folder in jobs.copy():
            replacement = root / f"{i:03}-repeat"
            if replacement.is_dir():
                if read(folder / "attempt.json")["status"] != "contaminated":
                    raise ValueError("Only contamination can be replaced")
                jobs.append((i, replacement))
        extras = set(root.rglob("attempt.json")) - {
            folder / "attempt.json" for _, folder in jobs
        }
        if extras:
            raise ValueError(f"Unplanned attempts: {extras}")
        prior_stop = 0
        for i, folder in jobs:
            case = plan[i]
            path = folder / "attempt.json"
            row = read(path) if path.exists() else dict(**case, status="not_launched")
            info = dict(**row, order=i, attempt=folder.name, excluded=False)
            tables["attempts"].append(info)
            if any(row.get(k) != v for k, v in case.items()):
                raise ValueError(f"Wrong attempt in {folder}")
            if (
                row["status"] == "contaminated"
                and (root / f"{i:03}-repeat").is_dir()
                and folder.name == f"{i:03}"
            ):
                result = read(folder / "run/paced0/result.json")
                if result["gpu"]["clean"] or row["start"] < prior_stop:
                    raise ValueError("Invalid contamination record")
                prior_stop = row["start"] + row["gpu_s"]
                info.update(excluded=True, error="GPU contamination, separate repeat")
                continue
            if row["status"] not in ("gate_failed", "measured"):
                continue
            try:
                if row["start"] < prior_stop or row["exit"] != 0:
                    raise ValueError("Overlapping or unsuccessful launch")
                prior_stop = row["start"] + row["gpu_s"]
                validated = validate(folder, case, sidecars=sidecars)
                cfg, result, trace = validated[:3]
                if result["realtime"] != (row["status"] == "measured"):
                    raise ValueError("Attempt status disagrees with joint gate")
                block = case["block"]
                anchor = anchors.get(block, trace)
                n = min(anchor["pcm"].shape[1], case["rooms"])
                differences = same_fields(anchor, trace, n)
                info.update(
                    anchor=block not in anchors,
                    fields=len(trace),
                    matched_listeners=n,
                    different_fields=" ".join(differences),
                )
                if differences:
                    raise ValueError(f"Signal mismatch: {differences}")
                if case["rooms"] == 8 and (block not in anchors or n < 8):
                    yaw, truth = schedule(case)
                    for tick, listener in np.ndindex(yaw.shape):
                        tables["schedule"].append(
                            dict(
                                block=block,
                                seed=case["seed"],
                                tick=tick,
                                listener=listener,
                                yaw_deg=yaw[tick, listener],
                                source0_deg=truth[tick, listener, 0],
                                source1_deg=truth[tick, listener, 1],
                            )
                        )
                if block not in anchors or n < case["rooms"]:
                    anchors[block] = trace
                key = dict(**case, order=i, attempt=folder.name)
                if sidecars or low:
                    key.update(observation_hz=cfg["hz"], camera_hz=cfg["camera_hz"])
                    for listener, q in enumerate(result["quality"]["rows"]):
                        onset0, onset1 = q["onset_ticks"]
                        tables["quality"].append(
                            dict(
                                **key,
                                listener=listener,
                                complete=q["complete"],
                                total=q["total"],
                                max_gap_ticks=q["max_gap_ticks"],
                                onset0=onset0,
                                onset1=onset1,
                                misses=q["misses"],
                                extras=q["extras"],
                                passed=q["passed"],
                            )
                        )
                summarize(tables, key, validated)
            except (ValueError, KeyError, OSError, IndexError) as exc:
                info.update(status="audit_failed", error=str(exc))
    if seen != ({"elab3"} if low else set(HOSTS)):
        raise ValueError("Supply one plan per host")
    tables["paired"] = list(contrasts(tables["runs"]))
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elab1", type=Path, nargs="?", help="Omit for --lower-rate")
    parser.add_argument(
        "--lower-rate", action="store_true", help="Audit the separate eLab3 20/15 grid"
    )
    parser.add_argument(
        "--sidecars",
        action="store_true",
        help="Require yaw, render and host-copy records",
    )
    parser.add_argument("elab3", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.lower_rate != (args.elab1 is None):
        parser.error("Use both hosts for 60/30 and only eLab3 for --lower-rate")
    roots = [args.elab3] if args.lower_rate else [args.elab1, args.elab3]
    tables = collect(roots, low=args.lower_rate, sidecars=args.sidecars)
    args.out.mkdir(parents=True)
    for name, rows in tables.items():
        if not rows:
            continue
        with (args.out / f"{name}.csv").open("x", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=dict.fromkeys(k for r in rows for k in r)
            )
            writer.writeheader()
            writer.writerows(rows)
        print(name, len(rows))
    unusable = [
        r
        for r in tables["attempts"]
        if not r["excluded"] and r["status"] not in ("measured", "gate_failed")
    ]
    if unusable:
        raise SystemExit(f"{len(unusable)} unavailable attempts, see attempts.csv")


if __name__ == "__main__":
    main()
