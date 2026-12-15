"""Recent spatial evidence shared by the scalar and device implementations."""

import numpy as np


def current_activity(xp, samples, threshold_dbfs):
    """Energy in this read, without borrowing an earlier token's silence."""
    frames = samples.reshape(*samples.shape[:2], -1, 800)
    peak = xp.amax((frames**2).mean(-1), (1, 2))
    # For brief arrivals, require a simultaneous crossing on every
    # channel if neither 50 ms frame is above threshold.
    fast = samples.reshape(*samples.shape[:2], -1, 160)
    common = xp.amax(xp.amin((fast**2).mean(-1), 1), 1)
    peak = xp.maximum(peak, common)
    return (peak > 0) & (10 * xp.log10(xp.clip(peak, 1e-30, None)) >= threshold_dbfs)


def steering(positions, vectors):
    hz = np.fft.rfftfreq(512, 1 / 16000)[10:193]
    return np.exp(2j * np.pi * hz[:, None, None] * (positions @ vectors.T)[None] / 343)


def stereo_tables(positions):
    """Sample physical delays, with mirror azimuths about the local baseline."""
    x, y, z = positions[1] - positions[0]
    if z != 0 or not np.hypot(x, y):
        raise ValueError("Adaptive stereo requires a nonzero horizontal baseline.")
    axis = np.arctan2(y, x)
    # Cell centers avoid emitting two identical rays at the endfire limit.
    offset = np.arccos(np.arange(-199, 200, 2) / 200)
    rays = np.stack((axis - offset, axis + offset), axis=1)
    vectors = np.stack([np.cos(rays[:, 0]), np.sin(rays[:, 0])], axis=1)
    return steering(positions[:, :2], vectors), np.degrees(rays) % 360, np.hanning(400)


def responses(xp, samples, grid, window):
    """Pool 25 ms steered powers by RMS and excess over diffuse response."""
    m = samples.shape[1]
    frames = samples[:, :, -1600:].reshape(-1, m, 4, 400)
    spectrum = xp.fft.rfft(frames * window, 512)[..., 10:193]
    power = (xp.abs(spectrum) ** 2).mean(1, keepdims=True)
    # Soft whitening retains evidence in broadband transients without giving
    # empty bins the same weight as the few occupied bins of a narrow tone.
    white = spectrum / xp.sqrt(power + 0.1 * power.mean(-1, keepdims=True) + 1e-15)

    def beam(x):
        y = xp.einsum("fmg,bmtf->btfg", grid.conj(), x)
        energy = m * (xp.abs(x) ** 2).sum((1, 3))
        return (xp.abs(y) ** 2).sum(2) / xp.clip(energy[..., None], 1e-20, None)

    raw, broad = beam(spectrum), beam(white)
    excess = xp.clip((m * xp.amax(raw, -1) - 1) / (m - 1), 0, 1)
    weight = xp.sqrt(xp.amax((frames**2).mean(-1), 1)) * excess**2
    weight = weight / xp.clip(weight.sum(1, keepdims=True), 1e-20, None)

    def pool(x):
        return (weight[..., None] * x).sum(1)

    return pool(raw), pool(broad), raw


def stereo(xp, samples, grid, rays, window):
    """One horizontal delay, no front/back selection or point confidence."""
    raw, broad, slices = responses(xp, samples, grid, window)
    return rays[broad.argmax(-1)], xp.amax(raw, -1) >= 0.625


def refine(xp, samples, grid, vectors, window, found, mask, *, three_d, vote_window):
    """Qualify the long-window fit and recover a missing recent primary."""
    raw, broad, slices = responses(xp, samples, grid, window)
    m = samples.shape[1]
    power = (samples[:, :, -1600:].reshape(-1, m, 4, 400) ** 2).mean(-1)
    changing = xp.amax(power, (1, 2)) > 4 * xp.amin(xp.amax(power, 1), 1)
    supported = (xp.amax(raw, -1) >= (1 + 0.25 * (m - 1)) / m) | (changing & mask[:, 0])
    count = mask.sum(-1)
    # A long-window plane-wave fit can lose all eligible bins under
    # multipath. Retain separate supported events on concurrent sources.
    primary = raw if not three_d else broad
    use = count == 0
    if three_d:
        nearest = (found[:, 0] @ vectors.T).argmax(-1)
        rows = (
            np.arange(len(found))
            if xp is np
            else xp.arange(len(found), device=found.device)
        )
        use |= (count == 1) & (xp.amax(broad, -1) > broad[rows, nearest] + 0.05)
    selected = xp.where(use[:, None], vectors[primary.argmax(-1)], found[:, 0])
    # A lone clean wave can move farther than a long-window estimate
    # suggests. Require agreement of the last two slice fits and a strong
    # endpoint to avoid following an echo after the source has stopped.
    latest = slices[:, -2:]
    rays = vectors[latest.argmax(-1)]
    follow = (count <= 1) & (xp.amin(xp.amax(latest, -1), -1) > 0.98)
    follow &= (rays[:, 0] * rays[:, 1]).sum(-1) > np.cos(np.deg2rad(20))
    follow &= xp.amax(power[:, :, -1], 1) * 4 >= xp.amax(power, (1, 2))
    found[:, 0] = xp.where(follow[:, None], rays[:, 1], selected)
    mask[:, 0] |= use
    mask &= supported[:, None]
    if not three_d and m == 4:
        anchor, other, ok = _partner(xp, samples, grid, vectors, vote_window)
        # A new direction must not displace a supported primary.
        add = (
            ok
            & (count <= 1)
            & supported
            & ((count == 0) | ((anchor * found[:, 0]).sum(-1) > np.cos(np.deg2rad(30))))
        )
        first = xp.where((count == 0)[:, None], anchor, found[:, 0])
        swap = xp.arctan2(first[:, 1], first[:, 0]) % (2 * np.pi) > xp.arctan2(
            other[:, 1], other[:, 0]
        ) % (2 * np.pi)
        found[:, 0] = xp.where(
            add[:, None], xp.where(swap[:, None], other, first), found[:, 0]
        )
        found[:, 1] = xp.where(
            add[:, None], xp.where(swap[:, None], first, other), found[:, 1]
        )
        mask[:, 1] |= add
    # Direction-local power after whitening, relative to incoherent channels.
    # Nearest grid node only, never a probability or source-count estimate.
    alignment = found @ vectors.T
    node = alignment.argmax(-1)
    rows = (
        np.arange(len(found))
        if xp is np
        else xp.arange(len(found), device=found.device)
    )
    confidence = xp.clip((m * broad[rows[:, None], node] - 1) / (m - 1), 0, 1)
    if three_d:
        # A shallow vertical aperture can fit widely separated elevations
        # almost equally well. Measure support above the strongest competing
        # lobe outside a 45-degree cone. Do not suppress either observation.
        rival = xp.amax(
            xp.where(alignment < np.cos(np.pi / 4), broad[:, None, :], 0.0), -1
        )
        alternative = xp.clip((m * rival - 1) / (m - 1), 0, 1)
        confidence = xp.clip(confidence - alternative, 0, 1)
    return found, mask, confidence


