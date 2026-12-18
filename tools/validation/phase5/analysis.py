"""Rebuild development tables from attempts. Never treat windows as replicates."""

import argparse
import csv
from collections import defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np

from tools.validation.phase5.common import read, voice_group


def ratio(x, n):
    return x / n if n else None


def p95(values):
    return float(np.percentile(values, 95)) if values else None


def complete(r):
    return bool(
        r["exact"]
        and r["fully_resolvable"]
        and r["available"]
        and not r.get("unresolved_observation_count", 0)
        and not r.get("observations_truncated", 0)
    )


def summary(rows):
    resolved = [r for r in rows if r["fully_resolvable"]]
    active = [r for r in resolved if r["received_count"]]
    quiet = [r for r in resolved if not r["received_count"]]
    pairs = [r for r in active if r["expected"] == 2]
    matched = [e for r in resolved for e in r["errors"] if e <= 20 + 1e-12]

    def gap(r):
        return r["fully_resolvable"] and r["received_count"] > 0 and not complete(r)

    runs = [len(list(g)) for failed, g in groupby(rows, key=gap) if failed]
    good = sum(complete(r) for r in active)
    return dict(
        windows=len(rows),
        active=len(active),
        complete=good,
        rate=ratio(good, len(active)),
        misses=sum(r["misses"] for r in resolved),
        extras=sum(r["extras"] for r in resolved),
        paired_windows=len(pairs),
        pair_rate=ratio(sum(complete(r) for r in pairs), len(pairs)),
        second_recall=ratio(
            sum(1 in r["matched_source_indices"] for r in pairs), len(pairs)
        ),
        quiet=len(quiet),
        quiet_active=sum(r["activity"] for r in quiet),
        quiet_false=ratio(sum(r["activity"] for r in quiet), len(quiet)),
        quiet_events=sum(r["detected"] for r in quiet),
        gap_ms=100 * max(runs, default=0),
        long_gaps=sum(n >= 5 for n in runs),
        matched_p95_deg=p95(matched),
        unavailable=sum(not r["available"] for r in rows),
        tails=len(rows) - len(resolved),
        ambiguous=sum(r["ambiguity_count"] for r in rows),
        unresolved=sum(r.get("unresolved_observation_count", 0) for r in rows),
        truncated=sum(r.get("observations_truncated", 0) for r in rows),
    )


def live(folder):
    report = read(folder / "report.json")
    m = report["measurement"]
    q = read(folder / "quality.json")
    rows = q["rows"]["live"]
    common = summary(rows[7:])
    if common["rate"] != q["live"]["common_after_750ms"]["active_complete_set_rate"]:
        raise ValueError("Saved live accuracy disagrees with captured sets")
    latency = {
        f"{name}_{p}_ms": m["steady"][source][p]
        for name, source in [
            ("scheduled", "deadline_to_sdk_ms"),
            ("processing", "sdk_ready_ms"),
        ]
        for p in ("p50", "p95", "p99")
    }
    fb = [
        p["framebuffer_mb"]
        for s in read(folder / "gpu-monitor.json")
        if m["rows"][0]["window_end_wall"] <= s["wall"] <= m["rows"][-1]["ready_wall"]
        for p in s.get("processes", [])
        if p["pid"] == report["pid"]
    ]
    onsets = q["live"]["direction_onset_responses"]
    delays = [r["response_delay_ms"] for r in onsets]
    wall = [r["scheduled_response_ms"] for r in m["onsets"]]
    joint = sum(
        complete(r) and r["received_count"] > 0 and r["completion_delay_ms"] <= 100
        for r in rows[7:]
    )
    return dict(
        **common,
        **{"all_" + k: v for k, v in summary(rows).items()},
        **latency,
        joint=joint,
        joint_rate=ratio(joint, common["active"]),
        startup_s=report["startup_to_measurement_s"],
        app_s=report["app_startup_s"],
        frames=m["camera_frames"][0],
        expected_frames=m["expected_camera_frames"],
        **m["camera_minima"],
        scalar_discrepancies=len(q["discrepancies"]),
        camera_wall_hz=m["camera_frames"][0] / m["wall_elapsed_s"],
        updates=m["updates"],
        steady=m["steady_updates"],
        hz=m["updates_per_wall_s"],
        lost=m["missed_audio_updates"],
        discontinuities=m["discontinuities"],
        late=m["steady_delivery_over_100ms"],
        drift_ms=m["deadline_drift_ms"],
        backlog=m["last_tick_backlog"],
        gpu_clean=m["gpu_load"]["clean"],
        fb_delta_mb=fb[-1] - fb[0] if len(fb) > 1 else None,
        fb_peak_mb=m["gpu_load"]["own_framebuffer_peak_mb"],
        rss_peak_mib=report["process_peak_rss_mb"],
        samples=m["audio_clock_samples"][0],
        onset_count=len(delays),
        onset_misses=delays.count(None),
        onset_max_ms=max((v for v in delays if v is not None), default=None),
        energy_onset_p95_ms=p95([v for v in wall if v is not None]),
        energy_misses=wall.count(None),
        simulation_p95_ms=m["simulation_step_ms"]["p95"],
        timing=m["interactive_timing_pass"],
        accuracy=q["single_voice_quality_pass"],
        passed=q["combined_pass"],
        backend=report["workload"]["backend"],
        gpu=report["gpu"],
    )


