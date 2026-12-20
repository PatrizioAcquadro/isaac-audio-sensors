"""Joint direct-wave fit for overlapping broadband sounds on a planar quad."""

from functools import lru_cache

import numpy as np


@lru_cache(maxsize=2)
def table(geometry):
    """Cache fixed geometry and lag terms shared by all listener rows."""
    from ._adaptive_localization import steering
    from ._multisource_sparse import direction_grid

    vectors, _ = direction_grid(False)
    grid = steering(np.asarray(geometry), vectors) / 2
    # Score unordered pairs once. Keep the ordinary peak estimator for
    # close directions where the lobes can be hard to distinguish.
    i, j = np.triu_indices(len(vectors), 10)
    keep = j - i <= len(vectors) - 10
    i, j = i[keep], j[keep]
    overlap = np.swapaxes(grid.conj(), 1, 2) @ grid
    # Eleven 32 ms frames, up to five hops of displacement in either
    # direction. Each step loses one overlapping frame.
    correction = 11 / (11 - np.abs(np.arange(-5, 6)))
    return i, j, np.ascontiguousarray(np.abs(overlap[:, i, j]) ** 2), correction


def estimate(xp, samples, grid, window, broad, spectrum, pairs):
    """Fit two nonnegative powers, then test the waves against the mixture."""
    i, j, overlap, correction = pairs
    power = (xp.abs(spectrum) ** 2).mean(1)
    weights = (power / (power + 0.1 * power.mean(2, keepdims=True) + 1e-15)).mean(1)
    bands = weights.sum(1)
    weights /= xp.clip(bands[:, None], 1e-15, None)

    # Fit the off-diagonal spatial covariance. Unit steering outer products
    # have squared norm 3/4 after removing their diagonal. Their inner
    # product is the squared steering overlap minus the same 1/4 floor.
    c = (weights @ overlap - 0.25) / 0.75
    response = (broad - 0.25) / 0.75
    x, y = response[:, i], response[:, j]
    denominator = xp.clip(1 - c**2, 1e-12, None)
    a, b = (x - c * y) / denominator, (y - c * x) / denominator
    score = xp.where((a > 0) & (b > 0), a * x + b * y, -1.0)
    best = score.argmax(1)
    rows = (
        np.arange(len(samples))
        if xp is np
        else xp.arange(len(samples), device=samples.device)
    )
    left, right = i[best], j[best]
    weak = xp.minimum(a[rows, best], b[rows, best])
    strong = xp.maximum(a[rows, best], b[rows, best])
    distance = right - left
    separated = xp.minimum(distance, 72 - distance) >= 12
    valid = separated & (bands >= 40) & (weak > 0.10) & (weak > 0.4 * strong)

    u = xp.swapaxes(grid[:, :, left], 0, 2)[:, :, None] / 2
    v = xp.swapaxes(grid[:, :, right], 0, 2)[:, :, None] / 2
    dot = (u.conj() * v).sum(1)
    # Verify on the whole causal 200 ms, nulling each opposing wave.
    # Require comparable energy in common bands, not just two maxima.
    frames = (
        np.lib.stride_tricks.sliding_window_view(samples, 512, axis=-1)[:, :, ::256]
        if xp is np
        else samples.unfold(2, 512, 256)
    )
    z = xp.fft.rfft(frames * window, 512)[..., 10:193]
    energy = (xp.abs(z) ** 2).mean(1)
    floor = energy + 0.1 * energy.mean(2, keepdims=True) + 1e-15
    occupancy = energy / floor
    # Short bursts and a single narrow tone over diffuse background
    # can look spatially broad. Require sustained broadband excitation.
    width = occupancy.sum(2)
    mean = width.mean(1)
    change = xp.diff(xp.log(energy.sum(2) + 1e-15), axis=1)
    valid &= (mean >= 50) & ((change**2).mean(1) < 0.25)
    valid &= ((width - mean[:, None]) ** 2).mean(1) < 0.1**2 * mean**2
    scale = xp.sqrt(floor)
    one = (z * u.conj()).sum(1) / scale
    two = (z * v.conj()).sum(1) / scale
    # The two-beam covariance determinant vanishes for a fixed channel
    # transfer. Pool with weight proportional to angular resolution.
    # This cancels the per-bin division by the steering Gram determinant
    # and keeps nearly parallel beams from amplifying rounding noise.
    p1, p2 = xp.abs(one) ** 2, xp.abs(two) ** 2
    p, q = p1.sum(1), p2.sum(1)
    determinant = p * q
    determinant -= xp.abs((one.conj() * two).sum(1)) ** 2
    support = occupancy.mean(1)
    gap = 1 - xp.abs(dot[:, 0]) ** 2
    volume = (4 * occupancy.sum(1)) ** 2
    rank = (support * determinant / xp.clip(volume, 1e-20, None)).sum(1)
    resolution = (support * gap).sum(1)
    valid &= rank > 0.075 * resolution

    first, second = one - dot * two, two - dot.conj() * one
    f, g = (xp.abs(first) ** 2).sum(1), (xp.abs(second) ** 2).sum(1)
    shared = xp.minimum(f, g).sum(1)
    # Neighboring bins share a Hann main lobe. A per-bin minimum can
    # understate their common energy when the two spectra fluctuate.
    grouped = xp.minimum(
        f.reshape(len(f), -1, 3).sum(2), g.reshape(len(g), -1, 3).sum(2)
    ).sum(1)
    f, g = f.sum(1), g.sum(1)
    # In a reflection field, nulling can remove some of the other wave.
    # Weight the balance test by how much of the mixture a single ray
    # explains. Apply full weight if either time scale has a majority
    # beam, and cap compensation for diffuse fields at 10 percent.
    total = xp.clip(4 * occupancy.sum((1, 2)), 1e-15, None)
    peak = xp.maximum(p.sum(1), q.sum(1)) / total
    dominance = xp.clip(2 * xp.maximum(xp.amax(broad, 1), peak), 0.9, 1.0)
    required = 0.35 * dominance * (f + g)
    balanced = 3 * xp.minimum(f, g) > 2 * dominance * xp.maximum(f, g)
    # For uneven returns require stronger spatial rank and corroboration.
    # In a dominant field look for the same bin favoring opposite beams
    # at different times. A single fixed transfer cannot switch like this.
    left_wins = (p1 > 0.95 * 4 * occupancy) & (p1 > p2 + occupancy)
    right_wins = (p2 > 0.95 * 4 * occupancy) & (p2 > p1 + occupancy)
    switches = (left_wins.any(1) & right_wins.any(1)).sum(1)
    supported = (rank > 0.09 * resolution) & (grouped > required)
    supported &= (xp.amax(broad, 1) < 0.5) | (switches >= 2)
    valid &= (balanced & (shared > required)) | supported
    # Check delayed copies across frame boundaries as well as within a
    # frame. Zero-padding prevents a return at the opposite edge wrapping.
    a = xp.fft.fft(first, 32, axis=1)
    b = xp.fft.fft(second, 32, axis=1)
    cross = xp.fft.ifft(a * b.conj(), axis=1)
    cross = xp.fft.ifft(xp.roll(cross, 5, 1)[:, :11], 512)
    peak = 512 * xp.amax(xp.amax(xp.abs(cross), 2) * correction, 1)
    valid &= peak**2 < 0.45**2 * f * g
    left, right = _center_fit(xp, i, j, left, right, score)
    return left, right, valid


