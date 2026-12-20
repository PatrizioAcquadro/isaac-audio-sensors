"""Select and extract image regions with live Isaac Lab audio. Run from repo root."""

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np

from examples.isaac_lab.gaze import HEIGHT, HZ, WIDTH, now, observation, reader
from examples.isaac_lab.look_scene import RESETS, TICKS, create, drive, stimuli
from tools.validation.audio_runtime_performance import GpuMonitor


def snapshot(sensor, cursor, data, tick):
    """Own both the controller inputs and the evidence before the next update."""
    block = cursor.read(267)
    status = sensor.processing_status
    tensors = {name: getattr(data, name) for name in data.__dataclass_fields__}
    tensors.update(
        {
            name: getattr(block, name)
            for name in (
                "episode_id",
                "start_sample",
                "end_sample",
                "channel_validity",
                "lost_samples",
                "discontinuity",
                "samples",
            )
        }
    )
    tensors.update(
        {
            name: status[name]
            for name in (
                "observation_start_sample",
                "observation_end_sample",
                "acquisition_fault",
            )
        }
    )
    saved = {k: v.cpu().numpy() for k, v in tensors.items()}
    packet = []
    for i, episode in enumerate(saved["episode_id"]):
        end = int(saved["end_sample"][i])
        healthy = (
            saved["channel_validity"][i].all()
            and not saved["lost_samples"][i]
            and not saved["acquisition_fault"][i]
            and end == saved["observation_end_sample"][i]
            and not saved["discontinuity"][i]
        )
        packet.append(
            (tick, int(episode), end, observation(saved, i) if healthy else None)
        )
    return packet, saved


def expose(camera, event):
    """Apply every issued command to this exposure. Record crop sums for readback."""
    camera.update(2 / HZ)
    data = camera.data
    rgb = data.output["rgb"].torch[..., :3].cpu().numpy()
    for choices in event["choices"].values():
        for image, action in zip(rgb, choices, strict=True):
            crops = [image[y:b, x:r].copy() for x, y, r, b in action["boxes"]]
            action["sums"] = [int(crop.sum()) for crop in crops]
    event.update(
        frame=camera.frame.torch.tolist(),
        position=data.pos_w.torch.tolist(),
        quat=data.quat_w_world.torch.tolist(),
    )
    return rgb


