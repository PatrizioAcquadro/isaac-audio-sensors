"""Failures are injected into one development row, leaving its neighbor live."""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from isaac_audio_sensors.core.acoustics import free_field_environment
from isaac_audio_sensors.core.effects import EffectsConfig, ElectronicsConfig
from isaac_audio_sensors.lab import (
    AcquisitionFault,
    AudioArraySensor,
    AudioArraySensorCfg,
    EntityBindingCfg,
    SourceEntityCfg,
)
from isaac_audio_sensors.lab._entity_audio import EntityAudioBackend
from isaac_audio_sensors.lab._geometry_audio import GeometryEntityAudio
from isaac_audio_sensors.lab.entity_binding import EntityBinding
from isaac_audio_sensors.lab.waveform import AudioReader, _AudioHistory


@pytest.fixture
def audio(tmp_path, monkeypatch, request):
    from scipy.io.wavfile import write

    assert torch.cuda.is_available()
    monkeypatch.chdir(tmp_path)
    write(
        "voice.wav", 16000, np.random.default_rng(1).normal(0, 0.1, 16000).astype("f")
    )
    robot = torch.zeros((2, 13), device="cuda:0")
    robot[:, 3] = 1
    source = robot.clone()
    source[:, 0] = 1.5
    binding = EntityBinding(
        {
            "robot": SimpleNamespace(root_state_w=robot),
            "speaker": SimpleNamespace(root_state_w=source),
        },
        EntityBindingCfg(
            environment=free_field_environment(environment_id="test"),
            source_entities=(
                SourceEntityCfg(entity_name="speaker", audio_asset_path="voice.wav"),
            ),
        ),
    )
    cfg = AudioArraySensorCfg(
        prim_path="/World/Audio",
        update_period=0.1,
        energy_threshold_dbfs=-60,
        doa_enabled=True,
        localization_context_s=0.2,
        localization_dereverberation=False,
    )
    if request.param == "analytic":
        yield EntityAudioBackend(binding, cfg), source
        return
    from pxr import UsdGeom

    from isaac_audio_sensors.isaac.acoustic_scene import (
        AcousticSceneSession,
        GeometryAcousticsConfig,
    )
    from tests.isaac.geometry_helpers import LIBRARY, SPECULAR_LIBRARY, stage

    if not LIBRARY.exists() or not SPECULAR_LIBRARY.exists():
        pytest.skip("Native providers unavailable")
    cfg.backend = "geometry_acoustics"
    if request.param == "parallel":
        cfg.geometry_workers = 2
    cfg.geometry_config = GeometryAcousticsConfig(
        library_path=str(LIBRARY),
        specular_library_path=str(SPECULAR_LIBRARY),
        reflection_order=0,
    )
    if request.param == "clipped":
        cfg.effects = EffectsConfig(
            electronics=ElectronicsConfig(
                enabled=True, full_scale=0.001, bit_depth=16, dither_enabled=False
            )
        )
    stages = [stage(), stage()]
    for value in stages:
        UsdGeom.Cube.Define(value, "/Remote").AddTranslateOp().Set((100, 100, -100))
    sessions = [AcousticSceneSession(v) for v in stages]
    backend = GeometryEntityAudio(binding, cfg, sessions)
    try:
        yield backend, source
    finally:
        backend.close()
        for session in sessions:
            session.close()


def advance(backend, time):
    backend.acquire(torch.full((2,), time, dtype=torch.float64, device="cuda:0"))


@pytest.mark.parametrize("audio", ["analytic", "native", "parallel"], indirect=True)
def test_bad_pose_does_not_stop_neighbor(audio):
    backend, source = audio
    h = _AudioHistory(backend, 1600)
    advance(backend, 0.1)
    advance(backend, 0.2)
    reader = AudioReader(h)
    source[0, 0] = torch.nan
    advance(backend, 0.3)
    block = reader.read()
    assert backend.fault.tolist() == [AcquisitionFault.INVALID_POSE, 0]
    assert block.valid_samples.tolist() == [0, 1600]
    assert block.lost_samples.tolist() == [1600, 0]
    assert block.discontinuity.tolist() == [True, False]
    assert not block.channel_validity[0].any()
    source[0, 0] = 1.5
    for tick in range(4, 7):
        advance(backend, tick / 10)
    assert backend.perception.samples[1] == 9600
    assert backend.perception.samples[0] >= 3200
    assert backend.observations(backend.ids).bearing_deg_mask.all()


