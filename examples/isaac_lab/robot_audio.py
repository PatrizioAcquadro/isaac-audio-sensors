"""Record three Lab streams. Start with isaaclab -p robot_audio.py OUTPUT."""

import argparse
import json
import os
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory


def make_learner(channels, device):
    """Predict the next 10 Hz log levels from the previous measured levels."""
    import torch

    model = torch.nn.Linear(channels, channels, device=device)
    optimizer = torch.optim.SGD(model.parameters(), lr=0.03)
    previous = None

    def learn(rms, ready, boundary):
        nonlocal previous
        levels = torch.log1p(1000 * rms)
        loss = None
        count = 0
        if previous is not None:
            inputs, valid = previous
            use = valid & ready & ~boundary
            count = int(use.sum())
            if count:
                loss = (model(inputs[use]) - levels[use]).square().mean()
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        previous = levels, ready
        return count, None if loss is None else float(loss.detach())

    return learn


def checked_record(sensor, interval, row, frame_index, start):
    """Ensure the saved input is the same interval the live model saw."""
    import numpy as np

    frame, signal = sensor.recording_frame(
        row, frame_index=frame_index, expected_start_sample=start
    )
    end = int(interval.end_sample[row])
    length = int(interval.valid_samples[row])
    if (
        int(interval.start_sample[row]) != start
        or int(interval.episode_id[row]) != frame.diagnostics["lab"]["episode_id"]
        or bool(interval.discontinuity[row]) != signal.discontinuity
        or tuple(interval.channel_validity[row].tolist()) != signal.channel_validity
        or not np.array_equal(
            signal.samples, interval.samples[row, :, :length].cpu().numpy()
        )
    ):
        raise RuntimeError("Reader and recording disagree")
    return frame, signal, end


