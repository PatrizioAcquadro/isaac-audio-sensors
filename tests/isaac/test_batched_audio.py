"""Mixture parity and independence for CUDA audio computation."""

import numpy as np
import pytest
import torch

from isaac_audio_sensors.lab._torch_localizer import TorchEventLocalizer, dereverberate

LAYOUTS = (
    ((-0.033, -0.033, 0), (-0.033, 0.033, 0), (0.033, 0.033, 0)),
    ((-0.033, -0.033, 0), (-0.033, 0.033, 0), (0.033, 0.033, 0), (0.033, -0.033, 0)),
    (
        (-0.03, -0.03, 0),
        (-0.03, 0.03, 0),
        (0.03, 0.03, 0),
        (0.03, -0.03, 0),
        (0, 0, 0.04),
    ),
    (
        (0.03, 0.03, 0.03),
        (0.03, -0.03, -0.03),
        (-0.03, 0.03, -0.03),
        (-0.03, -0.03, 0.03),
    ),
)


def mixture(positions, count=2):
    rng = np.random.default_rng(72)
    positions = np.array(positions)
    result = np.zeros((len(positions), 12000))
    t = np.arange(12000) / 16000
    for az, el in ((20, 15), (100, -25))[:count]:
        az, el = np.radians([az, el if positions[:, 2].any() else 0])
        direction = np.array(
            [np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)]
        )
        emitted = rng.normal(0, 0.08, 14000)
        for channel, position in enumerate(positions):
            result[channel] += np.interp(
                (t + position @ direction / 343) * 16000 + 1000,
                np.arange(len(emitted)),
                emitted,
            )
    return result.astype(np.float32)


@pytest.fixture
def cuda():
    if not torch.cuda.is_available():
        pytest.fail("CUDA audio validation requires the actual GPU.")
    return "cuda:0"


def test_bearing_projection_matches_recording_at_float32_wrap(cuda):
    from isaac_audio_sensors.lab._torch_perception import _canonical_bearing

    degrees = torch.tensor([-1e-8, 0.0, 1e-8, 359.99997], device=cuda).remainder(360)
    result = _canonical_bearing(degrees)
    assert result[0] == result[1] == 0
    assert torch.equal(result[2:], degrees[2:])


def separated_band_voices(positions):
    """Independent emitters with distinct spectral support; second is 9 dB lower."""
    positions = np.asarray(positions)
    rng = np.random.default_rng(903)
    frequencies = np.fft.rfftfreq(12000, 1 / 16000)
    samples = np.zeros((len(positions), 12000))
    for bearing, band, gain in (
        (20, (500, 1800), 1),
        (120, (2600, 4500), 10 ** (-9 / 20)),
    ):
        spectrum = np.fft.rfft(rng.normal(0, 0.08, 12000))
        spectrum *= (frequencies >= band[0]) & (frequencies <= band[1])
        azimuth = np.radians(bearing)
        vector = np.array([np.cos(azimuth), np.sin(azimuth), 0])
        samples += gain * np.fft.irfft(
            spectrum[None]
            * np.exp(
                2j * np.pi * frequencies[None] * (positions @ vector)[:, None] / 343
            ),
            n=12000,
        )
    return samples.astype(np.float32)


@pytest.mark.parametrize("positions", LAYOUTS)
def test_coherence_filter_preserves_weak_independent_direction_and_batch(
    positions, cuda
):
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    positions = np.asarray(positions)
    signal = separated_band_voices(positions)
    values = np.stack([signal, signal * 1e-3, np.zeros_like(signal)])
    scalar = MaintainedEventLocalizer(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
    )
    model = TorchEventLocalizer(
        positions,
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
    )
    found, mask = model.localize(torch.tensor(values, device=cuda))
    assert mask.sum(dim=-1).tolist() == [2, 2, 0]
    for row in (0, 1):
        events, diagnostic = scalar.localize(values[row], positions, 16000)
        assert len(events) == 2 and not diagnostic["event_confidence_available"]
        actual = found[row, mask[row]].cpu().numpy()
        expected = np.array(
            [
                [
                    np.cos(np.radians(e.estimated_bearing_deg))
                    * np.cos(np.radians(e.estimated_elevation_deg or 0)),
                    np.sin(np.radians(e.estimated_bearing_deg))
                    * np.cos(np.radians(e.estimated_elevation_deg or 0)),
                    np.sin(np.radians(e.estimated_elevation_deg or 0)),
                ]
                for e in events
            ]
        )
        errors = np.degrees(np.arccos(np.clip(actual @ expected.T, -1, 1)))
        assert errors.min(axis=0).max() < 0.1
        bearings = sorted(e.estimated_bearing_deg % 360 for e in events)
        np.testing.assert_allclose(bearings, [20, 120], atol=10, rtol=0)
    alone, valid = model.localize(torch.tensor(values[:1], device=cuda))
    torch.testing.assert_close(
        found[0, mask[0]], alone[0, valid[0]], atol=1e-5, rtol=1e-4
    )


def test_wpe_batch_independence_and_silence(cuda):
    torch.manual_seed(72)
    samples = torch.randn(1, 4, 12000, device=cuda) * 0.08
    alone = dereverberate(samples)
    mixed = dereverberate(
        torch.cat([samples, samples * 1e-7, torch.zeros_like(samples)])
    )
    torch.testing.assert_close(mixed[:1], alone, atol=1e-6, rtol=1e-4)
    torch.testing.assert_close(mixed[1:2] / 1e-7, alone, atol=1e-6, rtol=1e-4)
    assert torch.isfinite(mixed).all()
    assert not mixed[2].any()


