"""Optional interference suppression for planar 16 kHz recordings."""

from __future__ import annotations

import numpy as np

from isaac_audio_sensors.core.plugins._adaptive_localization import (
    PARTNER_SAMPLES,
    _planar_separation,
)

_FFT = 512
_HOP = 128


def _analysis(xp, samples):
    # Centering here pads both ends with zeros. No samples beyond the
    # requested read are needed, even for its final synthesis frame.
    if xp is np:
        padded = np.pad(samples, ((0, 0), (0, 0), (256, 384)))
        frames = np.lib.stride_tricks.sliding_window_view(padded, _FFT, axis=2)
        frames = frames[:, :, ::_HOP]
        window = np.hanning(_FFT + 1)[:-1]
    else:
        padded = xp.nn.functional.pad(samples, (256, 384))
        frames = padded.unfold(2, _FFT, _HOP)
        window = xp.hann_window(_FFT, dtype=samples.dtype, device=samples.device)
    return xp.fft.rfft(frames * window, _FFT), window


def _look(xp, spectrum, grid, azimuth, nodes):
    """Find a spatially distinct pass band without asserting another source."""
    # Use only complete 50%-overlapping frames. Do not vote with the
    # padded end frames that are used for waveform reconstruction.
    z = xp.moveaxis(spectrum[:, :, 2:-2:2], 3, 1)
    energy = (xp.abs(z) ** 2).sum(2)
    floor = energy[:, 193:, -6:].mean((1, 2), keepdims=True)
    e = xp.clip(energy[:, 10:90], 1e-15, None)
    atoms = grid[10:90] * 0.5
    fit = xp.abs(xp.swapaxes(atoms.conj(), 1, 2)[None] @ z[:, 10:90]) ** 2
    fit /= e[:, :, None]
    peak = xp.amax(fit, 2)
    index = fit.argmax(2)
    if xp is np:
        primary = np.rint(azimuth / 5).astype(int) % 72
        rows, age = np.arange(len(z)), np.arange(z.shape[-1])
    else:
        primary = xp.round(azimuth / 5).long() % 72
        rows = xp.arange(len(z), device=z.device)
        age = xp.arange(z.shape[-1], device=z.device, dtype=e.dtype)
    excess = xp.clip(peak - fit[rows, :, primary], 0, 0.35)
    votes = xp.clip(peak - 0.78, 0, None) ** 2 * excess
    votes *= e / (e + 6 * floor) * xp.exp((age - age[-1]) / 12)
    mass = xp.zeros_like(azimuth[:, None] + nodes)
    if xp is np:
        np.add.at(mass, (rows[:, None, None], index), votes)
    else:
        mass.scatter_add_(1, index.flatten(1), votes.flatten(1))
    distance = _planar_separation(xp, nodes, primary[:, None])
    mass *= distance > 50
    pooled = sum(xp.roll(mass, j, 1) for j in range(-3, 4)) * (distance > 50)
    best = pooled.argmax(1)
    local = _planar_separation(xp, nodes, best[:, None]) <= 15
    return mass * local * (xp.amax(pooled, 1) > 0)[:, None]


def _weights(xp, spectrum, positions, azimuth):
    # Work relative to mic zero so the mono output preserves its phase
    # for a plane wave from the pass direction.
    options = {} if xp is np else dict(device=spectrum.device)
    nodes = xp.arange(72, dtype=xp.float64, **options)
    radians = nodes * (np.pi / 36)
    vectors = xp.stack((xp.cos(radians), xp.sin(radians)), 1)
    hz = xp.arange(257, dtype=xp.float64, **options) * (16000 / _FFT)
    delay = (positions[:, :2] - positions[:1, :2]) / 343
    grid = xp.exp((2j * np.pi * hz[:, None, None]) * (delay @ vectors.T))
    mass = _look(xp, spectrum, grid, azimuth, nodes)
    ray = mass @ vectors
    length = xp.sqrt((ray**2).sum(1, keepdims=True))
    ray /= xp.clip(length, 1e-20, None)
    v = xp.exp((2j * np.pi * hz[None, :, None]) * (ray @ delay.T)[:, None])
    # Minimum variance distortionless response. Diagonal loading limits
    # amplification where the phase differences are poorly resolved.
    z = xp.moveaxis(spectrum, 3, 1)
    # Reduce self-cancellation of an isolated target. Estimate the
    # interference from bins consistent with the requested null.
    theta = azimuth * (np.pi / 180)
    null = xp.stack((xp.cos(theta), xp.sin(theta)), 1)
    u = xp.exp((2j * np.pi * hz[None, :, None]) * (null @ delay.T)[:, None])
    projection = (u.conj()[..., None] * z).mean(2)
    energy = (xp.abs(z) ** 2).mean(2)
    coherence = xp.abs(projection) ** 2 / xp.clip(energy, 1e-18, None)
    noise = z * coherence[:, :, None]
    covariance = noise @ xp.swapaxes(noise.conj(), 2, 3) / z.shape[-1]
    power = energy.mean(2)
    loading = power[:, 192:].mean(1, keepdims=True) + 0.001 * power
    eye = xp.eye(4, dtype=xp.float64, **options)
    covariance += xp.clip(loading, 1e-14, None)[:, :, None, None] * eye
    w = xp.linalg.solve(covariance, v[..., None])[..., 0]
    response = (v.conj() * w).sum(2, keepdims=True).real
    return w / xp.clip(response, 1e-20, None), length[:, 0] > 0, coherence


