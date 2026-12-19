"""Recent spatial evidence shared by the scalar and device implementations."""

import numpy as np

from . import _broadband_pair

PARTNER_SAMPLES = 12800  # 800 ms of causal mixture for the transfer estimate.
HISTORY_SAMPLES = 25600  # 1.6 s at 16 kHz. Does not delay startup.


def current_activity(xp, samples, threshold_dbfs, channel_validity=None):
    """Energy in this read, without borrowing an earlier token's silence."""
    # At 30 or 60 Hz the sample clock uses fractional intervals. Keep
    # all of the current block, including its partial final 10 ms slice.
    n = samples.shape[-1]
    frames = samples.reshape(*samples.shape[:2], -1, min(800, n))
    power = (frames**2).mean(-1)
    # For brief arrivals, require a simultaneous crossing on every
    # available channel if neither 50 ms frame is above threshold.
    fast = samples[..., : n // 160 * 160].reshape(*samples.shape[:2], -1, 160)
    if n % 160:
        fast = xp.concatenate((fast, samples[:, :, None, -160:]), axis=2)
    short = (fast**2).mean(-1)
    if channel_validity is not None:
        valid = channel_validity[:, :, None]
        power = xp.where(valid, power, 0.0)
        short = xp.where(valid, short, xp.inf)
    common = xp.amax(xp.amin(short, 1), 1)
    if channel_validity is not None:
        common = xp.where(channel_validity.any(1), common, 0.0)
    peak = xp.maximum(xp.amax(power, (1, 2)), common)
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
    grid = steering(positions[:, :2], vectors)
    # Expected cross-channel term for a spherically diffuse field.
    hz = np.fft.rfftfreq(512, 1 / 16000)[10:193]
    coherence = np.sinc(2 * hz * np.hypot(x, y) / 343)
    diffuse = coherence[:, None] * (grid[:, 0].conj() * grid[:, 1]).real
    return grid, np.degrees(rays) % 360, np.hanning(400), diffuse


def responses(xp, samples, grid, window, *, paired_response=None):
    """Pool 25 ms steered powers by RMS and excess over diffuse response."""
    m = samples.shape[1]
    # The last four slices define current support. Only stereo can also
    # integrate a weak delay across the existing 250 ms context.
    frames = samples.reshape(len(samples), m, -1, 400)
    spectrum = xp.fft.rfft(frames * window, 512)[..., 10:193]
    power = (xp.abs(spectrum) ** 2).mean(1, keepdims=True)
    # Soft whitening retains evidence in broadband transients without giving
    # empty bins the same weight as the few occupied bins of a narrow tone.
    scale = xp.sqrt(power + 0.1 * power.mean(-1, keepdims=True) + 1e-15)

    def beam(x):
        y = xp.einsum("fmg,bmtf->btfg", grid.conj(), x)
        energy = m * (xp.abs(x) ** 2).sum((1, 3))
        return (xp.abs(y) ** 2).sum(2) / xp.clip(energy[..., None], 1e-20, None)

    if paired_response is None:
        raw, broad = beam(spectrum), beam(spectrum / scale)
    else:
        raw, broad = paired_response(spectrum, grid, 1 / scale)
    excess = xp.clip((m * xp.amax(raw, -1) - 1) / (m - 1), 0, 1)
    weight = xp.sqrt(xp.amax((frames**2).mean(-1), 1)) * excess**2

    def pool(x, duration):
        w = weight[:, -duration:]
        w = w / xp.clip(w.sum(1, keepdims=True), 1e-20, None)
        return (w[..., None] * x[:, -duration:]).sum(1)

    current = pool(raw, 4)
    whitened = pool(broad, 4)
    if m == 2:
        # A dominant spectral line leaves little useful evidence in the
        # other bins. For a weak broadband peak, integrate more slices.
        peak = xp.amax(whitened, 1)
        narrow = pool(
            xp.amax(power[:, 0], -1, keepdims=True)
            / xp.clip(power[:, 0].sum(-1, keepdims=True), 1e-20, None),
            4,
        )
        # Give new delay evidence more weight during motion.
        age = np.arange(1, 11) if xp is np else xp.arange(1, 11, device=weight.device)
        decay = weight * age
        history = (broad * decay[..., None]).sum(1) / xp.clip(
            decay.sum(1, keepdims=True), 1e-20, None
        )
        delay = xp.where(peak[:, None] < 0.75, history, whitened)
        whitened = xp.where((narrow > 0.4) & (peak[:, None] < 0.7), current, delay)
    return current, whitened, raw, spectrum


def _concentrated(xp, spectrum):
    power = (xp.abs(spectrum) ** 2).mean(1)
    return xp.amax(power, 2).sum(1) > 0.4 * power.sum((1, 2))


def _arrival(xp, samples, grid):
    """Steer the first 6 ms after a distinct rise over the preceding 8 ms."""
    level = (samples.reshape(len(samples), samples.shape[1], -1, 16) ** 2).mean((1, 3))
    if xp is np:
        chunks = np.lib.stride_tricks.sliding_window_view(level, 14, axis=1)
        rows = np.arange(len(level))
        offsets = np.arange(96)
        window = np.hanning(96)
    else:
        chunks = level.unfold(1, 14, 1)
        rows = xp.arange(len(level), device=samples.device)
        offsets = xp.arange(96, device=samples.device)
        window = xp.hann_window(
            96, periodic=False, dtype=samples.dtype, device=samples.device
        )
    before = chunks[..., :8].mean(-1)
    after = chunks[..., 8:].mean(-1)
    # Ignore fluctuations in a quiet tail far below the main event.
    ratio = (after / (before + 1e-15)) * (after > 0.02 * xp.amax(level, 1)[:, None])
    first = (ratio.argmax(1) + 8) * 16
    signal = xp.swapaxes(samples, 1, 2)[rows[:, None], first[:, None] + offsets]
    spectrum = xp.fft.rfft(xp.swapaxes(signal, 1, 2) * window, 512)[..., 10:193]
    beam = xp.einsum("fmg,bmf->bfg", grid.conj(), spectrum)
    energy = (xp.abs(spectrum) ** 2).sum((1, 2)) * samples.shape[1]
    fit = (xp.abs(beam) ** 2).sum(1) / xp.clip(energy[:, None], 1e-20, None)
    clear = (xp.amax(ratio, 1) > 20) & (xp.amax(fit, 1) > 0.9)
    if samples.shape[1] > 2:
        # On a noncoplanar array a common phase is not evidence of a
        # vertical arrival. The onset must favor an actual traveling wave.
        uniform = (xp.abs(spectrum.sum(1)) ** 2).sum(1)
        clear &= xp.amax(fit, 1) * energy > uniform
    return fit.argmax(1), clear, first


def _history(xp, samples, size):
    """Match the device history's left padding before the buffer fills."""
    if samples.shape[-1] >= size:
        return samples[:, :, -size:]
    padding = size - samples.shape[-1]
    if xp is np:
        return np.pad(samples, ((0, 0), (0, 0), (padding, 0)))
    return xp.nn.functional.pad(samples, (padding, 0))


def field_matrix(positions):
    """Fit pressure at the centroid and its two horizontal derivatives."""
    offsets = positions - positions.mean(0)
    return np.linalg.pinv(np.column_stack((np.ones(len(offsets)), offsets)))[:3].astype(
        np.complex128
    )


def _rotate_line(xp, ray, field, settled, current):
    # Multiplying by conjugate pressure cancels the oscillator phase.
    def gradient(wave):
        value = wave @ field.T
        g = value[:, 1:] * value[:, :1].conj()
        length = xp.sqrt((xp.abs(g) ** 2).sum(1, keepdims=True))
        return g / xp.clip(length, 1e-12, None)

    u, v = gradient(settled), gradient(current)
    # Least-squares horizontal rotation of both quadratures. Agreement
    # falls when a single rotation cannot explain the change.
    c = (u.conj() * v).sum(1).real
    s = (u[:, 0].conj() * v[:, 1] - u[:, 1].conj() * v[:, 0]).real
    agreement = xp.sqrt(c**2 + s**2)
    scale = xp.clip(agreement, 1e-12, None)
    x, y = ray[:, 0], ray[:, 1]
    return xp.stack(
        ((c * x - s * y) / scale, (s * x + c * y) / scale, ray[:, 2]), 1
    ), agreement


def _sustained(xp, samples, grid, *, motion=None):
    """Reuse an onset only while the same spatial spectral line persists."""
    samples = _history(xp, samples, HISTORY_SAMPLES)
    batch, channels, size = samples.shape

    def indices(n):
        return np.arange(n) if xp is np else xp.arange(n, device=samples.device)

    # Search for the last sharp rise over a real pre-onset noise floor.
    # Refine within 8 ms. A padded boundary alone cannot trigger recovery.
    energy = (samples.reshape(batch, channels, -1, 16) ** 2).mean((1, 3))
    slab = (
        np.lib.stride_tricks.sliding_window_view(energy, 14, axis=1)
        if xp is np
        else energy.unfold(1, 14, 1)
    )
    before, after = slab[..., :8].mean(-1), slab[..., 8:].mean(-1)
    ratio = after / (before + 1e-15)
    trigger = (
        (before > 1e-18)
        & (ratio > 10)
        & (after > 0.1 * energy[:, -50:].mean(1, keepdims=True))
    )
    axis = indices(ratio.shape[1])
    last = xp.amax(trigger * axis, 1)
    near = (xp.abs(axis[None] - last[:, None]) < 8) & (before > 1e-18)
    start = ((ratio * near).argmax(1) + 8) * 16
    rows = indices(batch)

    def segment(offset, duration):
        i = xp.clip(start + offset, 0, size - duration)
        values = xp.swapaxes(samples, 1, 2)[
            rows[:, None], i[:, None] + indices(duration)
        ]
        return xp.swapaxes(values, 1, 2)

    def transform(x):
        window = (
            np.hanning(x.shape[-1])
            if xp is np
            else xp.hann_window(
                x.shape[-1], periodic=False, device=x.device, dtype=x.dtype
            )
        )
        return xp.fft.rfft(x * window, 512)[..., 10:193]

    spectrum = transform(samples.reshape(batch, channels, -1, 400))
    end = spectrum[:, :, -1]
    band = (xp.abs(end) ** 2).sum(1).argmax(1)

    def tone(x):
        wave = x[rows, :, band]
        power = (xp.abs(wave) ** 2).sum(1)
        fraction = power / xp.clip((xp.abs(x) ** 2).sum((1, 2)), 1e-20, None)
        return wave / xp.sqrt(xp.clip(power[:, None], 1e-20, None)), fraction

    # Fit the onset before late reflections. Compare the settled
    # channel ratios (including multipath) with every subsequent 25 ms.
    first, _ = tone(transform(segment(0, 96 if motion is None else 64)))
    settled, line = tone(transform(segment(400, 400)))
    current, recent = tone(end)
    fit = xp.abs((first[:, :, None] * grid[band].conj()).sum(1)) ** 2 / channels
    peak = xp.amax(fit, 1)
    similarity = xp.abs((current * settled.conj()).sum(1)) ** 2
    comp = spectrum[rows, :, :, band]
    power = (xp.abs(comp) ** 2).sum(1)
    alignment = xp.abs((comp * settled[:, :, None].conj()).sum(1)) ** 2
    full = indices(power.shape[1]) * 400 >= start[:, None] + 400
    continuous = (power > 0.2 * (xp.abs(spectrum) ** 2).sum((1, 3))) & (
        power > 0.05 * xp.amax(power * full, 1)[:, None]
    )
    # On a raised array the additional spatial constraints let us use
    # a 4 ms onset and one settled slice if the onset spans two
    # cycles. Low frequencies and stereo need longer confirmation.
    # Require the settled slice itself to be concentrated. A short
    # broadband impulse can otherwise finish on a single ringing bin.
    early = (band + 10 >= 16) & (line > 0.4)
    required = 3 if motion is None else xp.where(early, 1, 3)
    supported = (
        trigger.any(1)
        & (recent > 0.35)
        & (line > 0.30)
        & (peak > 0.92)
        & (full.sum(1) >= required)
        & (~full | continuous).all(1)
    )
    if channels > 2:
        supported &= peak * channels > xp.abs(first.sum(1)) ** 2
    consistent = alignment > (0.995 if channels == 2 else 0.98) * power
    stable = supported & (similarity > 0.9975) & (~full | consistent).all(1)
    node = fit.argmax(1)
    if motion is None:
        return node, stable

    field, vectors = motion
    ray = vectors[node]
    moved, agreement = _rotate_line(xp, ray, field, settled, current)
    # An abrupt change of source on the same frequency invalidates the
    # onset even if the two endpoint gradients happen to align.
    step = xp.abs((comp[:, :, 1:] * comp[:, :, :-1].conj()).sum(1)) ** 2
    smooth = step > 0.95 * power[:, 1:] * power[:, :-1]
    turning = supported & (agreement > 0.98) & (~full[:, :-1] | smooth).all(1)
    return xp.where(stable[:, None], ray, moved), stable | turning


def _delay(xp, delay, spectrum, diffuse, grid, raw):
    # Diffuse energy can pull weak delay estimates toward broadside.
    # Discount half the apparent incoherent fraction, with the same
    # soft whitening as the beam. Keep the measured lobe and its sign.
    energy = (xp.abs(spectrum) ** 2).mean(1)
    power = energy[:, -4:]
    weight = power / (power + 0.1 * power.mean(-1, keepdims=True) + 1e-15)
    weight = weight.mean(1)
    weight /= xp.clip(weight.sum(1, keepdims=True), 1e-15, None)
    peak = xp.amax(delay, 1)
    corrected = delay - 0.5 * (1 - peak[:, None]) * (weight @ diffuse)
    original = delay.argmax(1)
    best = corrected.argmax(1)
    line = xp.amax(power, -1) / xp.clip(power.sum(-1), 1e-15, None)
    use = (
        (peak < 0.75)
        & (line.mean(1) < 0.35)
        & (xp.abs(original - 99.5) > 50)
        & (xp.abs(original - 99.5) < 90)  # Avoid the ill-conditioned delay limit.
        & ((original < 100) == (best < 100))
    )
    # Five grid steps are 5% of the physical one-sided delay range.
    selected = xp.where(use, original + xp.clip(best - original, -5, 5), original)

    # Diffuse-field correction can overshoot. Compare normalized onsets
    # in the last 100 ms with the unwhitened delay. If both agree on
    # a smaller delay in a coherent field, keep the uncorrected peak.
    p = energy[:, 1:]
    rise = xp.clip(p - energy[:, :-1], 0, None)
    cross = spectrum[:, 0, 1:] * spectrum[:, 1, 1:].conj()
    cross /= p + 0.1 * p.mean(-1, keepdims=True) + 1e-15
    phase = grid[:, 0].conj() * grid[:, 1]
    relative = rise[:, -4:] / xp.clip(power, 1e-18, None)
    onset = ((cross[:, -4:] * relative).sum(1) @ phase).real.argmax(1)
    direct = raw.argmax(1)
    sign = xp.where(original >= 100, 1, -1)
    veto = (
        (xp.amax(raw, 1) > 0.95)
        & (xp.abs(onset - direct) < 10)
        & ((original - onset) * sign > 5)
        & ((original - direct) * sign > 5)
    )
    selected = xp.where(veto, original, selected)
    # Only move farther toward endfire if the higher-energy leading
    # edges across the full history corroborate the recent onset.
    leading = ((cross * xp.sqrt(rise)).sum(1) @ phase).real.argmax(1)
    extend = (
        (peak < 0.75)
        & (line.mean(1) < 0.35)
        & (xp.abs(selected - 99.5) > 50)
        & (xp.abs(selected - 99.5) < 94)
        & ((onset - selected) * sign > 5)
        & ((leading - selected) * sign > 5)
    )
    selected = xp.where(extend, selected + 5 * sign, selected)
    # A strong reflection can bias even a coherent broadband peak
    # toward broadside. Require raw and rising power to independently
    # place the delay in the outer tenth of the physical range.
    edge = xp.minimum((direct - 99.5) * sign, (leading - 99.5) * sign)
    magnitude = (selected - 99.5) * sign
    advance = xp.clip(xp.minimum(direct * sign, leading * sign) - selected * sign, 0, 5)
    corroborated = (
        (edge > 90) & (magnitude > 65) & (magnitude < 94) & (line.mean(1) < 0.35)
    )
    return xp.where(corroborated, selected + advance * sign, selected)


def stereo(xp, samples, grid, rays, window, diffuse):
    """One horizontal delay, no front/back selection or point confidence."""
    sustained, stable = _sustained(xp, samples, grid)
    samples = samples[:, :, -4000:]
    raw, delay, _, spectrum = responses(xp, samples, grid, window)
    node, clear, _ = _arrival(xp, samples, grid)
    line = _concentrated(xp, spectrum[:, :, -4:])
    selected = xp.where(
        clear & line, node, _delay(xp, delay, spectrum, diffuse, grid, raw)
    )
    selected = xp.where(stable, sustained, selected)
    return rays[selected], xp.amax(raw, -1) >= 0.625


def _inconsistent_tone(xp, spectrum, grid):
    """Check whether a dominant tone can support a single 3D wavefront."""
    # A spatially uniform phase can occur in a standing wave. On a
    # noncoplanar array it is not a possible far-field propagation delay.
    # Compare with *all* physical rays, including the vertical poles.
    power = (xp.abs(spectrum) ** 2).mean(1)
    rows = (
        np.arange(len(power))
        if xp is np
        else xp.arange(len(power), device=power.device)
    )
    frame = power.sum(2).argmax(1)
    band = power[rows, frame].argmax(1)
    narrow = power[rows, frame, band] > power[rows, frame].sum(1) / 3
    wave = xp.swapaxes(spectrum, 1, 3)[rows, band, frame]
    level = xp.abs(wave)
    unequal = xp.amin(level, 1) < 0.6 * xp.amax(level, 1)
    phase = wave / xp.clip(level, 1e-12, None)
    uniform = xp.abs(phase.mean(1)) ** 2
    travel = xp.abs((phase[..., None] * grid[band].conj()).mean(1)) ** 2
    return narrow & unequal & (uniform > xp.amax(travel, 1) + 0.01)


def refine(
    xp,
    samples,
    grid,
    vectors,
    window,
    found,
    mask,
    *,
    three_d,
    vote_window,
    field=None,
    compensated_tone=None,
    yaw=None,
    project=None,
    recent_responses=None,
    submit=None,
    pairs=None,
    pending_pair=None,
):
    """Qualify the long-window fit and recover a missing recent primary."""
    if recent_responses is None:
        recent_responses = responses(xp, samples[:, :, -1600:], grid, window)
    raw, broad, slices, spectrum = recent_responses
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
    if three_d:
        supported &= (count > 1) | ~_inconsistent_tone(xp, spectrum, grid)
        # Interpolate the local lobe on the unit sphere. Working in XYZ
        # avoids wraparound and keeps a peak across the pole contiguous.
        neighborhood = (found[:, 0] @ vectors.T) > np.cos(np.pi / 8)
        floor = xp.amin(xp.where(neighborhood, broad, 2.0), 1)
        weights = xp.clip(broad - floor[:, None], 0, None) * neighborhood
        center = weights @ vectors
        length = (center**2).sum(1, keepdims=True) ** 0.5
        found[:, 0] = xp.where(
            (count[:, None] <= 1) & (length > 1e-12),
            center / xp.clip(length, 1e-12, None),
            found[:, 0],
        )
        # Direct energy at a sharp onset can precede the reflected field.
        node, clear, _ = _arrival(xp, samples[:, :, -3200:], grid)
        line = _concentrated(xp, spectrum) & (count <= 1)
        recover = line & clear & (xp.amax(raw, 1) < 0.95)
        found[:, 0] = xp.where(recover[:, None], vectors[node], found[:, 0])
        # Abstain on a flat, poorly fitting tonal field unless an
        # independent onset supports the ray. Scale by the available
        # contrast between diffuse (1/m) and coherent (1) power.
        spread = xp.amax(broad, 1) - xp.amin(broad, 1)
        flat = (spread < 0.1 * (m - 1) / m) & (xp.amax(raw, 1) < 0.85)
        supported = (supported & ~(line & flat)) | recover
        sustained, stable = _sustained(xp, samples, grid, motion=(field, vectors))
        stable &= count <= 1
        found[:, 0] = xp.where(stable[:, None], sustained, found[:, 0])
        mask[:, 0] |= stable
        supported |= stable
    mask &= supported[:, None]
    if not three_d and m == 4:
        # Both secondary tests read the same primary. Finish both before
        # updating the first event or its mask.
        args = xp, samples, grid, vectors, vote_window, found[:, 0]
        pending = (
            submit(_independent_partner, *args, project=project) if submit else None
        )
        anchor, other, ok = _partner(
            xp,
            samples[:, :, -3200:],
            grid,
            vectors,
            vote_window,
            found[:, 0],
            count == 1,
            project=project,
        )
        # A new direction must not displace a supported primary.
        add = (
            ok
            & (count <= 1)
            & supported
            & ((count == 0) | ((anchor * found[:, 0]).sum(-1) > np.cos(np.deg2rad(30))))
        )
        partner, independent, evidence = (
            pending() if pending else _independent_partner(*args, project=project)
        )
        extra = ~add & independent & (mask.sum(1) == 1)
        other = xp.where(extra[:, None], partner, other)
        add |= extra
        first = xp.where(((count == 0) & ~extra)[:, None], anchor, found[:, 0])
        _insert_partner(xp, found, mask, first, other, add)
        _intermittent_pair(xp, vectors, found, mask, *evidence, yaw=yaw)
        if pairs is not None:
            left, right, valid = (
                pending_pair()
                if pending_pair
                else _broadband_pair.estimate(
                    xp, samples[:, :, -3200:], grid, vote_window, broad, spectrum, pairs
                )
            )
            # The joint fit can replace a split or missed peak. Preserve
            # higher cardinalities and the original path on weak evidence.
            valid &= count <= 2
            found[:, 0] = xp.where(valid[:, None], vectors[left], found[:, 0])
            found[:, 1] = xp.where(valid[:, None], vectors[right], found[:, 1])
            mask[:, :2] |= valid[:, None]
        # A new impulse at the end of a Hann window can be nearly
        # invisible to the fit. Recenter on its leading edge. Only
        # correct a conflicting singleton after a sustained quiet gap.
        tip = samples[:, :, -96:]
        floor = (samples[:, :, -1600:-96] ** 2).mean((1, 2))
        rising = (tip**2).mean((1, 2)) > 20 * (floor + 1e-15)
        onset, clear, _ = _arrival(xp, samples[:, :, -224:], grid)
        conflict = (found[:, 0] * vectors[onset]).sum(1) < np.cos(np.deg2rad(30))
        update = rising & clear & conflict & (mask.sum(1) == 1)
        found[:, 0] = xp.where(update[:, None], vectors[onset], found[:, 0])
        if compensated_tone is not None:
            direction, use = compensated_tone
            # The separate tone correction only refines a singleton.
            use = use & (mask.sum(1) == 1)
            found[:, 0] = xp.where(use[:, None], direction, found[:, 0])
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


def _planar_separation(xp, first, second):
    """Shortest distance in degrees between nodes on the 5° azimuth grid."""
    # A dot product for exactly 60° can round to either side of 0.5
    # across CPU and GPU reductions. Keep the strict boundaries exact.
    distance = xp.abs(first - second)
    return 5 * xp.minimum(distance, 72 - distance)


def _direction_fit(xp, waves, steering, energy, floor, project):
    """Strongest direction in each frequency bin and time slice."""
    if project is not None:
        # All rays share one denominator. Reduce before normalizing so
        # we can leave the full direction grid in the CUDA kernel.
        power, index = project(xp.swapaxes(waves, 1, 2), steering)
        return power / xp.clip(energy, floor, None), index, None
    if steering.ndim == 3:
        steering = steering[None]
    fit = xp.abs(xp.swapaxes(steering.conj(), 2, 3) @ waves) ** 2 / xp.clip(
        energy[:, :, None], floor, None
    )
    return xp.amax(fit, 2), fit.argmax(2), fit


def _partner(xp, samples, grid, vectors, window, reference, single, *, project=None):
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

    def histogram(index, vote):
        hist = _histogram(xp, index, vote)
        return sum(xp.roll(hist, d, 1) for d in range(-3, 4))

    nodes = np.arange(72) if xp is np else xp.arange(72, device=z.device)
    separation = _planar_separation(xp, anchor[:, None], nodes)

    def votes(y, steering):
        y = y[:, :, :, -6:]
        e = (xp.abs(y) ** 2).sum(2)
        peak, index, fit = _direction_fit(xp, y, steering, e, 1e-15, project)
        weight = e * (xp.clip(peak - 0.85, 0, None) / 0.15) ** 2
        vote = weight / xp.clip(e.sum((1, 2))[:, None, None], 1e-15, None)
        secondary = histogram(index, vote) * (separation > 60)
        return secondary.argmax(-1), xp.amax(secondary, -1), peak, index, e, fit

    other, mass, peak, index, mixed, fit = votes(z, atom)
    independent, score, _, _, _, _ = votes(residual, projected)
    # Discard secondary lobes visible only after nulling. Near a deep
    # null a weak mirror can dominate the entire residual.
    valid = (
        strong
        & (mass > 0.02)
        & (score > 0.05)
        & (mass > 0.1 * score)
        & (_planar_separation(xp, other, independent) < 30)
    )
    # A brief independent signal can be weak in the full mixture.
    # Weight its original direction votes by spectral excess after
    # removing the direct plane wave. Estimate the local background
    # over this context in a ±250 Hz neighborhood.
    blocked = z - u[..., None] * a[:, :, None]
    energy = (xp.abs(blocked) ** 2).sum(2)
    avg = energy.mean(-1)
    if xp is np:
        from scipy.ndimage import uniform_filter1d

        def smooth(x):
            return uniform_filter1d(x, size=17, axis=-1, mode="constant")

        floor = smooth(avg) / smooth(np.ones_like(avg))
    else:
        floor = xp.nn.functional.avg_pool1d(
            avg[:, None], 17, stride=1, padding=8, count_include_pad=False
        )[:, 0]
    ratio = energy[:, :, -6:] / xp.clip(floor[:, :, None], 1e-15, None)
    excess = xp.clip(ratio - 2, 0, None)
    votes_extra = histogram(index, excess * xp.clip(peak - 0.82, 0, None) ** 2)
    votes_extra *= separation > 45
    candidate = votes_extra.argmax(-1)
    eligible = strong & (xp.amax(votes_extra, 1) > 0.5)

    # Two changing, spectrally sparse arrivals may have no stable
    # broadband anchor. Only supplement an existing single direction.
    sparse = flat < power[:, -6:].mean((1, 2)) / 4
    focus = (reference @ vectors.T).argmax(1)
    if fit is None:
        # Only the reference ray is needed in addition to the winner.
        direction = xp.moveaxis(atom[:, :, focus], -1, 0)
        beam = (direction.conj()[..., None] * z[..., -6:]).sum(2)
        primary_fit = xp.abs(beam) ** 2 / xp.clip(mixed, 1e-15, None)
    else:
        rows = (
            np.arange(len(peak))
            if xp is np
            else xp.arange(len(peak), device=peak.device)
        )
        primary_fit = fit[rows, :, focus]
    second, clear = _sparse_partner(
        xp, vectors, nodes, reference, focus, peak, index, mixed, primary_fit
    )
    broadband = valid | eligible
    return (
        xp.where(broadband[:, None], primary, reference),
        xp.where(
            broadband[:, None], vectors[xp.where(valid, other, candidate)], second
        ),
        broadband | (single & sparse & clear),
    )


def _sparse_partner(
    xp, vectors, nodes, reference, focus, peak, index, energy, primary_fit
):
    rows = (
        np.arange(len(peak)) if xp is np else xp.arange(len(peak), device=peak.device)
    )
    # If the primary fits a bin almost as well as the winner, that
    # bin cannot distinguish a second direction from a spatial alias.
    primary_bin = _planar_separation(xp, index, focus[:, None, None]) <= 15
    peak = peak * (primary_bin | (peak > primary_fit + 0.04))
    # Keep very coherent time-frequency bins. Soft whitening limits
    # the contribution of one loud band without amplifying quiet bins.
    coherence = xp.clip((peak - 0.98) / 0.02, 0, None) ** 2
    votes = coherence * energy / (energy + 0.1 * energy.mean(1, keepdims=True) + 1e-15)
    ray, level, dominant, _, _, _, distinct = _vote_peak(
        xp, vectors, nodes, rows, focus, index, votes, 65
    )
    # Empirical support in equivalent full votes. Require a distinct
    # runner-up spanning multiple slices with recent evidence.
    clear = (
        (level > 2)
        & (dominant > 2)
        & (level > 0.1 * dominant)
        & distinct
        & ((ray * reference).sum(1) < np.cos(np.deg2rad(65)))
    )
    return ray, clear


def _separate_peaks(xp, nodes, focus, strength, separation):
    # Check local maxima before excluding the primary. Otherwise the
    # shoulder of its lobe can become the largest remaining peak.
    distance = _planar_separation(xp, focus[:, None], nodes)
    local = xp.amax(xp.stack([xp.roll(strength, j, 1) for j in range(-4, 5)], 1), 1)
    peaks = strength * ((distance > separation) & (strength >= local))
    return peaks, distance


def _vote_peak(
    xp, vectors, nodes, rows, focus, index, votes, separation, *, persistent=False
):
    """Pool adjacent azimuths, retaining the per-slice temporal evidence."""
    shape = (len(votes), votes.shape[2], len(nodes))
    if xp is np:
        hist = np.zeros(shape, dtype=votes.dtype)
        np.add.at(
            hist, (rows[:, None, None], np.arange(shape[1])[None, None], index), votes
        )
    else:
        hist = votes.new_zeros(shape)
        hist.scatter_add_(2, index.transpose(1, 2), votes.transpose(1, 2))
    pooled = sum(xp.roll(hist, j, 2) for j in range(-3, 4))
    strength = pooled.sum(1)
    peaks, distance = _separate_peaks(xp, nodes, focus, strength, separation)
    node = peaks.argmax(1)
    level = peaks[rows, node]
    centered = _planar_separation(xp, node[:, None], nodes)
    competing = xp.amax(peaks * (centered > 30), 1)
    dominant = xp.amax(strength * (distance <= 15), 1)
    slices = pooled[rows, :, node]
    weights = hist.sum(1) * (centered <= 15)
    ray = weights @ vectors
    ray /= xp.clip((ray**2).sum(1, keepdims=True) ** 0.5, 1e-12, None)
    distinct = level > 2 * competing
    if persistent:
        # Require the last 112 ms to independently select the same
        # lobe as the full 336 ms.
        recent, _ = _separate_peaks(xp, nodes, focus, pooled[:, -6:].sum(1), separation)
        distinct &= _planar_separation(xp, node, recent.argmax(1)) <= 10
    else:
        distinct &= (xp.amax(slices, 1) < 0.75 * level) & (
            slices[:, -3:].sum(1) > 0.25 * level
        )
    primary = pooled[rows, :, focus]
    return ray, level, dominant, node, slices, primary, distinct


def _independent_partner(
    xp, samples, grid, vectors, window, reference, *, project=None
):
    """Recover dispersed secondary energy masked by a dominant arrival."""
    samples = _history(xp, samples, PARTNER_SAMPLES)
    frames = (
        np.lib.stride_tricks.sliding_window_view(samples, 512, axis=-1)[:, :, ::256]
        if xp is np
        else samples.unfold(2, 512, 256)
    )
    z = xp.einsum("bmtf->bfmt", xp.fft.rfft(frames * window, 512)[..., 10:90])
    y = z[:, :, :, -20:]
    focus = (reference @ vectors.T).argmax(1)
    atom = grid[:80] * 0.5
    u = xp.moveaxis(atom[:, :, focus], -1, 0)
    # Fit a fixed per-frequency transfer from the primary beam to
    # each channel. Compare short and medium horizons on the same bins.
    a = (u.conj()[..., None] * z).sum(2)
    transfer = (a[:, :, None].conj() * z).sum(3) / xp.clip(
        (xp.abs(a) ** 2).sum(2, keepdims=True), 1e-18, None
    )
    residual = y - transfer[..., None] * a[:, :, None, -20:]
    history = z[..., -40:]
    e = (xp.abs(history) ** 2).sum(2)
    peak, index, _ = _direction_fit(xp, history, atom, e, 1e-18, project)
    evidence = z, atom, peak, index, e
    peak, index, e = (value[..., -20:] for value in (peak, index, e))
    prior = xp.abs(a[:, :, -20:]) ** 2
    nodes = np.arange(72) if xp is np else xp.arange(72, device=z.device)
    sep = _planar_separation(xp, index, focus[:, None, None])
    persistent, present, corroborate = _persistent_partner(
        xp, vectors, nodes, focus, index, peak, prior, sep, e, residual
    )
    prior, e = prior[:, :, -6:], e[:, :, -6:]
    peak, index, sep = peak[:, :, -6:], index[:, :, -6:], sep[:, :, -6:]
    residual = residual[..., -6:]
    quality = prior.sum((1, 2)) / xp.clip(e.sum((1, 2)), 1e-18, None)
    weight = (
        xp.clip((peak - 0.84) / 0.16, 0, None) ** 2
        * e
        / (e + 0.1 * e.mean(1, keepdims=True) + 1e-18)
    )
    weight *= (sep <= 15) | (peak > prior / xp.clip(e, 1e-18, None) + 0.07)
    if xp is np:
        rows, freq = np.arange(len(y)), np.arange(80)
    else:
        rows = xp.arange(len(y), device=z.device)
        freq = xp.arange(80, device=z.device)
    ray, level, _, node, slices, support, distinct = _vote_peak(
        xp, vectors, nodes, rows, focus, index, weight, 55
    )
    dominant = support.sum(1)
    # Estimate how much of the proposed partner the observed transfer
    # fails to predict, and require evidence across several bands.
    w = (
        weight
        * (_planar_separation(xp, index, node[:, None, None]) <= 15)
        / xp.clip(level[:, None, None], 1e-18, None)
    )
    frac = (w * (xp.abs(residual) ** 2).sum(2) / xp.clip(e, 1e-18, None)).sum((1, 2))
    band = w.sum(2)
    center = (band * freq).sum(1)
    span = (band * xp.abs(freq - center[:, None])).sum(1)
    flat = xp.exp(xp.log(e + 1e-20).mean(1)).mean(1) / xp.clip(
        e.mean((1, 2)), 1e-18, None
    )
    # A reflected copy tends to follow the same temporal envelope.
    agreement = xp.minimum(slices, support).sum(1)
    ok = (level > 6) & (dominant > 3) & distinct
    ok &= (
        (quality > 0.9)
        & (flat < 0.25)
        & (frac > 0.2)
        & (span > 3)
        & (agreement < 0.6 * level)
    )
    # A short peak can be too faint to stand alone. Let it corroborate
    # the longer fit only when both independently choose the same lobe.
    same = (ray * persistent).sum(1) > np.cos(np.deg2rad(10))
    present |= corroborate & distinct & same & (quality > 0.9)
    present &= (quality > 0.5) & (flat < 0.25)
    return xp.where(ok[:, None], ray, persistent), ok | present, (*evidence, flat)


def _persistent_partner(
    xp, vectors, nodes, focus, index, peak, prior, sep, e, residual
):
    """Integrate scattered direct arrivals without carrying a stopped voice."""
    rows = np.arange(len(e)) if xp is np else xp.arange(len(e), device=e.device)
    weight = (
        xp.clip((peak - 0.80) / 0.20, 0, None) ** 2
        * e
        / (e + 0.1 * e.mean(1, keepdims=True) + 1e-18)
    )
    weight *= (sep <= 15) | (peak > prior / xp.clip(e, 1e-18, None) + 0.08)
    ray, level, _, node, slices, support, distinct = _vote_peak(
        xp, vectors, nodes, rows, focus, index, weight, 55, persistent=True
    )
    # Require continuing votes from both directions.
    votes = slices[:, -6:].sum(1)
    earlier = slices[:, :-6].sum(1)
    ok = (
        distinct
        & (level < support.sum(1))
        & (support[:, -6:].sum(1) > 3)
        & (votes > 2)
        & (xp.amax(slices[:, -6:], 1) < 0.75 * votes)
        & (slices[:, -1] > 0.15)
    )
    # A room tail can retain its direction as it decays. Require the
    # unexplained power in the lobe to persist, not just the vote count.
    local = weight * (_planar_separation(xp, index, node[:, None, None]) <= 15)
    # Reject a transient or one harmonic leaking into neighboring bins.
    ok &= (local[:, :, -6:].sum(2) > 0.2).sum(1) >= 4
    innovation = local * (xp.abs(residual) ** 2).sum(2)
    fraction = (innovation[:, :, -6:] / xp.clip(e[:, :, -6:], 1e-18, None)).sum((1, 2))
    power = innovation.sum(1)
    ok &= (fraction > 0.15 * votes) & (
        power[:, -6:].mean(1) > 0.25 * power[:, :-6].mean(1)
    )
    overlap = xp.minimum(slices, support).sum(1)
    # With independent short-window confirmation, require a majority
    # of unshared support and continued dominance of the primary.
    # A delayed copy can outlive the primary in a band. Require most
    # recent votes to rival the preceding 48 ms of primary power in
    # their own bins, even when the primary dominates overall.
    previous = xp.maximum(prior[:, :, -9:-3], prior[:, :, -8:-2])
    previous = xp.maximum(previous, prior[:, :, -7:-1])
    independent = local[:, :, -6:] * (2 * e[:, :, -6:] > previous)
    sustained = ok & (earlier > 5)
    corroborate = (
        sustained
        & (2 * overlap < level)
        & (2 * independent.sum((1, 2)) > votes)
        & (votes < support[:, -6:].sum(1))
        & (xp.amin(slices[:, -3:], 1) > 0.15)
    )
    # A rising partner may have little early support. Require coherent
    # arrivals across at least four bins and three slices which exceed
    # even the preceding 64 ms of the dominant beam in those bins.
    strongest = xp.maximum(previous, prior[:, :, -10:-4])
    direct = local[:, :, -6:] * (e[:, :, -6:] > strongest) * (peak[:, :, -6:] > 0.9)
    rising = (
        ok
        & (earlier > 2)
        & (overlap < 0.6 * level)
        & (votes < support[:, -6:].sum(1))
        & (xp.amin(slices[:, -3:], 1) > 0.15)
        & ((direct.sum(2) > 0.1).sum(1) >= 4)
        & ((direct.sum(1) > 0.1).sum(1) >= 3)
    )
    return ray, (sustained & (overlap < 0.45 * level)) | rising, corroborate


def _intermittent_pair(
    xp, vectors, found, mask, spectrum, atom, peak, index, energy, flat, *, yaw=None
):
    """Test both directions for new, nearly simultaneous energy in separate bins."""

    # Forty overlapping slices span 656 ms. Compare each with the preceding
    # four hops (64 ms) of the opposite beam, even for the earliest slice.
    shift = None
    margin = 0.0
    # Rotate each vote into the latest array frame. Steer the two
    # beams in the original frame of each slice, including the lookback.
    if yaw is not None and yaw.shape[1] >= 45 * 256:
        yaw = yaw[:, -45 * 256 :]
        valid = xp.isfinite(yaw).all(1, keepdims=True)
        delta = xp.where(valid, yaw[:, 255:-256:256] - yaw[:, -1:], 0)
        shift = xp.round(delta * (36 / np.pi))
        shift = shift.astype(int) if xp is np else shift.long()
        index = (index + shift[:, None, -40:]) % 72
        # Quantizing head turns can move a diffuse peak between bins.
        # Require extra current support only when realignment occurred.
        margin = 0.25 * (shift != 0).any(1)

    def beam(node):
        if shift is None:
            wave = xp.moveaxis(atom[:, :, node], -1, 0)[..., None]
        else:
            local = (node[:, None] - shift) % 72
            wave = xp.moveaxis(atom[:, :, local], 2, 0)
        power = xp.abs((wave.conj() * spectrum[..., -44:]).sum(2)) ** 2
        past = xp.maximum(power[..., :-4], power[..., 1:-3])
        past = xp.maximum(past, xp.maximum(power[..., 2:-2], power[..., 3:-1]))
        return power[..., 4:], past

    nodes = np.arange(72) if xp is np else xp.arange(72, device=energy.device)
    first = (found[:, 0] @ vectors.T).argmax(1)
    primary, past = beam(first)
    # A few loud harmonics can dominate the mean. Blend in the geometric
    # mean so that quieter bands can still contribute coherent votes.
    floor = xp.exp(xp.log(energy + 1e-18).mean(1, keepdims=True))
    scale = energy + 1.5 * floor + 0.03 * energy.mean(1, keepdims=True)
    weight = xp.clip((peak - 0.8) / 0.2, 0, None) ** 2 * energy / scale
    distinct = (peak - 0.08) * energy > primary
    votes = weight * distinct * energy / (energy + 4 * past + 1e-18)
    hist = _histogram(xp, index, votes)
    pooled = sum(xp.roll(hist, j, 1) for j in range(-3, 4))
    pooled *= _planar_separation(xp, first[:, None], nodes) > 55
    candidate = pooled.argmax(1)
    distance = _planar_separation(xp, candidate[:, None], nodes)
    rival = xp.amax(pooled * (distance > 30), 1)
    clear = xp.amax(pooled, 1) > 1.5 * rival

    sparse = flat < 0.25
    count = mask.sum(1)
    existing = (found[:, 1] @ vectors.T).argmax(1)
    second = xp.where(count == 2, existing, candidate)
    other, previous = beam(second)
    contrast = (primary - other) / (energy + 1e-18)
    # Discount energy already explained by the opposite beam. Require
    # both current contrast and recent power above the quietest slice.
    background = xp.amin(floor, (1, 2))

    def evidence(node, advantage, earlier):
        local = _planar_separation(xp, index, node[:, None, None]) <= 15
        support = weight * local * xp.clip((advantage - 0.08) / 0.5, 0, 1)
        direct = (support * (energy > 4 * earlier)).sum(1)
        recent = support[:, :, -6:]
        power = energy[:, :, -6:]
        fresh = recent * power**2 / (power + earlier[:, :, -6:] + 1e-18)
        # Require stronger support when none of it is an independent rise.
        amount = recent.sum((1, 2))
        power_support = fresh.sum((1, 2))
        present = (amount > 0.25) & (power_support > 16 * background)
        # One coherent bin can be a reflection. To corroborate an uneven
        # pair require more than one full vote and four times the ordinary
        # power support, independently in each direction.
        strong_now = (amount > 1) & (power_support > 64 * background)
        rises = direct[:, -6:].sum(1)
        present &= (amount > 0.25 + margin) | (rises > 0)
        # Positive excess power pointing into this lobe, including
        # less coherent bins that low-level speech may still occupy.
        selected = local[:, :, -6:] * xp.clip(advantage[:, :, -6:], 0, None)
        excess = (selected * power).sum((1, 2))
        return direct, present, rises, excess, strong_now, support

    a, now_a, rises_a, energy_a, strong_a, votes_a = evidence(first, contrast, previous)
    b, now_b, rises_b, energy_b, strong_b, votes_b = evidence(second, -contrast, past)

    # Two peaks in disjoint intervals can describe a single moving source.
    def adjacent(values):
        return values[:, :-2] + values[:, 1:-1] + values[:, 2:]

    overlap = xp.minimum(adjacent(a), adjacent(b)).sum(1) / 3
    add = (count == 1) & clear & now_a & now_b
    # With less spectral sparsity demand better balanced rises. A small
    # collection of outlying bins may just follow the dominant sound.
    left, right = a.sum(1), b.sum(1)
    weak, strong = xp.minimum(left, right), xp.maximum(left, right)
    independent = xp.minimum(rises_a, rises_b)
    sustained = (overlap > 0.75) & (weak > flat * strong)
    # Strong recent evidence in both lobes can corroborate overlapping
    # rises even when one talker dominated the longer history.
    confirmed = (overlap > 0.75) & strong_a & strong_b
    # A short mask may leave fewer than one full vote now. Require a
    # fresh independent rise and substantial history in that same lobe,
    # with the opposite lobe still strongly supported.
    renewed_a = (left > 8) & (rises_a > 0) & (energy_a > 64 * background)
    renewed_b = (right > 8) & (rises_b > 0) & (energy_b > 64 * background)
    confirmed |= (overlap > 0.75) & ((strong_a & renewed_b) | (strong_b & renewed_a))
    usual = sparse & (sustained | (independent > 0.5 + margin))
    add &= (weak > 2.5) & (usual | confirmed)
    if shift is not None:
        # Only compare the histories in a common array frame.
        supported = _simultaneous_support(
            xp,
            votes_a,
            votes_b,
            a,
            b,
            peak,
            sparse,
            xp.minimum(energy_a, energy_b),
            background,
        )
        add |= (count == 1) & clear & valid[:, 0] & (weak > 2.5) & supported

    # Follow small motion inside the proposed lobe with the last 112 ms.
    recent = _histogram(xp, index[..., -6:], (weight * distinct)[..., -6:])

    def normalized(ray):
        return ray / xp.clip((ray**2).sum(1, keepdims=True) ** 0.5, 1e-18, None)

    prior_ray = normalized((hist * (distance <= 15)) @ vectors)
    latest = normalized((recent * (distance <= 35)) @ vectors)
    ray = normalized(prior_ray + 2 * latest)
    add &= (ray * found[:, 0]).sum(1) < np.cos(np.deg2rad(50))
    # A previously split pair can have almost all its independent energy
    # on one side. Suppress only that unsupported partner.
    wide = (count == 2) & (_planar_separation(xp, first, second) > 55)
    reject = wide & sparse & (weak < 0.2) & (strong > 4)
    swap = reject & (left < right)
    # A momentary spectral peak can survive after the talker stops.
    # A new arrival after silence has no earlier activity to decay.
    was_active = xp.amax(floor[:, :, :-6], (1, 2)) > 4 * background
    quiet = xp.minimum(energy_a, energy_b) < 32 * background
    # Check the quieter lobe's own history. During turn-taking it may
    # have stronger accumulated evidence despite a short mask.
    quieter_a = energy_a < energy_b
    paused = wide & ~reject & was_active & quiet
    paused &= xp.where(quieter_a, rises_a, rises_b) < 0.25
    paused &= ~sparse | (xp.where(quieter_a, left, right) < 8)
    swap |= paused & quieter_a
    reject |= paused
    found[:, 0] = xp.where(swap[:, None], found[:, 1], found[:, 0])
    mask[:, 1] &= ~reject
    _insert_partner(xp, found, mask, found[:, 0], ray, add)

    # A few bins of the louder talker can pull a short fit toward a
    # reflection. Average coherent arrivals over 400 ms, in the current
    # array frame when yaw is available. Only move existing bearings.
    if shift is not None:
        votes = _histogram(xp, index[..., -24:], weight[..., -24:])
        _center_pair(xp, vectors, nodes, votes, found, mask, sparse & valid[:, 0])


def _simultaneous_support(xp, votes_a, votes_b, a, b, peak, sparse, excess, background):
    """Check for continuing evidence when the opposite beam masks a rise."""
    # With two sustained sources there may be few new onsets. Require
    # simultaneous votes in both the 656 ms history and the last 112 ms.
    first, second = votes_a.sum(1), votes_b.sum(1)
    joint = (first > 0.5) & (second > 0.5)
    sustained = (joint.sum(1) >= 8) & (joint[:, -6:].sum(1) >= 2)

    # For sparse arrivals, corroborate each side with sharply steered
    # bins in multiple slices or repeated independent rises. Both sides
    # must still be audible in the last 64 ms.
    sharp = peak[..., -6:] > 0.94

    def repeated(votes):
        slices = (votes[..., -6:] * sharp).sum(1)
        return (slices > 0.25).sum(1) >= 3

    def renewed(rises):
        return (rises[:, -12:].sum(1) > 2.5) & (rises[:, -6:].sum(1) > 0.25)

    recent = xp.minimum(first[:, -3:].sum(1), second[:, -3:].sum(1))
    current = (recent > 0.5) & (excess > 64 * background)
    clear = (repeated(votes_a) & repeated(votes_b)) | (renewed(a) & renewed(b))
    return sustained | (sparse & current & clear)


def _center_pair(xp, vectors, nodes, votes, found, mask, sparse):
    """Refine a sparse pair without pooling either lobe into its neighbor."""
    pair = sparse & mask[:, 0] & mask[:, 1] & (mask.sum(1) == 2)
    focus = (found[:, :2] @ vectors.T).argmax(-1)
    # Disjoint 35 degree neighborhoods prevent double-counting a vote.
    pair &= _planar_separation(xp, focus[:, 0], focus[:, 1]) > 70
    distance = _planar_separation(xp, focus[:, :, None], nodes)
    local = votes[:, None, :] * (distance <= 35)
    pair &= xp.amin(local.sum(2), 1) > 2.5
    rays = local @ vectors
    rays /= xp.clip((rays**2).sum(2, keepdims=True) ** 0.5, 1e-18, None)
    first, second = rays[:, 0], rays[:, 1]
    pair &= (first * second).sum(1) < np.cos(np.deg2rad(50))
    _insert_partner(xp, found, mask, first, second, pair)


def _histogram(xp, index, votes):
    if xp is np:
        hist = np.zeros((len(votes), 72), dtype=votes.dtype)
        np.add.at(hist, (np.arange(len(votes))[:, None, None], index), votes)
    else:
        hist = votes.new_zeros((len(votes), 72))
        hist.scatter_add_(1, index.flatten(1), votes.flatten(1))
    return hist


def _insert_partner(xp, found, mask, first, other, add):
    # Compute both before writing. The primary may be a view into found.
    swap = xp.arctan2(first[:, 1], first[:, 0]) % (2 * np.pi) > xp.arctan2(
        other[:, 1], other[:, 0]
    ) % (2 * np.pi)
    found[:, 1] = xp.where(
        add[:, None], xp.where(swap[:, None], first, other), found[:, 1]
    )
    found[:, 0] = xp.where(
        add[:, None], xp.where(swap[:, None], other, first), found[:, 0]
    )
    mask[:, 1] |= add


def suppress_echo(xp, samples):
    """Compare long-lag peaks in pressure and spatial residual cepstra."""
    x = _history(xp, samples, PARTNER_SAMPLES)
    # A delayed wave from a different direction can reinforce pressure
    # but cancel in the channel differences. Requiring opposite signs
    # rejects many periodic sources and repeated microphone noise.
    pressure = x.mean(1, keepdims=True)
    signals = xp.concatenate((pressure, x - pressure), 1)
    power = xp.abs(xp.fft.rfft(signals, 16384)) ** 2
    cepstrum = xp.fft.irfft(xp.log(power + 1e-20))[..., 1024:3841]
    common = cepstrum[:, 0]
    spatial = cepstrum[:, 1:].mean(1)
    contrast = common - spatial

    def rms(signal):
        return (signal**2).mean(1, keepdims=True) ** 0.5

    clear = (common > 6 * rms(common)) & (contrast > 6 * rms(contrast))
    clear &= spatial < -2 * rms(spatial)
    lag = (contrast * clear).argmax(1) + 1024
    if xp is np:
        times = np.arange(PARTNER_SAMPLES)
        rows = np.arange(len(x))
    else:
        times = xp.arange(PARTNER_SAMPLES, device=x.device)
        rows = xp.arange(len(x), device=x.device)
    # Predict the copy from earlier multichannel samples only. Fit one
    # dominant delay (64-240 ms) per array, without circular wraparound.
    index = times[None] - lag[:, None]
    delayed = x[rows[:, None], :, xp.clip(index, 0, None)]
    delayed = xp.swapaxes(delayed, 1, 2) * (index[:, None] >= 0)

    # Split long dot products across blocks. Each listener still
    # gets a single regularized transfer for the whole history.
    def blocks(wave):
        return xp.swapaxes(wave.reshape(len(x), 4, -1, 256), 1, 2)

    previous = blocks(delayed)
    cov = (previous @ xp.swapaxes(previous, 2, 3)).sum(1)
    cross = (previous @ xp.swapaxes(blocks(x), 2, 3)).sum(1)
    eye = np.eye(4) if xp is np else xp.eye(4, device=x.device, dtype=x.dtype)
    # Ridge of 1% of mean channel energy stabilizes coherent inputs.
    cov = cov + (0.0025 * (delayed**2).sum((1, 2)) + 1e-15)[:, None, None] * eye
    coef = (
        np.linalg.solve(cov, cross) if xp is np else xp.linalg.solve_ex(cov, cross)[0]
    )
    pred = xp.swapaxes(xp.swapaxes(coef, 1, 2)[:, None] @ previous, 1, 2).reshape(
        x.shape
    )
    use = clear.any(1) & xp.isfinite(coef).all((1, 2))
    return xp.where(use[:, None, None], x - pred, x)