@pytest.mark.parametrize("positions", LAYOUTS[1:3])
@pytest.mark.parametrize("bearing", [0, 45, 90, 135])
def test_symmetric_direct_channels_preserve_wpe_and_direction(positions, bearing, cuda):
    from isaac_audio_sensors.core.plugins._multisource_sparse import (
        WpeSparseCovariance,
        _dereverberate,
    )

    positions = np.asarray(positions)
    azimuth = np.radians(bearing)
    direction = np.array([np.cos(azimuth), np.sin(azimuth), 0])
    distances = np.linalg.norm(3 * direction - positions, axis=1)
    emitted = np.random.default_rng(77101).normal(0, 0.1, 16000)
    samples = np.array(
        [
            np.interp(
                np.arange(12000) + 1000 - distance * 16000 / 343,
                np.arange(len(emitted)),
                emitted,
            )
            / (4 * np.pi * distance)
            for distance in distances
        ],
        dtype=np.float32,
    )
    expected_pcm = _dereverberate(samples, 16000)
    actual_pcm = (
        dereverberate(torch.tensor(samples[None], device=cuda))[0].cpu().numpy()
    )
    assert np.isfinite(actual_pcm).all()
    assert (
        np.linalg.norm(actual_pcm - expected_pcm) / np.linalg.norm(expected_pcm) < 1e-4
    )
    expected, _ = WpeSparseCovariance().localize(samples, positions, 16000)
    model = TorchEventLocalizer(positions, device=cuda)
    found, mask = model.localize(torch.tensor(samples[None], device=cuda))
    actual = found[0, mask[0]].cpu().numpy()
    assert len(actual) == len(expected) == 1
    assert actual[0] @ direction > np.cos(np.radians(5))
    assert np.linalg.norm(actual[0] - expected[0]) < 0.002


@pytest.mark.parametrize("seed", [2, 10])
def test_equal_peak_plateaus_preserve_events_across_precision_and_device(seed, cuda):
    from isaac_audio_sensors.core.plugins._multisource_sparse import (
        GroupSparseCovariance,
        direction_grid,
    )

    positions = np.asarray(LAYOUTS[2])
    scalar = GroupSparseCovariance()
    vectors, near = direction_grid(True)
    rng = np.random.default_rng(seed)
    histogram = np.zeros(len(vectors), dtype=np.float32)
    # Sparse support creates equal neighborhood sums away from the threshold.
    histogram[rng.choice(len(vectors), 30, replace=False)] = rng.uniform(
        0.005, 0.05, 30
    )
    expected, _ = scalar.events(vectors, histogram.astype(np.float64), near, {})
    actual, _ = scalar.events(vectors, histogram, near, {})
    np.testing.assert_allclose(actual, expected, atol=1e-12, rtol=0)
    model = TorchEventLocalizer(positions, device=cuda)
    found, mask = model._events(torch.tensor(histogram[None], device=cuda))
    actual = found[0, mask[0]].cpu().numpy()
    assert len(actual) == len(expected)
    distances = np.linalg.norm(actual[:, None] - expected, axis=-1)
    assert distances.min(axis=0).max() < 1e-12
    assert distances.min(axis=1).max() < 1e-12


@pytest.mark.parametrize("positions", LAYOUTS)
def test_cuda_localizer_matches_scalar_mixtures(positions, cuda):
    from isaac_audio_sensors.core.plugins._multisource_sparse import WpeSparseCovariance

    values = np.stack([mixture(positions, count) for count in (0, 1, 2)])
    localizer = TorchEventLocalizer(np.array(positions), device=cuda)
    directions, mask = localizer.localize(torch.tensor(values, device=cuda))
    for index, samples in enumerate(values):
        expected, _ = WpeSparseCovariance().localize(
            samples.astype(float), np.array(positions), 16000
        )
        actual = directions[index, mask[index]].cpu().numpy()
        assert len(actual) == len(expected)
        if len(actual):
            errors = np.degrees(np.arccos(np.clip(actual @ expected.T, -1, 1)))
            # Float32 spatial fitting and output vectors retain sub-grid agreement.
            assert errors.min(axis=0).max() < 0.1
    permutation = torch.tensor([2, 0, 1], device=cuda)
    shuffled, shuffled_mask = localizer.localize(
        torch.tensor(values, device=cuda)[permutation]
    )
    torch.testing.assert_close(mask[permutation], shuffled_mask)
    torch.testing.assert_close(
        directions[permutation][shuffled_mask],
        shuffled[shuffled_mask],
        atol=1e-5,
        rtol=1e-4,
    )
    alone, valid = localizer.localize(torch.tensor(values[2:3], device=cuda))
    torch.testing.assert_close(
        directions[2, mask[2]], alone[0, valid[0]], atol=1e-5, rtol=1e-4
    )


@pytest.mark.parametrize("capacity", [1, 3])
@pytest.mark.parametrize("context_s,wpe", [(0.15, False), (0.25, True), (0.75, True)])
def test_cuda_bearing_order_and_truncation_match_core(cuda, capacity, context_s, wpe):
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    positions = np.asarray(LAYOUTS[1])
    angle = np.radians(60)
    rotation = np.array(
        [
            [np.cos(angle), -np.sin(angle), 0],
            [np.sin(angle), np.cos(angle), 0],
            [0, 0, 1],
        ]
    )
    samples = mixture(positions @ rotation.T)
    events, _ = MaintainedEventLocalizer(
        context_duration_s=context_s, dereverberation_enabled=wpe
    ).localize(samples, positions, 16000)
    expected = sorted(event.estimated_bearing_deg for event in events)
    assert len(expected) == 2 and expected[0] < 180 < expected[1]
    p = TorchPerception(
        num_envs=1,
        positions=positions,
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=capacity,
        max_doa_candidates=2,
        device=cuda,
        localization_context_s=context_s,
        localization_dereverberation=wpe,
    )
    ids = torch.tensor([0], device=cuda)
    p.ingest(
        ids,
        torch.tensor(samples[None], device=cuda),
        torch.tensor([12000], device=cuda),
    )
    data = p.observations(ids)
    actual = data.bearing_deg[0, data.bearing_deg_mask[0]].cpu().numpy()
    np.testing.assert_allclose(actual, expected[:capacity], atol=0.1, rtol=0)
    assert int(data.observations_truncated[0]) == max(0, len(expected) - capacity)


