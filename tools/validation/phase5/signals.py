"""Development rendering on a common sample clock. No estimator sees stems."""

import os
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import numpy as np

from examples.isaac_lab.indoor_single_voice import NOMINAL_SQUARE
from isaac_audio_sensors.core.acoustics import free_field_environment
from isaac_audio_sensors.core.backends.analytic import AnalyticAcoustics
from isaac_audio_sensors.core.math_utils import quaternion_from_yaw_deg
from isaac_audio_sensors.core.types import (
    AudioSceneSnapshot,
    AudioSourceSpec,
    AudioTimeWindow,
    MicrophoneArraySpec,
)
from tools.validation.lab_perception import FS

CENTER = np.array([0.0, 0.0, 1.2])
POSITIONS = np.array([mic.relative_position_m for mic in NOMINAL_SQUARE])
ROOM = Path("examples/isaac_lab/indoor_single_voice_room.usda")


def native(stack, order, dimensions):
    from pxr import Usd, UsdGeom

    from isaac_audio_sensors.isaac.acoustic_scene import (
        AcousticSceneSession,
        GeometryAcoustics,
        GeometryAcousticsConfig,
    )

    stage = Usd.Stage.Open(str(ROOM))
    if dimensions is not None:
        # Scale only the six active acoustic faces in a private in-memory layer.
        stage = Usd.Stage.Open(stage.Flatten())
        ratio = np.array(dimensions) / [6, 5, 3]
        for prim in stage.Traverse():
            if prim.IsA(UsdGeom.Mesh):
                points = UsdGeom.Mesh(prim).GetPointsAttr()
                points.Set((np.asarray(points.Get()) * ratio).tolist())
    session = AcousticSceneSession(stage, roots=("/World",))
    stack.callback(session.close)
    config = GeometryAcousticsConfig(
        library_path=os.environ["IAS_STEAM_LIBRARY"],
        specular_library_path=os.environ["IAS_PRA_LIBRARY"],
        reflection_order=order,
    )
    engine = GeometryAcoustics(acoustic_scene=session, geometry_config=config)
    stack.callback(engine.close)
    return engine


def render(
    path,
    seconds,
    trajectory,
    order=None,
    *,
    center=CENTER,
    dimensions=None,
    microphones=NOMINAL_SQUARE,
    ticks_per_s=60,
):
    """trajectory(t) returns source position, velocity and array yaw in degrees."""
    array = MicrophoneArraySpec(
        array_id="array",
        prim_path="/Array",
        position_world=tuple(center),
        orientation_world_quat=(0, 0, 0, 1),
        sample_rate_hz=FS,
        microphones=microphones,
    )
    source = AudioSourceSpec(
        source_id="voice",
        prim_path="/Voice",
        gain_db=0.0,
        class_label="sound",
        audio_asset_path=str(path.resolve().relative_to(Path.cwd())),
        position_world=tuple(center),
        orientation_world_quat=(0, 0, 0, 1),
        start_time_s=0.0,
        duration_s=None,
    )
    environment = free_field_environment(environment_id="development")
    chunks = []
    with ExitStack() as stack:
        engine = (
            AnalyticAcoustics() if order is None else native(stack, order, dimensions)
        )
        for tick in range(round(seconds * ticks_per_s)):
            a, b = tick * FS // ticks_per_s, (tick + 1) * FS // ticks_per_s
            position, velocity, yaw = trajectory(a / FS)
            scene = AudioSceneSnapshot(
                stage_id="development",
                arrays=(
                    replace(
                        array,
                        orientation_world_quat=quaternion_from_yaw_deg(float(yaw)),
                    ),
                ),
                sources=(
                    replace(
                        source,
                        position_world=tuple(position),
                        velocity_world_mps=tuple(velocity),
                    ),
                ),
                environment=environment,
            )
            block = engine.propagate(
                scene,
                "array",
                AudioTimeWindow(
                    start_time_s=a / FS, end_time_s=b / FS, frame_index=tick
                ),
            )
            if (
                block.discontinuity
                or not all(block.channel_validity)
                or block.samples.shape != (len(microphones), b - a)
                or not np.isfinite(block.samples).all()
                or not np.array_equal(
                    block.microphone_positions_m,
                    [m.relative_position_m for m in microphones],
                )
            ):
                raise ValueError(f"Invalid rendered audio at tick {tick}")
            chunks.append(block.samples)
    return np.concatenate(chunks, axis=1)