def scale(folder):
    stats = read(folder / "free0/result.json")
    cfg = read(folder / "config.json")
    q = stats["quality"]
    return dict(
        hz=stats["hz"],
        aggregate=stats["aggregate"],
        wall=stats["wall"],
        gpu=cfg["gpu"],
        startup_s=cfg["startup_s"],
        gpu_clean=stats["gpu"]["clean"],
        isolation=read(folder / "isolation.json")["passed"],
        valid=stats["valid"],
        missed=stats["missed"],
        clock_errors=stats["clock_errors"],
        frames=stats["camera"][0]["frames"],
        renders=stats.get("renders"),
        camera_valid=stats["camera"][0]["valid"],
        expected_frames=stats["seconds"] * cfg["camera_hz"],
        workers=stats["worker_count"],
        fb_peak_mb=stats["gpu"]["own_framebuffer_peak_mb"],
        rss_peak_mib=stats["peak_mib"],
        work_p95_ms=stats["work"]["p95"],
        rate=q["rate"],
        all_rate=q["all_rate"],
        worst=q["worst"],
        accuracy=q["all_pass"],
        complete=sum(r["complete"] for r in q["rows"]),
        active=sum(r["total"] for r in q["rows"]),
        extras=sum(r["extras"] for r in q["rows"]),
        misses=sum(r["misses"] for r in q["rows"]),
    )


def mae(found, expected):
    errors = [
        abs(a - b)
        for a, b in zip(found, expected, strict=True)
        if a is not None and b is not None
    ]
    return float(np.mean(errors)) if errors else None


def level_mae(found, expected):
    """Channel 0 sets the reference level, so its residual is zero by construction."""
    return mae(found[1:], expected[1:])


def external(folder):
    rows = read(folder / "rows.json")
    result = {}
    for key, metric in (("level", level_mae), ("delay", mae)):
        differences = [metric(r[key], r["geometry"][key]) for r in rows]
        result[key + "_mae"] = np.mean([v for v in differences if v is not None])
    return dict(
        **result,
        blocks=len(rows),
        activity=np.mean([r["active"] for r in rows]),
        correct=np.mean(
            [r["error_deg"] is not None and r["error_deg"] <= 20 for r in rows]
        ),
        unavailable=sum(r["error_deg"] is None for r in rows),
        angular_p95=p95([r["error_deg"] for r in rows if r["error_deg"] is not None]),
    )


def physical(folder):
    checks = read(folder.parent / "checks.json")["geometry"]
    data = read(folder / "result.json")
    for s in data["segments"]:
        delay = s.pop("pair_samples")
        db = s.pop("channel_dbfs")
        s.pop("band_dbfs")
        yield dict(
            **s,
            origin=data["marker"]["origin"],
            **{f"lag{i}": v for i, v in enumerate(delay)},
            missing_delays=delay.count(None),
            delay_mae=mae(delay, checks["nominal"]["delay"]),
            sensitivity_max=max(mae(delay, g["delay"]) for g in checks["sensitivity"])
            if any(v is not None for v in delay)
            else None,
            level_mae=level_mae(np.subtract(db, db[0]), checks["nominal"]["level"]),
        )