def test_raised_correlated_channels_preserve_reference_events(cuda):
    from isaac_audio_sensors.core.plugins._multisource_sparse import WpeSparseCovariance

    # Nearby channels make WPE ill-conditioned with independent emitters.
    rng = np.random.default_rng(72)
    azimuth = rng.uniform(-np.pi, np.pi, 4096)
    radius = rng.uniform(1.5, 3, 4096)
    height = radius * np.tan(rng.uniform(-np.pi / 6, np.pi / 6, 4096))
    rng = np.random.default_rng(350)
    assets = rng.normal(0, 0.08, (2, 32000)).astype(np.float32)
    positions = np.asarray(LAYOUTS[2], dtype=np.float32)
    values = []
    times = np.arange(13600, 25600) / 16000
    for index in (9, 12, 46, 62):
        x, y = radius[index] * np.array(
            [np.cos(azimuth[index]), np.sin(azimuth[index])]
        )
        sources = np.array(
            [[x, y, height[index]], [-y, x, height[index]]], dtype=np.float32
        )
        samples = np.zeros((5, 12000), dtype=np.float32)
        for source, asset in zip(sources, assets, strict=True):
            distance = np.linalg.norm(source - positions, axis=1)
            for channel, d in enumerate(distance):
                samples[channel] += np.interp(
                    (times - float(d / np.float32(343))) * 16000,
                    np.arange(len(asset)),
                    asset,
                ).astype(np.float32) / (4 * np.pi * d)
        values.append(samples)
    localizer = TorchEventLocalizer(positions, device=cuda)
    vectors, mask = localizer.localize(torch.tensor(np.stack(values), device=cuda))
    for row, samples in enumerate(values):
        expected, _ = WpeSparseCovariance().localize(
            samples.astype(float), positions, 16000
        )
        actual = vectors[row, mask[row]].cpu().numpy()
        assert len(actual) == len(expected)
        errors = np.degrees(np.arccos(np.clip(actual @ expected.T, -1, 1)))
        assert errors.min(axis=0).max() < 0.5


@pytest.mark.parametrize("block_size", [267, 800, 1600])
def test_cuda_activity_matches_auditok_tokens(cuda, block_size):
    from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
    from isaac_audio_sensors.lab._torch_perception import activity

    rng = np.random.default_rng(18)
    # Include isolated short activity, tolerated gaps, tails and channel-any energy.
    signals = rng.choice([0.0, 0.1], size=(24, 2, 12))
    signals = np.repeat(signals, 800, axis=-1).astype(np.float32)
    detectors = [AuditokActivityDetector(energy_threshold_dbfs=-40) for _ in signals]
    history = torch.zeros((24, 2, 16000), device=cuda)
    for start in range(0, signals.shape[-1], block_size):
        block = signals[..., start : start + block_size]
        n = block.shape[-1]
        history = torch.cat(
            [history[..., n:], torch.tensor(block, device=cuda)], dim=-1
        )
        actual = activity(
            history,
            torch.full((24,), start + n, device=cuda),
            torch.full((24,), start, device=cuda),
            -40,
        )
        expected = [
            detector.detect(samples, 16000).active
            for detector, samples in zip(detectors, block, strict=True)
        ]
        assert actual.tolist() == expected


@pytest.mark.parametrize("capacity", [0, 1, 3])
@pytest.mark.parametrize(
    "context_s,wpe,coherence",
    [(0.15, False, None), (0.25, True, None), (0.75, True, None), (0.2, False, 0.98)],
)
def test_perception_partial_reset_and_capacity(
    cuda, capacity, context_s, wpe, coherence
):
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    p = TorchPerception(
        num_envs=2,
        positions=LAYOUTS[1],
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=capacity,
        max_doa_candidates=2,
        device=cuda,
        localization_context_s=context_s,
        localization_dereverberation=wpe,
        localization_spatial_coherence=coherence,
    )
    signal = (
        mixture(LAYOUTS[1]) if coherence is None else separated_band_voices(LAYOUTS[1])
    )
    samples = torch.tensor(np.stack([signal] * 2), device=cuda)
    ids = torch.arange(2, device=cuda)
    for start in range(0, 12000, 1600):
        values = samples[..., start : start + 1600]
        p.ingest(ids, values, torch.full((2,), values.shape[-1], device=cuda))
        result = p.observations(ids)
        if start + values.shape[-1] < round(context_s * 16000):
            assert not result.observation_mask.any()
    assert (result.observation_mask.sum(dim=1) == min(2, capacity)).all()
    assert (result.observations_truncated == max(0, 2 - capacity)).all()
    assert not result.bearing_confidence_mask.any()
    untouched = p.history[0].clone()
    p.reset(ids[1:])
    torch.testing.assert_close(p.history[0], untouched)
    assert p.samples.tolist() == [12000, 0]
    result = p.observations(ids)
    assert result.observation_mask.sum(dim=1).tolist() == [min(2, capacity), 0]


