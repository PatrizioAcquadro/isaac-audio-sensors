"""Numerical and event-selection invariants of the maintained spatial solver."""

import numpy as np
import pytest

pytest.importorskip("pyroomacoustics")
from isaac_audio_sensors.core.plugins._multisource_sparse import (
    GroupSparseCovariance,
    direction_grid,
)
from tests.helpers import adaptive_estimator


@pytest.mark.parametrize("coherence", [None, 0.98])
def test_direct_covariance_localization_does_not_import_wpe(monkeypatch, coherence):
    import builtins

    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    original = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name.startswith("nara_wpe"):
            raise ImportError("WPE deliberately unavailable")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    signal = np.random.default_rng(91).normal(0, 0.1, 2400)
    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    vector = np.array([np.cos(np.radians(55)), np.sin(np.radians(55)), 0])
    frequencies = np.fft.rfftfreq(len(signal), 1 / 16000)
    samples = np.fft.irfft(
        np.fft.rfft(signal)[None]
        * np.exp(2j * np.pi * frequencies[None] * (positions @ vector)[:, None] / 343),
        n=len(signal),
    )
    events, diagnostic = MaintainedEventLocalizer(
        context_duration_s=0.15,
        dereverberation_enabled=False,
        spatial_coherence_threshold=coherence,
    ).localize(samples, positions, 16000)
    assert len(events) == 1
    assert events[0].estimated_bearing_deg == pytest.approx(55, abs=5)
    assert diagnostic["doa_estimator"] == "group_sparse_covariance"


@pytest.mark.parametrize("three_d", [False, True])
@pytest.mark.parametrize("coherence", [None, 0.98])
def test_silence_geometry_and_unbounded_event_selection(three_d, coherence):
    positions = np.array(
        [[0, 0, 0], [0.06, 0, 0], [0, 0.06, 0], [0, 0, 0.06 if three_d else 0]]
    )
    estimator = GroupSparseCovariance(spatial_coherence_threshold=coherence)
    samples = np.zeros((4, 12000))
    samples.setflags(write=False)
    found, diagnostic = estimator.localize(samples, positions, 16000)
    assert found.shape == (0, 3)
    assert diagnostic["status"] == "no_events"
    with pytest.raises(ValueError, match="non-collinear"):
        estimator.localize(samples[:2], positions[:2], 16000)
    vectors, near = direction_grid(three_d)
    truth = np.array([[1, 0, 0], [-1, 0, 0], [0, 0, 1] if three_d else [0, 1, 0]])
    histogram = np.zeros(len(vectors))
    histogram[np.argmax(vectors @ truth.T, axis=0)] = 1 / 3
    found, _ = estimator.events(vectors, histogram, near, {})
    assert len(found) == 3
    assert len(set(np.argmax(found @ truth.T, axis=1))) == 3
    assert np.all(np.max(found @ truth.T, axis=1) > np.cos(np.radians(10)))


def test_group_solver_matches_nonnegative_orthogonal_closed_form():
    from isaac_audio_sensors.core.plugins._multisource_sparse import fit_groups

    observed = np.array([[2, -1, 0.02, 3, -2], [1, 3, 0.01, -1, 4]], dtype=float)
    dictionary = np.broadcast_to(np.eye(5), (2, 5, 5))
    expected = np.maximum(observed, 0)
    expected[:, :-2] *= np.maximum(
        1 - 0.5 / np.linalg.norm(expected[:, :-2], axis=0), 0
    )
    fitted, diagnostic = fit_groups(dictionary, observed, 0.5)
    np.testing.assert_allclose(fitted, expected, atol=5e-5)
    assert diagnostic["solver_converged"]


def test_peak_contrast_uses_the_mixture_and_preserves_the_primary():
    from examples.core.overlapping_sources import POSITIONS, microphone_signals
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    settings = dict(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
    )
    estimator = MaintainedEventLocalizer(**settings, peak_contrast=True)
    mixture = microphone_signals()
    original, _ = MaintainedEventLocalizer(**settings).localize(
        mixture, POSITIONS, 16000
    )
    assert len(original) == 1
    pair, _ = estimator.localize(mixture, POSITIONS, 16000)
    assert len(pair) == 2 and pair[0] == original[0]
    for count in range(4):
        events, _ = estimator.localize(microphone_signals(count, 0.2), POSITIONS, 16000)
        bearings = sorted(event.estimated_bearing_deg % 360 for event in events)
        np.testing.assert_allclose(bearings, [15, 125, 235][:count], atol=10)


