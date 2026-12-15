"""Run with isaaclab -p examples/isaac_lab/live_waveform.py from a checkout."""

import argparse
import os
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from isaaclab.app import AppLauncher


def run(asset, record=None):
    import isaaclab.sim as sim
    import torch

    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.lab import (
        AudioArraySensor,
        AudioArraySensorCfg,
        EntityBindingCfg,
        SourceEntityCfg,
    )

    world = sim.SimulationContext(sim.SimulationCfg(device="cuda:0", dt=1 / 60))
    sim.create_prim("/World/Robot", "Xform")

    # Minimal scripted root poses. A Lab scene can supply actual entities instead.
    def entity(x, y):
        pose = torch.zeros((1, 13), device="cuda:0")
        pose[0, 0], pose[0, 1], pose[0, 3] = x, y, 1
        return SimpleNamespace(data=SimpleNamespace(root_state_w=pose))

    scene = {"robot": entity(0, 0), "speaker": entity(1, 0.4)}
    sensor = AudioArraySensor(
        AudioArraySensorCfg(
            prim_path="/World/Robot/Audio",
            update_period=0.1,
            audio_history_samples=3200,
            energy_threshold_dbfs=-60,
            doa_enabled=True,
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
    if record:
        from recording_session import open_session

        session = open_session(record, sensor)
        session.begin_episode(
            "example",
            "robot",
            "example",
            trajectory_id="stationary",
            source_asset_ids=("probe",),
        )

    for step in range(1, 241):
        world.step(render=False)
        sensor.update(1 / 60)
        if step % 3 == 0:  # Independent 20 Hz per-microphone RMS
            block = reader.read(800)
            rms = (
                block.samples.square().sum(-1)
                / block.valid_samples[:, None].clamp_min(1)
            ).sqrt()
        if step % 6 == 0:  # Built-in 10 Hz directions
            data = sensor.data
            print(
                int(block.end_sample[0]),
                block.samples.device,
                "RMS",
                rms[block.channel_validity].tolist(),
                "bearings",
                data.bearing_deg[data.bearing_deg_mask].tolist(),
            )
            if record:
                index = step // 6 - 1
                frame, signal = sensor.recording_frame(
                    0, frame_index=index, expected_start_sample=index * 1600
                )
                result = session.append_frame(frame, signal, is_reset=index == 0)
                if not result.accepted:
                    raise RuntimeError(result.reason)
    if record:
        session.end_episode()
        session.finalize()
    print("Recent PCM", sensor.read_audio(1600).samples.shape)
    world.stop()
    world.clear_instance()


if __name__ == "__main__":
    from indoor_probe import write_probe

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="New session directory")
    args = parser.parse_args()
    root = os.getenv("ISAAC_SHARED_KIT_ROOT")
    app = AppLauncher(
        headless=True, kit_args=f"--portable-root {root}" if root else ""
    ).app
    try:
        with TemporaryDirectory(dir=".") as directory:
            path = Path(directory) / "probe.wav"
            write_probe(path)
            run(path.resolve().relative_to(Path.cwd()), args.record)
    except Exception:
        traceback.print_exc()
        app.close(exit_code=1)
        raise
    app.close()