@pytest.mark.parametrize(
    "dynamic,stereo", [(False, False), (True, False), (True, True)]
)
def test_entity_received_pcm_matches_core_and_partial_reset(
    cuda, tmp_path, monkeypatch, dynamic, stereo
):
    from types import SimpleNamespace

    import soundfile as sf

    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.core.backends.analytic import AnalyticAcoustics
    from isaac_audio_sensors.core.types import (
        AudioSceneSnapshot,
        AudioSourceSpec,
        AudioTimeWindow,
        MicrophoneArraySpec,
        MicrophoneSpec,
    )
    from isaac_audio_sensors.lab._entity_audio import EntityAudioBackend
    from isaac_audio_sensors.lab.entity_binding import (
        EntityBinding,
        EntityBindingCfg,
        SourceEntityCfg,
    )

    monkeypatch.chdir(tmp_path)
    sf.write(
        "sound.wav",
        np.random.default_rng(2).normal(0, 0.1, 4500),
        16000,
        subtype="FLOAT",
    )
    robot = torch.zeros((2, 13), device=cuda)
    robot[:, 3] = 1
    source_state = robot.clone()
    source_state[:, :3] = torch.tensor([[1.5, 0.5, 0], [0, 2, 0]], device=cuda)
    scene = {
        name: SimpleNamespace(data=SimpleNamespace(root_state_w=state))
        for name, state in (("robot", robot), ("speaker", source_state))
    }
    microphones = tuple(
        MicrophoneSpec(mic_id=str(i), relative_position_m=p)
        for i, p in enumerate(LAYOUTS[1][:2] if stereo else LAYOUTS[1])
    )
    environment = free_field_environment(environment_id="test")
    binding = EntityBinding(
        scene,
        EntityBindingCfg(
            environment=environment,
            microphones=microphones,
            source_entities=(
                SourceEntityCfg(
                    entity_name="speaker",
                    audio_asset_path="sound.wav",
                    start_time_s=0.05,
                    duration_s=0.5,
                    loop_count=1,
                ),
            ),
        ),
    )
    cfg = SimpleNamespace(
        speed_of_sound_mps=343,
        localization_context_s=0.2 if dynamic else 0.75,
        localization_dereverberation=not dynamic,
        localization_spatial_coherence=0.98 if dynamic else None,
        localization_peak_contrast=dynamic,
        localization_dynamic=dynamic,
        localization_adaptive=stereo,
        update_period=0.1,
        energy_threshold_dbfs=-60,
        doa_enabled=dynamic,
        max_observations=1,
        max_doa_candidates=2,
    )
    from isaac_audio_sensors.lab.waveform import AudioReader, _AudioHistory

    gpu = EntityAudioBackend(binding, cfg)
    history = _AudioHistory(gpu, 800)
    reader = AudioReader(history)
    slow = AudioReader(history)
    assert not reader.read().channel_validity.any()
    with pytest.raises(ValueError, match="max_samples"):
        reader.read(801)
    array = MicrophoneArraySpec(
        array_id="a",
        prim_path="/a",
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        sample_rate_hz=16000,
        microphones=microphones,
    )
    snapshot = AudioSceneSnapshot(
        stage_id="test",
        arrays=(array,),
        environment=environment,
        sources=(
            AudioSourceSpec(
                source_id="s",
                prim_path="/s",
                class_label="Sound",
                audio_asset_path="sound.wav",
                position_world=(1.5, 0.5, 0),
                orientation_world_quat=(0, 0, 0, 1),
                start_time_s=0.05,
                duration_s=0.5,
                gain_db=0,
                loop_count=1,
            ),
        ),
    )
    core = AnalyticAcoustics()
    previous = 0
    times = torch.zeros(2, dtype=torch.float64, device=cuda)
    for tick in range(40):
        times += 1 / 60
        gpu.acquire(times)
        end = int(gpu.cursor[0])
        block = core.propagate(
            snapshot,
            "a",
            AudioTimeWindow(
                start_time_s=previous / 16000, end_time_s=end / 16000, frame_index=tick
            ),
        )
        actual = gpu.perception.history[0, :, -(end - previous) :].cpu().numpy()
        np.testing.assert_allclose(actual, block.samples, rtol=2e-4, atol=2e-7)
        delivered = reader.read(267)
        n = end - previous
        assert delivered.microphone_ids == block.microphone_ids
        assert delivered.samples.device == gpu.perception.history.device
        assert delivered.valid_samples.tolist() == [n, n]
        assert delivered.start_sample.tolist() == [previous, previous]
        assert delivered.channel_validity.all() and delivered.fresh.all()
        assert not delivered.lost_samples.any()
        assert not delivered.samples[:, :, n:].any()
        np.testing.assert_array_equal(delivered.samples[0, :, :n].cpu(), actual)
        if tick == 5:
            first = slow.read(200)
            assert first.overflow_samples.tolist() == [800, 800]
            assert first.lost_samples.tolist() == [800, 800]
            assert first.discontinuity.all()
            tail = slow.read()
            assert tail.start_sample.tolist() == [1000, 1000]
            assert not tail.discontinuity.any()
            saved = history.read()
            assert saved.fresh is None
            assert torch.equal(
                saved.samples, torch.cat([first.samples, tail.samples[:, :, :600]], -1)
            )
            first.samples.zero_()
            tail.end_sample.zero_()
            assert torch.equal(saved.samples, history.read().samples)
            assert not slow.read().fresh.any()
            original = saved.samples.clone()
        previous = end
        if dynamic and tick == 17:
            obs = gpu.perception.observations(gpu.ids)
            if stereo:
                assert obs.ambiguity_mask.all() and not obs.bearing_deg_mask.any()
                assert obs.candidate_bearing_deg_mask.all()
                assert (
                    obs.bearing_confidence_mask.all()
                    and not obs.bearing_confidence.any()
                )
            else:
                assert obs.bearing_deg_mask.all()
    assert torch.equal(saved.samples, original)
    retained = gpu.perception.history[0].clone()
    history.reset(gpu.ids[1:])
    gpu.reset(torch.tensor([1], device=cuda))
    torch.testing.assert_close(gpu.perception.history[0], retained)
    assert gpu.cursor[1] == 0
    reset = reader.read()
    assert reset.episode_id.tolist() == [0, 1]
    assert reset.discontinuity.tolist() == [False, True]
    assert not reset.fresh.any()
    assert not history.read().samples[1].any()
    assert torch.equal(saved.samples, original)
    times[1] = 0
    times += 0.2
    gpu.acquire(times)
    assert gpu.perception.discontinuity.all()
    assert not gpu.perception.history.any()
    assert not gpu.perception.observations(gpu.ids).observation_mask.any()
    times += 1 / 60
    gpu.acquire(times)
    assert not gpu.perception.discontinuity.any()
    assert gpu.discontinuity_count.tolist() == [1, 1]
    recovered = reader.read()
    assert recovered.discontinuity.all()
    assert recovered.lost_samples.tolist() == [3200, 3200]
    assert not recovered.overflow_samples.any()
    assert not reader.read().discontinuity.any()
    gpu.reset(torch.tensor([1], device=cuda))
    assert gpu.discontinuity_count.tolist() == [1, 0]


@pytest.mark.parametrize("threshold", [-1e6, 1e6])
def test_activity_extreme_finite_thresholds_match_reference(cuda, threshold):
    from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
    from isaac_audio_sensors.lab._torch_perception import activity

    values = np.zeros((2, 1600), dtype=np.float32)
    history = torch.zeros((1, 2, 16000), device=cuda)
    actual = activity(
        history,
        torch.tensor([1600], device=cuda),
        torch.tensor([0], device=cuda),
        threshold,
    )
    expected = AuditokActivityDetector(energy_threshold_dbfs=threshold).detect(
        values, 16000
    )
    assert bool(actual[0]) == expected.active


@pytest.mark.parametrize("peak", [25, 63])
def test_centroid_grid_boundaries_match_scalar_reduction(cuda, peak):
    from isaac_audio_sensors.core.plugins._multisource_sparse import (
        GroupSparseCovariance,
        direction_grid,
    )
    from isaac_audio_sensors.lab._torch_localizer import TorchEventLocalizer

    positions = LAYOUTS[1]
    scalar = GroupSparseCovariance()
    vectors, near = direction_grid(False)
    histogram = np.zeros(len(vectors))
    histogram[(np.arange(peak - 2, peak + 3) % len(vectors))] = [
        0.03,
        0.04,
        0.1,
        0.04,
        0.03,
    ]
    expected, _ = scalar.events(vectors, histogram, near, {})
    localizer = TorchEventLocalizer(
        positions,
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
    )
    directions, mask = localizer._events(torch.tensor(histogram[None], device=cuda))
    actual = directions[0, mask[0]].cpu().numpy()
    assert len(actual) == len(expected)
    np.testing.assert_allclose(actual, expected, atol=1e-12, rtol=0)


