from __future__ import annotations

import math
from dataclasses import fields, replace
from types import SimpleNamespace

import pytest
import torch
from isaaclab.sensors import SensorBase, SensorBaseCfg

from isaac_audio_sensors.core.acoustics import (
    free_field_environment,
    shoebox_environment,
)
from isaac_audio_sensors.core.directivity import DirectivityPattern
from isaac_audio_sensors.core.microphone_array import (
    create_microphone_array,
    microphone_layout,
)
from isaac_audio_sensors.core.types import (
    AcousticEnvironmentSpec,
    AudioSceneSnapshot,
    AudioSourceSpec,
)
from isaac_audio_sensors.lab import (
    AudioArraySensor,
    AudioArraySensorCfg,
    AudioArraySensorData,
    EntityBindingCfg,
    SourceEntityCfg,
)
from isaac_audio_sensors.lab.entity_binding import EntityBinding
from isaac_audio_sensors.lab.reference_backend import ReferenceBackend

DB_DOUBLE = 20.0 * math.log10(2.0)


@pytest.mark.parametrize("offset", [(0.0, 0.0, 0.0), (0.2, -0.1, 0.3)])
@pytest.mark.parametrize("relative_quat", [(0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.6, 0.8)])
def test_mount_composition_preserves_identity_and_custom_transforms(
    offset, relative_quat
):
    from isaac_audio_sensors.lab.entity_binding import (
        _compose_pose,
        _normalize,
        _quat_mul,
        _rotate,
    )

    assert torch.cuda.is_available(), "Actual GPU required for pose-path validation"
    position = torch.tensor([[1.0, -2.0, 0.4], [-3.0, 0.2, 1.0]], device="cuda:0")
    quat = _normalize(
        torch.tensor([[0.1, 0.2, 0.3, 0.9], [-0.4, 0.1, 0.2, 0.8]], device="cuda:0")
    )
    expected_position = position + _rotate(
        position.new_tensor(offset).expand_as(position), quat
    )
    expected_quat = _normalize(
        _quat_mul(quat, quat.new_tensor(relative_quat).expand_as(quat))
    )
    actual_position, actual_quat = _compose_pose(position, quat, offset, relative_quat)
    torch.testing.assert_close(actual_position, expected_position, atol=0, rtol=0)
    torch.testing.assert_close(actual_quat, expected_quat, atol=0, rtol=0)