@pytest.mark.parametrize("reflection", [0.2, 0.4])
def test_peak_contrast_separates_sustained_overlap_from_a_reflected_solo(reflection):
    from examples.core.overlapping_sources import POSITIONS, microphone_signals
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    settings = dict(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
    )
    # Nearly all of the quieter signal's band overlaps the first. At the
    # higher reflection level the sparse fit loses even the main direction.
    mixture = microphone_signals(
        reflection=reflection, second_gain=0.1, second_high=1600
    )
    sparse, _ = MaintainedEventLocalizer(**settings).localize(mixture, POSITIONS, 16000)
    assert len(sparse) == (1 if reflection == 0.2 else 0)
    estimator = MaintainedEventLocalizer(**settings, peak_contrast=True)
    for signal, expected in [
        (microphone_signals(1, reflection), [15]),
        (mixture, [15, 125]),
    ]:
        events, _ = estimator.localize(signal, POSITIONS, 16000)
        bearings = sorted(event.estimated_bearing_deg % 360 for event in events)
        np.testing.assert_allclose(bearings, expected, atol=12)


def test_shared_spectrum_distinguishes_independent_phases_from_a_delayed_copy():
    from examples.core.overlapping_sources import POSITIONS, shared_spectrum
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    estimator = MaintainedEventLocalizer(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
    )
    for echo, expected in [(False, [15, 125]), (True, [15])]:
        events, diagnostic = estimator.localize(
            shared_spectrum(echo=echo), POSITIONS, 16000
        )
        assert len(diagnostic["scores"]) == len(events)
        np.testing.assert_allclose(
            [e.estimated_bearing_deg for e in events], expected, atol=5
        )


def test_quieter_arrival_among_early_echoes_preserves_the_primary():
    from examples.core.overlapping_sources import POSITIONS, reflected_voices
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    estimator = MaintainedEventLocalizer(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
    )
    solo, pair = reflected_voices()
    for signal, expected in [(solo, [15]), (pair, [15, 105])]:
        events, _ = estimator.localize(signal, POSITIONS, 16000)
        np.testing.assert_allclose(
            [event.estimated_bearing_deg for event in events], expected, atol=10
        )


def test_fading_voice_requires_fresh_support_after_the_midpoint():
    from examples.core.overlapping_sources import POSITIONS, fading_or_stopped
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    estimator = MaintainedEventLocalizer(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
    )
    fading, stopped = fading_or_stopped()
    np.testing.assert_array_equal(fading[:, :1600], stopped[:, :1600])
    for signal, expected in [(fading, [15, 105]), (stopped, [15])]:
        events, _ = estimator.localize(signal, POSITIONS, 16000)
        np.testing.assert_allclose(
            [event.estimated_bearing_deg for event in events], expected, atol=10
        )


def test_decay_check_recovers_a_soft_return_only_with_new_energy():
    from examples.core.overlapping_sources import POSITIONS, soft_return_or_stop
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    estimator = MaintainedEventLocalizer(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
    )
    returned, stopped = soft_return_or_stop()
    np.testing.assert_array_equal(returned[:, :2400], stopped[:, :2400])
    for signal, expected in [(returned, [0, 90]), (stopped, [0])]:
        events, _ = estimator.localize(signal, POSITIONS, 16000)
        np.testing.assert_allclose(
            [event.estimated_bearing_deg for event in events], expected, atol=10
        )


def test_narrow_tone_cannot_supply_a_fallback_peak(monkeypatch):
    from examples.core.overlapping_sources import POSITIONS, microphone_signals
    from isaac_audio_sensors.core.plugins import _multisource_sparse as sparse

    settings = dict(spatial_coherence_threshold=0.98, peak_contrast=True)
    # A 375 Hz plane wave falls on one FFT bin with Hann leakage to neighbors.
    time = np.arange(3200) / 16000 + POSITIONS[:, :1] / 343
    tone = 0.01 * np.sin(2 * np.pi * 375 * time)
    normal = GroupSparseCovariance(**settings)
    assert len(normal.localize(tone, POSITIONS, 16000)[0]) == 1

    # Suppress the sparse fit to isolate the alternate primary search.
    monkeypatch.setattr(sparse, "SPARSE_PENALTY", 2.0)
    assert not len(normal.localize(tone, POSITIONS, 16000)[0])
    broad = microphone_signals(1, reflection=0)
    assert len(normal.localize(broad, POSITIONS, 16000)[0]) == 1