@pytest.mark.parametrize("audio", ["native", "parallel"], indirect=True)
def test_scene_update_is_local_and_shutdown_joins_workers(audio):
    from pxr import UsdGeom

    backend, _ = audio
    workers = []
    if backend.workers:
        workers = list(backend.workers.processes)
        assert len(workers) == 2 and all(w.is_alive() for w in workers)
    advance(backend, 0.1)
    before = backend.perception.history[:, :, -1600:].clone()
    torch.testing.assert_close(before[0], before[1], rtol=0, atol=0)

    # Move an opaque obstacle into just one direct path, then remove it.
    stage = backend.producers[0].session.stage
    wall = UsdGeom.Cube.Define(stage, "/Wall")
    wall.GetSizeAttr().Set(1.0)
    wall.AddTranslateOp().Set((0.75, 0, 0))
    wall.AddScaleOp().Set((0.1, 1, 1))
    advance(backend, 0.2)
    history = backend.perception.history
    assert history[0, :, -800:].abs().max() < 1e-7
    assert history[1, :, -800:].abs().max() > 1e-5
    stage.RemovePrim("/Wall")
    advance(backend, 0.3)
    torch.testing.assert_close(
        history[0, :, -800:], history[1, :, -800:], rtol=0, atol=0
    )
    backend.close()
    assert not any(w.is_alive() for w in workers)


@pytest.mark.parametrize("audio", ["native"], indirect=True)
@pytest.mark.parametrize("fault", ["channel", "stale", "absent", "clock", "layout"])
def test_native_channel_and_timestamp_faults(audio, fault, monkeypatch):
    backend, _ = audio
    h = _AudioHistory(backend, 3200)
    advance(backend, 0.1)
    advance(backend, 0.2)
    reader = AudioReader(h)
    producer = backend.producers[0]
    propagate = producer.propagate

    def inject(*args):
        block = propagate(*args)
        if fault == "clock":
            return replace(block, clock_domain="wall")
        if fault == "layout":
            return replace(
                block, microphone_positions_m=block.microphone_positions_m[::-1]
            )
        if fault == "stale":
            return replace(
                block,
                time_window=replace(block.time_window, start_time_s=0, end_time_s=0.1),
            )
        valid = (False,) + (fault == "channel",) * (len(block.microphone_ids) - 1)
        return replace(block, channel_validity=valid)

    monkeypatch.setattr(producer, "propagate", inject)
    advance(backend, 0.3)
    block = reader.read()
    assert block.discontinuity.tolist() == [True, False]
    expected = (
        AcquisitionFault.PARTIAL_CHANNELS
        if fault == "channel"
        else AcquisitionFault.INVALID_BLOCK
    )
    assert backend.fault.tolist() == [expected, 0]
    assert block.channel_validity[0].tolist() == [False] + [fault == "channel"] * 3
    assert block.lost_samples.tolist() == [0 if fault == "channel" else 1600, 0]
    assert not block.samples[0, 0].any()
    advance(backend, 0.4)
    assert backend.observations(backend.ids).bearing_deg_mask[:, 0].tolist() == [
        False,
        True,
    ]
    monkeypatch.setattr(producer, "propagate", propagate)
    advance(backend, 0.5)
    assert backend.perception.samples.tolist() == [1600, 8000]
    assert not backend.observations(backend.ids).bearing_deg_mask[0].any()
    advance(backend, 0.6)
    assert backend.observations(backend.ids).bearing_deg_mask.all()