class _Scene(dict):
    def __init__(self, *args, env_origins=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.env_origins = env_origins


def _entity(root_state: torch.Tensor, body_state: torch.Tensor | None = None):
    data = SimpleNamespace(root_state_w=root_state)
    if body_state is not None:
        data.body_state_w = body_state
    return SimpleNamespace(data=data, body_names=("head",))


def _root_state(positions: tuple[tuple[float, float, float], ...]) -> torch.Tensor:
    state = torch.zeros((len(positions), 13), dtype=torch.float32)
    state[:, :3] = torch.tensor(positions)
    state[:, 3] = 1.0
    return state


def _snapshot(
    array,
    sources: tuple[AudioSourceSpec, ...],
    *,
    environment: AcousticEnvironmentSpec | None = None,
) -> AudioSceneSnapshot:
    return AudioSceneSnapshot(
        stage_id="reference",
        arrays=(array,),
        sources=sources,
        environment=(
            environment
            if environment is not None
            else free_field_environment(environment_id="reference_free_field")
        ),
    )


def test_reference_backend_resolves_selected_array_from_each_snapshot() -> None:
    first = create_microphone_array(
        array_id="first",
        prim_path="/World/First",
        layout_name="mono",
    )
    selected = create_microphone_array(
        array_id="selected",
        prim_path="/World/Selected",
        layout_name="quad_front",
    )
    snapshot = replace(_snapshot(selected, ()), arrays=(first, selected))

    reference = ReferenceBackend(
        backend_id="analytic_acoustics",
        max_observations=8,
        energy_threshold_dbfs=-60.0,
        effects=AudioArraySensorCfg(prim_path="/World/Audio").effects,
        snapshots=(snapshot,),
        array_ids=("selected",),
    )
    assert reference.array_ids == ("selected",)


def test_reference_backend_supports_standard_doa_opt_in() -> None:
    array = create_microphone_array(
        array_id="array",
        prim_path="/World/Array",
        layout_name="quad_front",
    )
    reference = ReferenceBackend(
        backend_id="analytic_acoustics",
        max_observations=8,
        energy_threshold_dbfs=-60.0,
        doa_enabled=True,
        localization_context_s=0.25,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        effects=AudioArraySensorCfg(prim_path="/World/Audio").effects,
        snapshots=(_snapshot(array, ()),),
        array_ids=("array",),
    )

    assert reference._perception[0]._event_localizer.consumer_context_duration_s == 0.25
    assert not reference._perception[0]._event_localizer.dereverberation_enabled
    assert reference._perception[0]._event_localizer.spatial_coherence_threshold == 0.98
    assert reference._perception[0]._event_localizer.peak_contrast


def test_reference_backend_rejects_array_id_absent_from_snapshot() -> None:
    array = create_microphone_array(
        array_id="array",
        prim_path="/World/Array",
        layout_name="quad_front",
    )

    with pytest.raises(KeyError, match="AudioSceneSnapshot has no array 'missing'"):
        ReferenceBackend(
            backend_id="analytic_acoustics",
            max_observations=8,
            energy_threshold_dbfs=-60.0,
            effects=AudioArraySensorCfg(prim_path="/World/Audio").effects,
            snapshots=(_snapshot(array, ()),),
            array_ids=("missing",),
        )


def test_reference_backend_resets_only_selected_environment_pipelines(
    monkeypatch,
) -> None:
    array = create_microphone_array(
        array_id="array",
        prim_path="/World/Array",
        layout_name="quad_front",
    )
    reference = ReferenceBackend(
        backend_id="analytic_acoustics",
        max_observations=1,
        energy_threshold_dbfs=-60.0,
        effects=AudioArraySensorCfg(prim_path="/World/Audio").effects,
        snapshots=tuple(_snapshot(array, ()) for _ in range(3)),
        array_ids=("array", "array", "array"),
    )
    detectors = [pipeline._activity_detector for pipeline in reference._perception]
    assert len({id(detector) for detector in detectors}) == 3
    reset_counts = [0, 0, 0]
    for index, pipeline in enumerate(reference._perception):
        monkeypatch.setattr(
            pipeline,
            "reset",
            lambda selected=index: reset_counts.__setitem__(
                selected, reset_counts[selected] + 1
            ),
        )

    reference.reset(torch.tensor([2, 0]))

    assert reset_counts == [1, 0, 1]


def test_runtime_uses_real_isaac_lab_bases():
    assert issubclass(AudioArraySensor, SensorBase)
    assert issubclass(AudioArraySensorCfg, SensorBaseCfg)


def test_cfg_and_data_contract_are_minimal_and_fixed_shape():
    cfg = AudioArraySensorCfg(prim_path="/World/Audio", max_observations=2)
    cfg.validate()

    assert cfg.audio_history_samples == 0
    for capacity in (True, -1, 16001):
        with pytest.raises((TypeError, ValueError), match="audio_history_samples"):
            AudioArraySensorCfg(
                prim_path="/World/Audio", audio_history_samples=capacity
            ).validate()
    disabled = SimpleNamespace(is_initialized=True, _history=None)
    with pytest.raises(RuntimeError, match="audio_history_samples"):
        AudioArraySensor._require_history(disabled)
    scalar = SimpleNamespace(
        is_initialized=False,
        cfg=AudioArraySensorCfg(
            prim_path="/World/Audio",
            energy_threshold_dbfs=-60,
            audio_history_samples=1600,
        ),
    )
    with pytest.raises(ValueError, match="bind_entities"):
        AudioArraySensor.bind_reference(scalar, [], [])
    assert cfg.localization_yaw_compensation is False
    scalar.cfg.audio_history_samples = 0
    scalar.cfg.localization_yaw_compensation = True
    with pytest.raises(ValueError, match="Yaw compensation requires bind_entities"):
        AudioArraySensor.bind_reference(scalar, [], [])
    assert cfg.doa_enabled is False
    assert cfg.localization_context_s == 0.75
    assert cfg.localization_dereverberation is True
    assert cfg.localization_spatial_coherence is None
    assert cfg.localization_peak_contrast is False
    assert cfg.localization_dynamic is False
    assert AudioArraySensorCfg(prim_path="/World/Audio").max_observations == 1
    assert cfg.max_doa_candidates == 2
    data = AudioArraySensorData.allocate(num_envs=2, max_observations=2, device="cpu")
    assert data.observation_mask.shape == (2, 2)
    assert data.candidate_bearing_deg.shape == (2, 2, 2)
    assert data.observation_mask.dtype == torch.bool
    assert data.bearing_deg.dtype == torch.float32
    assert data.observations_truncated.dtype == torch.int64
    assert data.observation_mask.device.type == "cpu"
    assert not data.bearing_deg.any()
    assert not {"event_presence", "confidence", "sector_onehot", "per_mic_rms"} & {
        field.name for field in fields(data)
    }

    data.observation_mask[:] = True
    data.bearing_confidence[:] = 1.0
    data.reset(torch.tensor([False, True]))
    assert data.observation_mask[0].all()
    assert not data.observation_mask[1].any()
    assert data.bearing_confidence[0].eq(1.0).all()
    assert data.bearing_confidence[1].eq(0.0).all()

    with pytest.raises(ValueError, match="Unknown backend"):
        AudioArraySensorCfg(prim_path="/World/Audio", backend="unknown").validate()
    with pytest.raises(TypeError, match="integer"):
        AudioArraySensorCfg(prim_path="/World/Audio", max_observations=1.5).validate()
    with pytest.raises(ValueError, match="finite"):
        AudioArraySensorCfg(
            prim_path="/World/Audio", update_period=float("nan")
        ).validate()
    with pytest.raises(NotImplementedError, match="visualization"):
        AudioArraySensorCfg(prim_path="/World/Audio", debug_vis=True).validate()
    with pytest.raises(TypeError, match="real number"):
        AudioArraySensorCfg(
            prim_path="/World/Audio", energy_threshold_dbfs=True
        ).validate()
    with pytest.raises(ValueError, match="finite"):
        AudioArraySensorCfg(
            prim_path="/World/Audio", energy_threshold_dbfs=float("nan")
        ).validate()
    with pytest.raises(TypeError, match="doa_enabled"):
        AudioArraySensorCfg(prim_path="/World/Audio", doa_enabled=1).validate()
    with pytest.raises(ValueError, match="spatial coherence"):
        AudioArraySensorCfg(
            prim_path="/World/Audio", localization_spatial_coherence=1.01
        ).validate()


def test_lab_bindings_enforce_threshold_ownership() -> None:
    entity_sensor = SimpleNamespace(
        is_initialized=False,
        cfg=SimpleNamespace(energy_threshold_dbfs=None, doa_enabled=False),
    )
    with pytest.raises(ValueError, match="required by the entity binding"):
        AudioArraySensor.bind_entities(entity_sensor, object(), object())

    reference_sensor = SimpleNamespace(
        is_initialized=False,
        cfg=SimpleNamespace(energy_threshold_dbfs=None, doa_enabled=False),
    )
    with pytest.raises(ValueError, match="required by the reference binding"):
        AudioArraySensor.bind_reference(reference_sensor, (), ())

    doa_entity_sensor = SimpleNamespace(
        is_initialized=False,
        cfg=SimpleNamespace(energy_threshold_dbfs=None, doa_enabled=True),
    )
    with pytest.raises(ValueError, match="required by the entity binding"):
        AudioArraySensor.bind_entities(doa_entity_sensor, object(), object())


def test_entity_binding_applies_env_origin_body_mount_and_wxyz_conversion():
    root = _root_state(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
    body = root[:, None, :].clone()
    body[:, 0, :3] = torch.tensor(((1.0, 2.0, 0.0), (2.0, 3.0, 0.0)))
    half = math.sqrt(0.5)
    body[:, 0, 3:7] = torch.tensor((half, 0.0, 0.0, half))
    source = _root_state(((3.0, 0.0, 0.0), (4.0, 0.0, 0.0)))
    origins = torch.tensor(((10.0, 0.0, 0.0), (20.0, 0.0, 0.0)))
    scene = _Scene(
        robot=_entity(root, body),
        speaker=_entity(source),
        env_origins=origins,
    )
    binding = EntityBinding(
        scene,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="entity_origin"),
            array_mount_body_name="head",
            array_relative_position_m=(1.0, 0.0, 0.0),
            source_entities=(SourceEntityCfg(entity_name="speaker"),),
            state_position_frame="env",
        ),
    )

    batch = binding.pose_batch(torch.tensor([0, 1]), device="cpu")

    torch.testing.assert_close(
        batch.array_positions,
        torch.tensor(((11.0, 3.0, 0.0), (22.0, 4.0, 0.0))),
    )
    torch.testing.assert_close(
        batch.array_quats_xyzw,
        torch.tensor(((0.0, 0.0, half, half), (0.0, 0.0, half, half))),
    )
    torch.testing.assert_close(
        batch.source_positions[:, 0],
        torch.tensor(((13.0, 0.0, 0.0), (24.0, 0.0, 0.0))),
    )


