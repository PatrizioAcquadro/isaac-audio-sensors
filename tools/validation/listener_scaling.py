"""Live independent-listener development benchmark. Run with isaaclab -p."""

from __future__ import annotations

import argparse
import os
import resource
import time
import traceback
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import numpy as np

from tools.validation import audio_runtime_performance as bench
from tools.validation.indoor_capture import LiveWaveform

CLOCK = time.perf_counter
RESET = 37  # During sound, off the three-tick sample boundary.


def varied_probe(rng):
    """Six continuous four-second scenes with different spectra and dynamics."""
    t = np.arange(64000) / 16000
    hz = np.fft.rfftfreq(len(t), 1 / 16000)
    scenes = []
    for low, high in (
        (300, 5000),
        (300, 2200),
        (1200, 5000),
        (400, 4000),
        (300, 5000),
        (300, 5000),
    ):
        noise = np.fft.rfft(rng.standard_normal(len(t)))
        x = np.fft.irfft(noise * ((hz >= low) & (hz <= high)))
        scenes.append(x / x.std())
    # Leave the source active through the troughs and the scene transitions.
    scenes[3] *= 0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)
    scenes[4] += 1.5 * np.sin(2 * np.pi * (350 * t + 475 * t**2))
    phase = 2 * np.pi * 190 * t + 8 * np.sin(2 * np.pi * 2 * t)
    scenes[5] += sum(np.sin(k * phase) / k for k in range(2, 14)) * 2
    return np.concatenate([x / x.std() for x in scenes])


def stimuli(directory, count, probe):
    from examples.isaac_lab.indoor_probe import _write

    paths = []
    for i in range(count):
        rng = np.random.default_rng(11710 + i)
        if probe == "varied":
            x = varied_probe(rng)
        else:
            x = rng.standard_normal(64000)
            hz = np.fft.rfftfreq(len(x), 1 / 16000)
            x = np.fft.irfft(np.fft.rfft(x) * ((hz >= 300) & (hz <= 5000)))
        path = directory / f"probe{i}.wav"
        _write(path, 0.08 * x / x.std())
        paths.append(str(path.resolve().relative_to(Path.cwd())))
    return paths


def listener(sim_utils, args, paths, stack, root, count):
    import torch

    from examples.isaac_lab.indoor_single_voice import INDOOR_TEST_NOISE, NOMINAL_SQUARE
    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.lab import (
        AudioArraySensor,
        AudioArraySensorCfg,
        EntityBindingCfg,
        SourceEntityCfg,
    )
    from tools.smoke.live_isaac_lab_audio_smoke import _create_env_prims, _entity_scene

    _create_env_prims(sim_utils, root, count)
    scene = _entity_scene(torch, [(0, 0, 1.2)] * count, [(2.25, 0, 1.2)] * count)
    sources = []
    for i, path in enumerate(paths):
        name = f"voice{i}"
        scene[name] = _entity_scene(
            torch, [(0, 0, 1.2)] * count, [(2.25, 0, 1.2)] * count
        )["speaker"]
        sources.append(
            SourceEntityCfg(
                entity_name=name, audio_asset_path=path, duration_s=None, loop_count=-1
            )
        )
    options = {}
    sessions = None
    if args.native:
        config, sessions = bench.acoustic_rooms(
            count,
            os.environ["IAS_STEAM_LIBRARY"],
            os.environ["IAS_PRA_LIBRARY"],
            3,
            Path("examples/isaac_lab/indoor_single_voice_room.usda"),
        )
        for session in sessions:
            stack.callback(session.close)
            session.refresh()
        options.update(
            backend="geometry_acoustics",
            geometry_config=config,
            geometry_workers=args.workers,
            effects=INDOOR_TEST_NOISE,
        )
    microphones = NOMINAL_SQUARE[: args.mics]
    sensor = AudioArraySensor(
        AudioArraySensorCfg(
            prim_path=f"{root}/env_[0-9]+/Audio",
            update_period=1 / args.hz,
            audio_history_samples=1600,
            energy_threshold_dbfs=-60,
            doa_enabled=True,
            max_observations=32,
            max_doa_candidates=2,
            localization_context_s=0.2,
            localization_dereverberation=False,
            localization_spatial_coherence=0.98,
            localization_peak_contrast=True,
            localization_dynamic=True,
            localization_adaptive=True,
            localization_yaw_compensation=args.mics == 4 and not args.audio_only,
            **options,
        )
    ).bind_entities(
        scene,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="scale"),
            microphones=microphones,
            source_entities=tuple(sources),
        ),
        acoustic_scenes=sessions,
    )
    return sensor, scene, microphones