def capture(world, args, asset, started):
    import numpy as np
    import torch
    from beam_scan import BeamScan
    from recording_session import open_session
    from robot_scene import bind, create_scene, drive

    import isaac_audio_sensors

    torch.manual_seed(42)
    scene, camera = create_scene(args.mount)
    world.register_interactive_scene(scene)
    sensor = bind(scene, args.mount, args.provider, asset)
    world.reset()
    scene.reset()
    for _ in range(12):
        world.render()
    layout = sensor.read_audio(1)
    device = layout.samples.device
    if device.type != "cuda":
        raise RuntimeError("This example requires CUDA")
    print("DEVICE", device, torch.cuda.get_device_name(), isaac_audio_sensors.__file__)
    print(
        "Array",
        layout.microphone_ids,
        layout.microphone_positions_m,
        layout.sample_rate_hz,
    )
    scan = BeamScan(layout.microphone_positions_m, layout.sample_rate_hz)
    predict = scan.cuda(device)
    learn = make_learner(len(layout.microphone_ids), device)
    reader = sensor.audio_reader()
    n = scene.num_envs
    frames, starts = [0] * n, [0] * n
    first = True
    losses, pairs = [], 0
    sensor_s = learning_s = 0.0
    boundary = torch.zeros(n, device=device, dtype=torch.bool)
    output = args.output
    with ExitStack() as stack:
        writers = [
            stack.enter_context(
                open_session(
                    output / f"row-{row}",
                    sensor,
                    background=True,
                    tool_name="robot_audio",
                    session_id=f"{output.name}-{row}",
                )
            )
            for row in range(n)
        ]
        sync = stack.enter_context((output / "sync.jsonl").open("x"))
        references = stack.enter_context((output / "reference.jsonl").open("x"))
        loop = time.perf_counter()
        for tick in range(1, 241):
            if tick == 61:  # Row 0 continues. Row 2's source moves in drive().
                writers[1].end_episode()
                sensor.reset([1])
                frames[1] = starts[1] = 0
            drive(scene, args.mount, tick)
            render = tick % 6 == 0
            world.step(render=render)
            scene.update(1 / 60)
            # Synchronize for attribution in this small example, not for throughput.
            torch.cuda.synchronize()
            before = time.perf_counter()
            sensor.update(1 / 60)
            if tick % 2 == 0:
                data = sensor.data
                interval = reader.read(534)
                context = sensor.read_audio(scan.width)
            torch.cuda.synchronize()
            sensor_s += time.perf_counter() - before
            if tick % 2:
                continue

            rays, valid, rms, ready = predict(interval, context)
            boundary |= interval.discontinuity | ~interval.channel_validity.all(1)
            if not interval.fresh.all() or interval.lost_samples.any():
                raise RuntimeError(
                    "Incomplete interval. Inspect receiver loss and pose status."
                )
            if (
                first
                and valid[0]
                and (
                    data.bearing_deg_mask[0].any()
                    or data.candidate_bearing_deg_mask[0].any()
                )
            ):
                print(
                    "FIRST",
                    round(time.perf_counter() - started, 3),
                    "s",
                    tick,
                    "RMS",
                    rms[0].tolist(),
                    "built-in",
                    data.bearing_deg[0][data.bearing_deg_mask[0]].tolist(),
                    "alternatives",
                    data.candidate_bearing_deg[0][
                        data.candidate_bearing_deg_mask[0]
                    ].tolist(),
                    "scan",
                    rays[0].tolist(),
                    flush=True,
                )
                first = False

            rgb_id = None
            if render:
                torch.cuda.synchronize()
                before = time.perf_counter()
                count, loss = learn(rms, ready, boundary)
                torch.cuda.synchronize()
                learning_s += time.perf_counter() - before
                boundary.zero_()
                pairs += count
                if loss is not None:
                    losses.append(loss)
                camera.update(0.1)
                image = camera.data.output["rgb"].torch[0].cpu().numpy()
                rgb_id = int(camera.frame.torch[0])
                np.save(output / f"rgb-{rgb_id:03}.npy", image)

            for row, writer in enumerate(writers):
                if frames[row] == 0:
                    writer.begin_episode(
                        args.mount,
                        f"row-{row}",
                        args.mount,
                        trajectory_id=args.mount,
                        source_asset_ids=("probe",),
                    )
                frame, signal, end = checked_record(
                    sensor, interval, row, frames[row], starts[row]
                )
                index = writer.submit(frame, signal, is_reset=frames[row] == 0)
                entry = dict(
                    row=row,
                    index=index,
                    tick=tick,
                    rgb=rgb_id,
                    episode=int(interval.episode_id[row]),
                    start=starts[row],
                    end=end,
                    scan=rays[row].tolist() if valid[row] else [],
                    ready=bool(ready[row]),
                )
                print(json.dumps(entry), file=sync)
                starts[row] = end
                frames[row] += 1
            # For evaluation only. Neither estimator nor the learner receives this file.
            print(
                json.dumps(
                    dict(
                        tick=tick,
                        speakers=scene["speaker"]
                        .data.root_link_pose_w.torch[:, :3]
                        .tolist(),
                    )
                ),
                file=references,
            )
        loop_s = time.perf_counter() - loop
    if first or not losses or not np.isfinite(losses).all():
        raise RuntimeError("Expected detections and finite learning updates")
    print(
        "SUMMARY",
        json.dumps(
            dict(
                frames=[w.stats.committed for w in writers],
                sensor_s=sensor_s,
                loop_s=loop_s,
                updates=len(losses),
                pairs=pairs,
                learning_s=learning_s,
                mean_mse=float(np.mean(losses)),
                peak_memory_mb=torch.cuda.max_memory_allocated() / 1e6,
            )
        ),
    )


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for this run")
    parser.add_argument("--mount", choices=("rover", "turret"), default="rover")
    parser.add_argument(
        "--provider", choices=("analytic", "native"), default="analytic"
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output directory")
    if args.provider == "native":
        for name in ("IAS_STEAM_LIBRARY", "IAS_PRA_LIBRARY"):
            if not Path(os.getenv(name, "")).is_file():
                parser.error(f"Set {name} to the native library file")

    from indoor_probe import write_probe
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext
    from isaaclab_newton.physics import NewtonCfg

    root = os.getenv("ISAAC_SHARED_KIT_ROOT")
    cfg = SimulationCfg(
        device="cuda:0", dt=1 / 60, gravity=(0.0, 0.0, 0.0), physics=NewtonCfg()
    )
    options = dict(
        headless=True,
        require_kit=True,
        enable_cameras=True,
        width=640,
        height=480,
        kit_args=f"--portable-root {root}" if root else "",
    )
    args.output.mkdir(parents=True)
    with launch_simulation(cfg, options), TemporaryDirectory(dir=".") as folder:
        asset = Path(folder) / "probe.wav"
        write_probe(asset)
        world = SimulationContext(cfg)
        capture(world, args, asset.resolve().relative_to(Path.cwd()), started)
        world.stop()


if __name__ == "__main__":
    main()
