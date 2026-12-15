"""Common source, receiver and time windows for analytic propagation tests."""

from isaac_audio_sensors.core.microphone_array import create_microphone_array
from isaac_audio_sensors.core.types import (
    AudioSceneSnapshot,
    AudioSourceSpec,
    AudioTimeWindow,
)

SAMPLE_RATE_HZ = 48_000


def receiver(
    position_world=(0.0, 0.0, 1.0),
    orientation_world_quat=(0.0, 0.0, 0.0, 1.0),
):
    return create_microphone_array(
        array_id="rig",
        prim_path="/World/Rig",
        layout_name="quad_front",
        position_world=position_world,
        orientation_world_quat=orientation_world_quat,
        sample_rate_hz=SAMPLE_RATE_HZ,
    )


def emitter(position_world=(2.0, 0.0, 1.0)) -> AudioSourceSpec:
    return AudioSourceSpec(
        source_id="speaker",
        prim_path="/World/Speaker",
        class_label="Speech",
        audio_asset_path="generated://impulse",
        position_world=position_world,
        orientation_world_quat=None,
        start_time_s=0.0,
        duration_s=1.0,
        gain_db=0.0,
    )


def scene(environment, *, array=None, source=None) -> AudioSceneSnapshot:
    array = receiver() if array is None else array
    source = emitter() if source is None else source
    return AudioSceneSnapshot(
        stage_id="analytic_test",
        sources=(source,),
        arrays=(array,),
        environment=environment,
    )


def window(start, end, index=0):
    return AudioTimeWindow(start_time_s=start, end_time_s=end, frame_index=index)