def test_lab_link_pose_views_require_xyzw_and_follow_live_updates():
    pose = torch.tensor([[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]], device="cuda:0")
    scene = {
        "robot": SimpleNamespace(
            body_names=["mast"], body_link_pose_w=SimpleNamespace(torch=pose[:, None])
        ),
        "speaker": SimpleNamespace(root_link_pose_w=SimpleNamespace(torch=pose)),
    }
    options = dict(
        environment=free_field_environment(environment_id="views"),
        array_mount_body_name="mast",
        source_entities=(SourceEntityCfg(entity_name="speaker"),),
    )
    with pytest.raises(ValueError, match="xyzw"):
        EntityBinding(scene, EntityBindingCfg(**options))
    binding = EntityBinding(scene, EntityBindingCfg(**options, state_quat_order="xyzw"))
    pose[:, 0] = 2
    batch = binding.pose_batch(torch.tensor([0], device="cuda:0"), device="cuda:0")
    torch.testing.assert_close(batch.array_positions, pose[:, :3])
    torch.testing.assert_close(batch.array_quats_xyzw, pose[:, 3:])
    torch.testing.assert_close(batch.source_positions[:, 0], pose[:, :3])


def test_reference_path_projects_scalar_observations(monkeypatch):
    backend_id = "analytic_acoustics"
    env_ids = torch.tensor([0])

    array = create_microphone_array(
        array_id="array", prim_path="/World/Array", layout_name="quad_front"
    )
    sources = (
        AudioSourceSpec(
            source_id="b",
            prim_path="/World/right",
            class_label="Sound",
            audio_asset_path="generated://impulse",
            position_world=(0.0, 4.0, 0.0),
            orientation_world_quat=(0.0, 0.0, 0.0, 1.0),
            start_time_s=0.5,
            duration_s=1.0,
            gain_db=0.0,
        ),
        AudioSourceSpec(
            source_id="a",
            prim_path="/World/front",
            class_label="Sound",
            audio_asset_path="generated://impulse",
            position_world=(4.0, 0.0, 0.0),
            orientation_world_quat=(0.0, 0.0, 0.0, 1.0),
            start_time_s=0.0,
            duration_s=1.0,
            gain_db=0.0,
        ),
    )
    reference = ReferenceBackend(
        backend_id=backend_id,
        max_observations=1,
        energy_threshold_dbfs=-60.0,
        effects=AudioArraySensorCfg(
            prim_path="/World/Audio", backend=backend_id
        ).effects,
        snapshots=(_snapshot(array, sources),),
        array_ids=(array.array_id,),
    )
    from isaac_audio_sensors.lab import reference_backend

    scalar_frames = []
    simulate = reference_backend.simulate_frame

    def capture(*args, **kwargs):
        frame, block = simulate(*args, **kwargs)
        scalar_frames.append(frame)
        return frame, block

    monkeypatch.setattr(reference_backend, "simulate_frame", capture)
    reference_result = reference.observations(
        env_ids=env_ids,
        timestamps_s=torch.tensor([0.1], dtype=torch.float64),
        update_period=0.1,
        device="cpu",
    )

    assert len(scalar_frames) == 1
    assert scalar_frames[0].max_observations is None
    assert len(scalar_frames[0].observations) == 1
    assert reference_result.observation_mask.tolist() == [[True]]
    assert not reference_result.doa_mask.any()
    expected = AudioArraySensorData.from_observations(
        [scalar_frames[0].observations], device="cpu"
    )
    for item in fields(expected):
        torch.testing.assert_close(
            getattr(reference_result, item.name), getattr(expected, item.name)
        )