def test_captured_single_array_solver_preserves_eager_result_and_replaces_input(cuda):
    from isaac_audio_sensors.lab._torch_localizer import TorchEventLocalizer

    localizer = TorchEventLocalizer(
        LAYOUTS[1],
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
    )
    signal = separated_band_voices(LAYOUTS[1])[..., -3200:]
    assert localizer._solver_graph is not None
    graph = localizer._solver_graph
    for values in (signal, np.zeros_like(signal), signal * 0.01):
        samples = torch.tensor(values[None], device=cuda, dtype=torch.float64)
        actual = localizer._fit(samples).clone()
        localizer._solver_graph = None
        expected = localizer._fit(samples)
        localizer._solver_graph = graph
        torch.testing.assert_close(actual, expected, rtol=0, atol=0)


def test_adaptive_planar_solver_preserves_sparse_and_empty_fits(cuda):
    localizer = TorchEventLocalizer(
        LAYOUTS[1],
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
        dynamic=True,
    )
    localizer.prepare_adaptive_capture()
    if localizer._planar_solve is None:
        pytest.skip("CUDA fusion unavailable on this device")
    dictionary, correction, _, _, _ = localizer._solver_inputs
    for counts in ((48,), (48, 1, 17, 0)):
        used = torch.tensor(counts, device=cuda)
        valid = torch.arange(48, device=cuda)[None] < used[:, None]
        observed = dictionary[..., 9] * valid[..., None]
        inputs = (
            dictionary.expand(len(counts), -1, -1, -1),
            correction.expand(len(counts), -1, -1, -1),
            observed,
            valid,
            used,
        )
        expected = localizer._solve(*inputs)
        result = localizer._planar_solve(*inputs)
        torch.testing.assert_close(result, expected, rtol=1e-5, atol=2e-6)
        assert not result[~valid].any()


def test_peak_exclusion_matches_scalar_at_exact_grid_separation(cuda):
    from isaac_audio_sensors.core.plugins._multisource_sparse import (
        direction_grid,
    )

    positions = np.array(LAYOUTS[1])
    vectors, _ = direction_grid(False)
    model = TorchEventLocalizer(
        positions, device=cuda, context_duration_s=0.2, dereverberation_enabled=False
    )
    limit = np.cos(np.radians(20))
    expected = [[a @ b >= limit for b in vectors] for a in vectors]
    np.testing.assert_array_equal(model.exclusion.cpu().numpy(), expected)


def test_peak_contrast_batch_isolation_and_replay(cuda):
    from examples.core.overlapping_sources import (
        POSITIONS,
        fading_or_stopped,
        microphone_signals,
        reflected_voices,
        shared_spectrum,
        soft_return_or_stop,
    )
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    settings = dict(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
    )
    localizer = TorchEventLocalizer(POSITIONS, device=cuda, **settings)
    scalar = MaintainedEventLocalizer(**settings)
    signals = np.stack(
        [
            microphone_signals(0),
            microphone_signals(1, 0.2),
            microphone_signals(),
            microphone_signals(3, 0.2),
            separated_band_voices(POSITIONS)[:, -3200:],
            microphone_signals(1),
            microphone_signals(reflection=0.2, second_gain=0.1, second_high=1600),
            microphone_signals(second_gain=0.1, second_high=1600),
            shared_spectrum(),
            shared_spectrum(echo=True),
            *reflected_voices(),
            *fading_or_stopped(),
            *soft_return_or_stop(),
        ]
    )
    samples = torch.tensor(signals, device=cuda)
    vectors, mask = localizer.localize(samples)
    assert mask.sum(-1).tolist() == [0, 1, 2, 3, 2, 1, 2, 2, 2, 1, 1, 2, 2, 1, 2, 1]
    for i, signal in enumerate(signals):
        events, _ = scalar.localize(signal, POSITIONS, 16000)
        valid = vectors[i, mask[i]]
        angles = np.radians([event.estimated_bearing_deg for event in events])
        expected = np.column_stack(
            [np.cos(angles), np.sin(angles), np.zeros_like(angles)]
        )
        errors = np.degrees(np.arccos(np.clip(valid.cpu().numpy() @ expected.T, -1, 1)))
        assert len(valid) == len(events)
        if len(valid):
            assert errors.min(axis=0).max() < 0.1
        alone, selected = localizer.localize(samples[i : i + 1])
        torch.testing.assert_close(valid, alone[0, selected[0]], atol=1e-5, rtol=1e-4)


def test_dynamic_localization_deferred_read_and_partial_reset(cuda):
    from examples.core.dynamic_localization import POSITIONS, received_samples
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    pipeline = TorchPerception(
        num_envs=2,
        positions=POSITIONS,
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=2,
        max_doa_candidates=2,
        device=cuda,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
    )
    ids = torch.arange(2, device=cuda)
    stopped = received_samples(0)
    stopped[:, 1600:] = 0
    x = torch.tensor(np.stack([received_samples(300), stopped]), device=cuda)
    count = torch.full((2,), 1600, device=cuda)
    for block in x.split(1600, dim=-1):
        pipeline.ingest(ids, block, count)
    result = pipeline.observations(ids)
    assert pipeline.active.tolist() == [True, True]
    assert result.observation_mask.sum(-1).tolist() == [1, 0]
    assert result.bearing_deg[0, 0].item() == pytest.approx(320, abs=12)
    assert torch.equal(result.bearing_deg_mask, result.observation_mask)
    pipeline.reset(ids[1:])
    pipeline.ingest(ids[1:], x[:1, :, :1600], count[:1])
    repeated = pipeline.observations(ids)
    assert pipeline.last_processed.tolist() == [3200, 1600]
    assert torch.equal(result.bearing_deg, repeated.bearing_deg)
    assert torch.equal(result.observation_mask, repeated.observation_mask)

    # Only the first row has a spatially coherent arrival. A repeated read
    # preserves its decision even if the other row restarts on the same cue.
    pipeline.reset(ids)
    cue = received_samples(0)
    cue[:, :-480] = 0
    spike = cue.copy()
    spike[1:] = 0
    values = torch.tensor(np.stack([cue, spike]), device=cuda)
    for block in values.split(1600, dim=-1):
        pipeline.ingest(ids, block, count)
        response = pipeline.observations(ids)
    assert pipeline.active.tolist() == [True, False]
    assert response.observation_mask.sum(-1).tolist() == [1, 0]
    assert response.bearing_deg[0, 0].item() == pytest.approx(20, abs=3)
    pipeline.reset(ids[1:])
    pipeline.ingest(ids[1:], values[:1, :, -1600:], count[:1])
    repeated = pipeline.observations(ids)
    assert pipeline.active.tolist() == [True, False]
    assert torch.equal(response.bearing_deg, repeated.bearing_deg)
    assert torch.equal(response.observation_mask, repeated.observation_mask)


