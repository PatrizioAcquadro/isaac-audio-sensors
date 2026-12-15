"""Fuse the small group updates in the captured four-microphone solver."""

import torch
import triton
import triton.language as tl

from isaac_audio_sensors.core.plugins.multisource import (
    SPARSE_ITERATIONS,
    SPARSE_PENALTY,
)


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
    if dictionary.shape != (batch, 48, 32, 74) or valid.shape != (batch, 48):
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
    for i in range(SPARSE_ITERATIONS):
        residual = observed - (dictionary @ value.unsqueeze(-1)).squeeze(-1)
        update = correction @ residual.unsqueeze(-1)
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