def test_entity_binding_rejects_bad_shapes_dtypes_and_layouts():
    with pytest.raises(ValueError, match="source_entities"):
        EntityBindingCfg(environment=free_field_environment(environment_id="empty"))
    with pytest.raises(ValueError, match="directivity"):
        SourceEntityCfg(entity_name="speaker", directivity="unknown")
    with pytest.raises((TypeError, ValueError), match="relative_orientation_quat"):
        SourceEntityCfg(
            entity_name="speaker",
            directivity=DirectivityPattern.CARDIOID,
            relative_orientation_quat=None,
        )
    assert "microphone_relative_offsets_m" not in {
        field.name for field in fields(EntityBindingCfg)
    }
    with pytest.raises(TypeError, match="microphone_relative_offsets_m"):
        EntityBindingCfg(
            environment=free_field_environment(environment_id="legacy_field"),
            source_entities=(SourceEntityCfg(entity_name="speaker"),),
            microphone_relative_offsets_m=((0.0, 0.0, 0.0),),
        )

    bad_state = torch.zeros((1, 6), dtype=torch.float32)
    scene = _Scene(robot=_entity(bad_state), speaker=_entity(bad_state))
    with pytest.raises(ValueError, match="seven state columns"):
        EntityBinding(
            scene,
            EntityBindingCfg(
                environment=free_field_environment(environment_id="bad_shape"),
                source_entities=(SourceEntityCfg(entity_name="speaker"),),
            ),
        )

    double_state = _root_state(((0.0, 0.0, 0.0),)).double()
    scene = _Scene(robot=_entity(double_state), speaker=_entity(double_state))
    with pytest.raises(TypeError, match="float32"):
        EntityBinding(
            scene,
            EntityBindingCfg(
                environment=free_field_environment(environment_id="bad_dtype"),
                source_entities=(SourceEntityCfg(entity_name="speaker"),),
            ),
        )

    valid_state = _root_state(((0.0, 0.0, 0.0),))
    valid_scene = _Scene(
        robot=_entity(valid_state), speaker=_entity(valid_state.clone())
    )
    binding = EntityBinding(
        valid_scene,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="device"),
            source_entities=(SourceEntityCfg(entity_name="speaker"),),
        ),
    )
    with pytest.raises(ValueError, match="sensor is on cuda"):
        binding.pose_batch(torch.tensor([0]), device="cuda:0")