@pytest.mark.parametrize("positions", [LAYOUTS[1][:2], LAYOUTS[1], LAYOUTS[2]])
def test_adaptive_localization_cuda_masks_and_partial_reset(cuda, positions):
    from isaac_audio_sensors.lab._torch_perception import TorchPerception
    from tests.helpers import adaptive_estimator

    settings = dict(
        positions=positions,
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=2,
        max_doa_candidates=1,
        device=cuda,
        window_samples=800,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
        localization_adaptive=True,
    )
    p = TorchPerception(num_envs=2, **settings)
    rng = np.random.default_rng(14)
    times = np.arange(4000)
    signal = rng.normal(size=4020)
    x = np.array(
        [
            np.interp(
                times + 10 + 16000 * offset[0] / 343, np.arange(len(signal)), signal
            )
            for offset in positions
        ],
        dtype=np.float32,
    )
    ids = torch.arange(2, device=cuda)
    tensor = torch.tensor(np.stack([x, np.zeros_like(x)]), device=cuda)
    count = torch.full((2,), 800, device=cuda)
    for i, block in enumerate(tensor.split(800, dim=-1), 1):
        p.ingest(ids, block, count)
        fields = p.observations(ids)
        if i * 800 < p.localizer.context_samples:
            assert not fields.observation_mask.any()
    assert fields.observation_mask.sum(-1).tolist() == [1, 0]
    assert torch.equal(fields.bearing_confidence_mask, fields.observation_mask)
    assert not fields.detection_score_mask.any()
    (event,), diag = adaptive_estimator().localize(x, np.array(positions), 16000)
    assert diag["adaptive"] and diag["dynamic"]
    assert fields.bearing_confidence[0, 0].item() == pytest.approx(
        event.bearing_confidence, abs=1e-4
    )
    if len(positions) == 2:
        assert fields.ambiguity_mask[0, 0] and not fields.bearing_deg_mask.any()
        assert (
            fields.candidate_bearing_deg_mask[0, 0, 0]
            and fields.candidate_bearings_truncated[0, 0] == 1
        )
        assert fields.candidate_bearing_deg[0, 0, 0].item() == pytest.approx(
            event.candidate_bearing_deg[0], abs=0.01
        )
    else:
        assert bool(fields.elevation_deg_mask[0, 0]) == (len(positions) == 5)
        assert fields.bearing_deg_mask[0, 0] and not fields.ambiguity_mask.any()
    p.reset(ids[1:])
    repeated = p.observations(ids)
    assert p.samples.tolist() == [4000, 0]
    for field in fields.__dataclass_fields__:
        assert torch.equal(getattr(fields, field), getattr(repeated, field))

    if len(positions) == 4:
        # Compare the single and batched graphs across changes to the
        # ready rows. Replaying must never mutate earlier observations.
        assert p._adaptive_graph is not None
        live = TorchPerception(num_envs=1, **settings)
        assert live._adaptive_graph is not None
        for values in (tensor, tensor.flip(1)):
            live.reset(ids[:1])
            p.reset(ids)
            for block in values.split(800, dim=-1):
                p.ingest(ids, block, count)
                live.ingest(ids[:1], block[:1], count[:1])
                expected = p.observations(ids)
                observed = live.observations(ids[:1])
                for field in observed.__dataclass_fields__:
                    torch.testing.assert_close(
                        getattr(observed, field), getattr(expected, field)[:1]
                    )
            if values is tensor:
                first = observed
        assert abs((first.bearing_deg[0, 0].item() + 180) % 360 - 180) < 1
        assert observed.bearing_deg[0, 0].item() != first.bearing_deg[0, 0].item()


@pytest.mark.parametrize(("window", "short"), [(533, 533), (267, 266)])
def test_adaptive_fractional_read_uses_each_environments_actual_samples(
    cuda, window, short
):
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    pipeline = TorchPerception(
        num_envs=2,
        positions=LAYOUTS[1],
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=2,
        max_doa_candidates=2,
        device=cuda,
        window_samples=window,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
        localization_adaptive=True,
    )
    ids = torch.arange(2, device=cuda)
    # A crossing in the last sample belongs only to the longer row.
    # The next read must not reuse that sample or the other row's padding.
    data = torch.zeros(2, 4, short + 1, device=cuda)
    data[:, :, -1] = 0.02
    counts = torch.tensor([short, short + 1], device=cuda)
    pipeline.ingest(ids, data, counts)
    assert not pipeline.observations(ids).observation_mask.any()
    assert pipeline.active.tolist() == [False, True]
    pipeline.ingest(ids, data.zero_(), counts.flip(0))
    pipeline.observations(ids)
    assert pipeline.active.tolist() == [False, False]
    assert pipeline.samples.tolist() == [2 * short + 1] * 2


@pytest.mark.parametrize("postfilter", [False, True])
def test_adaptive_waveform_suppression_matches_numpy_across_environments(
    cuda, postfilter
):
    from isaac_audio_sensors.core.beamforming import suppress_planar_direction

    samples = np.pad(mixture(LAYOUTS[1]), ((0, 0), (800, 0)))
    recordings = np.stack([samples, samples[:, ::-1], np.zeros_like(samples)])
    angles = [20, 100, -180]
    result = suppress_planar_direction(
        torch.tensor(recordings, device=cuda), LAYOUTS[1], angles, postfilter=postfilter
    )
    assert result.is_cuda and result.shape == (3, 1600)
    for i, (x, angle) in enumerate(zip(recordings, angles, strict=True)):
        ref = suppress_planar_direction(x, LAYOUTS[1], angle, postfilter=postfilter)
        np.testing.assert_allclose(result[i].cpu().numpy(), ref, atol=1e-8)