def test_dynamic_localization_follows_turns_and_clears_only_the_stopped_signal():
    import json

    from examples.core.dynamic_localization import POSITIONS, received_samples
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    settings = dict(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
    )
    baseline = MaintainedEventLocalizer(**settings)
    dynamic = MaintainedEventLocalizer(**settings, dynamic=True)
    for speed in (-300, 300):
        samples = received_samples(speed)
        old, _ = baseline.localize(samples, POSITIONS, 16000)
        current, diagnostic = dynamic.localize(samples, POSITIONS, 16000)
        assert diagnostic["motion_refined"]
        json.dumps(diagnostic, allow_nan=False)
        target = (20 - speed * 0.2) % 360
        assert len(old) == len(current) == 1
        assert abs(old[0].estimated_bearing_deg - target) > 20
        assert current[0].estimated_bearing_deg == pytest.approx(target, abs=12)

    steady = received_samples(0)
    stopped = steady.copy()
    stopped[:, 1600:] = 0
    assert baseline.localize(stopped, POSITIONS, 16000)[0]
    events, diagnostic = dynamic.localize(stopped, POSITIONS, 16000)
    assert not events and diagnostic["reason"] == "quiet_tail"
    soft = steady.copy()
    soft[:, 1600:] *= 0.1
    cue = np.zeros_like(steady)
    cue[:, 1600:2240] = steady[:, 1600:2240]
    for signal in (steady, soft, cue):
        events, _ = dynamic.localize(signal, POSITIONS, 16000)
        assert len(events) == 1
        assert events == baseline.localize(signal, POSITIONS, 16000)[0]


def test_dynamic_localization_correlates_band_limited_motion_across_slices():
    from scipy.signal import butter, sosfilt

    from examples.core.dynamic_localization import POSITIONS, received_samples
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    estimator = MaintainedEventLocalizer(
        context_duration_s=0.2,
        dereverberation_enabled=False,
        spatial_coherence_threshold=0.98,
        peak_contrast=True,
        dynamic=True,
    )
    # Independent noise dominates the high bins of the phase-only fit.
    filtered = sosfilt(butter(5, 1600, fs=16000, output="sos"), received_samples(300))
    samples = filtered + np.random.default_rng(72).normal(0, 0.005, filtered.shape)
    events, diagnostic = estimator.localize(
        samples.astype(np.float32), POSITIONS, 16000
    )
    assert diagnostic["motion_refined"]
    assert len(events) == 1
    assert events[0].estimated_bearing_deg == pytest.approx(320, abs=12)


def test_dynamic_localization_late_arrival_respects_detector_and_context():
    from examples.core.dynamic_localization import observe, received_samples
    from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    def read(samples, dynamic=True, **settings):
        estimator = MaintainedEventLocalizer(
            context_duration_s=0.2,
            dereverberation_enabled=False,
            spatial_coherence_threshold=0.98,
            peak_contrast=True,
            dynamic=dynamic,
        )
        detector = AuditokActivityDetector(energy_threshold_dbfs=-60, **settings)
        return list(observe(samples, estimator, detector))[-1]

    cue = received_samples(0)
    cue[:, :-480] = 0
    frame = read(cue)
    perception = frame.diagnostics["perception"]
    assert perception["activity_detected"]
    assert perception["detector_diagnostics"]["spatial_onset"]
    assert len(frame.observations) == 1
    assert frame.observations[0].doa.estimated_bearing_deg == pytest.approx(20, abs=3)

    noise = cue.copy()
    noise[:, -480:] = np.random.default_rng(72).normal(0, 0.1, (4, 480))
    for inactive in (
        read(cue, dynamic=False),
        read(cue, min_activity_s=0.15),
        read(cue[:, -1600:]),
        read(noise),
    ):
        assert not inactive.diagnostics["perception"]["activity_detected"]
        assert not inactive.observations


def test_adaptive_stereo_is_one_unselected_pair_in_either_channel_order():
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    with pytest.raises(ValueError, match="dynamic"):
        MaintainedEventLocalizer(adaptive=True)
    estimator = adaptive_estimator()
    positions = np.array([[0, -0.033, 0], [0, 0.033, 0]])
    samples = np.tile(np.random.default_rng(53).normal(size=4000), (2, 1))
    assert (
        estimator.localize(samples[:, :-1], positions, 16000)[1]["reason"]
        == "insufficient_context"
    )
    for order in ([0, 1], [1, 0]):
        (event,), status = estimator.localize(samples[order], positions[order], 16000)
        assert status["adaptive"] and not status["resolved"]
        assert event.estimated_bearing_deg is None and event.ambiguity_class
        assert event.bearing_confidence == 0
        assert sorted(round(v) % 360 for v in event.candidate_bearing_deg) == [0, 180]
    assert not estimator.localize(samples * 0, positions, 16000)[0]
    assert (
        estimator.localize(samples, positions, 8000)[1]["reason"]
        == "unsupported_sample_rate"
    )
    positions[0, 2] = 0.01
    assert (
        estimator.localize(samples, positions, 16000)[1]["reason"]
        == "unsupported_geometry"
    )


