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


def refine(xp, samples, steering, vectors, anchor, window, paths):
    """Return quiet flags, supported motion flags and last-slice directions.

    Use the same array operations on NumPy (Core) and device tensors (Lab).
    Only the caller knows how many events survived the longer spatial fit.
    """
    frames = samples.reshape(-1, 4, 8, 400)
    power = xp.amax((frames**2).mean(-1), 1)
    # 300–6000 Hz on the 512-point FFT coincides with alternate 1024 bins.
    spectrum = xp.fft.rfft(frames[:, :, -6:] * window, 512)[..., 10:193]

    def response(x):
        beam = xp.einsum("fmg,bmtf->btfg", steering[::2].conj(), x)
        energy = 4 * (xp.abs(x) ** 2).sum((1, 3))
        return (xp.abs(beam) ** 2).sum(2) / xp.clip(energy[..., None], 1e-20, None)

    # Detector hangover alone cannot support a bearing. Require a drop to
    # a steady, spatially diffuse floor throughout the latest 100 ms.
    recent = power[:, -4:]
    peak = xp.amax(recent, 1)
    quiet = (
        (peak * 4 <= xp.amax(power[:, :4], 1))
        & (peak <= 1.5 * xp.amin(recent, 1))
        & (xp.amax(response(spectrum[:, :, -4:]), (1, 2)) < 0.375)
    )

    # SRP-PHAT: phase normalization limits the influence of a loud old slice.
    spatial = response(spectrum / xp.clip(xp.abs(spectrum), 1e-12, None))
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
    moving = (
        (strength >= xp.amax(spatial.mean(1), 1) + 0.02)
        & (minimum >= 0.4)
        & ((anchor * start).sum(-1) >= math.cos(math.radians(30)))
        & ((anchor * end).sum(-1) <= math.cos(math.radians(10)))
    )
    return quiet, moving, end