def _render(xp, spectrum, window, weights, coherence=None):
    mono = (xp.moveaxis(spectrum, 3, 1) * weights.conj()[..., None]).sum(2)
    if coherence is not None:
        # Reduce leakage where most microphone energy fits the null.
        # A bounded soft mask avoids dropping entire frequency bins.
        residual = xp.clip(1 - coherence, 0, 1)
        gain = xp.sqrt(1.1 * residual / (residual + 0.1))
        mono *= xp.clip(gain, 0.15, 1)
    frames = xp.fft.irfft(xp.swapaxes(mono, 1, 2), _FFT) * window
    # Sum the four overlapping quarters of the periodic Hann. Their
    # squared sum is 1.5. Only synthesize the last 100 ms.
    pieces = frames[:, -16:].reshape(len(frames), 16, 4, _HOP)
    output = sum(pieces[:, 3 - i : 16 - i, i] for i in range(4))
    return output.reshape(len(frames), -1)[:, -1600:] / 1.5


def suppress_planar_direction(
    samples, microphone_positions_m, azimuth_deg, *, postfilter=False
):
    """Filter the last 100 ms of a four-mic, 16 kHz horizontal recording.

    Supply 800 ms or more of received PCM, in channel order, and the
    local azimuth to suppress. Input shape is (4, samples) or
    (batch, 4, samples). Use one angle per recording. Returns mono PCM
    referenced to mic zero, with the same batch convention. NumPy and
    PyTorch tensors are supported. Tensor output stays on the input device.

    Set postfilter=True for stronger suppression of time-frequency bins
    coherent with the specified direction. It can attenuate or distort
    the wanted signal too. Keep the original recording for comparison.

    This is an interference-reduction aid. A residual may be noise or a
    reflection. It does not establish source presence or direction. With
    no distinct spatial evidence the reference microphone passes through.
    """
    if isinstance(samples, np.ndarray):
        xp = np
        options = dict(dtype=np.float64)
    else:
        import torch as xp

        if not isinstance(samples, xp.Tensor):
            raise TypeError("Expected a NumPy array or PyTorch tensor.")
        options = dict(device=samples.device, dtype=xp.float64)
    if (
        samples.ndim not in (2, 3)
        or samples.shape[-2] != 4
        or samples.shape[-1] < PARTNER_SAMPLES
    ):
        raise ValueError("Expected four channels and at least 12800 samples at 16 kHz.")
    complex_pcm = np.iscomplexobj(samples) if xp is np else samples.is_complex()
    if complex_pcm:
        raise ValueError("Expected real PCM.")
    x = xp.asarray(samples[..., -PARTNER_SAMPLES:], **options).reshape(
        -1, 4, PARTNER_SAMPLES
    )
    m = xp.asarray(microphone_positions_m, **options)
    az = xp.asarray(azimuth_deg, **options).reshape(-1)
    if not len(x) or len(az) != len(x) or m.shape != (4, 3):
        raise ValueError("Supply one angle per recording and four XYZ positions.")
    if not all(xp.isfinite(v).all() for v in (x, m, az)):
        raise ValueError("Expected finite recordings, angles and geometry.")
    if not (m[:, 2] == m[0, 2]).all() or xp.linalg.matrix_rank(m[:, :2] - m[0, :2]) < 2:
        raise ValueError("Expected a horizontal, noncollinear array.")
    spectrum, window = _analysis(xp, x)
    weights, supported, coherence = _weights(xp, spectrum, m, az)
    output = _render(xp, spectrum, window, weights, coherence if postfilter else None)
    output = xp.where(supported[:, None], output, x[:, 0, -1600:])
    return output[0] if samples.ndim == 2 else output
