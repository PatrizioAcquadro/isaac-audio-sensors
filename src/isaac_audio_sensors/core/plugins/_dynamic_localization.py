"""Causal refinement of 200 ms peak-contrast estimates on a planar array."""

import math

import numpy as np

# Six adjacent 25 ms slices. Each circular path ends at one existing 5° bin.
# The stationary row is the null hypothesis for motion.
_WINDOW = np.hanning(400)
_PATHS = (
    np.arange(72)[:, None] + np.arange(-3, 4)[:, None, None] * np.arange(-5, 1)
).reshape(-1, 6) % 72


# Offsets into the flattened (frame, bearing) map.
TABLES = _WINDOW, _PATHS + 72 * np.arange(6)


def _response(xp, x, steering):
    """Normalized steered power for each slice and azimuth."""
    beam = xp.einsum("fmg,bmtf->btfg", steering.conj(), x)
    energy = 4 * (xp.abs(x) ** 2).sum((1, 3))
    return (xp.abs(beam) ** 2).sum(2) / xp.clip(energy[..., None], 1e-20, None)


def _phase(xp, spectrum):
    return spectrum / xp.clip(xp.abs(spectrum), 1e-12, None)


def rising(xp, block, threshold_dbfs):
    """Check for a sustained rise at the end of a 100 ms read."""
    power = (block.reshape(-1, 4, 10, 160) ** 2).mean(-1)
    # Both final 10 ms slices on every microphone must clear the configured
    # threshold and the first half's strongest slice by a factor of four.
    recent = xp.amin(power[:, :, -2:], (1, 2))
    earlier = xp.amax(power[:, :, :5], (1, 2))
    level = 10 * xp.log10(xp.clip(recent / 4, 1e-30, None))
    return (recent > 0) & (recent >= 4 * earlier) & (level >= threshold_dbfs)


def arrival_support(xp, block, steering, window):
    """Require a spatially coherent wave in the last 25 ms."""
    x = xp.fft.rfft(block[:, :, None, -400:] * window, 512)[..., 10:193]
    return xp.amax(_response(xp, _phase(xp, x), steering), (1, 2)) >= 0.4


def scalar_onset(detector, localizer, samples, positions):
    """Supplement only the standard Auditok token on a planar array."""
    from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    if (
        type(localizer) is not MaintainedEventLocalizer
        or type(detector) is not AuditokActivityDetector
        or (detector.analysis_window_s, detector.min_activity_s, detector.max_silence_s)
        != (0.05, 0.1, 0.1)
        or samples.shape != (4, 3200)
        or not rising(
            np, samples[None, :, -1600:].astype(float), detector.energy_threshold_dbfs
        )[0]
        or np.linalg.matrix_rank(positions - positions[0]) != 2
        or not np.allclose(positions[:, 2], positions[0, 2], rtol=0, atol=1e-9)
    ):
        return False
    az = np.radians(np.arange(0, 360, 5))
    delay = positions[:, :2] @ np.stack([np.cos(az), np.sin(az)]) / 343
    frequencies = np.fft.rfftfreq(512, 1 / 16000)[10:193]
    steering = np.exp(2j * np.pi * frequencies[:, None, None] * delay)
    return bool(arrival_support(np, samples[None], steering, _WINDOW)[0])


def _spectral_weight(xp, spectrum):
    power = (xp.abs(spectrum) ** 2).mean(1, keepdims=True)
    # Downweight bins near the slice's spectral floor. Both backends use
    # the same middle bin because the spectrum has an odd number of bins.
    floor = (
        np.median(power, axis=-1, keepdims=True)
        if xp is np
        else power.median(dim=-1, keepdim=True).values
    )
    return power / (power + 4 * floor + 1e-16)


def _spectral_motion(xp, spatial, rows, path, gain):
    """Check the phase-only path against a switch between fixed sources."""
    support = spatial.reshape(len(rows), -1)[rows[:, None], path]
    static = xp.amax(spatial.mean(1), 1)
    improvement = support.mean(1) - static

    # A handoff can choose two unrelated angles and any split point.
    # A moving wave must explain at least 80% of that more flexible fit's gain.
    prefix = spatial.cumsum(1)
    left = xp.amax(prefix[:, :-1], 2)
    right = xp.amax(prefix[:, -1:] - prefix[:, :-1], 2)
    switch = xp.amax(left + right, 1) / spatial.shape[1]
    return (
        (xp.amin(support, 1) >= 0.4)
        & (gain + improvement >= 0.02)
        & (improvement >= 0.8 * (switch - static))
    )


def refine(
    xp,
    samples,
    steering,
    vectors,
    anchor,
    window,
    paths,
    *,
    raw=None,
    paired_response=None,
):
    """Return quiet flags, supported motion flags and last-slice directions.

    Use the same array operations on NumPy (Core) and device tensors (Lab).
    Only the caller knows how many events survived the longer spatial fit.
    """
    frames = samples.reshape(-1, 4, 8, 400)
    power = xp.amax((frames**2).mean(-1), 1)
    # 300–6000 Hz on the 512-point FFT coincides with alternate 1024 bins.
    spectrum = xp.fft.rfft(frames[:, :, -6:] * window, 512)[..., 10:193]
    steering = steering[::2]

    # Detector hangover alone cannot support a bearing. Require a drop to
    # a steady, spatially diffuse floor throughout the latest 100 ms.
    recent = power[:, -4:]
    peak = xp.amax(recent, 1)
    if raw is None:
        raw = _response(xp, spectrum[:, :, -4:], steering)
    quiet = (
        (peak * 4 <= xp.amax(power[:, :4], 1))
        & (peak <= 1.5 * xp.amin(recent, 1))
        & (xp.amax(raw, (1, 2)) < 0.375)
    )

    # SRP-PHAT: phase normalization limits the influence of a loud old slice.
    phase = _phase(xp, spectrum)
    weight = _spectral_weight(xp, spectrum)
    if paired_response is None:
        spatial = _response(xp, phase, steering)
        weighted = _response(xp, phase * weight, steering)
    else:
        spatial, weighted = paired_response(phase, steering, weight)
    support = spatial.reshape(len(samples), -1)[:, paths]
    scores = support.mean(-1)
    best = scores.argmax(-1)
    # Gather one path per environment without moving indices to the host.
    rows = (
        np.arange(len(samples))
        if xp is np
        else xp.arange(len(samples), device=samples.device)
    )
    strength = scores[rows, best]
    minimum = xp.amin(support[rows, best], 1)
    start = vectors[paths[best, 0]]
    end = vectors[best % 72]
    static = xp.amax(spatial.mean(1), 1)
    strong = (strength >= static + 0.02) & (minimum >= 0.4)
    corroborated = (strength >= 0.4) & _spectral_motion(
        xp, weighted, rows, paths[best], strength - static
    )
    moving = (
        (strong | corroborated)
        & (best // 72 != 3)
        & ((anchor * start).sum(-1) >= math.cos(math.radians(30)))
        & ((anchor * end).sum(-1) <= math.cos(math.radians(10)))
    )
    return quiet, moving, end
