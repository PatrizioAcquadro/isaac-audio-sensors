"""Run with isaaclab -p streaming_session.py PATH, then plain Python with --replay."""

import argparse
import os
import traceback
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


def capture(path, asset):
    import isaaclab.sim as sim
    import torch
    from lag_reader import LagReader
    from recording_session import open_session

    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.lab import (
        AudioArraySensor,
        AudioArraySensorCfg,
        EntityBindingCfg,
        SourceEntityCfg,
    )

    world = sim.SimulationContext(sim.SimulationCfg(device="cuda:0", dt=1 / 60))
    for i in range(2):
        sim.create_prim(f"/World/env_{i}", "Xform")

    def entity(x):
        pose = torch.zeros((2, 13), device="cuda:0")
        pose[:, 0], pose[:, 3] = x, 1
        return SimpleNamespace(data=SimpleNamespace(root_state_w=pose))

    scene = {"robot": entity(0), "speaker": entity(1)}
    sensor = AudioArraySensor(
        AudioArraySensorCfg(
            prim_path="/World/env_[0-9]+/Audio",
            update_period=1 / 60,
            audio_history_samples=1600,
            energy_threshold_dbfs=-60,
            doa_enabled=True,
            localization_context_s=0.2,
            localization_dereverberation=False,
            localization_spatial_coherence=0.98,
            localization_peak_contrast=True,
            localization_dynamic=True,
            localization_adaptive=True,
        )
    ).bind_entities(
        scene,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="example"),
            source_entities=(
                SourceEntityCfg(
                    entity_name="speaker", audio_asset_path=str(asset), duration_s=None
                ),
            ),
        ),
    )
    world.reset()
    reader = sensor.audio_reader()
    fast = sensor.audio_reader()
    layout = sensor.read_audio(1)
    replacement = LagReader(layout.microphone_positions_m, layout.sample_rate_hz)
    decisions = Counter()
    # Record row 1. Row 0 and the independent 20 Hz consumer keep running.
    with open_session(path, sensor, background=True) as writer:
        for tick in range(120):
            if tick == 49:  # Reset during the first sound, off the 20 Hz grid.
                writer.end_episode()
                sensor.reset([1])
            if tick in (0, 49):
                writer.begin_episode(
                    "demo",
                    "robot-1",
                    "demo",
                    trajectory_id="stationary",
                    source_asset_ids=("probe",),
                )
                index = next_sample = 0
            world.step(render=False)
            sensor.update(1 / 60)
            block = fast.read(267)
            state, rays = replacement.push(
                block.samples[1, :, : int(block.valid_samples[1])].cpu().numpy(),
                block.channel_validity[1].tolist(),
                boundary=bool(block.discontinuity[1]),
            )
            decisions[state] += 1
            data = sensor.data
            bearings = data.bearing_deg[data.bearing_deg_mask]
            frame, signal = sensor.recording_frame(
                1, frame_index=index, expected_start_sample=next_sample
            )
            writer.submit(frame, signal, is_reset=index == 0)
            next_sample += signal.samples.shape[1]
            index += 1
            if (tick + 1) % 3 == 0:
                audio = reader.read(800)
                rms = (
                    audio.samples.square().sum(-1)
                    / audio.valid_samples[:, None].clamp_min(1)
                ).sqrt()
                print(
                    tick,
                    bearings.tolist(),
                    rms.tolist(),
                    audio.lost_samples.tolist(),
                    "row 1 replacement",
                    state,
                    rays,
                )
    print(writer.stats)
    print("Replacement", decisions)
    world.stop()
    world.clear_instance()


def replay(path):
    from isaac_audio_sensors.recording import replay_session, validate_dataset

    report = validate_dataset(path, deep_audio=True)
    if report.error_count:
        raise ValueError(report.findings)
    for event in replay_session(path, with_audio=True):
        if event.kind == "frame":
            print(
                event.episode_id,
                event.frame.episode_sample_range,
                event.audio.shape,
                event.frame.frame.observations,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay:
        replay(args.path)
    else:
        from indoor_probe import write_probe
        from isaaclab.app import AppLauncher

        root = os.getenv("ISAAC_SHARED_KIT_ROOT")
        app = AppLauncher(
            headless=True, kit_args=f"--portable-root {root}" if root else ""
        ).app
        try:
            with TemporaryDirectory(dir=".") as directory:
                asset = Path(directory) / "probe.wav"
                write_probe(asset)
                capture(args.path, asset.resolve().relative_to(Path.cwd()))
        except Exception:
            traceback.print_exc()
            app.close(exit_code=1)
            raise
        app.close()