def test_adaptive_current_energy_and_recorded_confidence():
    from examples.core.dynamic_localization import observe, received_samples
    from isaac_audio_sensors.core.io.traces import (
        frame_from_trace_dict,
        frame_to_trace_dict,
    )
    from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector

    detector = AuditokActivityDetector(energy_threshold_dbfs=-60)
    x = received_samples(0)
    x = np.concatenate([x, np.zeros_like(x[:, :1600])], axis=1)
    warm, active, quiet = observe(x, adaptive_estimator(), detector)
    assert not warm.observations
    event = active.observations[0]
    assert event.doa.estimated_elevation_deg is None
    assert 0 < event.doa.bearing_confidence <= 1 and event.detection_score is None
    assert (
        frame_from_trace_dict(frame_to_trace_dict(active)).observations
        == active.observations
    )
    assert quiet.diagnostics["perception"]["detector_diagnostics"]["token_active"]
    assert (
        not quiet.observations
        and not quiet.diagnostics["perception"]["activity_detected"]
    )


def test_adaptive_nonplanar_distinguishes_vertical_delay_from_common_phase():
    estimator = adaptive_estimator()
    positions = np.array(
        [
            [-0.03, -0.03, 0],
            [-0.03, 0.03, 0],
            [0.03, 0.03, 0],
            [0.03, -0.03, 0],
            [0, 0, 0.04],
        ]
    )
    # The same narrowband signal and gain mismatch with or without the
    # vertical propagation delay. A single plane wave cannot arrive at
    # all five microphones simultaneously.
    time = np.arange(3200) / 16000
    for sign in [0, -1, 1]:
        wave = np.sin(2 * np.pi * 1000 * (time + sign * positions[:, 2:3] / 343))
        wave[-1] *= 0.4
        events, status = estimator.localize(wave, positions, 16000)
        if not sign:
            assert not events and status["status"] == "no_events"
        else:
            (event,) = events
            assert event.estimated_elevation_deg * sign > 70


def test_adaptive_weak_arrival_preserves_broadband_direction():
    estimator = adaptive_estimator()
    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    time = np.arange(3200) / 16000
    frequencies = np.fft.rfftfreq(len(time), 1 / 16000)

    def plane_wave(signal, degrees):
        az = np.radians(degrees)
        delay = positions @ [np.cos(az), np.sin(az), 0] / 343
        return np.fft.irfft(
            np.fft.rfft(signal) * np.exp(2j * np.pi * delay[:, None] * frequencies)
        )

    noise = plane_wave(np.random.default_rng(532).normal(0, 0.01, len(time)), 25)
    envelope = np.clip((time - 0.11) * 100, 0, 1)
    tone = plane_wave(0.0025 * envelope * np.sin(2 * np.pi * 2310 * time), 150)
    for samples, expected in [(noise, [25]), (noise + tone, [25, 150])]:
        events, _ = estimator.localize(samples, positions, 16000)
        directions = sorted(event.estimated_bearing_deg % 360 for event in events)
        assert directions == pytest.approx(expected, abs=20)