def _partner(xp, samples, grid, vectors, window):
    # Broadband anchor and distinct, independently supported changes in
    # local inter-channel ratios. Six latest 32 ms slices, 50% overlap.
    frames = (
        np.lib.stride_tricks.sliding_window_view(samples, 512, axis=-1)[:, :, ::256]
        if xp is np
        else samples.unfold(2, 512, 256)
    )
    spec = xp.fft.rfft(frames * window, 512)[..., 10:90]
    m = spec.shape[1]
    power = (xp.abs(spec) ** 2).mean(1)
    white = (
        spec / (power[:, None] + power.mean(-1)[:, None, :, None] * 0.1 + 1e-15) ** 0.5
    )
    atom = grid[:80] / m**0.5
    recent = white[:, :, -6:]
    beam = xp.einsum("fmg,bmtf->btfg", atom.conj(), recent)
    level = (xp.abs(recent) ** 2).sum((1, 3))
    response = (
        (xp.abs(beam) ** 2).sum(2) / xp.clip(level[..., None], 1e-15, None)
    ).mean(1)
    anchor = response.argmax(-1)
    primary = vectors[anchor]
    total = power[:, -6:].sum(-1)
    stable = xp.amin(total, 1) > 0.25 * xp.amax(total, 1)
    # A spectral flatness check restricts cancellation to a broadband
    # interferer. A single voice or tone can be its own strongest echo.
    flat = xp.exp(xp.log(xp.clip(power[:, -6:], 1e-20, None)).mean(-1)).mean(-1)
    strong = (
        stable & (flat > power[:, -6:].mean((1, 2)) / 3) & (xp.amax(response, -1) > 0.5)
    )
    u = xp.moveaxis(atom[:, :, anchor], -1, 0)
    z = xp.einsum("bmtf->bfmt", spec)
    a = (u.conj()[..., None] * z).sum(2)
    transfer = (a[:, :, None].conj() * z).sum(-1) / xp.clip(
        (xp.abs(a) ** 2).sum(-1)[:, :, None], 1e-15, None
    )
    residual = z - transfer[..., None] * a[:, :, None]
    # Remove the predictable part of each microphone from both the
    # mixture and the steering vectors. A fixed echo also cancels.
    projected = atom[None] - u[..., None] * (u.conj()[..., None] * atom[None]).sum(
        2, keepdims=True
    )
    projected = projected / xp.clip(
        (xp.abs(projected) ** 2).sum(2, keepdims=True) ** 0.5, 1e-6, None
    )

    def votes(y, steering):
        y = y[:, :, :, -6:]
        e = (xp.abs(y) ** 2).sum(2)
        fit = xp.abs(xp.swapaxes(steering.conj(), 2, 3) @ y) ** 2 / xp.clip(
            e[:, :, None], 1e-15, None
        )
        peak = xp.amax(fit, 2)
        index = fit.argmax(2)
        weight = e * (xp.clip(peak - 0.85, 0, None) / 0.15) ** 2
        vote = weight / xp.clip(e.sum((1, 2))[:, None, None], 1e-15, None)
        # Accumulate votes within 15 degrees around each planar node.
        hist = xp.zeros_like(response)
        if xp is np:
            np.add.at(hist, (np.arange(len(z))[:, None, None], index), vote)
        else:
            hist.scatter_add_(1, index.flatten(1), vote.flatten(1))
        smooth = sum(xp.roll(hist, d, 1) for d in range(-3, 4))
        secondary = smooth * ((primary @ vectors.T) < 0.5)
        return vectors[secondary.argmax(-1)], xp.amax(secondary, -1)

    other, mass = votes(z, atom[None])
    independent, score = votes(residual, projected)
    # Discard secondary lobes visible only after nulling. Near a deep
    # null a weak mirror can dominate the entire residual.
    valid = (
        strong
        & (mass > 0.02)
        & (score > 0.05)
        & (mass > 0.1 * score)
        & ((other * independent).sum(1) > np.cos(np.deg2rad(30)))
    )
    return primary, other, valid