def collect(root):
    tables = defaultdict(list)
    examples = {}
    for path in sorted(root.rglob("attempt.json")):
        folder = path.parent
        row = read(path)
        study = row["study"]
        case = str(folder.relative_to(root))
        batch = folder.relative_to(root).parts[0]
        row.update(case=case, batch=batch)
        if row["status"] == "started" and list(
            folder.parent.glob(folder.name + "-retry*")
        ):
            row.update(status="interrupted", error="Replaced by separate retry")
        tables["attempts"].append(row)
        if row["status"] in ("failed", "skipped", "started", "interrupted") or row.get(
            "exclusion"
        ):
            continue
        if study == "A":
            tables["live"].append({**row, **live(folder / "run")})
        if study == "D":
            tables["scaling"].append({**row, **scale(folder / "run")})
        if study == "B":
            if row["condition"] != "cues":
                if batch not in examples:
                    examples[batch] = read(root / batch / "examples.json")
                idx = row["example"]
                source = examples[batch][idx]
                if source["cluster"] != row["cluster"]:
                    raise ValueError("Example and replay disagree on source group")
                if source["clips"] == [None, None]:
                    # Also repair historical grouping in derived tables only.
                    row = dict(row, cluster=voice_group(idx))
            data = read(folder / "result.json")
            rows = data["rows"]
            onset = data["onsets"]
            summary_row = dict(
                **row,
                **summary(rows[7:]),
                **{"all_" + k: v for k, v in summary(rows).items()},
                onsets=len(onset),
                missed_onsets=sum(r["response_delay_ms"] is None for r in onset),
                response_p95_ms=p95(
                    [
                        r["response_delay_ms"]
                        for r in onset
                        if r["response_delay_ms"] is not None
                    ]
                ),
            )
            tables["motion"].append(summary_row)
            for cue in data["cues"]:
                first, last = cue["direct_ms"]
                response = cue["correct_ms"]
                tables["cues"].append(
                    dict(
                        **row,
                        **cue,
                        complete_missing=cue["complete_ms"] is None,
                        complete_after_offset=cue["complete_ms"] is not None
                        and cue["complete_ms"] > last - first,
                        miss=response is None,
                        after_offset=response is not None and response > last - first,
                    )
                )
        if study == "C":
            for metrics in physical(folder):
                tables["physical"].append(dict(**row, **metrics))
        if study == "external":
            tables["external"].append(dict(**row, **external(folder)))
        if study == "ambient":
            tables["ambient"].append(
                dict(**row, **read(folder / "result.json")["stats"])
            )
    return tables


def paired_interval(differences):
    """Equal weight per independent cluster. Resample whole paired clusters."""
    means = np.array([np.mean(v) for v in differences.values()])
    n = len(means)
    if not n:
        return dict(clusters=0)
    low = high = None
    # Three-example cells and the two development placements are descriptive.
    if n > 3:
        rng = np.random.default_rng(501)
        draws = rng.choice(means, (10000, n)).mean(axis=1)
        low, high = np.percentile(draws, [2.5, 97.5])
    return dict(
        clusters=n,
        mean=means.mean(),
        lower=low,
        upper=high,
        minimum=means.min(),
        maximum=means.max(),
    )


def contrasts(table, row):
    if table == "live":
        return {
            "filtered": ["release"],
            "unfiltered": ["filtered"],
            "adaptive-yaw": ["adaptive"],
        }.get(row["arm"], [])
    if table == "scaling":
        return ["adaptive"] if row["arm"] == "adaptive-yaw" else []
    if table == "physical":
        return ["recorded"] if row["arm"] != "recorded" else []
    if table == "external":
        return ["analytic"] if row["arm"] == "dynamic-sound" else []
    if row["arm"] == "adaptive-yaw":
        return ["adaptive", "filtered"]
    return ["filtered"] if row["arm"] != "filtered" else []