def test_adaptive_pair_recovers_overlapping_noise_and_checks_independence():
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent
    from isaac_audio_sensors.core.plugins import _broadband_pair as pair

    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    vectors, _ = direction_grid(False)
    grid = recent.steering(positions, vectors)
    frequencies = np.fft.rfftfreq(3200, 1 / 16000)
    rng = np.random.default_rng(33)
    a, b = rng.standard_normal((2, 3200))

    def wave(x, degrees):
        delay = positions @ vectors[degrees // 5] / 343
        band = (frequencies > 300) & (frequencies < 4800)
        phase = np.exp(2j * np.pi * delay[:, None] * frequencies)
        return np.fft.irfft(np.fft.rfft(x) * band * phase)

    first = wave(a, 330)
    mixture = first + wave(b, 80) + rng.standard_normal(first.shape)
    events, _ = adaptive_estimator().localize(mixture, positions, 16000)
    assert sorted(e.estimated_bearing_deg % 360 for e in events) == pytest.approx(
        [80, 330], abs=5
    )

    # These checks govern only the joint replacement. A delayed copy can
    # still produce a separate spatial peak in the underlying sparse fit.
    samples = np.stack(
        [
            mixture,
            first + 0.7 * wave(b, 80),
            first + 0.7 * wave(np.roll(a, 128), 80),
            first,
            first + wave(b, 345),
            first + wave(np.roll(a, 128), 80),
            first + wave(np.roll(a, 1024), 80),
            np.zeros_like(first),
        ]
    )
    _, broad, _, spectrum = recent.responses(
        np, samples[:, :, -1600:], grid, np.hanning(400)
    )
    _, _, accept = pair.estimate(
        np,
        samples,
        grid,
        np.hanning(512),
        broad,
        spectrum,
        pair.table(tuple(map(tuple, positions))),
    )
    assert accept.tolist() == [True, True, False, False, False, False, False, False]


def test_joint_center_aligns_wraparound_and_preserves_separation():
    from isaac_audio_sensors.core.plugins._broadband_pair import _center_fit

    # The second fit wraps the first lobe across zero. The second
    # row would narrow the pair to 55 degrees. The last fit is unrelated.
    i, j = np.array([[10, 70], [2, 14], [1, 11], [35, 55]]).T
    scores = np.array([[1.0, 0.99, 0.8, 0.99], [1.0, 0.8, 0.99, 0.8]])
    a, b = _center_fit(np, i, j, np.array([10, 10]), np.array([70, 70]), scores)
    assert list(zip(a, b, strict=True)) == [(0, 12), (10, 70)]


def test_planar_partner_boundaries_are_exact_across_zero():
    from isaac_audio_sensors.core.plugins._adaptive_localization import (
        _planar_separation,
    )

    # The 215° / 155° pair straddled the 60° gate on CPU and CUDA.
    first = np.array([215, 5, 15, 345, 355, 0]) // 5
    second = np.array([155, 305, 330, 30, 25, 180]) // 5
    np.testing.assert_array_equal(
        _planar_separation(np, first, second), [60, 60, 45, 45, 30, 180]
    )


def test_simultaneous_support_needs_recent_coincidence_or_independent_returns():
    from isaac_audio_sensors.core.plugins._adaptive_localization import (
        _simultaneous_support,
    )

    # A steady pair, a stopped partner, alternating directions, and
    # coincident returns too brief to establish a sustained pair.
    a = np.zeros((8, 2, 40))
    a[:, 0, ::2] = 0.7
    b = a.copy()
    b[1, :, -6:] = 0
    b[2] = np.roll(b[2], 1, axis=1)
    b[3, :, :-6] = 0
    # Sparse cases with only three sharp arrivals or independent rises.
    a[4:] = b[4:] = 0
    a[4:, 0, -3:] = b[4:, 0, -3:] = 0.4
    coherence = np.full_like(a, 0.9)
    coherence[4] = 0.99
    rises = np.zeros((8, 40))
    rises[5:, -8:] = 0.4
    second = rises.copy()
    second[6, -6:] = 0
    energy = np.full(8, 80)
    energy[7] = 64
    result = _simultaneous_support(
        np, a, b, rises, second, coherence, np.arange(8) >= 4, energy, np.ones(8)
    )
    np.testing.assert_array_equal(
        result, [True, False, False, False, True, True, False, False]
    )


def test_sparse_pair_recentering_keeps_counts_and_separate_lobes():
    from isaac_audio_sensors.core.plugins._adaptive_localization import _center_pair

    vectors, _ = direction_grid(False)
    # Correct a biased partner across 0 degrees. Keep a lone bearing,
    # a touching pair of neighborhoods, weak support and broadband as-is.
    found = vectors[np.tile([20, 68], (5, 1))]
    found[2] = vectors[[13, 71]]
    mask = np.ones((5, 2), bool)
    mask[1, 1] = False
    votes = np.zeros((5, 72))
    votes[:, [1, 19, 71]] = [2, 4, 2]
    votes[3, 19] = 2.5
    before, counts = found.copy(), mask.copy()
    _center_pair(np, vectors, np.arange(72), votes, found, mask, np.arange(5) != 4)
    np.testing.assert_array_equal(mask, counts)
    np.testing.assert_array_equal(found[1:], before[1:])
    angles = np.rad2deg(np.arctan2(found[0, :, 1], found[0, :, 0]))
    assert sorted(angles) == pytest.approx([0, 95])


def test_sparse_partner_requires_a_distinguishable_delay():
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent

    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    angles = np.deg2rad(np.arange(0, 360, 5))
    vectors = np.column_stack((np.cos(angles), np.sin(angles), np.zeros_like(angles)))
    grid = recent.steering(positions, vectors)
    time = np.arange(3200) / 16000

    def tone(hz, node):
        delay = positions @ vectors[node] / 343
        return np.sin(2 * np.pi * hz * (time + delay[:, None]))

    primary = sum(tone(hz, 0) for hz in [735, 1235, 2040])
    # Opposite directions give the same phase at the half-wave baseline.
    for hz, expected in [(1500, True), (343 / (2 * 0.066), False)]:
        other = tone(hz, 36) * np.clip((time - 0.11) * 100, 0, 1)
        first, second, present = recent._partner(
            np,
            (primary + 0.35 * other)[None],
            grid,
            vectors,
            np.hanning(512),
            vectors[:1],
            np.array([True]),
        )
        assert bool(present[0]) == expected
        if expected:
            np.testing.assert_allclose(first[0], vectors[0], atol=0.01)
            np.testing.assert_allclose(second[0], vectors[36], atol=0.01)


@pytest.mark.parametrize("duration", [0.25, 1.2])
@pytest.mark.parametrize("stereo", [False, True])
def test_adaptive_steers_tonal_onset_before_strong_reflection(stereo, duration):
    positions = np.array(
        [
            [-0.033, -0.033, 0],
            [-0.033, 0.033, 0],
            [0.033, 0.033, 0],
            [0.033, -0.033, 0],
            [0, 0, 0.04],
        ]
    )
    if stereo:
        positions = positions[:2]
    time = np.arange(round(16000 * duration)) / 16000

    def wave(azimuth, elevation, start):
        az, el = np.deg2rad([azimuth, elevation])
        ray = [np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)]
        phase = time - start + (positions @ ray)[:, None] / 343
        return np.sin(2 * np.pi * 910 * phase) * (phase > 0)

    direct = wave(30, 0 if stereo else 30, 0.13)
    echo = wave(250, 0 if stereo else -45, 0.14)
    noise = np.random.default_rng(32).normal(0, 1e-5, direct.shape)
    samples = direct + 0.9 * echo + noise
    (event,), _ = adaptive_estimator().localize(samples, positions, 16000)
    if stereo:
        assert event.estimated_bearing_deg is None
        assert sorted(event.candidate_bearing_deg) == pytest.approx([30, 150], abs=5)
    else:
        assert event.estimated_bearing_deg == pytest.approx(30, abs=10)
        assert event.estimated_elevation_deg == pytest.approx(30, abs=10)


