"""Fuse the small group updates in the captured four-microphone solver."""

import torch
import triton
import triton.language as tl

from isaac_audio_sensors.core.plugins.multisource import (
    SPARSE_ITERATIONS,
    SPARSE_PENALTY,
)


@triton.jit
def _project_update(dictionary, correction, observed, value, update):
    # Each frequency is independent until the group shrinkage. Keep the
    # 32-component covariance residual on chip for the second product.
    band = tl.program_id(0)
    row = tl.arange(0, 32)
    col = tl.arange(0, 128)
    valid = col < 74
    base = band * 32 * 74
    x = tl.load(value + band * 74 + col, valid, 0.0)
    a = tl.load(
        dictionary + base + row[:, None] * 74 + col[None, :], valid[None, :], 0.0
    )
    residual = tl.load(observed + band * 32 + row) - tl.sum(a * x[None, :], 1)
    b = tl.load(
        correction + base + col[:, None] * 32 + row[None, :], valid[:, None], 0.0
    )
    tl.store(update + band * 74 + col, tl.sum(b * residual[None, :], 1), valid)


@triton.jit
def _shrink(value, update, dual, valid, penalty, candidate, next_dual, errors):
    # One warp handles four columns across 48 frequency bins. The last
    # two columns model noise and are exempt from group shrinkage.
    col = tl.program_id(0) * 4 + tl.arange(0, 4)
    row = tl.arange(0, 64)
    batch = tl.program_id(1)
    active = tl.load(valid + batch * 48 + row, row < 48, 0)
    i = (batch * 48 + row[:, None]) * 74 + col[None, :]
    mask = (row[:, None] < 48) & (col[None, :] < 74)
    fit = tl.load(value + i, mask, 0.0) + tl.load(update + i, mask, 0.0)
    previous = tl.load(dual + i, mask, 0.0)
    positive = tl.where(active[:, None], tl.maximum(fit + previous, 0.0), 0.0)
    norm = tl.sqrt(tl.sum(positive * positive, 0))
    scale = tl.maximum(1.0 - tl.load(penalty + batch) / tl.maximum(norm, 1e-20), 0.0)
    z = positive * tl.where(col < 72, scale, 1.0)[None, :]
    tl.store(candidate + i, z, mask)
    tl.store(next_dual + i, previous + fit - z, mask)
    tl.store(errors + i, fit - z, mask)


@triton.jit
def _advance(errors, candidate, next_dual, z, dual, value, done, check: tl.constexpr):
    i = tl.arange(0, 4096)
    mask = i < 48 * 74
    batch = tl.program_id(0)
    i = i + batch * 48 * 74
    new = tl.load(candidate + i, mask, 0.0)
    d = tl.load(next_dual + i, mask, 0.0)
    if check:
        old = tl.load(z + i, mask, 0.0)
        delta = new - old
        err = tl.load(errors + i, mask, 0.0)
        tolerance = 1e-5 * tl.maximum(tl.sqrt(tl.sum(new * new, 0)), 1e-20)
        change = tl.maximum(tl.sum(delta * delta, 0), tl.sum(err * err, 0))
        finished = tl.load(done + batch)
        new = tl.where(finished, old, new)
        d = tl.where(finished, tl.load(dual + i, mask, 0.0), d)
        tl.debug_barrier()
        tl.store(done + batch, finished | (tl.sqrt(change) < tolerance))
    tl.store(z + i, new, mask)
    tl.store(dual + i, d, mask)
    tl.store(value + i, new - d, mask)


def solve(dictionary, correction, observed, valid, used):
    """Same 100 iterations and convergence test as TorchEventLocalizer._solve."""
    batch = len(dictionary)
    if (
        dictionary.shape != (batch, 48, 32, 74)
        or correction.shape != (batch, 48, 74, 32)
        or observed.shape != (batch, 48, 32)
        or valid.shape != (batch, 48)
        or used.shape != (batch,)
    ):
        raise ValueError("Expected planar four-channel fits on 72 directions.")
    z = dictionary.new_zeros((batch, 48, 74))
    dual = torch.zeros_like(z)
    value = torch.zeros_like(z)
    candidate = torch.empty_like(z)
    next_dual = torch.empty_like(z)
    errors = torch.empty_like(z)
    penalty = SPARSE_PENALTY * used.float().sqrt()
    done = used == 0
    valid = valid.contiguous()
    dictionary = dictionary.contiguous()
    correction = correction.contiguous()
    observed = observed.contiguous()
    update = torch.empty_like(z)
    for i in range(SPARSE_ITERATIONS):
        _project_update[(batch * 48,)](
            dictionary, correction, observed, value, update, enable_fp_fusion=False
        )
        _shrink[(19, batch)](
            value,
            update,
            dual,
            valid,
            penalty,
            candidate,
            next_dual,
            errors,
            num_warps=1,
            enable_fp_fusion=False,
        )
        _advance[(batch,)](
            errors,
            candidate,
            next_dual,
            z,
            dual,
            value,
            done,
            i > 20,
            num_warps=8,
            enable_fp_fusion=False,
        )
    return z