def run(world, scene, camera, sensor, args, mode, stress, monitor):
    import torch

    out = args.output / (mode + ("-stress" if stress else "-normal"))
    out.mkdir()
    sensor.reset()
    cursor = sensor.audio_reader()
    layout = sensor.read_audio(1)
    if layout.samples.device.type != "cuda":
        raise RuntimeError("Expected CUDA microphone data")
    episodes = layout.episode_id.tolist()
    images = np.empty((TICKS // 2, len(episodes), HEIGHT, WIDTH, 3), dtype=np.uint8)
    images.fill(0)
    commands, trace, timing = [], [], []
    with reader(args.reader_cpu) as pipe:
        affinity = pipe.recv()
        torch.cuda.synchronize()
        first = world.get_physics_step_count()
        generation = world.render_generation
        start = now() + 0.05
        pipe.send((start, TICKS, episodes, RESETS, mode == "sync"))
        for tick in range(1, TICKS + 1):
            if (remaining := start + tick / HZ - now()) > 0:
                time.sleep(remaining)
            wake = now()
            render = tick % 2 == 0
            if render:
                event = pipe.recv()
                if event["tick"] != tick:
                    raise RuntimeError("Mismatched command")
                event["dispatch"] = now() - start
            if tick in RESETS:
                sensor.reset([RESETS.index(tick)])
            drive(scene, tick, args.seed)
            world.step(render=render)
            scene.update(1 / HZ)
            if render:
                images[tick // 2 - 1] = expose(camera, event)
                event.update(
                    applied=now() - start,
                    generation=world.render_generation - generation,
                )
                commands.append(event)
            # Inject a known producer stall, never a simulated change of signal.
            if stress and tick <= 360 and tick % 30 == 27:
                time.sleep(0.120)
            before = now()
            sensor.update(1 / HZ)
            data = sensor.data
            torch.cuda.synchronize()
            ready = now()
            packet, saved = snapshot(sensor, cursor, data, tick)
            copied = now()
            pipe.send(packet)
            sent = now()
            for name in ("robot", "left", "right"):
                saved[name] = scene[name].data.root_link_pose_w.torch.cpu().numpy()
            trace.append(saved)
            if stress and tick > 360 and (remaining := wake + 0.020 - now()) > 0:
                time.sleep(remaining)
            timing.append([wake, before, ready, copied, sent, now()])
        elapsed = now() - start
        received = pipe.recv()
    if world.get_physics_step_count() - first != TICKS:
        raise RuntimeError("Lost physics step")
    report = dict(
        seed=args.seed,
        mode=mode,
        stress=stress,
        elapsed=elapsed,
        gpu=monitor.assessment(start, start + elapsed),
        cpu=sorted(os.sched_getaffinity(0)),
        reader_cpu=affinity,
        intrinsics=camera.data.intrinsic_matrices.torch.tolist(),
        start=start,
        episodes=episodes,
    )
    np.save(out / "rgb.npy", images)
    np.savez(
        out / "trace.npz", **{k: np.stack([r[k] for r in trace]) for k in trace[0]}
    )
    np.savetxt(
        out / "clock.csv",
        np.column_stack((np.array(timing) - start, received)),
        delimiter=",",
        header="wake,before,ready,copied,sent,done,received",
    )
    (out / "commands.json").write_text(json.dumps(commands) + "\n")
    (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    print("RUN", out, report, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="New directory under the current directory"
    )
    parser.add_argument("--seed", type=int, default=518000)
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--reader-cpu", type=int)
    parser.add_argument(
        "--compare", action="store_true", help="Include synchronous and stressed trials"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    paths = stimuli(args.output, args.seed)
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext
    from isaaclab_newton.physics import NewtonCfg

    cfg = SimulationCfg(
        device="cuda:0", dt=1 / HZ, gravity=(0.0, 0.0, 0.0), physics=NewtonCfg()
    )
    root = os.getenv("ISAAC_SHARED_KIT_ROOT")
    options = dict(
        headless=True,
        require_kit=True,
        enable_cameras=True,
        width=640,
        height=480,
        limit_cpu_threads=4,
        kit_args=f"--portable-root {root}" if root else "",
    )
    with launch_simulation(cfg, options):
        import torch
        from omni.kit.viewport.utility import get_active_viewport

        import isaac_audio_sensors

        if not torch.cuda.is_available():
            raise RuntimeError("CUDA required")
        print(
            "DEVICE",
            torch.cuda.get_device_name(),
            isaac_audio_sensors.__file__,
            flush=True,
        )
        world = SimulationContext(cfg)
        scene, camera, sensor = create(paths)
        world.register_interactive_scene(scene)
        world.reset()
        scene.reset()
        viewport = get_active_viewport()
        if viewport is not None:
            viewport.updates_enabled = False
        monitor = GpuMonitor()
        monitor.thread.start()
        try:
            for tick in range(1, 181):
                drive(scene, tick, args.seed)
                world.step(render=tick % 2 == 0)
                scene.update(1 / HZ)
                sensor.update(1 / HZ)
                _ = sensor.data
                if tick % 2 == 0:
                    camera.update(2 / HZ)
                    _ = camera.data
            if args.cpu is not None:
                os.sched_setaffinity(0, [args.cpu])
            trials = [("wall", False), ("sync", False), ("sync", True), ("wall", True)]
            if not args.compare:
                trials = trials[:1]
            elif args.seed % 2:
                trials.reverse()
            for mode, stress in trials:
                run(world, scene, camera, sensor, args, mode, stress, monitor)
        finally:
            monitor.stop.set()
            monitor.thread.join()
            (args.output / "gpu.json").write_text(json.dumps(monitor.samples) + "\n")
            world.stop()


if __name__ == "__main__":
    main()