def test_entity_binding_rejects_non_free_field_analytic_environment() -> None:
    binding_cfg = EntityBindingCfg(
        environment=shoebox_environment(
            environment_id="room",
            dimensions_m=(4.0, 4.0, 3.0),
        ),
        source_entities=(SourceEntityCfg(entity_name="speaker"),),
    )
    sensor = SimpleNamespace(
        _entity_binding=SimpleNamespace(cfg=binding_cfg),
        _reference_backend=None,
        cfg=SimpleNamespace(
            backend="analytic_acoustics",
            analytic_max_order=0,
            analytic_air_absorption=False,
            analytic_ray_tracing=False,
            effects=AudioArraySensorCfg(prim_path="/World/Audio").effects,
        ),
        is_initialized=False,
    )

    with pytest.raises(ValueError, match="explicit free_field"):
        AudioArraySensor._validate_bound_runtime(sensor)


def test_entity_binding_uses_canonical_entity_directivity_and_microphone_gain() -> None:
    state = _root_state(((0.0, 0.0, 0.0),))
    microphones = tuple(
        replace(
            microphone,
            gain_db=DB_DOUBLE,
            directivity=DirectivityPattern.SUPERCARDIOID,
            relative_orientation_quat=(0.0, 0.0, 0.0, 1.0),
        )
        for microphone in microphone_layout("quad_front")
    )
    binding = EntityBinding(
        _Scene(robot=_entity(state), speaker=_entity(state.clone())),
        EntityBindingCfg(
            environment=free_field_environment(environment_id="entity_directivity"),
            microphone_layout=None,
            microphones=microphones,
            source_entities=(
                SourceEntityCfg(
                    entity_name="speaker",
                    gain_db=DB_DOUBLE,
                    directivity=DirectivityPattern.FIGURE_EIGHT,
                ),
            ),
        ),
    )

    torch.testing.assert_close(
        binding.static.mic_gain_scale,
        torch.full((4,), 2.0),
    )
    torch.testing.assert_close(
        binding.static.mic_directivity_coefficient,
        torch.full((4,), 0.37),
    )
    torch.testing.assert_close(binding.static.source_gain_scale, torch.tensor([2.0]))
    torch.testing.assert_close(
        binding.static.source_directivity_coefficient,
        torch.tensor([0.0]),
    )