@triton.jit
def _select(scores, eligible, exclude, allowed, separated, indices, accepted):
    # Greedy nonmaximum suppression and centroid rejection are distinct.
    # Even a rejected peak suppresses its grid neighbors. Only an accepted
    # centroid can reject a subsequent direction within 30 degrees.
    row = tl.program_id(0)
    col = tl.arange(0, 128)
    mask = col < 72
    offset = row * 72 + col
    level = tl.load(scores + offset, mask, -float("inf"))
    remaining = tl.load(eligible + offset, mask, 0)
    valid = tl.load(allowed + offset, mask, 0)
    for i in range(18):
        maximum = tl.max(tl.where(remaining, level, -float("inf")), 0)
        index = tl.min(tl.where(remaining & (level == maximum), col, 72), 0)
        present = index < 72
        take = tl.max(tl.where((col == index) & valid, 1, 0), 0) != 0
        tl.store(indices + row * 18 + i, index)
        tl.store(accepted + row * 18 + i, take)
        removed = tl.load(exclude + index * 72 + col, mask & present, 0)
        far = tl.load(separated + (row * 72 + index) * 72 + col, mask & take, 1)
        remaining = remaining & ~removed
        valid = valid & far


def select_peaks(scores, eligible, exclusion, centers, allowed, separated):
    """Return up to 18 planar peaks in greedy order, including rejected slots."""
    batch = len(scores)
    chosen = torch.empty((batch, 18), device=scores.device, dtype=torch.long)
    accepted = torch.empty_like(chosen, dtype=torch.bool)
    _select[(batch,)](
        scores.contiguous(),
        eligible.contiguous(),
        exclusion.contiguous(),
        allowed.contiguous(),
        separated.contiguous(),
        chosen,
        accepted,
        num_warps=1,
    )
    values = centers.gather(1, chosen.clamp_max(71)[..., None].expand(-1, -1, 3))
    return torch.where((chosen < 72)[..., None], values, 0.0), accepted


@triton.jit
def _scan(
    waves,
    steering,
    row,
    freq,
    grid,
    t,
    ray,
    bands: tl.constexpr,
    times: tl.constexpr,
    rays: tl.constexpr,
):
    re = tl.full((4, rays), 0.0, tl.float64)
    im = tl.full((4, rays), 0.0, tl.float64)
    for mic in tl.static_range(4):
        i = (((row // bands * 4 + mic) * bands + freq) * times + t) * 2
        j = ((grid * 4 + mic) * 72 + ray) * 2
        a = tl.load(waves + i, t < times, 0.0)
        b = tl.load(waves + i + 1, t < times, 0.0)
        c = tl.load(steering + j)
        d = tl.load(steering + j + 1)
        re += a[:, None] * c[None, :] + b[:, None] * d[None, :]
        im += b[:, None] * c[None, :] - a[:, None] * d[None, :]
    energy = re * re + im * im
    return tl.max(energy, 1, return_indices=True)


@triton.jit
def _project(
    waves,
    steering,
    power,
    winner,
    bands: tl.constexpr,
    times: tl.constexpr,
    per_row: tl.constexpr,
):
    # Four simultaneous snapshots at one frequency. Keep the 72 complex
    # inner products in registers and return only the first maximizing ray.
    row = tl.program_id(0)
    freq = row % bands
    t = tl.program_id(1) * 4 + tl.arange(0, 4)
    grid = row if per_row else freq
    # Two exact tiles avoid evaluating 56 padded directions. Retain the
    # earlier tile on ties, including silence.
    peak, index = _scan(
        waves, steering, row, freq, grid, t, tl.arange(0, 64), bands, times, 64
    )
    tail, last = _scan(
        waves, steering, row, freq, grid, t, 64 + tl.arange(0, 8), bands, times, 8
    )
    index = tl.where(tail > peak, 64 + last, index)
    peak = tl.maximum(peak, tail)
    tl.store(power + row * times + t, peak, t < times)
    tl.store(winner + row * times + t, index, t < times)


def plane_waves(spectrum, steering):
    """Project against a shared grid or one residual steering grid per row."""
    batch, mics, bands, times = spectrum.shape
    if mics != 4 or steering.shape not in ((bands, 4, 72), (batch, bands, 4, 72)):
        raise ValueError("Expected four-channel planar spectra and 72 directions.")
    power = spectrum.real.new_empty((batch, bands, times))
    winner = torch.empty_like(power, dtype=torch.long)
    _project[(batch * bands, triton.cdiv(times, 4))](
        torch.view_as_real(spectrum.contiguous()),
        torch.view_as_real(steering.contiguous()),
        power,
        winner,
        bands,
        times,
        steering.ndim == 4,
        num_warps=2,
    )
    return power, winner