def _center_fit(xp, i, j, left, right, score):
    """Center two broad lobes without changing the independent-wave test."""

    # Nearby unordered fits can exchange places across 0 degrees. Align
    # both ends to the winner before averaging signed 5-degree offsets.
    def delta(nodes, center):
        return (nodes[None, :] - center[:, None] + 36) % 72 - 36

    li, lj = delta(i, left), delta(j, left)
    ri, rj = delta(i, right), delta(j, right)
    swap = abs(lj) + abs(ri) < abs(li) + abs(rj)
    dl, dr = xp.where(swap, lj, li), xp.where(swap, ri, rj)

    # Only fits within 45 degrees on both sides and within 10% of
    # the winning score contribute. Retain the 60-degree separation.
    weight = xp.clip(score - 0.9 * xp.amax(score, 1)[:, None], 0, None)
    weight *= (abs(dl) <= 9) & (abs(dr) <= 9)
    weight /= xp.clip(weight.sum(1, keepdims=True), 1e-15, None)

    def shift(center, offset):
        steps = xp.round((weight * offset).sum(1))
        return (center + (steps.astype(int) if xp is np else steps.long())) % 72

    a, b = shift(left, dl), shift(right, dr)
    keep = (abs(a - b) >= 12) & (abs(a - b) <= 60)
    return (
        xp.where(keep, xp.minimum(a, b), left),
        xp.where(keep, xp.maximum(a, b), right),
    )