def test_reference_clock_consumes_elapsed_audio_and_deferred_intervals(monkeypatch):
    from isaac_audio_sensors.lab import reference_backend

    array = create_microphone_array(
        array_id="array", prim_path="/World/Array", layout_name="stereo_y"
    )
    reference = ReferenceBackend(
        backend_id="analytic_acoustics",
        max_observations=2,
        energy_threshold_dbfs=-60.0,
        doa_enabled=True,
        effects=AudioArraySensorCfg(prim_path="/World/Audio").effects,
        snapshots=(
            _snapshot(
                array,
                (
                    AudioSourceSpec(
                        source_id="sound",
                        prim_path="/World/Sound",
                        class_label="Sound",
                        audio_asset_path="generated://impulse",
                        position_world=(4.0, 0.0, 0.0),
                        orientation_world_quat=(0.0, 0.0, 0.0, 1.0),
                        start_time_s=0.0,
                        duration_s=1.0,
                        gain_db=0.0,
                    ),
                ),
            ),
        ),
        array_ids=("array",),
    )
    frames = []
    simulate = reference_backend.simulate_frame

    def capture(*args, **kwargs):
        frame, block = simulate(*args, **kwargs)
        frames.append(frame)
        return frame, block

    monkeypatch.setattr(reference_backend, "simulate_frame", capture)
    timestamp = torch.tensor([0.05], dtype=torch.float64)
    for _tick in range(6):
        data = reference.observations(
            env_ids=torch.tensor([0]),
            timestamps_s=timestamp,
            update_period=0.05,
            device="cpu",
        )
        timestamp += 0.05
    assert data.observation_mask[0, 0]
    assert data.doa_mask[0, 0]
    assert frames[-1].diagnostics["perception"]["doa_context"]["complete"]
    for previous, current in zip(frames[:-1], frames[1:], strict=True):
        assert previous.end_time_s == current.start_time_s
        assert current.diagnostics["perception"]["reset_reason"] is None
    reference.observations(
        env_ids=torch.tensor([0]),
        timestamps_s=torch.tensor([0.5], dtype=torch.float64),
        update_period=0.05,
        device="cpu",
    )
    assert frames[-1].diagnostics["perception"]["reset_reason"] is None
    assert frames[-1].end_time_s == 0.5
    assert frames[-1].diagnostics["perception"]["doa_context"]["complete"]
    assert len(frames) == 10
    reference.observations(
        env_ids=torch.tensor([0]),
        timestamps_s=torch.tensor([0.5], dtype=torch.float64),
        update_period=0.05,
        device="cpu",
    )
    assert len(frames) == 10
    reference.reset(torch.tensor([0]))
    empty = reference.observations(
        env_ids=torch.tensor([0]),
        timestamps_s=torch.zeros(1, dtype=torch.float64),
        update_period=0.05,
        device="cpu",
    )
    assert not empty.observation_mask.any()


def test_lab_clock_keeps_substep_precision_after_a_long_episode(monkeypatch):
    import warp as wp

    class ClockSensor(AudioArraySensor):
        def __init__(self):
            self._is_initialized = True
            self._audio_time = torch.tensor([86400.0, 0.0], dtype=torch.float64)
            self._audio_compensation = torch.zeros_like(self._audio_time)
            self._audio_last_update = self._audio_time.clone()
            self._entity_backend = None
            self._is_outdated = wp.from_torch(torch.zeros(2, dtype=torch.bool))
            self.cfg = SimpleNamespace(update_period=0.1)

        def __del__(self):
            pass

    monkeypatch.setattr(SensorBase, "update", lambda *args, **kwargs: None)
    sensor = ClockSensor()
    for _ in range(6):
        sensor.update(1 / 60)
    assert wp.to_torch(sensor._is_outdated).all()
    for _ in range(594):
        sensor.update(1 / 60)
    torch.testing.assert_close(
        sensor._audio_time,
        torch.tensor([86410.0, 10.0], dtype=torch.float64),
        rtol=0,
        atol=1e-11,
    )
    for invalid in (-0.1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="dt"):
            sensor.update(invalid)