@pytest.mark.parametrize(
    ("window", "stride", "tick"), [(267, 1, 4), (533, 2, 8), (533, 2, 7)]
)
def test_deferred_fractional_window_excludes_previous_final_sample(
    cuda, window, stride, tick
):
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    p = TorchPerception(
        num_envs=2,
        positions=LAYOUTS[1],
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=2,
        max_doa_candidates=2,
        device=cuda,
        window_samples=window,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
        localization_adaptive=True,
    )
    ids = torch.arange(2, device=cuda)
    # Skip observations and land on a short window, including an odd tick.
    start, end = (tick - stride) * 16000 // 60, tick * 16000 // 60
    block = torch.zeros(2, 4, end, device=cuda)
    block[0, :, start - 1] = 0.02
    block[1, :, start] = 0.02
    p.ingest(ids, block, torch.full_like(ids, end))
    p.observations(ids)
    assert p.active.tolist() == [False, True]


def test_rotating_tone_uses_only_relative_yaw_and_continuous_pcm(cuda):
    from isaac_audio_sensors.lab._torch_perception import (
        TorchPerception,
        _rotating_tone,
    )

    positions = LAYOUTS[1]
    p = TorchPerception(
        num_envs=2,
        positions=positions,
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=2,
        max_doa_candidates=1,
        device=cuda,
        window_samples=800,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
        localization_adaptive=True,
        localization_yaw_compensation=True,
    )
    ids = torch.arange(2, device=cuda)
    counts = torch.full_like(ids, 400)
    offsets = torch.tensor(positions, device=cuda)
    times = torch.arange(400, device=cuda) / 16000
    # The same acoustic motion in two world frames, crossing the yaw wrap.
    for i in range(20):
        az = np.deg2rad(95 - 5 * i)
        delay = (offsets[:, 0] * np.cos(az) + offsets[:, 1] * np.sin(az)) / 343
        tone = (2 * np.pi * 800 * (times + delay[:, None])).sin().expand(2, -1, -1)
        half = torch.deg2rad(ids.float() * 150 + i * 5) / 2
        q = torch.zeros(2, 4, device=cuda)
        q[:, 2], q[:, 3] = half.sin(), half.cos()
        if i % 2:
            q[1].neg_()
        p.ingest(ids, tone, counts, array_quats_xyzw=q)

    # The 500 ms tone is ready before the longer speech history.
    assert torch.isnan(p.yaw_history[:, :-8000]).all()
    assert torch.isfinite(p.yaw_history[:, -8000:]).all()

    def estimate():
        return _rotating_tone(
            p.history.double(), p.yaw_history, p.localizer, p.short_window
        )

    ray, valid = estimate()
    assert valid.all()
    torch.testing.assert_close(
        ray,
        torch.tensor([[1.0, 0.0, 0.0]], dtype=ray.dtype, device=cuda).expand_as(ray),
        atol=1e-5,
        rtol=0,
    )
    output = p.observations(ids)
    assert output.bearing_deg_mask[:, 0].all()
    assert ((output.bearing_deg[:, 0] + 180) % 360 - 180).abs().max() < 0.01
    p.reset(ids[:1])
    assert estimate()[1].tolist() == [False, True]
    assert torch.isnan(p.yaw_history[0]).all()
    # One 60 Hz tilted block can fit entirely between two 25 ms centers.
    # It must still break the track after the receiver returns to level.
    saved = p.yaw_history[1, -534:-267].clone()
    p.yaw_history[1, -534:-267] = torch.nan
    assert not estimate()[1].any()
    p.yaw_history[1, -534:-267] = saved
    # A tilted receiver interrupts the level-array fit.
    q[1] = torch.tensor([1.0, 0.0, 0.0, 0.0], device=cuda)
    p.ingest(ids, tone, counts, array_quats_xyzw=q)
    assert not estimate()[1].any()

    # A sharp direct onset precedes a stronger reflected line. Only the
    # level receiver may use that onset, rotated into its current frame.
    p.reset(ids)
    for i in range(20):
        az = np.deg2rad(95 - 5 * i)
        q[:, 2], q[:, 3] = np.sin(-az / 2), np.cos(-az / 2)
        delay = (offsets[:, 0] * np.cos(az) + offsets[:, 1] * np.sin(az)) / 343
        direct = (2 * np.pi * 800 * (times + delay[:, None])).sin()
        echo = (offsets[:, 0] * np.cos(az + 1) + offsets[:, 1] * np.sin(az + 1)) / 343
        reflected = (2 * np.pi * 800 * (times + echo[:, None])).sin()
        block = 1e-4 * reflected if i < 4 else direct
        if i > 4:
            block = block + 3 * reflected
        p.ingest(ids, block.expand(2, -1, -1), counts, array_quats_xyzw=q)
    ray, valid = estimate()
    assert valid.tolist() == [True, False]
    assert ray[0, 0] > np.cos(np.deg2rad(6))


def test_captured_planar_peak_order_matches_eager(cuda):
    localizer = TorchEventLocalizer(
        LAYOUTS[1],
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
        dynamic=True,
    )
    localizer.prepare_adaptive_capture()
    if localizer._planar_solve is None:
        pytest.skip("CUDA fusion unavailable on this device")
    # Empty, ties around the seam, repeated neighbors and perturbed fits.
    histogram = torch.rand(32, 72, generator=torch.Generator().manual_seed(5)).to(cuda)
    histogram[:3] = 0
    histogram[1, [0, 1, 4, 7, 65, 71]] = 10
    histogram[2, ::4] = 10
    expected, mask = localizer._events(histogram)
    graph = torch.cuda.CUDAGraph()
    with torch.cuda.graph(graph):
        actual, found = localizer._events(histogram)
    graph.replay()
    assert torch.equal(found, mask)
    torch.testing.assert_close(actual[mask], expected[mask], rtol=1e-12, atol=1e-12)