@pytest.mark.parametrize("audio", ["clipped"], indirect=True)
def test_native_electronics_report_saturation(audio):
    backend, _ = audio
    from isaac_audio_sensors.core.types import AudioTimeWindow

    block = backend.producers[0].propagate(
        backend.snapshots()[0],
        "array",
        AudioTimeWindow(start_time_s=0, end_time_s=0.1, frame_index=0),
    )
    assert np.abs(block.samples).max() <= np.float32(0.001)
    assert all(block.channel_clipping)
    backend.reset(backend.ids)
    advance(backend, 0.1)
    assert all(backend.channel_clipping[0])


@pytest.mark.parametrize("audio", ["native", "analytic"], indirect=True)
def test_large_jump_is_a_gap_and_not_a_large_padded_block(audio, monkeypatch):
    backend, _ = audio
    history = _AudioHistory(backend, 800)
    reader = AudioReader(history)
    widths = []
    ingest = backend.perception.ingest

    def capture(ids, values, counts, **kwargs):
        widths.append(values.shape[-1])
        return ingest(ids, values, counts, **kwargs)

    monkeypatch.setattr(backend.perception, "ingest", capture)
    times = torch.tensor([10.0, 0.05], dtype=torch.float64, device="cuda:0")
    backend.acquire(times)
    assert widths == [800]
    assert reader.read().lost_samples.tolist() == [160000, 0]
    assert backend.fault.tolist() == [AcquisitionFault.POSE_GAP, 0]
    backend.acquire(times + 0.05)
    recovered = reader.read()
    assert backend.discontinuity_count.tolist() == [1, 0]
    assert recovered.start_sample.tolist() == [160000, 800]
    assert recovered.valid_samples.tolist() == [800, 800]
    assert not recovered.lost_samples.any()


@pytest.mark.parametrize("audio", ["analytic"], indirect=True)
def test_recording_requires_current_contiguous_retained_window(audio):
    backend, _ = audio

    class RecordingSensor(AudioArraySensor):
        def __init__(self):
            self._is_initialized = True
            self._entity_backend = backend
            self._history = _AudioHistory(backend, 1600)
            self._audio_time = backend.time
            self._audio_last_update = backend.time.clone()
            self.cfg = SimpleNamespace(
                backend="analytic_acoustics", effects=EffectsConfig()
            )

        def __del__(self):
            pass

        def process(self):
            self._data = backend.observations(backend.ids)
            self._audio_last_update.copy_(backend.time)

        def _update_outdated_buffers(self):
            pass

    sensor = RecordingSensor()
    advance(backend, 0.1)
    sensor.process()
    frame, block = sensor.recording_frame(0, frame_index=0, expected_start_sample=0)
    np.testing.assert_array_equal(block.samples, sensor.read_audio().samples[0].cpu())
    assert frame.diagnostics["lab"]["end_sample"] == 1600
    assert frame.diagnostics["lab"]["acquisition_time_s"] == 0.1
    assert frame.array_pose.position_m == (0, 0, 0)
    assert frame.array_pose.orientation_xyzw == (0, 0, 0, 1)
    # The pose belongs to acquisition, even if the scene moves before recording.
    backend.binding._robot.root_state_w[:, 0] = 0.25
    backend.reset(backend.ids[1:])
    again, _ = sensor.recording_frame(0, frame_index=0, expected_start_sample=0)
    assert again.array_pose == frame.array_pose
    assert not frame.observations  # The 200 ms localizer is still warming up.
    with pytest.raises(ValueError, match="Expected sample"):
        sensor.recording_frame(0, frame_index=1, expected_start_sample=1600)
    advance(backend, 0.15)
    with pytest.raises(ValueError, match="No current"):
        sensor.recording_frame(0, frame_index=1, expected_start_sample=1600)
    advance(backend, 0.2)
    sensor.process()
    frame, _ = sensor.recording_frame(0, frame_index=1, expected_start_sample=1600)
    assert frame.observations[0].doa.estimated_bearing_deg == float(
        sensor.data.bearing_deg[0, 0]
    )
    assert frame.observations[0].detection_score is None
    sensor._history = _AudioHistory(backend, 800)
    with pytest.raises(ValueError, match="audio_history_samples"):
        sensor.recording_frame(0, frame_index=1, expected_start_sample=1600)
