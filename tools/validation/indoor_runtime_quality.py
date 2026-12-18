"""Score actual loaded single-voice PCM and outputs, including misses and extras.

Run after audio_runtime_performance.py with Isaac's Python (USD/native producer).
Use --replay with ordinary Python to rescore a saved run without Isaac or USD.
Scalar replay is a CPU reference; the CUDA lane is the saved live observation.
Reference rendering/scoring is outside the measured loop and never enters inference.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from examples.isaac_lab.indoor_single_voice import NOMINAL_SQUARE
from tools.validation import lab_perception as evaluation
from tools.validation.audio_runtime_performance import (
    acoustic_rooms,
    bearing_at,
    commanded_pose,
    distribution,
    window_work,
)

POSITIONS = np.array([mic.relative_position_m for mic in NOMINAL_SQUARE])
# EntityStaticBatchMeta stores offsets in float32 before TorchPerception
# builds its dictionary. Keep scalar archive coordinates at nominal precision.
LAB_POSITIONS = POSITIONS.astype(np.float32)


def check_poses(args, rows):
    """Compare captured CUDA poses with the geometry used to score each tick."""
    x, y, z = args.array_position
    radius = args.distance_m or 2.25
    for row in rows:
        angle, yaw, offset = commanded_pose(row["audio_s"], args)
        theta, half = math.radians(angle), math.radians(yaw) / 2
        receiver = [x, y + offset, z, math.cos(half), 0, 0, math.sin(half)]
        source = [x + radius * math.cos(theta), y + radius * math.sin(theta), z]
        for name, expected in (("receiver_xyz_wxyz", receiver), ("source_xyz", source)):
            # Allow float32 trig and pose storage at room scale.
            if not np.allclose(row[name], expected, atol=2e-6, rtol=0):
                raise ValueError(f"{name} differs from reference at tick {row['tick']}")


def check_live_trace(report, measurement, outputs):
    """New matched pilots retain independent counters and all Lab fields."""
    from tools.validation.indoor_capture import check_timeline

    args = report["args"]
    mode = args.get("audio_mode")
    if mode is None:  # Pre-counter captures retain the original checks.
        return
    if mode not in ("full", "record"):
        raise ValueError("Quality scoring requires live perception")
    check_timeline(
        measurement,
        mode=mode,
        camera_hz=args["camera_hz"] if args["workload"] == "render" else None,
        depth=args["camera_depth"],
    )
    if args.get("trace_poses"):
        check_poses(SimpleNamespace(**args), measurement["rows"])
    shape = outputs["observation_mask"].shape
    expected = {
        "observation_mask": shape,
        "doa_mask": shape,
        "ambiguity_mask": shape,
        "observations_truncated": shape[:2],
        "candidate_bearings_truncated": shape,
        "candidate_elevations_truncated": shape,
    }
    for name in (
        "detection_score",
        "bearing_deg",
        "elevation_deg",
        "bearing_confidence",
        "candidate_bearing_deg",
        "candidate_elevation_deg",
    ):
        expected[name] = expected[name + "_mask"] = (
            shape + (2,) if name.startswith("candidate") else shape
        )
    if outputs.keys() != expected.keys():
        raise ValueError("Missing or unexpected Lab observation fields")
    for name, dims in expected.items():
        values = outputs[name]
        dtype = (
            bool
            if name.endswith("_mask")
            else np.int64
            if name.endswith("_truncated")
            else np.float32
        )
        if (
            values.shape != dims
            or values.dtype != dtype
            or (dtype is np.int64 and (values < 0).any())
            or (dtype is np.float32 and values[~outputs[name + "_mask"]].any())
        ):
            raise ValueError(f"Invalid Lab field or unavailable value: {name}")


def direct_pcm(directory, report):
    """Same producer's order-zero LoS component, with unchanged motion cadence.

    This tests single-voice direct/specular rooms, not physical truth or NLOS.
    References use the first environment, as do the retained live PCM/outputs.
    """
    from pxr import Usd, UsdGeom

    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.core.types import (
        AudioSceneSnapshot,
        AudioSourceSpec,
        AudioTimeWindow,
        MicrophoneArraySpec,
    )
    from isaac_audio_sensors.isaac.acoustic_scene import GeometryAcoustics

    args = SimpleNamespace(**report["args"])
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, "Z")
    cfg, sessions = acoustic_rooms(
        1,
        args.geometry_library,
        args.specular_library,
        0,
        args.acoustic_stage,
        stage=stage,
        envelope=getattr(args, "acoustic_envelope", False),
    )
    producer = GeometryAcoustics(acoustic_scene=sessions[0], geometry_config=cfg)
    array = MicrophoneArraySpec(
        array_id="array",
        prim_path="/Array",
        sample_rate_hz=16000,
        position_world=tuple(args.array_position),
        orientation_world_quat=(0, 0, 0, 1),
        microphones=NOMINAL_SQUARE,
    )
    source = AudioSourceSpec(
        source_id="speaker",
        gain_db=0.0,
        prim_path="/Source",
        class_label="audio",
        audio_asset_path=str(directory / "source.wav"),
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        start_time_s=0.0,
        duration_s=None,
        loop_count=-1,
    )
    chunks = []
    radius = args.distance_m or 2.25
    try:
        for row in report["measurement"]["rows"]:
            t = row["audio_s"]
            azimuth, heading, offset = commanded_pose(t, args)
            angle, yaw = math.radians(azimuth), math.radians(heading)
            x, y, z = args.array_position
            snap = AudioSceneSnapshot(
                stage_id="scoring",
                arrays=(
                    replace(
                        array,
                        position_world=(x, y + offset, z),
                        orientation_world_quat=(
                            0,
                            0,
                            math.sin(yaw / 2),
                            math.cos(yaw / 2),
                        ),
                    ),
                ),
                sources=(
                    replace(
                        source,
                        position_world=(
                            x + radius * math.cos(angle),
                            y + radius * math.sin(angle),
                            z,
                        ),
                    ),
                ),
                environment=free_field_environment(environment_id="scoring"),
            )
            tick = row["tick"]
            chunks.append(
                producer.propagate(
                    snap,
                    "array",
                    AudioTimeWindow(
                        start_time_s=math.floor(tick * 16000 / 60 + 1e-7) / 16000,
                        end_time_s=math.floor((tick + 1) * 16000 / 60 + 1e-7) / 16000,
                        frame_index=tick,
                    ),
                ).samples
            )
    finally:
        producer.close()
        sessions[0].close()
    return np.concatenate(chunks, axis=-1)


def channel_power(pcm, size=evaluation.HOP):
    """Mean square per channel in nonoverlapping scoring windows."""
    return np.square(pcm.astype(float)).reshape(len(pcm), -1, size).mean(-1)


def received_reference(directory, report):
    """Save power and truth for scoring, separate from the inference input."""
    args = SimpleNamespace(**report["args"])
    direct = direct_pcm(directory, report)
    samples = np.load(directory / "received-pcm.npz")["samples"]
    emitted = np.load(directory / "source-pcm.npz")["samples"]
    if direct.shape != samples.shape or emitted.shape != samples.shape:
        raise ValueError("Reference, source and live PCM shapes disagree")

    noise = samples - emitted
    times = np.arange(1, samples.shape[1] // evaluation.HOP + 1) / 10
    data = dict(
        samples=samples,
        positions=POSITIONS,
        sample_rate_hz=16000,
        received_power=channel_power(emitted).max(0)[:, None],
        direct_power=channel_power(direct).max(0)[:, None],
        noise_power=channel_power(noise).max(0),
        # Separate 10 ms boundaries for bursts and pauses inside scoring bins.
        direct_power_10ms=channel_power(direct, 160).max(0),
        received_power_10ms=channel_power(emitted, 160).max(0),
        noise_power_10ms=channel_power(noise, 160).max(0),
        scheduled_count=np.ones(len(times)),
        directions=np.array([evaluation.direction(bearing_at(t, args)) for t in times])[
            :, None
        ],
        azimuth_only=True,
    )
    np.savez(directory / "received-reference.npz", **data)
    return data


def score_live(data, report, outputs):
    rows = []
    updates = [r for r in report["measurement"]["rows"] if "sdk_ready_ms" in r]
    for step, timing in enumerate(updates):
        mask = outputs["bearing_deg_mask"][step, 0]
        found = [evaluation.direction(b) for b in outputs["bearing_deg"][step, 0, mask]]
        diag = {"status": "events" if found else "no_events"}
        if timing["audio_s"] < report["args"]["context_s"]:
            diag = {"status": "unavailable"}
        truncated = int(outputs["observations_truncated"][step, 0])
        row = evaluation.assess(found, diag, data, step, truncated=truncated)
        row.update(
            time_s=timing["audio_s"],
            activity=timing["activity_detected"],
            diagnostic=diag,
            compute_ms=timing["sdk_ready_ms"],
            completion_delay_ms=timing["deadline_to_sdk_ms"],
            ambiguity_count=int(outputs["ambiguity_mask"][step, 0].sum()),
            observations_truncated=truncated,
        )
        rows.append(row)
    return rows


def check_capture(measurement, samples, outputs, seconds, *, adaptive=False):
    """Check the single-array planar profile against the recorded acquisition."""
    count = round(seconds * 10)
    rows = measurement["rows"]
    if (
        measurement["updates"] != count
        or len(rows) != count * 6
        or samples.shape != (4, count * evaluation.HOP)
        or measurement["audio_clock_samples"] != [samples.shape[1]]
        or not np.isfinite(samples).all()
    ):
        raise ValueError("PCM length or acquisition clock mismatch")
    mask = outputs["bearing_deg_mask"]
    if (
        mask.dtype != bool
        or mask.shape != (count, 1, 32)
        or not np.array_equal(mask, outputs["observation_mask"])
        or not np.array_equal(mask, outputs["doa_mask"])
        or (
            adaptive
            and (
                not np.array_equal(mask, outputs["bearing_confidence_mask"])
                or np.any(
                    (outputs["bearing_confidence"] < 0)
                    | (outputs["bearing_confidence"] > 1)
                )
            )
        )
        or any(
            v.any()
            for k, v in outputs.items()
            if k.endswith("_mask")
            and k not in ("observation_mask", "doa_mask", "bearing_deg_mask")
            and not (adaptive and k == "bearing_confidence_mask")
        )
        or any(
            v.shape[:2] != (count, 1) or not np.isfinite(v).all()
            for v in outputs.values()
        )
    ):
        raise ValueError("Invalid planar observations or masks")
    for i, row in enumerate(rows):
        due = (i + 1) % 6 == 0
        if (
            row["tick"] != i
            or row["audio_s"] != (i + 1) / 60
            or ("sdk_ready_ms" in row) != due
        ):
            raise ValueError("Acquisition or observation timestamp mismatch")
        if due:
            step = i // 6
            end = (step + 1) * evaluation.HOP
            bearings = outputs["bearing_deg"][step, 0, mask[step, 0]]
            if (
                row.get("processed_samples", end) != end
                or row["unprocessed_samples"]
                or row["events"] != len(bearings)
                or bearings.tolist() != row["bearings"]
            ):
                raise ValueError(
                    "Observation and live sample clock or bearings disagree"
                )


def load_capture(directory, report, data):
    """Check replay inputs and compare the reset prefix before inference."""
    if (
        data["sample_rate_hz"] != evaluation.FS
        or not np.array_equal(data["positions"], POSITIONS)
        or not data["azimuth_only"]
    ):
        raise ValueError("Reference does not match the indoor array")
    with np.load(directory / "received-pcm.npz") as pcm:
        if not np.array_equal(data["samples"], pcm["samples"]):
            raise ValueError("Reference and live PCM differ")
    with np.load(directory / "observations.npz") as archive:
        outputs = dict(archive)
    check_capture(
        report["measurement"],
        data["samples"],
        outputs,
        report["args"]["seconds"],
        adaptive=report["args"].get("adaptive_localization", False),
    )
    with (
        np.load(directory / "reset-pcm.npz") as pcm,
        np.load(directory / "reset-observations.npz") as reset,
    ):
        samples = pcm["samples"]
        fields = dict(reset)
    check_capture(
        report["after_reset"],
        samples,
        fields,
        report["args"]["reset_seconds"],
        adaptive=report["args"].get("adaptive_localization", False),
    )
    check_live_trace(report, report["measurement"], outputs)
    check_live_trace(report, report["after_reset"], fields)
    if report["args"].get("audio_mode") == "record":
        import soundfile as sf

        for name, expected in (
            ("received.wav", data["samples"]),
            ("reset.wav", samples),
        ):
            audio, rate = sf.read(directory / name, dtype="float32", always_2d=True)
            if rate != evaluation.FS or not np.array_equal(audio.T, expected):
                raise ValueError(f"Recording differs from live capture: {name}")
    n = min(samples.shape[1], data["samples"].shape[1])
    if (
        not np.array_equal(samples[:, :n], data["samples"][:, :n])
        or fields.keys() != outputs.keys()
        or any(
            not np.array_equal(
                fields[k][: n // evaluation.HOP], v[: n // evaluation.HOP]
            )
            for k, v in outputs.items()
        )
    ):
        raise ValueError("Reset PCM or observations differ from the original prefix")
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument(
        "--replay", action="store_true", help="Use saved reference, read only"
    )
    args = parser.parse_args()
    directory = args.run
    destination = directory / "quality.json"
    if not args.replay and destination.exists():
        raise FileExistsError(destination)
    report = json.loads((directory / "report.json").read_text())
    if report["args"].get("observation_hz", 10) != 10:
        raise ValueError("The indoor quality scorer requires 10 Hz observations.")
    if (
        report["args"].get("audio_mode", "full") not in ("full", "record")
        or not report["args"]["geometry_library"]
        or report["status"] != "measured"
        or report["args"]["envs"] != 1
    ):
        raise ValueError(
            "A completed single-environment native Geometry run is required"
        )
    data = (
        evaluation.load_input(directory / "received-reference.npz")
        if args.replay
        else received_reference(directory, report)
    )
    outputs = load_capture(directory, report, data)
    scalar = evaluation.run_stream(
        data,
        localization_context_s=report["args"]["context_s"],
        localization_dereverberation=report["args"]["wpe"],
        localization_spatial_coherence=report["args"]["spatial_coherence"],
        localization_peak_contrast=report["args"].get("peak_contrast", False),
        localization_dynamic=report["args"].get("dynamic_localization", False),
        localization_adaptive=report["args"].get("adaptive_localization", False),
    )
    live = score_live(data, report, outputs)
    comparisons = [
        evaluation.score(a["directions"], b["directions"])
        for a, b in zip(live, scalar, strict=True)
    ]
    differences = [
        dict(
            update=i + 1,
            audio_s=a["time_s"],
            scalar_count=b["detected"],
            cuda_count=a["detected"],
            scalar_directions=b["directions"],
            cuda_directions=a["directions"],
        )
        for i, (a, b) in enumerate(zip(live, scalar, strict=True))
        if a["detected"] != b["detected"]
        or a["activity"] != b["activity"]
        or any(e > 0.1 for e in comparisons[i]["errors"])
    ]
    context = round(report["args"]["context_s"] * 16000)
    result = dict(
        scope="loaded CUDA outputs; same-PCM scalar reference; one voice, LoS",
        window_work_ms=window_work(report["measurement"]["rows"]),
        live=evaluation.case_report(data, live, context_samples=context),
        scalar=evaluation.case_report(data, scalar, context_samples=context),
        activity_agreement=float(
            np.mean(
                [
                    a["activity"] == b["activity"]
                    for a, b in zip(live, scalar, strict=True)
                ]
            )
        ),
        count_agreement=float(np.mean([c["count"] for c in comparisons])),
        direction_difference_deg=distribution(
            [e for c in comparisons for e in c["errors"]]
        ),
        discrepancies=differences,
        rows=dict(live=live, scalar=scalar),
    )
    gate = result["live"]["common_after_750ms"]
    result["single_voice_quality_pass"] = bool(
        gate["active_resolvable_updates"] > 0
        and gate["active_complete_set_rate"] >= 0.9
        and gate["active_long_error_runs"] == 0
        and all(
            s["response_delay_ms"] is not None and s["response_delay_ms"] <= 400
            for s in result["live"]["direction_onset_responses"]
        )
    )
    result["combined_pass"] = bool(
        result["single_voice_quality_pass"]
        and report["measurement"]["interactive_timing_pass"]
        and report["measurement"]["gpu_load"]["clean"]
    )
    if not args.replay:
        destination.write_text(json.dumps(result, indent=2) + "\n")
    measurement = report["measurement"]
    summary = {k: v for k, v in result.items() if k not in ("rows", "live", "scalar")}
    summary.update(
        run=directory.name,
        backend=report["workload"]["backend"],
        active_complete_sets=sum(
            r["exact"] is True and r["received_count"] > 0 for r in live[7:]
        ),
        camera_hz=report["args"]["camera_hz"]
        if report["args"]["workload"] == "render"
        else None,
        live_after_750ms=gate,
        all_windows=result["live"]["including_warmup"],
        onset=result["live"]["direction_onset_responses"],
        updates_per_wall_s=measurement["updates_per_wall_s"],
        lost_windows=measurement["missed_audio_updates"],
        gpu_clean=measurement["gpu_load"]["clean"],
        processing_ms=measurement["steady"]["sdk_ready_ms"],
        scheduled_delay_ms=measurement["steady"]["deadline_to_sdk_ms"]
        if report["args"]["paced"]
        else None,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
