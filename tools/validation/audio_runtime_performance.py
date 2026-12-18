"""Live SDK latency and throughput; run with Isaac Lab's Python runtime."""

from __future__ import annotations

import argparse
import fcntl
import gc
import json
import math
import os
import platform
import resource
import shutil
import subprocess
import threading
import time
import traceback
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from types import SimpleNamespace


def runner_revision(root):
    """Report the runner checkout only. An extracted kit may sit inside another repo."""
    if not (root / ".git").exists() or not shutil.which("git"):
        return {"branch": None, "commit": None}
    return {
        "branch": subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=root, text=True
        ).strip(),
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip(),
    }


def distribution(values):
    """Linear percentiles, retaining sample count and maximum for finite runs."""
    ordered = sorted(values)
    if not ordered:
        return {"n": 0}

    def percentile(q):
        index = (len(ordered) - 1) * q
        lo = int(index)
        return ordered[lo] + (ordered[math.ceil(index)] - ordered[lo]) * (index - lo)

    return dict(
        n=len(ordered),
        mean=sum(ordered) / len(ordered),
        p50=percentile(0.5),
        p95=percentile(0.95),
        p99=percentile(0.99),
        maximum=ordered[-1],
    )


def summarize(rows, envs, elapsed_s, *, paced=True, observation_hz=10):
    updates = [r for r in rows if "sdk_ready_ms" in r]
    steady = [r for r in updates if r["phase"] == "steady"]
    active = [r for r in steady if r["events"] > 0]
    keys = (
        "sdk_ready_ms",
        "pcm_to_sdk_gpu_ms",
        "acquire_wall_ms",
        "consumer_cpu_ms",
        "deadline_to_sdk_ms",
        "window_age_wall_ms",
    )
    result = {
        "updates": len(updates),
        "steady_updates": len(steady),
        "steady_active_updates": len(active),
        "steady": {k: distribution([r[k] for r in steady]) for k in keys},
        "steady_active": {k: distribution([r[k] for r in active]) for k in keys},
        "startup_updates": [r for r in updates if r["phase"] != "steady"],
        "first_activity_update": next(
            (r for r in updates if r.get("activity_detected", r["events"] > 0)), None
        ),
        "first_direction_update": next((r for r in updates if r["events"] > 0), None),
        "simulation_step_ms": distribution([r["simulation_ms"] for r in rows]),
        "acquisition_ms": distribution([r["acquire_wall_ms"] for r in rows]),
        "max_tick_backlog": max(r["overdue_ticks"] for r in rows),
        "last_tick_backlog": rows[-1]["overdue_ticks"],
        "discontinuities": max(r.get("discontinuities", 0) for r in updates),
        "missed_audio_updates": sum(r.get("skipped_windows", 0) for r in updates),
        "steady_sdk_over_50ms": sum(r["sdk_ready_ms"] > 50 for r in steady),
        "steady_delivery_over_100ms": sum(
            r["deadline_to_sdk_ms"] > 100 for r in steady
        ),
        "wall_elapsed_s": elapsed_s,
        "simulated_s": len(rows) / 60,
        "aggregate_simulated_s_per_wall_s": envs * len(rows) / 60 / elapsed_s,
        "updates_per_wall_s": len(updates) / elapsed_s,
        "acquired_minus_processed_samples": rows[-1]["unprocessed_samples"],
        "deadline_drift_ms": (
            steady[-1]["deadline_to_sdk_ms"] - steady[0]["deadline_to_sdk_ms"]
        )
        if steady
        else None,
        "window_work_ms": window_work(rows, observation_hz),
    }
    result["interactive_timing_pass"] = bool(
        paced
        and steady
        and result["steady"]["sdk_ready_ms"]["p95"] <= 50
        and not result["missed_audio_updates"]
        and not result["discontinuities"]
        and result["last_tick_backlog"] <= 5
        and result["deadline_drift_ms"] <= 100
        and result["updates_per_wall_s"] >= 0.98 * observation_hz
        and result["steady_delivery_over_100ms"] == 0
    )
    return result