def test_adaptive_cuda_reuses_workspace_across_partial_chunks(cuda):
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    settings = dict(
        positions=LAYOUTS[1],
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=2,
        max_doa_candidates=2,
        device=cuda,
        window_samples=267,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
        localization_adaptive=True,
        localization_yaw_compensation=True,
    )
    batch = TorchPerception(num_envs=35, **settings)
    solo = TorchPerception(num_envs=1, **settings)
    assert batch._adaptive_graph is not None and len(batch._adaptive_input) < 35
    ids = torch.arange(35, device=cuda)
    audio = torch.tensor(mixture(LAYOUTS[1], 1)[:, :4000], device=cuda)
    audio = audio.expand(35, -1, -1).clone()
    audio[-1] = audio[-1].flip(0)
    audio[3] = 0
    q = torch.tensor([0.0, 0.0, 0.0, 1.0], device=cuda).expand(35, -1)
    for group, values in ((batch, audio), (solo, audio[-1:])):
        group.ingest(
            ids[: len(values)],
            values,
            torch.full((len(values),), 4000, device=cuda),
            array_quats_xyzw=q[: len(values)],
        )
    reference = solo.observations(ids[:1])
    assert reference.observation_mask.any()
    for reset in (ids[:0], ids[:20]):
        if len(reset):
            batch.reset(reset)
        result = batch.observations(ids)
        assert not result.observation_mask[3].any()
        assert not result.observation_mask[reset].any()
        for key in result.__dataclass_fields__:
            torch.testing.assert_close(
                getattr(result, key)[-1:], getattr(reference, key)
            )


def test_planar_projection_matches_dense_power_and_first_peak(cuda):
    from isaac_audio_sensors.lab._torch_localizer import TorchEventLocalizer

    localizer = TorchEventLocalizer(
        np.array(LAYOUTS[1]),
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
        dynamic=True,
    )
    localizer.prepare_adaptive_capture()
    if localizer._planar_solve is None:
        pytest.skip("Triton planar solver unavailable")
    from isaac_audio_sensors.lab._planar_solver import plane_waves

    x = torch.tensor(np.random.default_rng(81).normal(size=(3, 4, 3200)), device=cuda)
    x[0].zero_()
    spectrum = localizer._spectrum(x)[0]
    steering = localizer.steering
    # Include exact ties for nonzero waves, across both old steering chunks.
    tied = steering[:, :, :1].expand(-1, -1, 72)
    for grid in (steering, tied):
        power, winner = plane_waves(spectrum, grid)
        response = grid.conj().transpose(-1, -2)[None] @ spectrum.transpose(1, 2)
        reference, expected = response.abs().square().max(dim=-2)
        torch.testing.assert_close(power, reference, atol=1e-9, rtol=1e-12)
        assert torch.equal(winner, expected)

    # Residual projections have a different grid for each listener.
    # Short votes also exercise a partial tile on the time axis.
    for length in (6, 20):
        waves = spectrum[:, :, :80, -length:]
        grids = torch.stack([steering[:80].roll(i * 11, -1) for i in range(len(x))])
        power, winner = plane_waves(waves, grids)
        response = grids.conj().transpose(-1, -2) @ waves.transpose(1, 2)
        reference, expected = response.abs().square().max(dim=-2)
        torch.testing.assert_close(power, reference, atol=1e-9, rtol=1e-12)
        assert torch.equal(winner, expected)


def test_cached_planar_power_matches_independent_dense_scans(cuda):
    from isaac_audio_sensors.lab._torch_localizer import _TransferGrid, paired_response

    localizer = TorchEventLocalizer(
        np.array(LAYOUTS[1]),
        device=cuda,
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
        dynamic=True,
    )
    rng = np.random.default_rng(72)
    grid = localizer.steering[::2]
    shape = (3, 4, 6, len(grid))
    x = torch.tensor(rng.normal(size=shape) + 1j * rng.normal(size=shape), device=cuda)
    x[0].zero_()
    weights = torch.tensor(rng.random((3, 1, 6, len(grid))), device=cuda)
    weights[1, :, ::2] = 0
    for y, actual in zip(
        (x, x * weights), paired_response(x, grid, weights), strict=True
    ):
        beam = torch.einsum("fmg,bmtf->btfg", grid.conj(), y)
        power = 4 * y.abs().square().sum((1, 3))
        expected = beam.abs().square().sum(2) / power[..., None].clamp_min(1e-20)
        torch.testing.assert_close(actual, expected, atol=1e-12, rtol=1e-12)

    # Residual projections must suppress the anchor itself, including a
    # silent row and anchors on either side of the circular grid boundary.
    unit = grid * 0.5
    peaks = torch.tensor([0, 71, 21], device=cuda)
    anchor = unit.permute(2, 0, 1)[peaks]
    waves = x.permute(0, 3, 1, 2)
    covariance = waves @ waves.mH
    energy = waves.abs().square().sum((2, 3))
    norm = 1 - (anchor.conj().unsqueeze(2) @ unit).squeeze(2).abs().square()
    fit = (unit.conj() * (covariance @ unit)).sum(2).real
    fit = torch.where(norm > 1e-12, fit / norm.clamp_min(1e-12), 0)
    expected = fit.clamp_min(0).minimum(energy[..., None]).sum(1)
    actual = _TransferGrid(unit)(peaks, covariance, energy)
    torch.testing.assert_close(actual, expected, atol=1e-9, rtol=1e-12)


def test_partial_array_short_arrival_uses_only_valid_channels(cuda):
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    p = TorchPerception(
        num_envs=3,
        positions=((0, 0.08, 0), (0, -0.08, 0)),
        threshold_dbfs=-60,
        doa_enabled=True,
        max_observations=1,
        max_doa_candidates=2,
        device=cuda,
        localization_context_s=0.2,
        localization_dereverberation=False,
        localization_spatial_coherence=0.98,
        localization_peak_contrast=True,
        localization_dynamic=True,
        localization_adaptive=True,
    )
    # Above threshold for 10 ms, below it averaged over 50 ms. The same
    # zero channel is missing in row 0, physically silent in row 1.
    ids = torch.arange(3, device=cuda)
    pcm = torch.zeros((3, 2, 1600), device=cuda)
    pcm[:, 0, -160:] = 0.0015
    pcm[2, 1, -160:] = 0.0015
    p.channel_validity[0, 1] = False
    p.ingest(ids, pcm, torch.full((3,), 1600, device=cuda))
    data = p.observations(ids)
    assert p.active.tolist() == [True, False, True]
    assert not data.doa_mask.any()