def test_sustained_tone_requires_continuous_spatial_evidence():
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent

    positions = np.array([[0, -0.033, 0], [0, 0.033, 0]])
    grid = recent.stereo_tables(positions)[0]
    time = np.arange(16000) / 16000
    signal = np.sin(2 * np.pi * 910 * time) * (time >= 0.13)
    noise = np.random.default_rng(53).normal(0, 1e-5, (2, len(time)))
    stable = signal + noise
    moved = stable.copy()
    # The final line agrees with the onset, but its intermediate
    # channel phase proves that the old delay is no longer reliable.
    moved[0, 8000:9600] *= -1
    _, supported = recent._sustained(np, np.stack([stable, moved]), grid)
    assert supported.tolist() == [True, False]


def test_raised_tonal_onset_needs_enough_cycles_for_early_confirmation():
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent

    positions = np.array(
        [
            [-0.03, -0.03, 0],
            [-0.03, 0.03, 0],
            [0.03, 0.03, 0],
            [0.03, -0.03, 0],
            [0, 0, 0.04],
        ]
    )
    az = np.deg2rad(np.arange(0, 360, 5))
    rays = np.column_stack((np.cos(az), np.sin(az), np.zeros_like(az)))
    time = np.arange(3200) / 16000 - 0.13
    phase = time + positions[:, :1] / 343
    noise = np.random.default_rng(9).normal(0, 1e-5, phase.shape)
    signals = np.stack(
        [np.sin(2 * np.pi * hz * phase) * (phase > 0) + noise for hz in (375, 1000)]
    )
    found, supported = recent._sustained(
        np,
        signals,
        recent.steering(positions, rays),
        motion=(recent.field_matrix(positions), rays),
    )
    assert supported.tolist() == [False, True]
    np.testing.assert_allclose(found[1], rays[0], atol=0.05)


