"""Two procedural robot mounts and a shared observer camera. No asset server."""

import math
import os
from pathlib import Path

import isaaclab.sim as sim
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.sensors import Camera, CameraCfg
from isaaclab.utils import configclass, instantiate
from isaaclab_physx.renderers import IsaacRtxRendererCfg

from isaac_audio_sensors.core.acoustics import free_field_environment
from isaac_audio_sensors.core.math_utils import quaternion_from_yaw_deg
from isaac_audio_sensors.lab import (
    AudioArraySensor,
    AudioArraySensorCfg,
    EntityBindingCfg,
    SourceEntityCfg,
)

# Entity link, layout, mount translation in link meters, local yaw in degrees.
MOUNTS = {
    "rover": ("Chassis", "quad_cross", (0.10, 0.0, 0.15), 0),
    "turret": ("Head", "stereo_y", (0.0, 0.0, 0.12), 30),
}


def box(size, color, *, rigid=False):
    return sim.CuboidCfg(
        size=size,
        visual_material=sim.PreviewSurfaceCfg(diffuse_color=color),
        rigid_props=sim.UsdPhysicsRigidBodyCfg() if rigid else None,
        mass_props=sim.MassCfg(mass=1.0) if rigid else None,
        collision_props=sim.UsdPhysicsCollisionCfg() if rigid else None,
    )


def create_scene(mount, *, camera_enabled=True):
    link, _, offset, _ = MOUNTS[mount]
    rover = mount == "rover"
    height = 0.19 if rover else 0.85
    path = "{ENV_REGEX_NS}/" + link

    @configclass
    class Scene(InteractiveSceneCfg):
        robot: RigidObjectCfg = RigidObjectCfg(
            prim_path=path,
            spawn=box(
                (0.50, 0.32, 0.20) if rover else (0.19, 0.34, 0.16),
                (0.02, 0.32, 0.58),
                rigid=True,
            ),
            init_state=RigidObjectCfg.InitialStateCfg(pos=(0.0, 0.0, height)),
        )
        speaker: RigidObjectCfg = RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/Speaker",
            spawn=box((0.16, 0.16, 0.24), (0.9, 0.20, 0.02), rigid=True),
            init_state=RigidObjectCfg.InitialStateCfg(
                pos=(1.25, 0.4, height + offset[2])
            ),
        )
        board = AssetBaseCfg(
            prim_path=path + "/Array",
            spawn=box((0.20 if rover else 0.04, 0.20, 0.025), (0.94, 0.85, 0.12)),
            init_state=AssetBaseCfg.InitialStateCfg(
                pos=offset, rot=quaternion_from_yaw_deg(MOUNTS[mount][3])
            ),
        )
        if rover:
            left_track = AssetBaseCfg(
                prim_path=path + "/TrackL",
                spawn=box((0.54, 0.08, 0.17), (0.02, 0.025, 0.04)),
                init_state=AssetBaseCfg.InitialStateCfg(pos=(0.0, -0.19, -0.105)),
            )
            right_track = AssetBaseCfg(
                prim_path=path + "/TrackR",
                spawn=left_track.spawn,
                init_state=AssetBaseCfg.InitialStateCfg(pos=(0.0, 0.19, -0.105)),
            )
        else:
            stand = AssetBaseCfg(
                prim_path="{ENV_REGEX_NS}/Pedestal",
                spawn=box((0.13, 0.13, 0.77), (0.04, 0.07, 0.14)),
                init_state=AssetBaseCfg.InitialStateCfg(pos=(0.0, 0.0, 0.385)),
            )

    camera = (
        Camera(
            CameraCfg(
                prim_path="/World/Camera",
                renderer_cfg=IsaacRtxRendererCfg(enable_scene_partitioning=False),
                offset=CameraCfg.OffsetCfg(pos=(0.6, 0.0, 5.0), convention="opengl"),
                width=640,
                height=480,
                data_types=["rgb"],
                update_period=0,
                spawn=sim.PinholeCameraCfg(focal_length=21.0),
            )
        )
        if camera_enabled
        else None
    )
    scene = instantiate(Scene(num_envs=3, env_spacing=2.0))
    for name, cfg in (
        ("Floor", box((8.0, 6.0, 0.04), (0.12, 0.15, 0.20))),
        ("Sky", sim.DomeLightCfg(intensity=500)),
        ("Sun", sim.DistantLightCfg(intensity=1200)),
    ):
        cfg.func("/World/" + name, cfg, translation=(0.0, 0.0, -0.02))
    return scene, camera


def bind(scene, mount, provider, asset, *, rate=30, capacity=4000):
    link, layout, offset, yaw = MOUNTS[mount]
    sessions = None
    options = {}
    if provider == "native":
        from pxr import Usd

        from isaac_audio_sensors.isaac.acoustic_scene import (
            AcousticSceneSession,
            GeometryAcousticsConfig,
        )

        room = Path(__file__).with_name("indoor_single_voice_room.usda")
        sessions = [
            AcousticSceneSession(
                Usd.Stage.Open(str(room)), roots=("/World/Room/Envelope",)
            )
            for _ in range(scene.num_envs)
        ]
        options = dict(
            backend="geometry_acoustics",
            geometry_config=GeometryAcousticsConfig(
                library_path=os.environ["IAS_STEAM_LIBRARY"],
                specular_library_path=os.environ["IAS_PRA_LIBRARY"],
                reflection_order=0,
            ),
        )
    sensor = AudioArraySensor(
        AudioArraySensorCfg(
            prim_path=f"{scene.env_regex_ns}/{link}/Audio",
            update_period=1 / rate,
            audio_history_samples=capacity,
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
            **options,
        )
    )
    return sensor.bind_entities(
        scene,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="direct"),
            array_mount_body_name=link if mount == "turret" else None,
            array_relative_position_m=offset,
            array_relative_orientation_quat=quaternion_from_yaw_deg(yaw),
            state_quat_order="xyzw",
            microphone_layout=layout,
            source_entities=(
                SourceEntityCfg(
                    entity_name="speaker", audio_asset_path=str(asset), duration_s=None
                ),
            ),
        ),
        acoustic_scenes=sessions,
    )


def drive(scene, mount, tick):
    """Script rigid pose commands so both providers receive the same motion."""
    robot = scene["robot"]
    pose = robot.data.default_root_pose.torch.clone()
    pose[:, :3] += scene.env_origins
    t = tick / 60
    if mount == "rover":
        pose[:, 0] += 0.12 * t
    angle = math.radians(25 * math.sin(1.5 * t))
    pose[:, 5], pose[:, 6] = math.sin(angle / 2), math.cos(angle / 2)
    robot.write_root_pose_to_sim_index(root_pose=pose)
    if tick == 61:
        speaker = scene["speaker"]
        source = speaker.data.root_link_pose_w.torch.clone()
        source[2, 1] -= 0.8
        speaker.write_root_pose_to_sim_index(root_pose=source)
    scene.write_data_to_sim()