def paired(tables):
    specs = {
        "live": (
            "camera seconds",
            "rep",
            "rate joint_rate hz scheduled_p95_ms processing_p95_ms",
        ),
        "scaling": ("room envs seconds", "rep", "hz aggregate work_p95_ms rate"),
        "motion": (
            "room motion condition",
            "example",
            "rate pair_rate second_recall misses extras quiet_false "
            "matched_p95_deg gap_ms missed_onsets",
        ),
        "physical": (
            "room level_db",
            "take",
            "relative_db activity correct silent_activity delay_mae level_mae",
        ),
        "external": ("motion", "motion", "delay_mae level_mae correct activity"),
    }
    for table, (strata, unit, metrics) in specs.items():
        groups = defaultdict(dict)
        for r in tables[table]:
            key = tuple((k, r[k]) for k in ["batch", *strata.split()])
            arms = groups[key]
            if (r[unit], r["arm"]) in arms:
                raise ValueError("Do not pool retries in one batch")
            arms[r[unit], r["arm"]] = r
        for key, arms in groups.items():
            deltas = defaultdict(lambda: defaultdict(list))
            for (identity, arm), r in arms.items():
                for ref in contrasts(table, r):
                    base = arms.get((identity, ref))
                    if base is None or any(
                        x["status"] not in ("measured", "gate_failed")
                        for x in (r, base)
                    ):
                        continue
                    info = dict(table=table, **dict(key), arm=arm, reference=ref)
                    cluster = r.get("cluster", identity)
                    if cluster != base.get("cluster", identity):
                        raise ValueError("Paired inputs have different clusters")
                    for field in metrics.split():
                        if r[field] is None or base[field] is None:
                            continue
                        delta = r[field] - base[field]
                        deltas[arm, ref, field][cluster].append(delta)
                        tables["differences"].append(
                            dict(
                                **info,
                                metric=field,
                                unit=identity,
                                cluster=cluster,
                                delta=delta,
                            )
                        )
                    if table == "physical":
                        delay = mae(
                            [r[f"lag{i}"] for i in range(6)],
                            [base[f"lag{i}"] for i in range(6)],
                        )
                        r["recorded_delay_mae"] = delay
                        if delay is not None:
                            tables["differences"].append(
                                dict(
                                    **info,
                                    metric="recorded_delay_mae",
                                    unit=identity,
                                    cluster=cluster,
                                    delta=delay,
                                )
                            )
                            deltas[arm, ref, "recorded_delay_mae"][cluster].append(
                                delay
                            )
            for (arm, ref, field), diff in deltas.items():
                stats = paired_interval(diff)
                if table in ("live", "scaling", "external"):
                    # Timing repeats and two deterministic controls are descriptive.
                    stats["lower"] = stats["upper"] = None
                yield dict(
                    table=table,
                    **dict(key),
                    arm=arm,
                    reference=ref,
                    metric=field,
                    pairs=sum(map(len, diff.values())),
                    **stats,
                    scope="descriptive"
                    if stats["lower"] is None
                    else "development only",
                )


def cost(attempts):
    groups = defaultdict(list)
    for r in attempts:
        if r["study"] == "D" and r["status"] != "skipped":
            groups[r["batch"], r["room"], r["envs"], r["arm"]].append(r)
    for (batch, room, envs, arm), rows in groups.items():
        valid = sum(r["status"] == "measured" for r in rows)
        seconds = sum(r.get("gpu_s", 0) for r in rows)
        unknown = any(r["status"] in ("started", "interrupted") for r in rows)
        yield dict(
            batch=batch,
            room=room,
            envs=envs,
            arm=arm,
            attempts=len(rows),
            valid=valid,
            launch_s=seconds,
            valid_per_gpu_hour=None if unknown else ratio(3600 * valid, seconds),
        )


def write(tables, out):
    out.mkdir(parents=True)
    tables["paired"] = list(paired(tables))
    tables["cost"] = list(cost(tables["attempts"]))
    for name, rows in tables.items():
        if not rows:
            continue
        fields = dict.fromkeys(k for r in rows for k in r)
        with (out / f"{name}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(fields))
            writer.writeheader()
            writer.writerows(rows)
        print(name, len(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "root", type=Path, help="Parent containing one directory per campaign"
    )
    p.add_argument("out", type=Path)
    args = p.parse_args()
    tables = collect(args.root)
    if not tables["attempts"]:
        p.error("No attempts found")
    write(tables, args.out)


if __name__ == "__main__":
    main()