def test_independent_partner_requires_more_than_a_fading_primary():
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent

    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    angles = np.deg2rad(np.arange(0, 360, 5))
    vectors = np.column_stack((np.cos(angles), np.sin(angles), np.zeros_like(angles)))
    time = np.arange(12800) / 16000

    def wave(node, frequencies):
        delay = positions @ vectors[node] / 343
        return sum(np.sin(2 * np.pi * f * (time + delay[:, None])) for f in frequencies)

    primary = wave(0, [735, 1235, 2040]) * np.where(time > 0.745, 0.05, 1)
    weak = wave(24, [800, 1010, 1350, 1900]) * 0.125 * (time > 0.746)
    ray, valid, _ = recent._independent_partner(
        np,
        np.stack([primary, primary + weak]),
        recent.steering(positions, vectors),
        vectors,
        np.hanning(512),
        vectors[[0, 0]],
    )
    assert valid.tolist() == [False, True]
    np.testing.assert_allclose(ray[1], vectors[24], atol=0.02)

    # Confirm a returning source on multiple recent frames. A single
    # dominant frame after a gap is insufficient for the longer fit.
    visible = ((time > 0.49) & (time < 0.60)) | (time > 0.736)
    primary = wave(0, [735, 1235, 2040]) * np.where(visible, 0.04, 1)
    partner = wave(24, [1310, 1790, 2000, 2200]) * 0.25 * visible
    ray, valid, _ = recent._independent_partner(
        np,
        np.stack([primary, primary + partner, primary + partner * (time < 0.70)]),
        recent.steering(positions, vectors),
        vectors,
        np.hanning(512),
        vectors[[0, 0, 0]],
    )
    assert valid.tolist() == [False, True, False]
    np.testing.assert_allclose(ray[1], vectors[24], atol=0.02)

    glimpse = ((time > 0.49) & (time < 0.60)) | (time > 0.768)
    brief = wave(0, [735, 1235, 2040]) * np.where(glimpse, 0.04, 1)
    brief += wave(24, [1310, 1790, 2000, 2200]) * 0.25 * glimpse
    _, valid, _ = recent._independent_partner(
        np,
        brief[None],
        recent.steering(positions, vectors),
        vectors,
        np.hanning(512),
        vectors[[0]],
    )
    assert not valid[0]


@pytest.mark.parametrize("rate", [0, 100])
def test_intermittent_partner_needs_independent_and_recent_energy(rate):
    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    time = np.arange(12800) / 16000
    yaw = np.deg2rad(rate * (time - time[-1]))
    rng = np.random.default_rng(15)

    def wave(fundamental, angle, delay=0):
        az = np.deg2rad(angle) - yaw
        offset = positions[:, :2] @ np.array([np.cos(az), np.sin(az)]) / 343
        t = time + offset - delay
        return sum(
            np.sin(2 * np.pi * n * fundamental * t + 0.4 * n) for n in range(2, 14)
        )

    def envelope():
        return np.interp(time, np.arange(21) * 0.04, rng.uniform(0, 1, 21) ** 3)

    a, b = envelope(), envelope()
    primary = a * (
        wave(154, 25) + 0.25 * wave(154, -75, 0.009) + 0.21 * wave(154, 155, 0.017)
    )
    primary += rng.normal(0, 0.02, primary.shape)
    weak = 0.355 * b * (wave(203, 140) + 0.26 * wave(203, -165, 0.012))
    echo = 0.35 * np.roll(a, 512) * wave(154, 140, 0.032)
    estimator = adaptive_estimator()

    def bearings(other, angles=yaw if rate else None):
        events, _ = estimator.localize(
            0.1 * (primary + other), positions, 16000, array_yaw_rad=angles
        )
        return sorted(event.estimated_bearing_deg for event in events)

    assert bearings(weak) == pytest.approx([25, 140], abs=10 if rate else 5)
    if rate:
        wrapped = (yaw + 0.5) % (2 * np.pi)
        assert bearings(weak, wrapped) == pytest.approx(bearings(weak))
        # One bad sample, even between slice centers, breaks compensation.
        wrapped[-301] = np.nan
        assert bearings(weak, wrapped) == pytest.approx(bearings(weak, None))
        with pytest.raises(ValueError, match="one array yaw"):
            bearings(weak, yaw[1:])
    for other in (0, echo, weak * (time < 0.65)):
        assert bearings(other) == pytest.approx([25], abs=5)


def test_long_reflection_needs_spatial_evidence():
    from isaac_audio_sensors.core.plugins._adaptive_localization import suppress_echo

    rng = np.random.default_rng(17)
    direct = np.lib.stride_tricks.sliding_window_view(rng.normal(size=12803), 12800)
    # The delayed wave traverses the array in the opposite direction.
    reflected = direct.copy()
    lag = 2460
    reflected[:, lag:] += 0.355 * direct[::-1, :-lag]
    repeated = np.tile(rng.normal(size=(4, 800)), 16)
    data = np.stack([reflected, direct, repeated, np.zeros_like(direct)])
    clean = suppress_echo(np, data)
    assert np.linalg.norm(clean[0] - direct) < 0.5 * np.linalg.norm(reflected - direct)
    np.testing.assert_array_equal(clean[1:], data[1:])


