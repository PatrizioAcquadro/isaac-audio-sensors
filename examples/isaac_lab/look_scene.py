"""Development stimulus, robot, camera and sensor setup for look_at_sound."""

import math
from pathlib import Path

import numpy as np

from examples.isaac_lab.gaze import FOCAL, HEIGHT, HZ, WIDTH
from examples.isaac_lab.indoor_probe import RATE, _write

TICKS = 8 * HZ
RESETS = (241, None)  # first tick of the new episode, per robot
MOUNT = (0.0, 0.0, 0.20)
# Half-open emission intervals in 60 Hz ticks. Reset restarts the waveform.
CUES = (
    (
        (12, 56),
        (78, 84),
        (91, 144),
        (178, 190),
        (213, 258),
        (300, 306),
        (327, 389),
        (413, 437),
        (450, 456),
    ),
    (
        (46, 78),
        (85, 91),
        (119, 166),
        (190, 196),
        (205, 230),
        (258, 294),
        (307, 313),
        (356, 412),
        (438, 474),
    ),
)


def stimuli(folder, seed):
    paths = []
    for i, intervals in enumerate(CUES):
        rng = np.random.default_rng([seed, i])
        signal = np.zeros(TICKS * RATE // HZ)
        for start, stop in intervals:
            part = signal[start * RATE // HZ : stop * RATE // HZ]
            freq = np.fft.rfftfreq(len(part), 1 / RATE)
            x = np.fft.rfft(rng.standard_normal(len(part)))
            part[:] = np.fft.irfft(x * ((freq >= 300) & (freq <= 5000)), n=len(part))
            part *= 0.08 / part.std()
        path = folder / f"source{i}.wav"
        _write(path, signal)
        paths.append(str(path.resolve().relative_to(Path.cwd())))
    return paths


def create(paths):
    import isaaclab.sim as sim
    from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
    from isaaclab.scene import InteractiveSceneCfg
    from isaaclab.sensors import Camera, CameraCfg
    from isaaclab.utils import configclass, instantiate
    from isaaclab_physx.renderers import IsaacRtxRendererCfg

    from examples.isaac_lab.indoor_single_voice import NOMINAL_SQUARE
    from examples.isaac_lab.robot_scene import box
    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.lab import (
        AudioArraySensor,
        AudioArraySensorCfg,
        EntityBindingCfg,
        SourceEntityCfg,
    )

    def body(name, pos, color, size):
        return RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/" + name,
            spawn=box(size, color, rigid=True),
            init_state=RigidObjectCfg.InitialStateCfg(pos=pos),
        )

    @configclass
    class Scene(InteractiveSceneCfg):
        robot = body("Head", (0.0, 0.0, 0.8), (0.04, 0.16, 0.38), (0.28, 0.36, 0.18))
        left = body("Left", (2.0, 1.12, 1.0), (1.0, 0.005, 0.005), (0.1, 0.19, 0.28))
        right = body("Right", (2.0, -1.12, 1.0), (0.005, 1.0, 0.005), (0.1, 0.19, 0.28))
        backdrop = AssetBaseCfg(
            prim_path="{ENV_REGEX_NS}/Wall",
            spawn=box((0.1, 10.0, 5.0), (0.26, 0.28, 0.32)),
            init_state=AssetBaseCfg.InitialStateCfg(pos=(3.0, 0.0, 1.0)),
        )

    scene = instantiate(Scene(num_envs=len(RESETS), env_spacing=12.0))
    for name, cfg in (
        ("Floor", box((34.0, 34.0, 0.04), (0.12, 0.14, 0.18))),
        ("Sky", sim.DomeLightCfg(intensity=700)),
        ("Sun", sim.DistantLightCfg(intensity=1200)),
    ):
        cfg.func("/World/" + name, cfg, translation=(0.0, 0.0, -0.02))
    parent = scene.env_regex_ns + "/Head"
    camera = Camera(
        CameraCfg(
            prim_path=parent + "/Camera",
            renderer_cfg=IsaacRtxRendererCfg(enable_scene_partitioning=False),
            offset=CameraCfg.OffsetCfg(pos=MOUNT, convention="world"),
            width=WIDTH,
            height=HEIGHT,
            update_latest_camera_pose=True,
            data_types=["rgb"],
            update_period=0,
            spawn=sim.PinholeCameraCfg(
                horizontal_aperture=32.0, focal_length=32 * FOCAL / WIDTH
            ),
        )
    )
    sensor = AudioArraySensor(
        AudioArraySensorCfg(
            prim_path=parent + "/Audio",
            update_period=1 / HZ,
            audio_history_samples=1600,
            energy_threshold_dbfs=-60.0,
            doa_enabled=True,
            max_observations=4,
            max_doa_candidates=2,
            localization_context_s=0.2,
            localization_dereverberation=False,
            localization_spatial_coherence=0.98,
            localization_peak_contrast=True,
            localization_dynamic=True,
            localization_adaptive=True,
            localization_yaw_compensation=True,
        )
    ).bind_entities(
        scene,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="direct"),
            array_relative_position_m=MOUNT,
            state_quat_order="xyzw",
            microphones=NOMINAL_SQUARE,
            source_entities=tuple(
                SourceEntityCfg(
                    entity_name=name, audio_asset_path=path, duration_s=None
                )
                for name, path in zip(("left", "right"), paths, strict=True)
            ),
        ),
    )
    return scene, camera, sensor


def drive(scene, tick, seed):
    """Script translation and alternating smooth and rapid yaw, independent of cues."""
    robot = scene["robot"]
    pose = robot.data.default_root_pose.torch.clone()
    pose[:, :3] += scene.env_origins
    t = tick / HZ
    phase = (seed % 3) * 2 * math.pi / 3
    pose[:, 1] += 0.10 * math.sin(1.5 * t + phase)
    yaw = 16 * math.tanh(3 * math.sin(2.6 * t + phase))
    angle = math.radians(yaw) / 2
    pose[:, 5], pose[:, 6] = math.sin(angle), math.cos(angle)
    robot.write_root_pose_to_sim_index(root_pose=pose)
    scene.write_data_to_sim()