def trajectory(slots, ticks, sources, perturb=False):
    """Independent double precision schedules, rounded once to entity poses."""
    import torch

    t = np.arange(ticks + 1)[:, None] / 60
    phase = np.asarray(slots)[None, :] * 0.3
    yaw = 90 * np.sin(t + phase)
    y = 0.75 * np.sin(t / 0.75 + phase)
    pose = [y, np.cos(np.radians(yaw / 2)), np.sin(np.radians(yaw / 2))]
    truth = []
    for i in range(sources):
        angle = 35 * np.sin(t / (2.25 * np.radians(35)) + phase) + i * 100
        if perturb:
            angle = angle + 80 * ((np.asarray(slots) == 0) & (t > RESET / 60))
        x, sy = 2.25 * np.cos(np.radians(angle)), 2.25 * np.sin(np.radians(angle))
        pose.extend([x, sy])
        truth.append(np.degrees(np.arctan2(sy - y, x)) - yaw)
    values = torch.tensor(np.stack(pose, 2), device="cuda:0", dtype=torch.float32)
    return values, np.stack(truth, 2)


def place(scene, pose):
    state = scene["robot"].data.root_state_w
    state[:, 1], state[:, 3], state[:, 6] = pose[:, 0], pose[:, 1], pose[:, 2]
    for i in range((pose.shape[1] - 3) // 2):
        scene[f"voice{i}"].data.root_state_w[:, :2] = pose[:, 3 + 2 * i : 5 + 2 * i]


def _store_fields(trace, fields, row, count):
    """One transfer per dtype. Keep the original field shapes and precision."""
    import torch

    groups = {}
    for key, value in fields.items():
        groups.setdefault(value.dtype, []).append((key, value))
    for group in groups.values():
        values = torch.cat([value.reshape(-1) for _, value in group]).cpu().numpy()
        start = 0
        for key, value in group:
            end = start + value.numel()
            if key not in trace:
                # Large NumPy allocations can request huge pages on Linux.
                # Avoid synchronous compaction as the timed trace grows.
                trace[key] = torch.empty(
                    (count, *value.shape), dtype=value.dtype, device="cpu"
                ).numpy()
            trace[key][row] = values[start:end].reshape(value.shape)
            start = end


def capture(sensor, reader, data, tick, stride, ticks, trace):
    """Own the waveform and every due observation before the next update."""
    block = reader.read(267)
    fields = {"pcm": block.samples}
    for name in (
        "start_sample",
        "end_sample",
        "valid_samples",
        "lost_samples",
        "episode_id",
        "discontinuity",
        "channel_validity",
    ):
        fields[name] = getattr(block, name)
    _store_fields(trace, fields, tick - 1, ticks)
    if data is not None:
        fields = {key: getattr(data, key) for key in data.__dataclass_fields__}
        status = sensor.processing_status
        for key in (
            "observation_start_sample",
            "observation_end_sample",
            "acquisition_fault",
            "activity_detected",
            "discontinuity_count",
        ):
            fields[key] = status[key]
        _store_fields(trace, fields, tick // stride - 1, ticks // stride)


def check_clock(trace, ticks, stride, reset, native):
    # Reset on a read boundary, off the integral clock phase at 60 Hz.
    boundary = RESET - RESET % stride
    ticks_elapsed = np.arange(1, ticks + 1)[:, None]
    ages = ticks_elapsed - boundary * (reset & (ticks_elapsed > boundary))
    end = ages * 16000 // 60
    start = (ages - 1) * 16000 // 60
    restart = (ages == 1) & (ticks_elapsed > boundary)
    errors = (
        (trace["start_sample"] != start)
        | (trace["end_sample"] != end)
        | (trace["valid_samples"] != end - start)
        | (trace["lost_samples"] != 0)
        | ~trace["channel_validity"].all(-1)
        | (trace["episode_id"] - trace["episode_id"][0] != restart.cumsum(0))
        | (trace["discontinuity"] != (restart | ((ages == 1) & native)))
    )
    due = ages[stride - 1 :: stride]
    missed = (
        (trace["observation_end_sample"] != due * 16000 // 60)
        | (trace["observation_start_sample"] != (due - stride) * 16000 // 60)
        | (trace["acquisition_fault"] != 0)
        | (trace["discontinuity_count"] != int(native))
    )
    return dict(clock_errors=int(errors.sum()), missed=int(missed.sum()))


def isolate(args, pair, solo):
    """Change row zero and reset the last row. Match native noise by physical slot."""

    def exercise(group, slots):
        sensor, entities, _ = group
        trace = {}
        ticks = 78
        stride = 60 // args.hz
        pose, _ = trajectory(slots, ticks, args.sources, perturb=True)
        place(entities, pose[0])
        sensor.reset()
        reader = sensor.audio_reader()
        restart = np.array(slots) == args.envs - 1
        for tick in range(1, ticks + 1):
            if tick == RESET - RESET % stride + 1 and restart.any():
                sensor.reset(np.flatnonzero(restart).tolist())
            place(entities, pose[tick])
            sensor.update(1 / 60)
            data = sensor.data if tick % stride == 0 else None
            capture(sensor, reader, data, tick, stride, ticks, trace)
        trace["episode_id"] -= trace["episode_id"][0].copy()
        checks = check_clock(trace, ticks, stride, restart, args.native)
        return trace, checks

    batch, checks = exercise(pair, list(range(args.envs)))
    np.savez(args.out / "batch.npz", **batch)
    results = []
    backend = solo[0]._entity_backend
    if args.native:
        original = backend.snapshots

    def matched_slot():
        return [replace(original()[0], stage_id=f"geometry-env-{slot}")]

    for slot in range(args.envs):
        if args.native:
            backend.snapshots = matched_slot
        try:
            ref, solo_checks = exercise(solo, [slot])
        finally:
            if args.native:
                backend.snapshots = original
        np.savez(args.out / f"solo{slot}.npz", **ref)
        differences = {}
        failed = []
        for key in batch:
            a, b = batch[key][:, slot], ref[key][:, 0]
            if not np.array_equal(a, b):
                diff = a.astype(float) - b
                if key == "bearing_deg" or key == "candidate_bearing_deg":
                    diff = (diff + 180) % 360 - 180
                    limit = 0.1
                else:
                    limit = 1e-5 if key == "bearing_confidence" else 0
                differences[key] = float(np.abs(diff).max())
                if not differences[key] <= limit:
                    failed.append(key)
        results.append(dict(**solo_checks, differences=differences, failed=failed))
    passed = not any(checks.values()) and all(
        not (r["failed"] or r["missed"] or r["clock_errors"]) for r in results
    )
    return dict(passed=passed, **checks, rows=results)


def quality(trace, truth, args):
    """Continuous independent probes. Every endpoint has a scheduled source."""
    from tools.validation.lab_perception import direction, score

    stereo = args.mics == 2
    key = "candidate_bearing_deg" if stereo else "bearing_deg"
    mask = trace[key + "_mask"]
    expected = truth[60 // args.hz :: 60 // args.hz]
    values = trace[key].reshape(*expected.shape[:2], -1)
    mask = mask.reshape(values.shape)
    skip = int(0.75 * args.hz)
    diff = np.abs((values - expected[:, :, :1] + 180) % 360 - 180)
    closest = np.where(mask, diff, np.inf).min(2)
    match = (closest <= 20)[:, :, None]
    n = mask.sum(2)
    if args.sources == 2:
        match = np.zeros(expected.shape, bool)
        for i, j in np.ndindex(n.shape):
            row = score(
                [direction(b) for b in values[i, j, mask[i, j]]],
                [direction(b) for b in expected[i, j]],
            )
            match[i, j, row["matched"]] = True
    exact = match.all(2) & (n == (2 if stereo else args.sources))
    # Truncated events or unselected bearings cannot establish a complete set.
    exact &= trace["observations_truncated"] == 0
    if not stereo:
        exact &= trace["observation_mask"].sum(2) == n
    rows = []
    for j in range(args.envs):
        ok = exact[skip:, j]
        edges = np.flatnonzero(np.diff(np.r_[False, ~ok, False]))
        gap = int((edges[1::2] - edges[::2]).max(initial=0))
        onset = [
            int(hits[0]) + 1 if len(hits) else None
            for hits in map(np.flatnonzero, match[:, j].T)
        ]
        rows.append(
            dict(
                complete=int(ok.sum()),
                total=len(ok),
                all_complete=int(exact[:, j].sum()),
                max_gap_ticks=gap,
                onset_ticks=onset,
                misses=int((~match[skip:, j]).sum()),
                extras=None
                if stereo
                else int(n[skip:, j].sum() - match[skip:, j].sum()),
                passed=bool(
                    not stereo
                    and ok.mean() >= 0.9
                    and gap < args.hz * 0.5
                    and all(t and t <= 0.4 * args.hz for t in onset)
                ),
            )
        )
    return dict(
        rows=rows,
        all_pass=all(r["passed"] for r in rows),
        rate=float(exact[skip:].mean()),
        worst=float(exact[skip:].mean(0).min()),
        all_rate=float(exact.mean()),
        stereo=stereo,
    )


def read_cameras(cameras, hz, stats):
    import torch

    for i, camera in enumerate(cameras):
        camera.update(1 / hz)
        output = camera.data.output
        rgb = output["rgb"].torch[..., :3].float()
        depth = output["distance_to_image_plane"].torch
        valid = (torch.isfinite(depth) & (depth > 0)).float().flatten(1).mean(1)
        pixels = rgb.flatten(1)
        stats[i].append(
            torch.stack(
                (camera.frame.torch.float(), pixels.mean(1), pixels.var(1), valid),
                dim=1,
            )
        )


def warm_cameras(sim, cameras, args):
    """Exercise RGB-D readback at its requested rate without advancing physics."""
    import torch

    step, frame = sim.get_physics_step_count(), sim.render_generation
    stats = [[] for _ in cameras]
    times = []
    origin = CLOCK()
    for i in range(1, args.camera_warmup_seconds * args.camera_hz + 1):
        due = origin + i / args.camera_hz
        time.sleep(max(0, due - CLOCK()))
        sim.render()
        rendered = CLOCK()
        read_cameras(cameras, args.camera_hz, stats)
        torch.cuda.synchronize()
        ready = CLOCK()
        times.append((i, due - origin, rendered - origin, ready - origin))
    if sim.get_physics_step_count() != step or sim.render_generation - frame != len(
        times
    ):
        raise RuntimeError("Unexpected physics or render count during camera warmup")
    np.savetxt(
        args.out / "camera_warmup.csv",
        times,
        delimiter=",",
        header="frame,due_s,rendered_s,ready_s",
    )


def worker_usage(sensor):
    """Linux process CPU seconds and summed per-worker RSS high-water marks."""
    pool = getattr(sensor._entity_backend, "workers", None)
    ticks = peak_kib = 0
    if pool is None:
        return 0, 0, 0
    for child in pool.processes:
        proc = Path("/proc") / str(child.pid)
        stat = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        ticks += int(stat[11]) + int(stat[12])
        status = (proc / "status").read_text()
        peak_kib += int(status.split("VmHWM:")[1].split()[0])
    return len(pool.processes), ticks / os.sysconf("SC_CLK_TCK"), peak_kib / 1024


def run(args, sim, cameras, group, monitor, directory, paced):
    import torch

    sensor, entities, mics = group
    ticks, stride = args.seconds * 60, 60 // args.hz
    pose, truth = trajectory(range(args.envs), ticks, args.sources)
    place(entities, pose[0])
    sensor.reset()
    reader = sensor.audio_reader()
    trace = {}
    stats = [[] for _ in cameras]
    rows = []
    rendered = []
    stream = torch.cuda.Stream()
    torch.cuda.reset_peak_memory_stats()
    with ExitStack() as cleanup:
        writers = []
        if args.record:
            for i in range(args.envs):
                writer = LiveWaveform(directory / f"mic{i}.wav", mics)
                cleanup.callback(writer.writer.close)
                writers.append(writer)
        torch.cuda.synchronize()
        _, worker_start, _ = worker_usage(sensor)
        cpu = time.process_time()
        step = sim.get_physics_step_count()
        render_start = sim.render_generation if cameras else None
        start = CLOCK()
        for tick in range(1, ticks + 1):
            deadline = start + tick / 60
            if paced and (remaining := deadline - CLOCK()) > 0:
                time.sleep(remaining)
            wake = CLOCK()
            render = bool(cameras) and tick % (60 // args.camera_hz) == 0
            sim.step(render=render)
            if render:
                rendered.append((tick, sim.render_generation - render_start))
            place(entities, pose[tick])
            torch.cuda.synchronize()
            moved = CLOCK()
            sensor.update(1 / 60)
            torch.cuda.synchronize()
            acquired = CLOCK()
            data = None
            if tick % stride == 0:
                stream.wait_stream(torch.cuda.current_stream())
                with torch.cuda.stream(stream):
                    data = sensor.data
            if render:
                read_cameras(cameras, args.camera_hz, stats)
            torch.cuda.synchronize()
            ready = CLOCK()
            capture(sensor, reader, data, tick, stride, ticks, trace)
            copied = CLOCK()
            for i, writer in enumerate(writers):
                length = int(trace["valid_samples"][tick - 1, i])
                writer.append({"tick": tick - 1}, trace["pcm"][tick - 1, i, :, :length])
            done = CLOCK()
            rows.append((wake, moved, acquired, ready, copied, done, deadline))
        wall = CLOCK() - start
        cpu = time.process_time() - cpu
        workers, worker_end, worker_rss = worker_usage(sensor)
        if sim.get_physics_step_count() - step != ticks:
            raise RuntimeError("Unexpected physics step count")
    close_ms = (CLOCK() - start - wall) * 1000
    peak = torch.cuda.max_memory_allocated() / 1e6
    usage = monitor.assessment(start, start + wall)
    sm = [
        p["sm"]
        for s in monitor.samples
        if start <= s["wall"] <= start + wall
        for p in s.get("processes", [])
        if p["pid"] == os.getpid()
    ]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    timeline = (np.asarray(rows) - start) * 1000
    np.savetxt(
        directory / "ticks.csv",
        timeline,
        delimiter=",",
        fmt="%.6f",
        header="wake,posed,acquired,ready,copied,done,deadline",
    )
    # Input orientation belongs to the replay, never to the policy outputs.
    # One level (w, z) root quaternion per acquisition, excluding pose zero.
    if args.mics == 4 and not args.audio_only:
        np.save(directory / "receiver_wz.npy", pose[1:, :, 1:3].cpu().numpy())
    np.savez(directory / "trace.npz", truth=truth, **trace)
    for i, writer in enumerate(writers):
        pcm = np.concatenate(
            [
                a[i, :, : b[i]]
                for a, b in zip(trace["pcm"], trace["valid_samples"], strict=True)
            ],
            axis=1,
        )
        writer.verify(pcm)
    clock = check_clock(trace, ticks, stride, np.zeros(args.envs, bool), args.native)
    renders = sim.render_generation - render_start if cameras else 0
    if cameras:
        np.savetxt(
            directory / "renders.csv",
            rendered,
            fmt="%d",
            delimiter=",",
            header="tick,generation",
        )
        for generation, (tick, actual) in enumerate(rendered, 1):
            if generation != actual or tick != generation * (60 // args.camera_hz):
                raise RuntimeError("RGB-D render cadence mismatch")
    camera_checks = []
    for camera, samples in zip(cameras, stats, strict=True):
        output = camera.data.output
        rgb = output["rgb"].torch[..., :3]
        depth = output["distance_to_image_plane"].torch
        for view, values in enumerate(
            torch.stack(samples).cpu().numpy().transpose(1, 0, 2)
        ):
            index = len(camera_checks)
            np.savetxt(directory / f"camera{index}.csv", values, delimiter=",")
            # Preserve the final view outside the timed path for comparisons.
            np.savez(
                directory / f"camera{index}.npz",
                rgb=rgb[view].cpu().numpy(),
                depth=depth[view].cpu().numpy(),
            )
            valid = bool(
                renders == len(values) == args.seconds * args.camera_hz
                and (np.diff(values[:, 0]) == 1).all()
                and (values[:, 1:] > [30, 15, 0.1]).all()
                and rgb.shape[1:3] == depth.shape[1:3] == (480, 640)
            )
            camera_checks.append(dict(frames=len(values), valid=valid))
    expected_views = {"shared": 1, "off": 0}.get(args.camera, args.envs)
    if len(camera_checks) != expected_views:
        raise RuntimeError("Unexpected RGB-D view count")
    q = quality(trace, truth, args)
    wake, moved, acquired, ready, copied, done, due = timeline[60:].T
    obs = slice(stride - 1, None, stride)
    delay = (ready - due)[obs]
    sdk = (ready - moved)[obs]

    def dist(x):
        return bench.distribution(np.asarray(x).tolist())

    details = dict(
        sdk=dist(sdk),
        simulation=dist(moved - wake),
        acquire=dist(acquired - moved),
        perception_camera=dist((ready - acquired)[obs]),
        copy=dist(copied - ready),
        record=dist(done - copied),
        work=dist(done - wake),
    )
    if paced:
        details.update(
            scheduled=dist(delay),
            copied=dist((copied - due)[obs]),
            full=dist((done - due)[obs]),
            # WAV append runs on every physics tick, even at lower read rates.
            append_all_ticks=dist(done - due) if args.record else None,
            late=int((delay > 1000 / args.hz).sum()),
            over100=int((delay > 100).sum()),
            backlog=int(max(0, done[-1] - due[-1]) * 60 / 1000),
            drift=float(delay[-1] - delay[0]),
        )
    valid = (
        not any(clock.values())
        and usage["clean"]
        and all(c["valid"] for c in camera_checks)
        and all(np.isfinite(v).all() for v in trace.values())
    )
    timing_pass = bool(
        paced
        and valid
        and details["scheduled"]["p95"] <= 1000 / args.hz
        and details["sdk"]["p95"] <= 50
        and not details["over100"]
        and details["drift"] <= 100
        and details["backlog"] <= 5
        and args.seconds / wall >= 0.98
    )
    result = dict(
        paced=paced,
        seconds=args.seconds,
        wall=wall,
        **clock,
        valid=bool(valid),
        renders=renders,
        timing_pass=timing_pass if paced else None,
        realtime=timing_pass and q["all_pass"],
        hz=args.seconds * args.hz / wall,
        aggregate=args.envs * args.seconds / wall,
        gpu=usage,
        sm=dist(sm),
        cpu_cores=cpu / wall,
        worker_count=workers,
        worker_cpu_cores=(worker_end - worker_start) / wall,
        worker_peak_mib=worker_rss,
        peak_mib=rss,
        torch_mb=peak,
        close_ms=close_ms,
        camera=camera_checks,
        quality=q,
        **details,
    )
    bench.write(directory / "result.json", result)
    print(
        "RESULT",
        directory,
        valid,
        result["realtime"],
        q["rate"],
        q["worst"],
        result["hz"],
        details["work"]["p95"],
        details.get("scheduled", {}).get("p95"),
        flush=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--envs", type=int, required=True)
    p.add_argument("--seconds", type=int, default=8)
    p.add_argument("--hz", type=int, choices=(10, 20, 30, 60), default=60)
    p.add_argument("--camera-hz", type=int, choices=(15, 30), default=30)
    p.add_argument(
        "--camera",
        choices=("shared", "each", "tiled", "off"),
        default="shared",
        help="Shared view, separate products, tiled per-room views, or off.",
    )
    p.add_argument("--native", action="store_true")
    p.add_argument("--audio-only", action="store_true", help="Disable receiver yaw.")
    p.add_argument(
        "--disable-viewport",
        action="store_true",
        help="Suspend Kit's headless viewport while keeping all sensor cameras live.",
    )
    p.add_argument(
        "--camera-warmup-seconds",
        type=int,
        default=0,
        help="Run paced camera reads with physics stopped before isolation.",
    )
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--mics", type=int, choices=(2, 4), default=4)
    p.add_argument("--sources", type=int, choices=(1, 2), default=1)
    p.add_argument("--probe", choices=("broadband", "varied"), default="broadband")
    p.add_argument("--record", action="store_true")
    p.add_argument("--isolate", action="store_true")
    p.add_argument("--profile", action="store_true")
    p.add_argument("--paced", type=int, default=0)
    p.add_argument("--unpaced", type=int, default=0)
    p.add_argument("--cpus", type=int, nargs="+")
    p.add_argument(
        "--kit-threads",
        type=int,
        help="Set SimulationApp limit_cpu_threads at launch. Defaults to Kit's value.",
    )
    p.add_argument("--worker-cpus", type=int, nargs="+")
    p.add_argument(
        "--pin-workers",
        action="store_true",
        help="Assign each worker one logical CPU from --worker-cpus, in order.",
    )
    args = p.parse_args()
    if args.kit_threads is not None and args.kit_threads < 1:
        p.error("--kit-threads must be positive.")
    if args.camera_warmup_seconds < 0 or (
        args.camera_warmup_seconds and args.camera == "off"
    ):
        p.error("Camera warmup requires a nonnegative duration and an enabled camera.")
    if args.disable_viewport and args.camera == "off":
        p.error("--disable-viewport requires a camera workload.")
    if args.pin_workers and len(args.worker_cpus or ()) < min(args.envs, args.workers):
        p.error("Provide at least one CPU id per worker in --worker-cpus.")
    if (
        args.envs < 1
        or args.workers < 0
        or (args.workers and not args.native)
        or (args.pin_workers and not args.worker_cpus)
        or (args.worker_cpus and (not args.workers or args.envs < 2))
        or args.seconds < 3
        or min(args.paced, args.unpaced) < 0
        or not (args.paced or args.unpaced or args.isolate or args.profile)
        or (args.mics == 2 and args.sources > 1)
    ):
        p.error("Invalid trial. Stereo needs one source.")
    args.out.mkdir(parents=True, exist_ok=False)
    start = CLOCK()
    paths = stimuli(args.out, args.sources, args.probe)
    from isaaclab.app import AppLauncher

    root = os.getenv("ISAAC_SHARED_KIT_ROOT")
    options = (
        {} if args.kit_threads is None else {"limit_cpu_threads": args.kit_threads}
    )
    app = AppLauncher(
        headless=True,
        width=640,
        height=480,
        kit_args=f"--portable-root {root}" if root else "",
        enable_cameras=args.camera != "off",
        **options,
    ).app
    status = 1
    monitor = bench.GpuMonitor()
    try:
        import isaaclab.sim as sim_utils
        import torch

        import isaac_audio_sensors

        if not torch.cuda.is_available():
            raise RuntimeError("CUDA required")
        monitor.thread.start()
        with ExitStack() as stack:
            sim = sim_utils.SimulationContext(
                sim_utils.SimulationCfg(device="cuda:0", dt=1 / 60, render_interval=1)
            )
            stack.callback(sim.clear_instance)
            stack.callback(sim.stop)
            bench.scene(sim_utils, 1, "physics", (0, 0, 1.2))
            group = listener(sim_utils, args, paths, stack, "/World/Batch", args.envs)
            if args.isolate:
                solo = listener(sim_utils, args, paths, stack, "/World/Solo", 1)
            cameras = []
            if args.camera != "off":
                from isaaclab.sensors import Camera, CameraCfg

                for i in range(args.envs if args.camera == "each" else 1):
                    cameras.append(
                        Camera(
                            CameraCfg(
                                prim_path="/World/Batch/env_[0-9]+/Camera"
                                if args.camera == "tiled"
                                else f"/World/Camera{i}",
                                width=640,
                                height=480,
                                data_types=["rgb", "distance_to_image_plane"],
                                update_period=0,
                                spawn=sim_utils.PinholeCameraCfg(
                                    horizontal_aperture=32
                                ),
                            )
                        )
                    )
            sim.reset()
            if args.disable_viewport:
                from omni.kit.viewport.utility import get_active_viewport

                viewport = get_active_viewport()
                if viewport is not None and viewport.updates_enabled:
                    stack.callback(setattr, viewport, "updates_enabled", True)
                    viewport.updates_enabled = False
            for i, c in enumerate(cameras):
                views = range(args.envs) if args.camera == "tiled" else [i]
                c.set_world_poses_from_view(
                    eyes=torch.tensor(
                        [[j * 0.05, -2.2, 1.8] for j in views], device="cuda:0"
                    ),
                    targets=torch.tensor(
                        [[0.3, 0.6, 1.3]] * len(views), device="cuda:0"
                    ),
                )
            for _ in range(180):
                sim.step(render=bool(cameras))
            for c in cameras:
                c.update(3.0)
                _ = c.data.output
            if args.camera_warmup_seconds:
                warm_cameras(sim, cameras, args)
            if args.worker_cpus:
                for i, child in enumerate(group[0]._entity_backend.workers.processes):
                    cpus = (
                        [args.worker_cpus[i]] if args.pin_workers else args.worker_cpus
                    )
                    os.sched_setaffinity(child.pid, cpus)
            if args.cpus:
                original = os.sched_getaffinity(0)
                stack.callback(os.sched_setaffinity, 0, original)
                os.sched_setaffinity(0, args.cpus)
            meta = dict(
                **vars(args),
                gpu=torch.cuda.get_device_name(),
                torch=torch.__version__,
                cuda=torch.version.cuda,
                sdk=isaac_audio_sensors.__file__,
                startup_s=CLOCK() - start,
            )
            meta["out"] = str(args.out)
            bench.write(args.out / "config.json", meta)
            if args.isolate:
                checks = isolate(args, group, solo)
                bench.write(args.out / "isolation.json", checks)
                print("ISOLATION", checks["passed"], flush=True)
                if not checks["passed"]:
                    raise RuntimeError("Isolation failed")
            if args.profile:
                import cProfile
                import pstats

                sensor, entities, _ = group
                pose, _ = trajectory(range(args.envs), 120, args.sources)
                sensor.reset()
                with cProfile.Profile() as profile:
                    for tick in range(1, 121):
                        place(entities, pose[tick])
                        sensor.update(1 / 60)
                        _ = sensor.data
                        torch.cuda.synchronize()
                with (args.out / "profile.txt").open("w") as f:
                    pstats.Stats(profile, stream=f).sort_stats(
                        "cumulative"
                    ).print_stats(100)
            for paced, n in [(False, args.unpaced), (True, args.paced)]:
                for rep in range(n):
                    directory = args.out / f"{'paced' if paced else 'free'}{rep}"
                    directory.mkdir()
                    with bench.defer_full_collection():
                        run(args, sim, cameras, group, monitor, directory, paced)
            status = 0
    except Exception:
        traceback.print_exc()
    finally:
        monitor.stop.set()
        if monitor.thread.is_alive():
            monitor.thread.join()
        bench.write(args.out / "gpu.json", monitor.samples)
        app.close(exit_code=status)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