@pytest.mark.parametrize("size", [266, 267, 533, 534])
def test_adaptive_short_read_includes_partial_tail(size):
    from isaac_audio_sensors.core.plugins._adaptive_localization import current_activity

    samples = np.zeros((2, 4, size))
    # Above -60 dBFS in 160 samples, below it over any full block.
    samples[:, :, -1] = 0.014
    samples[0, 0] = 0
    assert current_activity(np, samples, -60).tolist() == [False, True]
    # One channel alone can cross the independent whole-block threshold.
    samples[0, 1, -1] = 0.03
    assert current_activity(np, samples, -60).all()


@pytest.mark.parametrize("angle", [-70, 70])
def test_raised_tone_tracks_horizontal_rotation_but_rejects_a_jump(angle):
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent

    positions = np.array(
        [
            [-0.03, -0.03, 0],
            [-0.03, 0.03, 0],
            [0.03, 0.03, 0],
            [0.03, -0.03, 0],
            [0, 0, 0.04],
        ]
    )
    theta = np.deg2rad(np.arange(0, 360, 5))
    rays = np.column_stack((np.cos(theta), np.sin(theta), np.zeros_like(theta)))
    time = np.arange(16000) / 16000
    noise = np.random.default_rng(42).normal(0, 1e-5, (5, len(time)))

    def wave(turn):
        az = np.deg2rad(angle) * turn
        phase = (
            time - 0.125 + positions[:, :2] @ np.stack((np.cos(az), np.sin(az))) / 343
        )
        return np.sin(2 * np.pi * 910 * phase) * (phase > 0) + noise

    gradual = wave(np.clip((time - 0.25) / 0.7, 0, 1))
    jump = wave(time >= 0.5)
    estimated, ok = recent._sustained(
        np,
        np.stack([gradual, jump]),
        recent.steering(positions, rays),
        motion=(recent.field_matrix(positions), rays),
    )
    assert ok.tolist() == [True, False]
    np.testing.assert_allclose(estimated[0], rays[angle // 5], atol=0.05)


def test_sharp_arrival_can_correct_only_a_conflicting_singleton():
    from isaac_audio_sensors.core.plugins import _adaptive_localization as recent

    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    angles = np.deg2rad(np.arange(0, 360, 5))
    rays = np.column_stack((np.cos(angles), np.sin(angles), np.zeros_like(angles)))
    # Supply the conflicting long-window fit directly. The last 6 ms
    # favor the positive X axis. Keep the two-source fit untouched.
    phase = (np.arange(3200) - 3104) / 16000 + positions[:, :1] / 343
    signal = np.sin(2 * np.pi * 1200 * phase) * (phase > 0)
    found = np.stack([rays[[18, 36]], rays[[18, 36]]])
    corrected, mask, _ = recent.refine(
        np,
        np.stack([signal, signal]),
        recent.steering(positions, rays),
        rays,
        np.hanning(400),
        found,
        np.array([[True, False], [True, True]]),
        three_d=False,
        vote_window=np.hanning(512),
    )
    assert mask.tolist() == [[True, False], [True, True]]
    np.testing.assert_allclose(corrected[0, 0], rays[0], atol=0.05)
    np.testing.assert_allclose(corrected[1], rays[[18, 36]])


def test_rising_partner_needs_new_energy_across_bands():
    from isaac_audio_sensors.core.plugins._adaptive_localization import (
        _persistent_partner,
    )

    # Only three early votes for a second lobe. The primary and rising
    # partner alternate until the latter fills the last three slices.
    peak = np.zeros((2, 80, 20))
    index = np.zeros_like(peak, dtype=int)
    energy = np.ones_like(peak)
    peak[:, :10, :-3] = 1
    peak[:, 10:13, 1] = 1
    peak[:, 10:14, -3:] = 1
    index[:, 10:14] = 18
    prior = np.zeros_like(peak)
    # The same lobe in the second row can be explained by delayed energy.
    prior[1, 10:14, -4] = 2
    residual = np.ones((2, 80, 4, 20)) / 2
    _, present, _ = _persistent_partner(
        np,
        direction_grid(False)[0],
        np.arange(72),
        np.zeros(2, dtype=int),
        index,
        peak,
        prior,
        5 * index,
        energy,
        residual,
    )
    assert present.tolist() == [True, False]
