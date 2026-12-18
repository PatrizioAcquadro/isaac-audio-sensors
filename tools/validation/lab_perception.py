"""Compare CUDA Lab perception with scalar perception on received-PCM archives."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from isaac_audio_sensors.core.perception import AudioPerceptionPipeline
from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
from isaac_audio_sensors.core.plugins.multisource import (
    MaintainedEventLocalizer,
    localization_context_samples,
    validate_spatial_coherence_threshold,
)
from isaac_audio_sensors.core.types import (
    AudioTimeWindow,
    MicrophoneArraySpec,
    MicrophoneSignalBlock,
    MicrophoneSpec,
)

FS = 16000
LAYOUTS = ("triangle", "square", "raised", "tetra")
HOP = 1600
PERIOD = HOP / FS
MATCHING_POLICY = "maximum valid cardinality, then minimum total angle"


def load_input(path):
    """Reject partial windows or misaligned scoring references before replay."""
    with np.load(path, allow_pickle=False) as archive:
        data = dict(archive)
    samples, positions = data["samples"], data["positions"]
    if (
        samples.ndim != 2
        or samples.shape[1] < 8 * HOP
        or samples.shape[1] % HOP
        or positions.shape != (samples.shape[0], 3)
        or int(data.get("sample_rate_hz", FS)) != FS
    ):
        raise ValueError("Received PCM requires aligned 16 kHz, 100 ms windows.")
    steps = samples.shape[1] // HOP
    received = data["received_power"]
    if received.ndim != 2 or received.shape[0] != steps:
        raise ValueError("Received-power references must align with PCM windows.")
    expected = {
        "direct_power": received.shape,
        "directions": (*received.shape, 3),
        "noise_power": (steps,),
        "scheduled_count": (steps,),
    }
    if any(data[key].shape != shape for key, shape in expected.items()):
        raise ValueError("Scoring references must align with received PCM windows.")
    for key in ("samples", "positions", "received_power", *expected):
        if not np.isfinite(data[key]).all():
            raise ValueError(f"Received input {key} must be finite.")
    for key in ("received_power", "direct_power", "noise_power", "scheduled_count"):
        if (data[key] < 0).any():
            raise ValueError(f"Received input {key} must be nonnegative.")
    if not np.allclose(np.linalg.norm(data["directions"], axis=-1), 1):
        raise ValueError("Scoring directions must be unit vectors.")
    return data


def score(found, truth):
    from scipy.optimize import linear_sum_assignment

    errors = []
    matches = []
    if len(found) and len(truth):
        cost = np.degrees(
            np.arccos(np.clip(np.asarray(found) @ np.asarray(truth).T, -1, 1))
        )
        # One invalid edge must cost more than every angular error combined.
        # First maximize cardinality inside the gate, then minimize total angle
        # among those assignments. Retain invalid-pair errors for honest p95.
        penalty = 180 * min(cost.shape) + 1
        # A 20° separation can evaluate to 20.00000000000001° after
        # rotation. Use the same inclusive edge for assignment and scoring.
        inside = cost <= 20 + 1e-12
        rows, cols = linear_sum_assignment(cost + ~inside * penalty)
        errors = cost[rows, cols].tolist()
        matches = [int(c) for r, c in zip(rows, cols, strict=True) if inside[r, c]]
    return dict(
        exact=len(matches) == len(found) == len(truth),
        count=len(found) == len(truth),
        misses=len(truth) - len(matches),
        extras=len(found) - len(matches),
        errors=errors,
        matched=matches,
        expected=len(truth),
        detected=len(found),
        directions=np.asarray(found).reshape(-1, 3).tolist(),
        truth=np.asarray(truth).reshape(-1, 3).tolist(),
    )


def direction(azimuth, elevation=0.0):
    az, el = np.radians([azimuth, elevation])
    return np.array([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)])


def received_reference(data, step, threshold_db=0.0):
    """Audibility proxy, not a perceptual oracle: 100 ms received energy vs noise.

    Presence includes reverberant tails. A source direction is scored only while
    its direct component exceeds the noise floor; the remainder is unresolved
    received activity. Sensitivity at +/-3 dB accompanies every result.
    """
    floor = max(float(data["noise_power"][step]), 1e-12) * 10 ** (threshold_db / 10)
    present = data["received_power"][step] > floor
    direct = present & (data["direct_power"][step] > floor)
    return dict(
        present=present, direct=direct, directions=data["directions"][step][direct]
    )


def assess(
    found, diagnostic, data, step, threshold_db=0.0, *, truncated=0, unresolved=0
):
    reference = received_reference(data, step, threshold_db)
    result = score(found, reference["directions"])
    result["source_indices"] = np.flatnonzero(reference["direct"]).tolist()
    result["matched_source_indices"] = [
        result["source_indices"][i] for i in result["matched"]
    ]
    result["received_count"] = int(reference["present"].sum())
    result["received_source_indices"] = np.flatnonzero(reference["present"]).tolist()
    result["unresolved_received_count"] = int(
        (reference["present"] & ~reference["direct"]).sum()
    )
    result["scheduled_count"] = int(data["scheduled_count"][step])
    result["excess_over_received"] = max(0, len(found) - result["received_count"])
    result["available"] = diagnostic.get("status") != "unavailable"
    result["count_status"] = diagnostic.get("count_status", "unspecified")
    result["fully_resolvable"] = result["unresolved_received_count"] == 0
    if truncated or unresolved:
        result["count_status"] = "uncertain"
    if not result["available"] or result["count_status"] == "uncertain":
        result["exact"] = result["count"] = False
    # Directional count is not the number of audible contributors in diffuse tails.
    if not result["fully_resolvable"]:
        result["exact"] = result["count"] = None
    return result


def run_stream(
    data,
    *,
    threshold_dbfs=-60,
    localization_context_s=0.75,
    localization_dereverberation=True,
    localization_spatial_coherence=None,
    localization_peak_contrast=False,
    localization_dynamic=False,
    localization_adaptive=False,
):
    estimator = MaintainedEventLocalizer(
        context_duration_s=localization_context_s,
        dereverberation_enabled=localization_dereverberation,
        spatial_coherence_threshold=localization_spatial_coherence,
        **({"peak_contrast": True} if localization_peak_contrast else {}),
        **({"dynamic": True} if localization_dynamic else {}),
        **({"adaptive": True} if localization_adaptive else {}),
    )
    positions = np.array(data["positions"], dtype=float, copy=True)
    positions.setflags(write=False)
    array = MicrophoneArraySpec(
        array_id="rig",
        prim_path="/Array",
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        sample_rate_hz=FS,
        microphones=tuple(
            MicrophoneSpec(mic_id=str(i), relative_position_m=tuple(p))
            for i, p in enumerate(positions)
        ),
    )
    perception = AudioPerceptionPipeline(
        activity_detector=AuditokActivityDetector(energy_threshold_dbfs=threshold_dbfs),
        event_localizer=estimator,
    )
    rows = []
    backlog = 0.0
    for step, end in enumerate(range(HOP, data["samples"].shape[1] + 1, HOP)):
        samples = np.array(data["samples"][:, end - HOP : end], dtype=np.float32)
        samples.setflags(write=False)
        block = MicrophoneSignalBlock(
            samples=samples,
            microphone_ids=tuple(str(i) for i in range(len(positions))),
            microphone_positions_m=tuple(map(tuple, positions)),
            array_id="rig",
            sample_rate_hz=FS,
            time_window=AudioTimeWindow(
                start_time_s=step / 10, end_time_s=(step + 1) / 10, frame_index=step
            ),
            clock_domain="evaluation",
            discontinuity=False,
            channel_validity=(True,) * len(positions),
            channel_clipping=(False,) * len(positions),
            producer_id="received_pcm",
            provenance="room_acoustics",
        )
        start = time.perf_counter()
        frame = perception.process(block, array, frame_id=f"frame_{step}")
        events = [o.doa for o in frame.observations if o.doa is not None]
        diag = frame.diagnostics["perception"]["localization"]
        activity = frame.diagnostics["perception"]["activity_detected"]
        elapsed = time.perf_counter() - start
        backlog = max(0.0, backlog - PERIOD) + elapsed
        found = np.array(
            [
                direction(e.estimated_bearing_deg, e.estimated_elevation_deg or 0)
                for e in events
                if e.estimated_bearing_deg is not None
            ]
        ).reshape(-1, 3)
        if bool(data.get("azimuth_only", False)) and len(found):
            found[:, 2] = 0
            found /= np.maximum(np.linalg.norm(found, axis=1)[:, None], 1e-12)
        truncated = frame.diagnostics["perception"]["truncated_observation_count"]
        unresolved = len(frame.observations) - len(found)
        result = assess(
            found, diag, data, step, truncated=truncated, unresolved=unresolved
        )
        result.update(
            time_s=(step + 1) / 10,
            compute_ms=elapsed * 1000,
            completion_delay_ms=backlog * 1000,
            activity=activity,
            diagnostic=diag,
            ambiguity_count=sum(e.ambiguity_class is not None for e in events),
            unresolved_observation_count=unresolved,
            observations_truncated=truncated,
        )
        rows.append(result)
    return rows


def onset_responses(rows, *, localization):
    """Responses to received onset bins; never move an estimate back in time.

    Bin starts are the onset reference and output timestamps are bin ends.
    Delay has 100 ms resolution. A response must occur before that received
    segment ends; later activity or a different source cannot repair a miss.
    """
    pending = {}
    previous = set()
    responses = []
    for row in rows:
        present = (
            set(row["source_indices"])
            if localization
            else ({0} if row["received_count"] else set())
        )
        found = (
            set(row["matched_source_indices"])
            if localization and row["available"]
            else ({0} if not localization and row["activity"] else set())
        )
        for source in sorted(previous - present):
            if source in pending:
                responses.append(pending.pop(source))
        for source in sorted(present - previous):
            pending[source] = dict(
                source_index=source if localization else None,
                onset_bin_start_s=row["time_s"] - PERIOD,
                response_delay_ms=None,
            )
        for source in sorted(present & found):
            if source in pending:
                response = pending.pop(source)
                response["response_delay_ms"] = 1000 * (
                    row["time_s"] - response["onset_bin_start_s"]
                )
                responses.append(response)
        previous = present
    responses.extend(pending.values())
    return sorted(
        responses, key=lambda r: (r["onset_bin_start_s"], r["source_index"] or 0)
    )


def summarize(rows):
    resolved = [r for r in rows if r["exact"] is not None]
    active_resolved = [r for r in resolved if r["received_count"] > 0]
    errors = [e for r in resolved for e in r["errors"]]
    matches = sum(r["expected"] - r["misses"] for r in resolved)
    detected = sum(r["detected"] for r in resolved)
    expected = sum(r["expected"] for r in resolved)
    longest_error = current_error = 0
    fragments = 0
    previous_matched = set()
    active_error_runs = []
    active_error = 0
    for row in rows:
        current_error = current_error + 1 if row["exact"] is False else 0
        longest_error = max(longest_error, current_error)
        current_matched = set(row.get("matched_source_indices", ()))
        current_sources = set(row["source_indices"])
        fragments += len((previous_matched & current_sources) - current_matched)
        previous_matched = current_matched
        if row["exact"] is False and row["received_count"] > 0:
            active_error += 1
        elif active_error:
            active_error_runs.append(active_error * PERIOD)
            active_error = 0
    if active_error:
        active_error_runs.append(active_error * PERIOD)
    long_runs = sum(d >= 0.5 for d in active_error_runs)
    return dict(
        updates=len(rows),
        longest_joint_error_s=longest_error * PERIOD,
        localization_interruptions=fragments,
        active_incorrect_run_durations_s=active_error_runs,
        active_long_error_runs=long_runs,
        active_long_error_runs_per_minute=(
            long_runs * 60 / (len(active_resolved) * PERIOD)
        )
        if active_resolved
        else None,
        resolvable_updates=len(resolved),
        exact=float(np.mean([r["exact"] for r in resolved])) if resolved else None,
        count=float(np.mean([r["count"] for r in resolved])) if resolved else None,
        active_resolvable_updates=len(active_resolved),
        active_complete_set_rate=float(np.mean([r["exact"] for r in active_resolved]))
        if active_resolved
        else None,
        active_count_rate=float(np.mean([r["count"] for r in active_resolved]))
        if active_resolved
        else None,
        precision=matches / detected if detected else None,
        recall=matches / expected if expected else None,
        angular_p95=float(np.percentile(errors, 95)) if errors else None,
        unavailable=sum(not r["available"] for r in rows),
        excess_over_received=sum(r["excess_over_received"] for r in rows),
        uncertain_count=sum(r["count_status"] == "uncertain" for r in rows),
        extras=sum(r["extras"] for r in resolved),
        misses=sum(r["misses"] for r in resolved),
        activity_updates=sum(r.get("activity", False) for r in rows),
        unresolved_received_updates=sum(not r["fully_resolvable"] for r in rows),
        ambiguity_observations=sum(r.get("ambiguity_count", 0) for r in rows),
        unresolved_observations=sum(
            r.get("unresolved_observation_count", 0) for r in rows
        ),
        observations_truncated=sum(r.get("observations_truncated", 0) for r in rows),
        compute_p95_ms=float(np.percentile([r["compute_ms"] for r in rows], 95)),
        max_completion_delay_ms=max(r["completion_delay_ms"] for r in rows),
    )


def direction_lag(data, rows):
    """Diagnostic single-source past-direction fit; never changes quality/time.

    Report only windows with one estimate/reference and angular speed >=20 deg/s.
    The omitted missing/extra windows remain failures in all quality summaries.
    A 10 ms scan/interpolation is a descriptive lag fit, not timestamp accuracy.
    """
    if data["directions"].shape[1] != 1:
        return {"status": "not_identifiable_multisource"}
    truth = data["directions"][:, 0]
    times = np.arange(1, len(rows) + 1) * PERIOD
    speed = (
        np.degrees(np.arccos(np.clip(np.sum(truth[1:] * truth[:-1], axis=1), -1, 1)))
        / PERIOD
    )
    indices = [
        i
        for i, r in enumerate(rows)
        if times[i] >= 1
        and r["expected"] == r["detected"] == 1
        and r["available"]
        and r["fully_resolvable"]
        and speed[i - 1] >= 20
    ]
    if len(indices) < 10:
        return {"status": "insufficient_directional_motion", "windows": len(indices)}
    found = np.array([rows[i]["directions"][0] for i in indices])
    delays = np.arange(0, 0.751, 0.01)
    errors = []
    for delay in delays:
        past = np.column_stack(
            [np.interp(times[indices] - delay, times, truth[:, c]) for c in range(3)]
        )
        past /= np.linalg.norm(past, axis=1)[:, None]
        errors.append(
            np.degrees(np.arccos(np.clip(np.sum(found * past, axis=1), -1, 1)))
        )
    medians = np.median(errors, axis=1)
    best = int(np.argmin(medians))
    return dict(
        status="diagnostic_only",
        windows=len(indices),
        eligible_single_reference_windows=int(
            sum(
                r["expected"] == 1 and times[i] >= 1 and speed[i - 1] >= 20
                for i, r in enumerate(rows)
            )
        ),
        fitted_lag_ms=float(delays[best] * 1000),
        current_median_error_deg=float(medians[0]),
        fitted_median_error_deg=float(medians[best]),
        scan_step_ms=10,
        at_scan_boundary=best in (0, len(delays) - 1),
    )


def case_report(data, rows, *, context_samples=12000):
    warmup_updates = (context_samples + HOP - 1) // HOP - 1
    sensitivity = {}
    for threshold in (-3, 3):
        rescored = []
        for step, row in enumerate(rows):
            rescored.append(
                {
                    **row,
                    **assess(
                        row["directions"], row["diagnostic"], data, step, threshold
                    ),
                }
            )
        sensitivity[str(threshold)] = summarize(rescored[warmup_updates:])
    onsets = onset_responses(rows, localization=True)
    ready_time = (warmup_updates + 1) * PERIOD
    responses = {}
    for label, items in (
        (
            "initial_acquisition",
            [r for r in onsets if r["onset_bin_start_s"] < ready_time],
        ),
        (
            "acquisition_already_active",
            [r for r in onsets if r["onset_bin_start_s"] >= ready_time],
        ),
    ):
        delays = [
            r["response_delay_ms"] for r in items if r["response_delay_ms"] is not None
        ]
        responses[label] = {
            "segments": len(items),
            "missed_segments": len(items) - len(delays),
            "p95_ms": float(np.percentile(delays, 95)) if delays else None,
        }
    return {
        **summarize(rows[warmup_updates:]),
        "common_after_750ms": summarize(rows[7:]),
        "including_warmup": summarize(rows),
        "context_duration_ms": context_samples / FS * 1000,
        "first_context_ready_ms": ready_time * 1000,
        "direction_lag": direction_lag(data, rows),
        "direction_response_summary": responses,
        "received_reference_sensitivity_db": sensitivity,
        "activity_onset_responses": onset_responses(rows, localization=False),
        "direction_onset_responses": onsets,
    }


def check_endpoint(time_s, step):
    """Allow roundoff between division by 10 and multiplication by 0.1."""
    if not math.isclose(time_s, step * PERIOD, rel_tol=0, abs_tol=1e-9):
        raise ValueError(f"Incorrect observation timestamp at step {step}.")


def parity(cases):
    """Compare the lanes on the same updates, independently of acoustic truth."""
    agreements, activity, errors = [], [], []
    for case in cases:
        rows = case["rows"]
        for step, (actual, reference) in enumerate(
            zip(rows["cuda"], rows["scalar"], strict=True), start=1
        ):
            check_endpoint(actual["time_s"], step)
            check_endpoint(reference["time_s"], step)
            result = score(actual["directions"], reference["directions"])
            agreements.append(result["count"])
            activity.append(actual["activity"] == reference["activity"])
            errors.extend(result["errors"])
    if not agreements:
        raise ValueError("Parity requires paired observations.")
    count = sum(agreements) / len(agreements)
    p95 = float(np.percentile(errors, 95)) if errors else None
    return {
        "count_agreement": count,
        "activity_agreement": sum(activity) / len(activity),
        "direction_pairs": len(errors),
        "direction_difference_p95_deg": p95,
        "passed": count >= 0.97 and all(activity) and p95 is not None and p95 <= 5,
    }


def finish_report(report):
    layouts = report["layouts"]
    if not layouts:
        raise ValueError("No layouts to compare.")
    report["matching_policy"] = MATCHING_POLICY
    report["status"] = (
        "passed" if all(s["passed"] for s in layouts.values()) else "failed"
    )
    return report


def rescore_report(report, inputs_dir):
    """Recompute reference metrics and parity from saved rows without inference."""
    if report.get("status") == "running":
        raise ValueError("Cannot rescore an unfinished report.")
    context_samples = localization_context_samples(
        report.get("localization_context_s", 0.75)
    )
    for summary in report["layouts"].values():
        for case in summary["cases"]:
            data = load_input(inputs_dir / case["input"])
            for lane in ("cuda", "scalar"):
                rows = case.get("rows", {}).get(lane, [])
                if len(rows) != len(data["received_power"]):
                    raise ValueError("Rescoring requires complete --include-rows data.")
                for step, row in enumerate(rows):
                    row.update(
                        assess(
                            row["directions"],
                            row["diagnostic"],
                            data,
                            step,
                            truncated=row.get("observations_truncated", 0),
                            unresolved=row.get("unresolved_observation_count", 0),
                        )
                    )
                case[lane] = case_report(data, rows, context_samples=context_samples)
        summary.update(parity(summary["cases"]))
    report["rescored_saved_directions"] = True
    return finish_report(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--layouts", nargs="+", choices=LAYOUTS, default=LAYOUTS)
    parser.add_argument("--input-glob", default="*_{layout}_*stationary*.npz")
    parser.add_argument("--threshold-dbfs", type=float, default=-60)
    parser.add_argument("--include-rows", action="store_true")
    parser.add_argument("--rescore-report", type=Path)
    parser.add_argument("--localization-context-s", type=float, default=0.75)
    parser.add_argument("--no-localization-wpe", action="store_true")
    parser.add_argument("--localization-spatial-coherence", type=float)
    parser.add_argument("--localization-peak-contrast", action="store_true")
    parser.add_argument("--localization-dynamic", action="store_true")
    parser.add_argument("--localization-adaptive", action="store_true")
    args = parser.parse_args()
    if not np.isfinite(args.threshold_dbfs):
        parser.error("--threshold-dbfs must be finite.")
    context_samples = localization_context_samples(args.localization_context_s)
    validate_spatial_coherence_threshold(args.localization_spatial_coherence)
    if args.localization_peak_contrast and args.localization_spatial_coherence in (
        None,
        1,
    ):
        parser.error("Peak contrast requires coherence between 0 and 1.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.rescore_report:
        if args.out.exists() and args.out.samefile(args.rescore_report):
            parser.error("Rescore to a different path to preserve the original report.")
        report = rescore_report(
            json.loads(args.rescore_report.read_text()), args.inputs_dir
        )
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        return 0 if report["status"] == "passed" else 1

    import torch

    import isaac_audio_sensors
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    if not torch.cuda.is_available():
        raise RuntimeError("Received-audio parity requires CUDA, without CPU fallback.")
    settings = {
        "threshold_dbfs": args.threshold_dbfs,
        "localization_context_s": args.localization_context_s,
        "localization_dereverberation": not args.no_localization_wpe,
        "localization_spatial_coherence": args.localization_spatial_coherence,
    }
    # The released SDK predates these options. Only pass enabled experiments.
    experiments = {
        "localization_peak_contrast": args.localization_peak_contrast,
        "localization_dynamic": args.localization_dynamic,
        "localization_adaptive": args.localization_adaptive,
    }
    report = {
        "gpu": torch.cuda.get_device_name(0),
        "sdk_source": isaac_audio_sensors.__file__,
        "layouts": {},
        "status": "running",
        "input_glob": args.input_glob,
        "response_clock": "100 ms received-onset bin start to observation bin end",
        "timing_scope": "offline replay; compute is not end-to-end SDK latency",
        **settings,
        **experiments,
    }
    settings.update({key: True for key, value in experiments.items() if value})
    for layout in args.layouts:
        paths = sorted(args.inputs_dir.glob(args.input_glob.format(layout=layout)))
        if not paths:
            raise ValueError(f"No matching received inputs for {layout}.")
        data = [load_input(path) for path in paths]
        reference = [run_stream(item, **settings) for item in data]
        lengths = {d["samples"].shape[-1] for d in data}
        if len(lengths) != 1 or not all(
            np.array_equal(d["positions"], data[0]["positions"]) for d in data
        ):
            raise ValueError(
                "Batched evaluation requires matching geometry and duration."
            )
        p = TorchPerception(
            num_envs=len(data),
            positions=data[0]["positions"],
            doa_enabled=True,
            max_observations=32,
            max_doa_candidates=2,
            device="cuda:0",
            **settings,
        )
        ids = torch.arange(len(data), device="cuda:0")
        values = torch.tensor(
            np.stack([d["samples"] for d in data]), dtype=torch.float32, device="cuda:0"
        )
        counts = torch.full((len(data),), HOP, device="cuda:0")
        results = [[] for _ in data]
        backlog_ms = 0.0
        for tick, start in enumerate(range(0, values.shape[-1], HOP)):
            torch.cuda.synchronize()
            begin = time.perf_counter()
            p.ingest(ids, values[..., start : start + HOP], counts)
            output = p.observations(ids)
            torch.cuda.synchronize()
            elapsed = (time.perf_counter() - begin) * 1000
            backlog_ms = max(0, backlog_ms - PERIOD * 1000) + elapsed
            for i, item in enumerate(data):
                valid = output.bearing_deg_mask[i]
                found = np.array(
                    [
                        direction(a, e)
                        for a, e in zip(
                            output.bearing_deg[i, valid].tolist(),
                            output.elevation_deg[i, valid].tolist(),
                            strict=True,
                        )
                    ]
                ).reshape(-1, 3)
                if bool(item.get("azimuth_only", False)) and len(found):
                    found[:, 2] = 0
                    found /= np.linalg.norm(found, axis=1)[:, None]
                diag = {"status": "events" if len(found) else "no_events"}
                if (tick + 1) * HOP < context_samples:
                    diag = {"status": "unavailable"}
                truncated = int(output.observations_truncated[i])
                unresolved = int((output.observation_mask[i] & ~valid).sum())
                row = assess(
                    found, diag, item, tick, truncated=truncated, unresolved=unresolved
                )
                row.update(
                    time_s=(tick + 1) * PERIOD,
                    activity=bool(p.active[i]),
                    diagnostic=diag,
                    compute_ms=elapsed,
                    completion_delay_ms=backlog_ms,
                    ambiguity_count=int(output.ambiguity_mask[i].sum()),
                    unresolved_observation_count=unresolved,
                    observations_truncated=truncated,
                )
                results[i].append(row)
        cases = [
            {
                "input": path.name,
                "scalar": case_report(item, ref, context_samples=context_samples),
                "cuda": case_report(item, actual, context_samples=context_samples),
                "rows": {"scalar": ref, "cuda": actual},
            }
            for path, item, ref, actual in zip(
                paths, data, reference, results, strict=True
            )
        ]
        summary = {"cases": cases, **parity(cases)}
        if not args.include_rows:
            for case in cases:
                del case["rows"]
        report["layouts"][layout] = summary
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        print(
            layout,
            json.dumps({k: v for k, v in summary.items() if k != "cases"}),
            flush=True,
        )
    finish_report(report)
    report["scope"] = (
        "paired integration preservation on supplied received recordings; "
        "not new acoustic qualification"
    )
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