def window_work(rows, observation_hz=10):
    """All acquisitions plus inference; final-chunk latency is separate."""
    sdk, pipeline = [], []
    for i, row in enumerate(rows):
        if "sdk_ready_ms" not in row or row["phase"] != "steady":
            continue
        window = rows[max(0, i + 1 - 60 // observation_hz) : i + 1]
        work = sum(r["acquire_wall_ms"] for r in window[:-1]) + row["sdk_ready_ms"]
        sdk.append(work)
        pipeline.append(
            work + sum(r["simulation_ms"] for r in window) + row["consumer_cpu_ms"]
        )
    return dict(sdk=distribution(sdk), simulation_sdk_consumer=distribution(pipeline))


MOTIONS = ("static", "source", "receiver", "translate", "joint", "combined", "turn")
TURN_STARTS = (1.2, 2.0, 5.0, 6.85)
TURN_DURATION = 0.2


def turn_yaw(t, speed):
    """Alternating finite-rate turns, with a hold after each stop."""
    return speed * sum(
        sign * min(TURN_DURATION, max(0.0, t - start))
        for start, sign in zip(TURN_STARTS, (1, -1, 1, -1), strict=True)
    )


def lateral_offset(t, args):
    if args.motion in ("translate", "combined"):
        return 0.75 * math.sin(t * args.translation_speed_m_s / 0.75)
    return 0.0


def commanded_pose(t, args):
    """World source azimuth, receiver yaw (degrees) and lateral displacement."""
    radius = args.distance_m or 2.25
    angle = 0.0
    yaw = 0.0
    if args.motion in ("source", "joint", "combined"):
        angle = 35 * math.sin(t * args.source_speed_m_s / (radius * math.radians(35)))
    if args.motion in ("receiver", "joint", "combined"):
        yaw = args.head_speed_deg_s * math.sin(t)
    if args.motion == "turn":
        yaw = turn_yaw(t, args.head_speed_deg_s)
    return angle, yaw, lateral_offset(t, args)


def bearing_at(audio_s, args):
    """First receiver's current local bearing. Source orbit stays world-fixed."""
    angle, yaw, offset = commanded_pose(audio_s, args)
    if offset:
        radius = args.distance_m or 2.25
        theta = math.radians(angle)
        angle = math.degrees(
            math.atan2(radius * math.sin(theta) - offset, radius * math.cos(theta))
        )
    return angle - yaw


def direction_lag(rows, args):
    """Past-direction fit is diagnostic; current-time errors remain unchanged."""
    import numpy as np

    selected = [
        r
        for r in rows
        if r.get("events") == 1
        and abs(
            bearing_at(r["audio_s"] + 0.001, args)
            - bearing_at(r["audio_s"] - 0.001, args)
        )
        / 0.002
        >= 20
    ]
    if len(selected) < 5:
        return {"status": "unidentifiable", "windows": len(selected)}
    times = np.array([r["audio_s"] for r in selected])
    bearings = np.array([r["bearings"][0] for r in selected])
    scan = []
    for lag in np.arange(0, 0.401, 0.01):
        past = times - lag
        expected = np.array([bearing_at(t, args) for t in past])
        error = np.abs((bearings - expected + 180) % 360 - 180)
        scan.append(
            dict(
                lag_ms=float(lag * 1000),
                mean_error_deg=float(error.mean()),
                p95_error_deg=float(np.percentile(error, 95)),
            )
        )
    return dict(
        status="diagnostic_single_voice",
        windows=len(selected),
        fit=min(scan, key=lambda r: r["mean_error_deg"]),
        scan=scan,
    )


class GpuMonitor:
    """Retain per-process activity; never terminate another GPU client."""

    def __init__(self):
        self.samples = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def sample(self):
        raw = subprocess.check_output(
            ["nvidia-smi", "pmon", "-c", "1", "-s", "um"],
            text=True,
            timeout=10,
        )
        processes = []
        for line in raw.splitlines():
            fields = line.split()
            if len(fields) < 12 or line.lstrip().startswith("#"):
                continue
            if fields[1].isdigit():
                processes.append(
                    dict(
                        pid=int(fields[1]),
                        kind=fields[2],
                        sm=int(fields[3]) if fields[3].isdigit() else 0,
                        framebuffer_mb=int(fields[9]) if fields[9].isdigit() else 0,
                        command=" ".join(fields[11:]),
                    )
                )
        sample = {"wall": time.perf_counter(), "processes": processes}
        self.samples.append(sample)
        return sample

    def run(self):
        while not self.stop.is_set():
            try:
                self.sample()
            except Exception as exc:
                self.samples.append({"wall": time.perf_counter(), "error": str(exc)})
            self.stop.wait(0.5)

    def assessment(self, start, end):
        selected = [s for s in self.samples if start <= s["wall"] <= end]
        external = [
            p
            for s in selected
            for p in s.get("processes", [])
            if p["pid"] != os.getpid() and ("C" in p["kind"] or p["sm"] >= 5)
        ]
        return dict(
            samples=len(selected),
            external_active=external,
            own_framebuffer_peak_mb=max(
                (
                    p["framebuffer_mb"]
                    for s in selected
                    for p in s.get("processes", [])
                    if p["pid"] == os.getpid()
                ),
                default=None,
            ),
            clean=any(
                p["pid"] == os.getpid()
                for s in selected
                for p in s.get("processes", [])
            )
            and not external
            and not any("error" in s for s in selected),
        )


@contextmanager
def gpu_lock(path):
    with path.open("a+") as handle:
        print(f"Waiting for exclusive GPU lock: {path}", flush=True)
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def scene(sim_utils, envs, workload, array_position):
    """Non-audio workloads use Lab's default ground asset and procedural bodies."""
    import omni.usd
    import torch
    from pxr import Gf, UsdPhysics

    root = "/World/Benchmark"
    sim_utils.create_prim(root, "Xform")
    for i in range(envs):
        sim_utils.create_prim(f"{root}/env_{i}", "Xform")
        sim_utils.create_prim(f"{root}/env_{i}/Audio", "Xform")
    if workload != "audio":
        ground = sim_utils.GroundPlaneCfg()
        ground.func("/World/Ground", ground)
        shape = sim_utils.CuboidCfg(
            size=(0.16, 0.16, 0.16),
            rigid_props=sim_utils.RigidBodyPropertiesCfg(disable_gravity=True),
            mass_props=sim_utils.MassPropertiesCfg(mass=1),
            collision_props=sim_utils.CollisionPropertiesCfg(),
            visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.2, 0.6, 0.8)),
        )
        for i in range(envs):
            for j in range(64):
                shape.func(
                    f"{root}/env_{i}/Body{j}",
                    shape,
                    translation=(i * 4 + (j % 8) * 0.25, (j // 8) * 0.25, 1),
                )
                prim = (
                    omni.usd.get_context()
                    .get_stage()
                    .GetPrimAtPath(f"{root}/env_{i}/Body{j}")
                )
                UsdPhysics.RigidBodyAPI(prim).CreateVelocityAttr().Set(
                    Gf.Vec3f(0.12 if j % 2 else -0.12, 0.07, 0.03)
                )
    for name, cfg in (
        ("Dome", sim_utils.DomeLightCfg(intensity=1000)),
        ("Sun", sim_utils.DistantLightCfg(intensity=2000)),
    ):
        cfg.func(f"/World/{name}", cfg)

    def entity(position):
        state = torch.zeros((envs, 13), device="cuda:0")
        state[:, :3] = torch.tensor(position, device="cuda:0")
        state[:, 3] = 1
        return SimpleNamespace(data=SimpleNamespace(root_state_w=state))

    x, y, z = array_position
    return dict(robot=entity((x, y, z)), speaker=entity((x + 2.25, y, z)))


def onsets(pcm, rows, origin, *, paced=True):
    """10 ms received-energy onset screen; private PCM is scoring only."""
    import numpy as np

    block = 160
    power = np.square(pcm[:, : pcm.shape[-1] // block * block].astype(float))
    audible = power.reshape(len(pcm), -1, block).mean(-1).max(0) >= 1e-6
    starts, last = [], -1000
    for index, active in enumerate(audible):
        if active:
            if index - last > 20:
                starts.append(index)
            last = index
    result = []
    for i, start in enumerate(starts):
        onset = start * 0.01
        # A read at the exclusive end of the previous block cannot hear this bin.
        # Map its first sample to the first tick whose end cursor exceeds it.
        tick = ((start * block + 1) * 60 - 1) // 16000
        lower, upper = rows[tick]["window_end_wall"], rows[tick]["acquired_wall"]
        next_onset = starts[i + 1] * 0.01 if i + 1 < len(starts) else len(rows) / 60
        response = next(
            (
                r
                for r in rows[tick:]
                if "sdk_ready_ms" in r
                and r["audio_s"] < min(next_onset, onset + 2)
                and r["source_correct"]
            ),
            None,
        )
        result.append(
            dict(
                received_audio_onset_s=onset,
                acquisition_wall_lower_s=lower - origin,
                acquisition_wall_upper_s=upper - origin,
                already_acquiring=onset >= 0.2,
                audio_response_ms=None
                if response is None
                else (response["audio_s"] - onset) * 1000,
                wall_response_lower_ms=None
                if response is None
                else (response["ready_wall"] - upper) * 1000,
                wall_response_upper_ms=None
                if response is None
                else (response["ready_wall"] - lower) * 1000,
                scheduled_response_ms=None
                if response is None or not paced
                else (response["ready_wall"] - origin - onset) * 1000,
            )
        )
    return result


def acoustic_rooms(
    envs,
    library,
    specular_library,
    order,
    stage_path=None,
    *,
    stage=None,
    envelope=False,
):
    """Isolated six-wall native fixture for remeasuring a selected indoor profile."""
    from pxr import Sdf, Usd, UsdGeom

    from isaac_audio_sensors.isaac.acoustic_scene import (
        AcousticSceneSession,
        GeometryAcousticsConfig,
    )

    if stage is None:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
    sessions = []
    for env in range(envs):
        if stage_path is not None:
            acoustic_stage = Usd.Stage.Open(str(stage_path))
            if acoustic_stage is None:
                raise RuntimeError(f"Cannot read acoustic stage: {stage_path}")
            sessions.append(AcousticSceneSession(acoustic_stage, roots=("/World",)))
            continue
        root = f"/World/Benchmark/env_{env}/Room"
        for i, (position, scale) in enumerate(
            (
                ((0, 0, -0.05), (6, 5, 0.1)),
                ((0, 0, 3.05), (6, 5, 0.1)),
                ((-3.05, 0, 1.5), (0.1, 5, 3)),
                ((3.05, 0, 1.5), (0.1, 5, 3)),
                ((0, -2.55, 1.5), (6, 0.1, 3)),
                ((0, 2.55, 1.5), (6, 0.1, 3)),
            )
        ):
            cube = UsdGeom.Cube.Define(stage, f"{root}/Wall{i}")
            cube.CreateSizeAttr(1.0)
            cube.AddTranslateOp().Set(position)
            cube.AddScaleOp().Set(scale)
            cube.GetPrim().CreateAttribute(
                "ias:absorption", Sdf.ValueTypeNames.Float
            ).Set(0.4)
            cube.GetPrim().CreateAttribute(
                "ias:scattering", Sdf.ValueTypeNames.Float
            ).Set(0.0)
            if envelope:
                cube.GetPrim().CreateAttribute(
                    "ias:acoustic_enabled", Sdf.ValueTypeNames.Bool
                ).Set(False)
        if envelope:
            # Equivalent interior boundaries for endpoints inside this closed
            # room. Keep the six rendered solid boxes and the physical load.
            faces = (
                ((-3, -2.5, 0), (3, -2.5, 0), (3, 2.5, 0), (-3, 2.5, 0)),
                ((-3, -2.5, 3), (3, -2.5, 3), (3, 2.5, 3), (-3, 2.5, 3)),
                ((-3, -2.5, 0), (-3, 2.5, 0), (-3, 2.5, 3), (-3, -2.5, 3)),
                ((3, -2.5, 0), (3, 2.5, 0), (3, 2.5, 3), (3, -2.5, 3)),
                ((-3, -2.5, 0), (3, -2.5, 0), (3, -2.5, 3), (-3, -2.5, 3)),
                ((-3, 2.5, 0), (3, 2.5, 0), (3, 2.5, 3), (-3, 2.5, 3)),
            )
            for i, points in enumerate(faces):
                mesh = UsdGeom.Mesh.Define(stage, f"{root}/Envelope/Face{i}")
                mesh.CreatePointsAttr(points)
                mesh.CreateFaceVertexCountsAttr([4])
                mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
                mesh.CreateSubdivisionSchemeAttr("none")
                mesh.CreatePurposeAttr("guide")
                mesh.GetPrim().CreateAttribute(
                    "ias:acoustic_enabled", Sdf.ValueTypeNames.Bool
                ).Set(True)
                for name, value in (("absorption", 0.4), ("scattering", 0.0)):
                    mesh.GetPrim().CreateAttribute(
                        f"ias:{name}", Sdf.ValueTypeNames.Float
                    ).Set(value)
            sessions.append(AcousticSceneSession(stage, roots=(f"{root}/Envelope",)))
        else:
            sessions.append(AcousticSceneSession(stage, roots=(root,)))
    config = GeometryAcousticsConfig(
        library_path=str(library),
        specular_library_path=str(specular_library or ""),
        reflection_order=order,
        max_delay_s=1.0,
    )
    return config, sessions


def motion_driver(entities, args):
    import torch

    # Evaluate phase before rounding the pose. Float32 time arguments
    # can already exceed the trace tolerance after 18 s of combined motion.
    radii = torch.linspace(1.5, 3.0, args.envs, device="cuda:0", dtype=torch.float64)
    radii[0] = 2.25
    if args.distance_m is not None:
        radii.fill_(args.distance_m)
    phases = torch.arange(args.envs, device="cuda:0", dtype=torch.float64) * 0.3

    def move(audio_s):
        yaws = torch.deg2rad(args.head_speed_deg_s * torch.sin(audio_s + phases))
        angles = torch.deg2rad(
            35
            * torch.sin(
                audio_s * args.source_speed_m_s / (radii * math.radians(35)) + phases
            )
        )
        if args.motion in ("static", "receiver", "translate", "turn"):
            angles.zero_()
        if args.motion in ("static", "source", "translate"):
            yaws.zero_()
        elif args.motion == "turn":
            yaws.fill_(math.radians(turn_yaw(audio_s, args.head_speed_deg_s)))
        state = entities["robot"].data.root_state_w
        state[:, 3] = torch.cos(yaws / 2)
        state[:, 6] = torch.sin(yaws / 2)
        source = entities["speaker"].data.root_state_w
        source[:, 0] = state[:, 0] + radii * torch.cos(angles)
        # The speaker must not inherit receiver translation.
        source[:, 1] = args.array_position[1] + radii * torch.sin(angles)
        if args.motion in ("translate", "combined"):
            state[:, 1] = args.array_position[1] + lateral_offset(audio_s, args)
        return state, source

    return move


@contextmanager
def defer_full_collection():
    """Move old-generation sweeps outside a finite trial in this process."""
    original = gc.get_threshold()
    timing = {}
    start = time.perf_counter()
    gc.collect()
    # Keep young collections active. This setting is process-wide, so only
    # the dedicated launcher opts in. It never runs inside the SDK.
    gc.set_threshold(original[0], original[1], 2**30)
    try:
        timing["before_ms"] = (time.perf_counter() - start) * 1000
        yield timing
    finally:
        gc.set_threshold(*original)
        start = time.perf_counter()
        gc.collect()
        timing["after_ms"] = (time.perf_counter() - start) * 1000


def run(sensor, sim, camera, args, monitor, move, *, reset=False):
    with ExitStack() as cleanup:
        if args.defer_full_gc:
            timing = cleanup.enter_context(defer_full_collection())
        result = _measure(sensor, sim, camera, args, monitor, move, reset, cleanup)
    if args.defer_full_gc:
        result["full_collection"] = timing
    return result


def _measure(sensor, sim, camera, args, monitor, move, reset, cleanup):
    import numpy as np
    import torch

    from tools.validation.indoor_capture import LiveWaveform, check_timeline

    backend = sensor._entity_backend if sensor else None
    perceive = args.audio_mode in ("full", "record")
    recorder = None
    if args.audio_mode == "record":
        recorder = LiveWaveform(
            args.out / ("reset.wav" if reset else "received.wav"),
            backend.binding.cfg.microphones,
        )
        cleanup.callback(recorder.writer.close)
    session = None
    if args.session_shard_frames:
        from examples.isaac_lab.recording_session import open_session

        path = args.out / (("reset-" if reset else "") + args.out.name)
        session = cleanup.enter_context(
            open_session(
                path, sensor, background=True, shard_frames=args.session_shard_frames
            )
        )
        session.begin_episode(
            "benchmark",
            "env0",
            "benchmark",
            trajectory_id=args.motion,
            source_asset_ids=(args.asset.stem,),
        )
        next_sample = 0
    chunks = []
    source_chunks = []
    observation_frames = []
    render_stats = []
    capture_times = []
    valid_counts = []
    clock_trace = []
    frame_trace = []
    poses = []
    previous_rgb = None
    audio_stream = torch.cuda.Stream() if args.overlap_camera else None

    def read_camera():
        nonlocal previous_rgb
        camera.update(1 / args.camera_hz)
        outputs = camera.data.output
        rgb = outputs["rgb"].torch[..., :3].float()
        stats = [rgb.mean(), rgb.var()]
        if args.camera_depth:
            depth = outputs["distance_to_image_plane"].torch
            stats.append((torch.isfinite(depth) & (depth > 0)).float().mean())
        if previous_rgb is not None:
            stats.append((rgb != previous_rgb).any().float())
        else:
            stats.append(rgb.new_ones(()))
        previous_rgb = rgb.clone()
        frame_trace.append(camera.frame.torch.clone())
        render_stats.append(torch.stack(stats))

    # Only acquisition-only, older SDKs and matched baseline controls need
    # the original independent tap. Normal capture reads the public stream.
    reader = sensor.audio_reader() if perceive and args.pcm_access == "public" else None
    public_checks = []
    spool = None
    if args.spool_capture:
        from tools.validation._capture_spool import CaptureSpool

        spool = CaptureSpool(cleanup, args.out)
        capture_columns = dict(
            counts=valid_counts,
            pcm=chunks,
            source=source_chunks,
            observations=observation_frames,
            frames=frame_trace,
            camera=render_stats,
            poses=poses,
            clock=clock_trace,
            checks=public_checks,
        )

    def capture(ids, values, counts, **kwargs):
        # All environments share acquisition clocks; row zero has no padded samples.
        started = time.perf_counter()
        chunks.append(values[:1].clone())
        valid_counts.append(counts[0].clone())
        capture_times.append((time.perf_counter() - started) * 1000)
        if perceive:
            return ingest(ids, values, counts, **kwargs)

    if backend and reader is None:
        ingest = backend.perception.ingest
        cleanup.callback(setattr, backend.perception, "ingest", ingest)
        backend.perception.ingest = capture
    # One-voice native reference before noise/electronics, never inference input.
    chain = backend.producers[0].chain if hasattr(backend, "producers") else None
    source_capture_times = []
    if chain is not None:
        apply_mixture = chain.apply_mixture

        def capture_source(values, **kwargs):
            started = time.perf_counter()
            source_chunks.append(values.copy())
            source_capture_times.append((time.perf_counter() - started) * 1000)
            return apply_mixture(values, **kwargs)

        cleanup.callback(setattr, chain, "apply_mixture", apply_mixture)
        chain.apply_mixture = capture_source
    seconds = args.reset_seconds if reset else args.seconds
    rows = []
    camera_start = camera.frame.torch.cpu().tolist() if camera is not None else None
    physics_start = sim.get_physics_step_count()
    render_start = sim.render_generation if camera is not None else None
    torch.cuda.synchronize()
    if args.measurement_cpu is not None:
        if not hasattr(os, "sched_getaffinity"):
            raise ValueError("--measurement-cpu needs thread affinity support")
        previous_cpus = os.sched_getaffinity(0)
        if not set(args.measurement_cpu).issubset(previous_cpus):
            raise ValueError("Choose only allowed CPUs for --measurement-cpu")
        cleanup.callback(os.sched_setaffinity, 0, previous_cpus)
        os.sched_setaffinity(0, args.measurement_cpu)
    origin = time.perf_counter()
    previous_sample = 0
    stride = 60 // args.observation_hz
    for tick in range(round(seconds * 60)):
        deadline = origin + (tick + 1) / 60
        if args.paced:
            time.sleep(max(0, deadline - time.perf_counter()))
        before_sim = time.perf_counter()
        camera_due = camera is not None and (tick + 1) % (60 // args.camera_hz) == 0
        sim.step(render=camera_due)
        stepped = time.perf_counter()
        due = (tick + 1) % stride == 0
        overlap = camera_due and due and audio_stream is not None
        if camera_due and not overlap:
            read_camera()
        readback = time.perf_counter()
        # A moving source and rotating receiver expose stale direction information.
        audio_s = (tick + 1) / 60
        receiver, source = move(audio_s)
        if args.trace_poses:
            poses.append(torch.cat((receiver[0, :7], source[0, :3])))
        moved = time.perf_counter()
        torch.cuda.synchronize()
        window_end = time.perf_counter()
        if sensor is not None:
            sensor.update(1 / 60)
            if reader is not None:
                started = time.perf_counter()
                block = reader.read(267)
                size = (tick + 1) * 16000 // 60 - tick * 16000 // 60
                chunks.append(block.samples[:1, :, :size])
                valid_counts.append(block.valid_samples[0])
                public_checks.append(
                    (block.start_sample == tick * 16000 // 60)
                    & (block.end_sample == (tick + 1) * 16000 // 60)
                    & (block.lost_samples == 0)
                    & block.channel_validity.all(1)
                )
                capture_times.append((time.perf_counter() - started) * 1000)
            acquired_event = torch.cuda.Event(enable_timing=True)
            acquired_event.record()
            submitted = time.perf_counter()
            torch.cuda.synchronize()
            acquired = time.perf_counter()
        step = sim.get_physics_step_count()
        row = dict(
            tick=tick,
            audio_s=audio_s,
            physics_step=step,
            simulated_s=step * sim.get_physics_dt(),
            phase="reset" if reset else "startup" if audio_s <= 1 else "steady",
            simulation_ms=(window_end - before_sim) * 1000,
            step_ms=(stepped - before_sim) * 1000,
            pose_ms=(moved - readback) * 1000,
            simulation_fence_ms=(window_end - moved) * 1000,
            window_end_wall=window_end,
        )
        if camera_due:
            row.update(
                camera_ms=(readback - stepped) * 1000,
                render_generation=sim.render_generation,
            )
        if backend:
            row.update(
                acquired_wall=acquired,
                acquire_wall_ms=(acquired - window_end) * 1000,
                acquire_fence_ms=(acquired - submitted) * 1000,
                pcm_capture_submit_ms=capture_times[-1],
                source_capture_ms=source_capture_times[-1]
                if chain is not None
                else 0.0,
            )
        if perceive:
            row["unprocessed_samples"] = int(
                backend.perception.samples[0] - backend.perception.last_processed[0]
            )
        if perceive and due:
            # The current mixture and pose are complete. Dispatch perception
            # before the independent RGB-D fetch. Both must finish this tick.
            ready_event = torch.cuda.Event(enable_timing=True)
            if overlap:
                audio_stream.wait_stream(torch.cuda.current_stream())
                with torch.cuda.stream(audio_stream):
                    data = sensor.data
                    ready_event.record()
                camera_start_wall = time.perf_counter()
                read_camera()
                row["camera_ms"] = (time.perf_counter() - camera_start_wall) * 1000
            else:
                data = sensor.data
                ready_event.record()
            dispatched = time.perf_counter()
            torch.cuda.synchronize()
            ready = time.perf_counter()
            cpu_start = time.perf_counter()
            fields = {
                name: getattr(data, name).cpu().numpy().copy()
                for name in data.__dataclass_fields__
            }
            observation_frames.append(fields)
            cpu_ready = time.perf_counter()
            mask = fields["bearing_deg_mask"][0]
            bearings = fields["bearing_deg"][0, mask].tolist()
            truth = bearing_at(audio_s, args) % 360
            errors = [abs((b - truth + 180) % 360 - 180) for b in bearings]
            sample = int(backend.perception.last_processed[0])
            row.update(
                processed_samples=sample,
                perception_fence_ms=(ready - dispatched) * 1000,
                observation_s=float(sensor._audio_last_update[0]),
                ready_wall=ready,
                sdk_ready_ms=(ready - window_end) * 1000,
                pcm_to_sdk_gpu_ms=acquired_event.elapsed_time(ready_event),
                consumer_cpu_ms=(cpu_ready - cpu_start) * 1000,
                deadline_to_sdk_ms=(ready - deadline) * 1000,
                window_age_wall_ms=(
                    ready
                    - (
                        rows[-stride]["window_end_wall"]
                        if len(rows) >= stride
                        else origin
                    )
                )
                * 1000,
                observation_audio_age_ms=1000 / args.observation_hz,
                localization_history_ms=args.context_s * 1000,
                events=int(fields["observation_mask"][0].sum()),
                activity_detected=bool(backend.perception.active[0]),
                bearings=bearings,
                angular_errors_deg=errors,
                source_correct=bool(errors and min(errors) <= 20),
                complete_set=bool(len(errors) == 1 and errors[0] <= 20),
                skipped_windows=max(
                    0,
                    round((sample - previous_sample) * args.observation_hz / 16000) - 1,
                ),
                discontinuities=int(backend.discontinuity_count.max()),
                unprocessed_samples=int(
                    backend.perception.samples[0] - backend.perception.last_processed[0]
                ),
            )
            previous_sample = sample
        if backend:
            clock_trace.append(
                (backend.cursor[0].clone(), sensor._audio_time[0].clone())
            )
        if recorder:
            start = time.perf_counter()
            samples = chunks[-1][0].cpu().numpy()
            row["writer_d2h_ms"] = (time.perf_counter() - start) * 1000
            recorder.append(row, samples)
            row["writer_ms"] = (time.perf_counter() - start) * 1000
        if spool is not None:
            start = time.perf_counter()
            spool.write(rows, stride, **capture_columns)
            capture_times.clear()
            source_capture_times.clear()
            row["capture_spool_ms"] = (time.perf_counter() - start) * 1000
        if session and due:
            start = time.perf_counter()
            index = (tick + 1) // stride - 1
            frame, signal = sensor.recording_frame(
                0, frame_index=index, expected_start_sample=next_sample
            )
            converted = time.perf_counter()
            session.submit(frame, signal, is_reset=index == 0)
            accepted = time.perf_counter()
            next_sample += signal.samples.shape[1]
            row.update(
                convert_ms=(converted - start) * 1000,
                submit_ms=(accepted - converted) * 1000,
                session_ms=(accepted - start) * 1000,
                queued=session.stats.queued,
            )
        finished = time.perf_counter()
        row.update(
            tick_work_ms=(finished - before_sim) * 1000,
            tick_delay_ms=(finished - deadline) * 1000,
        )
        row["overdue_ticks"] = max(0, math.floor((time.perf_counter() - deadline) * 60))
        rows.append(row)
    torch.cuda.synchronize()
    end = time.perf_counter()
    total_ticks = round(seconds * 60)
    result = dict(
        physics_start=physics_start,
        frame_start=camera_start[0] if camera_start else None,
        render_start=render_start,
        wall_elapsed_s=end - origin,
        simulated_s=total_ticks / 60,
        ticks_per_wall_s=total_ticks / (end - origin),
        last_tick_backlog=rows[-1]["overdue_ticks"],
        updates=0,
        interactive_timing_pass=None,
        gpu_load=monitor.assessment(origin, end),
    )
    if recorder:
        start = time.perf_counter()
        recorder.writer.close()
        result["writer_close_ms"] = (time.perf_counter() - start) * 1000
    if session:
        from dataclasses import asdict

        start = time.perf_counter()
        session.flush()
        drained = time.perf_counter()
        session.close()
        result["session"] = dict(
            drain_ms=(drained - start) * 1000,
            close_ms=(time.perf_counter() - drained) * 1000,
            stats=asdict(session.stats),
        )
        if (
            session.stats.committed != total_ticks // stride
            or next_sample != total_ticks * 16000 // 60
        ):
            raise ValueError("Session and physics clocks differ")
    if spool is not None:
        start = time.perf_counter()
        rows = spool.read_rows(rows)
        spool.restore(**capture_columns)
        result["restore_capture_s"] = time.perf_counter() - start
    if len(rows) != total_ticks:
        raise ValueError("Capture lost timing rows")
    result.update(rows=rows, max_tick_backlog=max(r["overdue_ticks"] for r in rows))
    if public_checks and not torch.stack(public_checks).all():
        raise ValueError(
            "Public audio delivery lost samples or changed channel validity"
        )
    if backend:
        start = time.perf_counter()
        if chain is not None:
            np.savez(
                args.out / ("reset-source-pcm.npz" if reset else "source-pcm.npz"),
                samples=np.concatenate(source_chunks, axis=-1),
            )
        pcm = torch.cat(chunks, dim=-1)[0].cpu().numpy()
        np.savez(
            args.out / ("reset-pcm.npz" if reset else "received-pcm.npz"), samples=pcm
        )
        if perceive:
            np.savez(
                args.out / ("reset-observations.npz" if reset else "observations.npz"),
                **{
                    name: np.stack([frame[name] for frame in observation_frames])
                    for name in observation_frames[0]
                },
            )
        result["export_s"] = time.perf_counter() - start
        if recorder:
            result["recording"] = recorder.verify(pcm)
        cursors, times = (
            torch.stack(v).tolist() for v in zip(*clock_trace, strict=True)
        )
        for row, cursor, timestamp, count, chunk in zip(
            rows,
            cursors,
            times,
            torch.stack(valid_counts).tolist(),
            chunks,
            strict=True,
        ):
            if chunk.shape[-1] != count:
                raise ValueError(f"Padded capture at tick {row['tick']}")
            row.update(acquired_samples=cursor, sensor_s=timestamp, sample_count=count)
        expected_samples = len(rows) * 16000 // 60
        clock_samples = backend.cursor.cpu().tolist()
        result["audio_clock_samples"] = clock_samples
        result["expected_audio_clock_samples"] = expected_samples
        result["discontinuities"] = int(backend.discontinuity_count.max())
        if (
            any(c != expected_samples for c in clock_samples)
            or pcm.shape != (4, expected_samples)
            or not np.isfinite(pcm).all()
        ):
            raise RuntimeError("Acquired samples disagree with elapsed audio time")
    if camera is not None:
        counters = torch.stack(frame_trace).flatten().tolist()
        stats = torch.stack(render_stats).tolist()
        for row, counter, values in zip(
            (r for r in rows if "camera_ms" in r), counters, stats, strict=True
        ):
            row.update(
                camera_frame=counter,
                rgb_mean=values[0],
                rgb_variance=values[1],
                rgb_changed=bool(values[-1]),
            )
            if args.camera_depth:
                row["valid_depth_fraction"] = values[2]
        result["adjacent_identical_rgb"] = [
            r["tick"] for r in rows if r.get("rgb_changed") is False
        ]
    if camera is not None:
        frames = [
            c - s
            for c, s in zip(
                camera.frame.torch.cpu().tolist(), camera_start, strict=True
            )
        ]
        expected_frames = len(rows) // (60 // args.camera_hz)
        result["camera_frames"] = frames
        result["expected_camera_frames"] = expected_frames
        if frames != [expected_frames] or len(render_stats) != expected_frames:
            raise RuntimeError("Camera frame count differs from the declared load")
        minima = torch.stack(render_stats).amin(dim=0).tolist()[:-1]
        result["camera_minima"] = dict(
            zip(
                ["rgb_mean", "rgb_variance", "valid_depth_fraction"],
                minima,
                strict=False,
            )
        )
        if not all(map(math.isfinite, minima)) or minima[0] < 30 or minima[1] < 15:
            raise RuntimeError(f"Black or flat measured RGB frame: {minima}")
        if args.camera_depth and minima[2] < 0.1:
            raise RuntimeError(f"Invalid measured depth frame: {minima}")
    if poses:
        for row, pose in zip(rows, torch.stack(poses).tolist(), strict=True):
            row["receiver_xyz_wxyz"] = pose[:7]
            row["source_xyz"] = pose[7:]
    check_timeline(
        result,
        mode=args.audio_mode,
        observation_hz=args.observation_hz,
        camera_hz=args.camera_hz if camera is not None else None,
        depth=args.camera_depth,
    )
    if not perceive:
        return result
    result.update(
        summarize(
            rows,
            args.envs,
            end - origin,
            paced=args.paced,
            observation_hz=args.observation_hz,
        )
    )
    active_rows = [r for r in rows if r.get("events", 0) > 0]
    result["returned_event_complete_set_rate"] = (
        sum(r["complete_set"] for r in active_rows) / len(active_rows)
        if active_rows
        else None
    )
    result["current_direction_error_deg"] = distribution(
        [error for r in active_rows for error in r["angular_errors_deg"]]
    )
    result.update(
        rows=rows,
        onsets=onsets(pcm, rows, origin, paced=args.paced),
        directional_lag=direction_lag(rows, args),
    )
    return result


def diagnostics(sensor, sim, camera, args, move):
    """Separate synchronized stage attribution; never mix into latency gates."""
    import torch

    from isaac_audio_sensors.lab.audio_array_sensor_data import AudioArraySensorData

    sensor.reset()
    # Leading silence must not turn an inference profile into a silence profile.
    for tick in range(60):
        move((tick + 1) / 60)
        sensor.update(1 / 60)
        if (tick + 1) % (60 // args.observation_hz) == 0:
            _ = sensor.data
    stages = {}
    scope_times, exclusive_times, stack = {}, {}, []
    patches = []

    record_function = torch.profiler.record_function

    @contextmanager
    def measured_scope(name, *args, **kwargs):
        with record_function(name, *args, **kwargs):
            if not name.startswith("audio."):
                yield
                return
            torch.cuda.synchronize()
            started = time.perf_counter()
            children = [0.0]
            stack.append(children)
            try:
                yield
            finally:
                torch.cuda.synchronize()
                elapsed = (time.perf_counter() - started) * 1000
                stack.pop()
                scope_times.setdefault(name, []).append(elapsed)
                exclusive_times.setdefault(name, []).append(elapsed - children[0])
                if stack:
                    stack[-1][0] += elapsed

    patches.append((torch.profiler, "record_function", record_function))
    torch.profiler.record_function = measured_scope

    def wrap(obj, name, label, predicate=None):
        original = getattr(obj, name)

        def measured(*args, **kwargs):
            if predicate is not None and not predicate(args, kwargs):
                return original(*args, **kwargs)
            torch.cuda.synchronize()
            start = time.perf_counter()
            value = original(*args, **kwargs)
            torch.cuda.synchronize()
            stages.setdefault(label, []).append((time.perf_counter() - start) * 1000)
            return value

        patches.append((obj, name, original))
        setattr(obj, name, measured)

    backend = sensor._entity_backend
    if hasattr(backend, "_geometry"):
        wrap(backend, "_geometry", "geometry")
    else:
        wrap(backend, "snapshots", "pose_device_to_host")
        for producer in backend.producers:
            wrap(producer, "propagate", "cpu_native_generation")
            wrap(producer.chain, "apply_mixture", "microphone_effects")
        import numpy as np

        wrap(
            torch,
            "as_tensor",
            "pcm_host_to_device_tensor",
            lambda a, k: (
                isinstance(a[0], np.ndarray)
                and a[0].ndim == 3
                and str(k.get("device")) == backend.device
            ),
        )
    wrap(sim.backend_manager, "step", "physics")
    wrap(sim, "render", "render")
    if camera is not None:
        wrap(camera, "_update_buffers_impl", "camera_capture")
    wrap(backend.perception, "ingest", "buffering")
    wrap(backend, "acquire", "acquisition_including_buffering")
    wrap(backend.perception, "observations", "perception_including_projection")
    wrap(backend.perception.localizer, "localize", "localization")
    wrap(AudioArraySensorData, "write", "sdk_write")
    # Existing record_function scopes identify propagation, activity and sparse fit.
    try:
        with torch.profiler.profile(
            activities=[
                torch.profiler.ProfilerActivity.CPU,
                torch.profiler.ProfilerActivity.CUDA,
            ]
        ) as profiler:
            active = 0
            for tick in range(args.diagnostic_updates * (60 // args.observation_hz)):
                camera_due = (
                    camera is not None and (tick + 1) % (60 // args.camera_hz) == 0
                )
                sim.step(render=camera_due)
                if camera_due:
                    camera.update(1 / args.camera_hz)
                    _ = camera.data.output["rgb"]
                move(1 + (tick + 1) / 60)
                sensor.update(1 / 60)
                if (tick + 1) % (60 // args.observation_hz) == 0:
                    active += int(sensor.data.observation_mask.any())
        if args.export_trace:
            profiler.export_chrome_trace(str(args.out / "trace.json"))
        events = [
            dict(
                name=e.key,
                cpu_total_ms=e.cpu_time_total / 1000,
                device_total_ms=e.device_time_total / 1000,
                calls=e.count,
            )
            for e in profiler.key_averages()
            if e.key.startswith("audio.") or "Memcpy" in e.key
        ]
    finally:
        for obj, name, original in reversed(patches):
            setattr(obj, name, original)
    return dict(
        updates_with_events=active,
        stage_wall_ms={k: distribution(v) for k, v in stages.items()},
        profiler_scopes=events,
        fenced_scopes_ms={k: distribution(v) for k, v in scope_times.items()},
        exclusive_scopes_ms={k: distribution(v) for k, v in exclusive_times.items()},
        cuda_profiler_status="available"
        if any(e["device_total_ms"] > 0 for e in events)
        else "unavailable; use fenced wall stages and CUDA event endpoints",
        scope="synchronized diagnostic, not qualification",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sdk-root",
        type=Path,
        help="Expected SDK import directory (default: checkout src)",
    )
    parser.add_argument("--asset", type=Path, required=True)
    parser.add_argument(
        "--out", type=Path, required=True, help="New directory; never overwritten"
    )
    parser.add_argument(
        "--audio-mode",
        choices=("off", "acquire", "full", "record"),
        default="full",
        help="Benchmark control. Record appends received PCM to a live WAV.",
    )
    parser.add_argument(
        "--session-shard-frames",
        type=int,
        help="Also record synchronized row-zero sessions with this shard limit.",
    )
    parser.add_argument(
        "--defer-full-gc",
        action="store_true",
        help="Run full Python collections at finite trial boundaries (process-wide).",
    )
    parser.add_argument(
        "--overlap-camera",
        action="store_true",
        help="Run perception on a separate CUDA stream during RGB-D readout, "
        "then fence both before delivery.",
    )
    parser.add_argument(
        "--pcm-access",
        choices=("auto", "disabled", "enabled", "public"),
        default="auto",
        help="Full/record capture. Auto uses public reads on supported SDKs. "
        "Disabled and enabled retain the private scoring tap as matched controls.",
    )
    parser.add_argument(
        "--export-trace",
        action="store_true",
        help="Save the optional large diagnostic trace",
    )
    parser.add_argument("--envs", type=int, default=1)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--reset-seconds", type=float, default=3)
    parser.add_argument("--paced", action="store_true")
    parser.add_argument(
        "--observation-hz", type=int, choices=(10, 20, 30, 60), default=10
    )
    parser.add_argument("--camera-hz", type=int, choices=(10, 15, 30, 60), default=60)
    parser.add_argument(
        "--workload", choices=("audio", "physics", "render"), default="render"
    )
    parser.add_argument("--context-s", type=float, default=0.2)
    parser.add_argument("--wpe", action="store_true")
    parser.add_argument("--spatial-coherence", type=float, default=None)
    parser.add_argument("--peak-contrast", action="store_true")
    parser.add_argument("--adaptive-localization", action="store_true")
    parser.add_argument("--yaw-compensation", action="store_true")
    parser.add_argument("--dynamic-localization", action="store_true")
    parser.add_argument("--motion", choices=MOTIONS, default="joint")
    parser.add_argument("--translation-speed-m-s", type=float, default=1.0)
    parser.add_argument(
        "--measurement-cpu",
        type=int,
        nargs="+",
        metavar="CPU",
        help="Pin only the calling thread during each Linux measurement. "
        "Restore its previous affinity on exit.",
    )
    parser.add_argument(
        "--spool-capture",
        action="store_true",
        help="Spool timing and parity data to temporary files during simulation. "
        "Post-run scoring still loads the complete evidence into host memory.",
    )
    parser.add_argument(
        "--trace-poses",
        action="store_true",
        help="Record first-row poses for offline checks",
    )
    parser.add_argument("--distance-m", type=float)
    parser.add_argument("--head-speed-deg-s", type=float, default=60)
    parser.add_argument("--source-speed-m-s", type=float, default=math.radians(35))
    parser.add_argument("--camera-depth", action="store_true")
    parser.add_argument("--camera-eye", type=float, nargs=3, default=(4.0, 4.0, 4.0))
    parser.add_argument("--camera-target", type=float, nargs=3, default=(0.8, 0.8, 1.0))
    parser.add_argument("--camera-aperture-mm", type=float, default=20.955)
    parser.add_argument("--noise-dbfs", type=float)
    parser.add_argument("--geometry-library", type=Path)
    parser.add_argument("--acoustic-envelope", action="store_true")
    parser.add_argument(
        "--acoustic-stage", type=Path, help="Read-only USD /World acoustic geometry"
    )
    parser.add_argument(
        "--array-position", type=float, nargs=3, default=(0.0, 0.0, 1.2)
    )
    parser.add_argument("--specular-library", type=Path)
    parser.add_argument("--reflection-order", type=int, default=3)
    parser.add_argument("--diagnostic-updates", type=int, default=5)
    parser.add_argument("--profile-initialization", action="store_true")
    parser.add_argument(
        "--gpu-lock", type=Path, default=Path("/tmp/isaac-audio-sensors-gpu.lock")
    )
    args = parser.parse_args()
    from isaac_audio_sensors.core.plugins.multisource import (
        validate_spatial_coherence_threshold,
    )

    validate_spatial_coherence_threshold(args.spatial_coherence)
    if args.peak_contrast and args.spatial_coherence in (None, 1):
        parser.error("Peak contrast requires coherence between 0 and 1.")
    if args.adaptive_localization and not args.dynamic_localization:
        parser.error("Adaptive localization requires dynamic localization.")
    if args.dynamic_localization and (
        not args.peak_contrast or args.wpe or args.context_s != 0.2
    ):
        parser.error(
            "Dynamic localization requires peak contrast, 0.2 s context and WPE off."
        )
    if args.acoustic_envelope and (not args.geometry_library or args.acoustic_stage):
        parser.error("--acoustic-envelope requires the built-in Geometry room")
    if args.noise_dbfs is not None and (
        not math.isfinite(args.noise_dbfs) or not -120 <= args.noise_dbfs <= 0
    ):
        parser.error("Noise level must be finite in [-120, 0] dBFS")
    if args.noise_dbfs is not None and not args.geometry_library:
        parser.error("Entity effects require the native Geometry backend")
    if any(
        not math.isfinite(v) or v <= 0
        for v in (
            args.head_speed_deg_s,
            args.source_speed_m_s,
            args.translation_speed_m_s,
            (args.distance_m if args.distance_m is not None else 2.25),
        )
    ):
        parser.error("Motion speeds and distance must be finite and positive")
    if args.acoustic_stage and not args.geometry_library:
        parser.error("--acoustic-stage requires --geometry-library")
    if args.envs < 1 or args.seconds < 3 or args.reset_seconds < 1:
        parser.error(
            "Positive environments, >=3 s measurement and >=1 s reset required"
        )
    if any(
        abs(s * 10 - round(s * 10)) > 1e-8 for s in (args.seconds, args.reset_seconds)
    ):
        parser.error("Measurement durations must end on a 100 ms observation boundary")
    if args.audio_mode != "full" and args.envs != 1:
        parser.error("Matched controls require one environment")
    if args.audio_mode in ("off", "acquire") and args.pcm_access != "auto":
        parser.error("--pcm-access requires full or record mode")
    if args.overlap_camera and args.audio_mode not in ("full", "record"):
        parser.error("--overlap-camera requires full or record mode")
    if args.session_shard_frames is not None and (
        args.session_shard_frames < 1
        or args.audio_mode not in ("full", "record")
        or args.pcm_access == "disabled"
    ):
        parser.error(
            "Session recording needs a positive shard size, perception and PCM"
        )
    args.asset = args.asset.resolve(strict=True)
    args.out.mkdir(parents=True, exist_ok=False)
    # Public source paths must stay inside this checkout. Preserve the input bytes.
    copied_asset = args.out / "source.wav"
    shutil.copyfile(args.asset, copied_asset)
    public_asset = copied_asset.resolve().relative_to(Path.cwd().resolve())
    evidence = dict(
        status="started",
        args={k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
    )
    output = args.out / "report.json"
    write(output, evidence)
    with gpu_lock(args.gpu_lock):
        monitor = GpuMonitor()
        monitor.sample()
        monitor.thread.start()
        app, sim, sensor = None, None, None
        sessions = []
        try:
            started = time.perf_counter()
            from isaaclab.app import AppLauncher

            kit_root = os.environ.get("ISAAC_SHARED_KIT_ROOT")
            app = AppLauncher(
                headless=True,
                kit_args=f"--portable-root {kit_root}" if kit_root else "",
                enable_cameras=args.workload == "render",
                width=640,
                height=480,
            ).app
            evidence["app_startup_s"] = time.perf_counter() - started
            import isaaclab.sim as sim_utils
            import torch

            import isaac_audio_sensors
            from isaac_audio_sensors.core.acoustics import free_field_environment
            from isaac_audio_sensors.core.effects import (
                EffectsConfig,
                NoiseConfig,
                NoiseLevelSpecConfig,
                SelfNoiseConfig,
            )
            from isaac_audio_sensors.core.types import MicrophoneSpec
            from isaac_audio_sensors.lab import AudioArraySensor, AudioArraySensorCfg
            from isaac_audio_sensors.lab.entity_binding import (
                EntityBindingCfg,
                SourceEntityCfg,
            )

            if not torch.cuda.is_available():
                raise RuntimeError("Actual CUDA GPU required; no CPU fallback")
            root = Path(__file__).resolve().parents[2]
            module = Path(isaac_audio_sensors.__file__).resolve()
            if module.parent.parent != (args.sdk_root or root / "src").resolve():
                raise RuntimeError(f"Wrong SDK import: {module}")
            evidence.update(
                sdk_import=str(module),
                sdk_version=isaac_audio_sensors.__version__,
                **runner_revision(root),
                gpu=torch.cuda.get_device_name(),
                torch=torch.__version__,
                cuda=torch.version.cuda,
                host=platform.platform(),
                pid=os.getpid(),
                hardware=subprocess.check_output(["nvidia-smi"], text=True),
                workload=dict(
                    physics_hz=60,
                    observation_hz=args.observation_hz,
                    rigid_bodies=64 * args.envs if args.workload != "audio" else 0,
                    camera=(
                        f"shared 640x480 RGB{'/depth' if args.camera_depth else ''} "
                        f"at {args.camera_hz} Hz"
                    )
                    if args.workload == "render"
                    else None,
                    backend="CUDA free-field analytic; mixture perception CUDA",
                    max_observations=32,
                    max_doa_candidates=2,
                    threshold_dbfs=-60,
                ),
            )
            sim = sim_utils.SimulationContext(
                sim_utils.SimulationCfg(device="cuda:0", dt=1 / 60, render_interval=1)
            )
            entities = scene(sim_utils, args.envs, args.workload, args.array_position)
            geometry_config = None
            if args.geometry_library and args.audio_mode != "off":
                geometry_config, sessions = acoustic_rooms(
                    args.envs,
                    args.geometry_library,
                    args.specular_library,
                    args.reflection_order,
                    args.acoustic_stage,
                    envelope=args.acoustic_envelope,
                )
                evidence["workload"]["backend"] = (
                    "CPU native geometry generation; H2D PCM; CUDA perception"
                )
                for session in sessions:
                    session.refresh()
                evidence["acoustic_triangles"] = [
                    sum(len(o.triangles) for o in s.objects.values()) for s in sessions
                ]
            camera = None
            if args.workload == "render":
                from isaaclab.sensors import Camera, CameraCfg

                camera = Camera(
                    CameraCfg(
                        prim_path="/World/Camera",
                        width=640,
                        height=480,
                        data_types=["rgb", "distance_to_image_plane"]
                        if args.camera_depth
                        else ["rgb"],
                        # Integer tick scheduling owns cadence. A float32
                        # SensorBase period can skip frames as time grows.
                        update_period=0,
                        spawn=sim_utils.PinholeCameraCfg(
                            horizontal_aperture=args.camera_aperture_mm
                        ),
                    )
                )
            if args.audio_mode == "off":
                evidence["workload"]["backend"] = "disabled"
            else:
                supported = hasattr(AudioArraySensor, "audio_reader")
                if args.pcm_access == "auto":
                    args.pcm_access = (
                        "public"
                        if supported and args.audio_mode != "acquire"
                        else "disabled"
                    )
                evidence["workload"]["pcm_access"] = args.pcm_access
                sensor = AudioArraySensor(
                    AudioArraySensorCfg(
                        prim_path="/World/Benchmark/env_[0-9]+/Audio",
                        update_period=1 / args.observation_hz,
                        **(
                            {"audio_history_samples": 1600}
                            if args.pcm_access != "disabled"
                            else {}
                        ),
                        energy_threshold_dbfs=-60.0,
                        doa_enabled=True,
                        max_observations=32,
                        max_doa_candidates=2,
                        localization_context_s=args.context_s,
                        localization_dereverberation=args.wpe,
                        localization_spatial_coherence=args.spatial_coherence,
                        **(
                            {"localization_peak_contrast": True}
                            if args.peak_contrast
                            else {}
                        ),
                        **(
                            {"localization_dynamic": True}
                            if args.dynamic_localization
                            else {}
                        ),
                        **(
                            {"localization_adaptive": True}
                            if args.adaptive_localization
                            else {}
                        ),
                        **(
                            {"localization_yaw_compensation": True}
                            if args.yaw_compensation
                            else {}
                        ),
                        backend="geometry_acoustics"
                        if geometry_config
                        else "analytic_acoustics",
                        geometry_config=geometry_config,
                        effects=EffectsConfig(
                            noise=NoiseConfig(
                                enabled=True,
                                seed=11700,
                                self_noise=SelfNoiseConfig(
                                    default=NoiseLevelSpecConfig(
                                        level_db=args.noise_dbfs
                                    )
                                ),
                            )
                        )
                        if args.noise_dbfs is not None
                        else EffectsConfig(),
                    )
                ).bind_entities(
                    entities,
                    EntityBindingCfg(
                        environment=free_field_environment(
                            environment_id="performance"
                        ),
                        microphones=tuple(
                            MicrophoneSpec(mic_id=str(i), relative_position_m=p)
                            for i, p in enumerate(
                                (
                                    (-0.033, -0.033, 0),
                                    (-0.033, 0.033, 0),
                                    (0.033, 0.033, 0),
                                    (0.033, -0.033, 0),
                                )
                            )
                        ),
                        source_entities=(
                            SourceEntityCfg(
                                entity_name="speaker",
                                audio_asset_path=str(public_asset),
                                duration_s=None,
                                loop_count=-1,
                            ),
                        ),
                    ),
                    acoustic_scenes=sessions or None,
                )
            if args.audio_mode in ("off", "acquire"):
                evidence["workload"]["observation_hz"] = None
            if args.audio_mode == "acquire":
                evidence["workload"]["backend"] = (
                    evidence["workload"]["backend"].split(";")[0]
                    + "; received CUDA PCM only"
                )
            move = motion_driver(entities, args)
            start = time.perf_counter()
            if args.profile_initialization:
                import numpy as np

                tensor = torch.tensor
                transfers = []

                def measured_tensor(values, *positional, **keywords):
                    if (
                        not isinstance(values, np.ndarray)
                        or str(keywords.get("device", "cpu")) != "cuda:0"
                    ):
                        return tensor(values, *positional, **keywords)
                    torch.cuda.synchronize()
                    before = time.perf_counter()
                    result = tensor(values, *positional, **keywords)
                    torch.cuda.synchronize()
                    transfers.append(
                        dict(
                            shape=list(values.shape),
                            input_bytes=values.nbytes,
                            wall_ms=(time.perf_counter() - before) * 1000,
                        )
                    )
                    return result

                torch.tensor = measured_tensor
                with torch.profiler.profile(
                    activities=[
                        torch.profiler.ProfilerActivity.CPU,
                        torch.profiler.ProfilerActivity.CUDA,
                    ]
                ) as init_profiler:
                    try:
                        sim.reset()
                        torch.cuda.synchronize()
                    finally:
                        torch.tensor = tensor
                evidence["initialization_array_host_to_device"] = transfers
                evidence["initialization_transfers"] = [
                    dict(
                        name=e.key, calls=e.count, device_ms=e.device_time_total / 1000
                    )
                    for e in init_profiler.key_averages()
                    if "Memcpy" in e.key
                ]
                evidence["initialization_transfer_status"] = (
                    "available"
                    if evidence["initialization_transfers"]
                    else "unavailable; missing CUPTI events, not zero transfer cost"
                )
            else:
                sim.reset()
            torch.cuda.synchronize()
            evidence["simulation_sensor_initialization_ms"] = (
                time.perf_counter() - start
            ) * 1000
            if camera is not None:
                camera.set_world_poses_from_view(
                    eyes=torch.tensor([args.camera_eye], device="cuda:0"),
                    targets=torch.tensor([args.camera_target], device="cuda:0"),
                )
            for _ in range(180):
                sim.step(render=camera is not None)
            if camera is not None:
                camera.update(3.0)
                image = camera.data.output["rgb"].torch.float()
                evidence["render_check"] = dict(
                    shape=list(image.shape),
                    mean=float(image[..., :3].mean()),
                    variance=float(image[..., :3].var()),
                )
                from PIL import Image

                Image.fromarray(image[0, ..., :3].byte().cpu().numpy()).save(
                    args.out / "render.png"
                )
                if args.camera_depth:
                    depth = camera.data.output["distance_to_image_plane"].torch
                    evidence["depth_check"] = dict(
                        shape=list(depth.shape),
                        finite_positive_fraction=float(
                            (torch.isfinite(depth) & (depth > 0)).float().mean()
                        ),
                    )
                    if evidence["depth_check"]["finite_positive_fraction"] < 0.1:
                        raise RuntimeError("Depth rendering produced no useful surface")
                if (
                    evidence["render_check"]["mean"] < 30
                    or evidence["render_check"]["variance"] < 15
                ):
                    raise RuntimeError("Rendering load produced black/flat frames")
            torch.cuda.reset_peak_memory_stats()
            evidence["startup_to_measurement_s"] = time.perf_counter() - started
            evidence["measurement"] = run(sensor, sim, camera, args, monitor, move)
            write(output, evidence)
            if sensor:
                start = time.perf_counter()
                sensor.reset()
                torch.cuda.synchronize()
                evidence["reset_ms"] = (time.perf_counter() - start) * 1000
                evidence["after_reset"] = run(
                    sensor, sim, camera, args, monitor, move, reset=True
                )
            evidence["torch_peak_allocated_mb"] = (
                torch.cuda.max_memory_allocated() / 1e6
            )
            evidence["torch_peak_reserved_mb"] = torch.cuda.max_memory_reserved() / 1e6
            evidence["process_peak_rss_mb"] = (
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            )
            if args.diagnostic_updates and args.audio_mode == "full":
                evidence["diagnostics"] = diagnostics(sensor, sim, camera, args, move)
            clean = evidence["measurement"]["gpu_load"]["clean"]
            evidence.update(
                status="measured",
                qualification="contaminated"
                if not clean
                else "pass"
                if args.paced
                and args.envs == 1
                and evidence["measurement"]["interactive_timing_pass"]
                else "measurement_only",
            )
            write(output, evidence)
            print(
                json.dumps(
                    {
                        k: evidence[k]
                        for k in ("status", "qualification", "torch_peak_allocated_mb")
                    }
                ),
                flush=True,
            )
        except BaseException as exc:
            evidence.update(
                status="failed", error=str(exc), traceback=traceback.format_exc()
            )
            write(output, evidence)
            raise
        finally:
            monitor.stop.set()
            monitor.thread.join(timeout=10)
            write(args.out / "gpu-monitor.json", monitor.samples)
            if sim is not None:
                if sensor is not None and hasattr(sensor._entity_backend, "close"):
                    sensor._entity_backend.close()
                for session in sessions:
                    session.close()
                with suppress(Exception):
                    sim.stop()
                    sim.clear_instance()
            if app is not None:
                # Fast shutdown may terminate Python before it can re-raise.
                app.close(exit_code=int(evidence["status"] == "failed"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
