"""WPE + group-sparse covariance fitting; optional mixture-only computation.

Pejoski and Kafedziski, Telfor Journal 2014, equation (9), solved with ADMM.
Adaptations: geometry-derived 3D atoms, fitted white/diffuse noise powers,
frequency normalization/thinning, finite iterations and angular event rejection.
"""

from functools import lru_cache

import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.spatial import cKDTree

from isaac_audio_sensors.core.plugins import _dynamic_localization as dynamic_doa
from isaac_audio_sensors.core.plugins.adapters import _validate_doa_inputs
from isaac_audio_sensors.core.plugins.pyroomacoustics import _stft

NFFT = 1024
SMOOTHING_DEG = 10


@lru_cache(maxsize=2)
def direction_grid(three_d):
    """The search directions and smoothing neighborhoods depend only on rank."""
    if three_d:
        from pyroomacoustics.doa import GridSphere

        vectors = GridSphere(n_points=642).cartesian.T
    else:
        azimuth = np.radians(np.arange(0, 360, 5))
        vectors = np.column_stack(
            [np.cos(azimuth), np.sin(azimuth), np.zeros_like(azimuth)]
        )
    vectors.setflags(write=False)
    near = cKDTree(vectors).query_ball_point(
        vectors, 2 * np.sin(np.radians(SMOOTHING_DEG) / 2)
    )
    return vectors, near


def spatial_grid(positions, sample_rate):
    """Prepare the same search space for scalar fitting and device setup."""
    if (
        positions.ndim != 2
        or positions.shape[1] != 3
        or not np.isfinite(positions).all()
    ):
        raise ValueError("Expected finite microphone positions of shape [channels, 3].")
    rank = np.linalg.matrix_rank(positions - positions[0]) if len(positions) >= 3 else 0
    if rank < 2:
        raise ValueError("Multisource localization requires non-collinear geometry")
    if rank == 2 and not np.allclose(positions[:, 2], positions[0, 2], atol=1e-9):
        raise ValueError("Planar localization requires array-local XY geometry")
    vectors, near = direction_grid(rank == 3)
    frequencies = np.fft.rfftfreq(NFFT, 1 / sample_rate)
    bins = np.flatnonzero((frequencies >= 300) & (frequencies <= 6000))
    return vectors, near, bins, frequencies[bins]


def steering_matrix(positions, vectors, frequencies):
    return np.exp(
        2j * np.pi * frequencies[:, None, None] * (positions @ vectors.T)[None] / 343
    )


def covariance_dictionary(positions, frequencies, steering):
    """Stack real and imaginary parts of direction, white and diffuse atoms."""
    m = len(positions)
    atoms = np.einsum("fmg,fng->fmng", steering, steering.conj())
    distances = np.linalg.norm(positions[:, None] - positions[None, :], axis=-1)
    noise = np.stack(
        [
            np.broadcast_to(np.eye(m), (len(frequencies), m, m)),
            np.sinc(2 * frequencies[:, None, None] * distances / 343),
        ],
        axis=-1,
    )
    atoms = (
        np.concatenate([atoms, noise], axis=-1).reshape(len(frequencies), m * m, -1) / m
    )
    return np.concatenate([atoms.real, atoms.imag], axis=1).astype(np.float32)


def fit_groups(dictionary, observed, penalty, *, rho=1.0, iterations=100):
    """Nonnegative group Lasso; the final two columns are unpenalized noise."""
    dictionary = np.asarray(dictionary, dtype=np.float32)
    observed = np.asarray(observed, dtype=np.float32)
    gram = dictionary @ dictionary.transpose(0, 2, 1)
    inverse = np.linalg.inv(gram + rho * np.eye(gram.shape[-1], dtype=np.float32))
    correction = dictionary.transpose(0, 2, 1) @ inverse
    z = np.zeros((len(dictionary), dictionary.shape[-1]), dtype=np.float32)
    dual = np.zeros_like(z)
    converged = False
    for iteration in range(iterations):
        previous = z
        value = z - dual
        residual = observed - (dictionary @ value[..., None])[..., 0]
        fitted = value + (correction @ residual[..., None])[..., 0]
        z = np.maximum(fitted + dual, 0)
        norms = np.linalg.norm(z[:, :-2], axis=0)
        z[:, :-2] *= np.maximum(1 - penalty / rho / np.maximum(norms, 1e-20), 0)
        dual += fitted - z
        primal_error = np.linalg.norm(fitted - z)
        change = np.linalg.norm(z - previous)
        tolerance = 1e-5 * max(np.linalg.norm(z), 1e-20)
        if iteration > 20 and max(primal_error, rho * change) < tolerance:
            converged = True
            break
    return z, dict(
        solver_iterations=iteration + 1,
        solver_converged=converged,
        solver_primal_residual=float(primal_error),
        solver_dual_residual=float(rho * change),
    )


@lru_cache(maxsize=12)
def neighborhoods(data, shape):
    vectors = np.frombuffer(data, dtype=np.float64).reshape(shape)
    near = cKDTree(vectors).query_ball_point(vectors, 2 * np.sin(np.radians(8) / 2))
    return np.concatenate(near), np.r_[0, np.cumsum([len(n) for n in near])][:-1]


def select_peaks(vectors, scores, threshold, separation=20, *, supported=None):
    vectors = np.asarray(vectors, dtype=np.float64)
    indices, offsets = neighborhoods(vectors.tobytes(), vectors.shape)
    maxima = np.maximum.reduceat(scores[indices], offsets)
    eligible = (scores >= threshold) & (scores >= maxima)
    if supported is not None:
        eligible &= supported
    peaks = np.flatnonzero(eligible).tolist()
    peaks.sort(key=lambda i: (-scores[i], i))
    selected = []
    for i in peaks:
        if all(
            vectors[i] @ vectors[j] < np.cos(np.radians(separation)) for j in selected
        ):
            selected.append(i)
    return vectors[selected], scores[selected]


def spatial_sampling_limit(positions):
    """Half-wavelength heuristic using the shortest spacing connecting the array."""
    distances = np.linalg.norm(positions[:, None] - positions[None, :], axis=-1)
    pitch = minimum_spanning_tree(distances).max()
    return 343 / (2 * pitch)


def _smooth(histogram, near):
    mean = histogram.mean()
    return np.array([histogram[n].sum() - len(n) * mean for n in near])


def _recent_votes(evidence, near, cutoff):
    """A coherent arrival in the latest half can survive a weak sparse fit."""
    _, _, total, coherence, winner, eligible, low, _ = evidence
    amplitude = np.sqrt(total) * eligible
    recent = slice(total.shape[-1] // 2, None)
    votes = amplitude[:, recent] * (coherence[:, recent] >= cutoff) * low[:, None]
    index = winner[:, recent]
    histogram = np.bincount(
        index.ravel(), weights=votes.ravel(), minlength=len(near)
    ) / max(amplitude.sum(), 1e-20)
    scores = _smooth(histogram, near)
    neighborhood = np.isin(index, near[scores.argmax()])
    bands = np.flatnonzero(np.any(neighborhood & (votes > 0), axis=1))
    # A single tone can span the four bins of the Hann main lobe.
    broad = len(bands) > 1 and bands[-1] - bands[0] > 4
    return histogram, scores, broad


def _contrast_votes(vectors, peak, backed, current, cutoff, evidence, near):
    """Contrast wave projections with the primary, preserving coherent rises."""
    x, steering, total, coherence, winner, eligible, low, _ = evidence
    anchor = steering[:, :, peak]
    response = np.einsum("fm,mft->ft", anchor.conj(), x)
    primary = np.abs(response) ** 2 / np.maximum(len(x) * total, 1e-20)
    clear = coherence >= cutoff
    # Above the array sampling limit require corroboration by the sparse fit.
    usable = low[:, None] | (clear & backed[winner])
    contrast = np.maximum(coherence - primary, 0) * usable
    amplitude = np.sqrt(total)
    weight = (
        eligible
        * np.sqrt(amplitude)
        * (1 - cutoff)
        / np.maximum(1 - coherence, 1 - cutoff)
    )
    # Relative magnitude growth over two STFT hops (16 ms at 16 kHz).
    rise = np.zeros_like(amplitude)
    rise[:, 2:] = np.maximum(
        1 - amplitude[:, :-2] / np.maximum(amplitude[:, 2:], 1e-20), 0
    )

    def pool(values):
        return np.bincount(winner.ravel(), values.ravel(), minlength=len(vectors))

    attack = weight * rise
    votes = pool(attack * contrast) / max(attack.sum(), 1e-20)
    cosine = vectors @ vectors[peak]
    transverse = np.maximum(1 - (cosine / np.cos(np.radians(30))) ** 2, 0)
    if current.any():
        # Sustained evidence on a distinct axis helps separate overlapping voices.
        # Leave the rise votes intact near the primary and its opposite reflection.
        sustained = weight * (1 - rise)
        votes += (
            current
            * transverse
            * pool(sustained * contrast * low[:, None])
            / max(sustained.sum(), 1e-20)
        )
    # Normalize a second map by the energy fraction outside the primary.
    # The geometric mean requires both maps to support the same bearing.
    residual = weight * np.maximum(1 - primary, 0) * low[:, None]
    residual_votes = pool(residual * contrast) / max(residual.sum(), 1e-20)
    scores = _smooth(votes, near)
    agreement = np.sqrt(
        np.maximum(scores, 0)
        * transverse
        * np.maximum(_smooth(residual_votes, near), 0)
    )
    rising = eligible & clear & (rise > 0)
    return scores, pool(weight * contrast), pool(rising), agreement, rising, transverse


def _renewal_score(x, anchor, candidate, maximum):
    """Test for new low-band energy above the predicted reflection tail.

    NumPy and batched Torch share this calculation. The trailing axes of
    x are frequency, microphone and frame. Steering columns have unit norm.
    """

    def reject(v, axis):
        return v - axis * (axis.conj() * v).sum(-1)[..., None]

    def unit(v):
        return v / ((abs(v) ** 2).sum(-1) + 1e-20)[..., None] ** 0.5

    # Null waves on both ends of the dominant axis. A fourth microphone
    # leaves a separate background measurement after fitting the candidate.
    reverse = unit(reject(anchor.conj(), anchor))
    wave = unit(reject(reject(candidate, anchor), reverse))
    primary = (anchor.conj()[..., None, :] @ x)[..., 0, :]
    residual = x - anchor[..., None] * primary[..., None, :]
    residual = residual - reverse[..., None] * (reverse.conj()[..., None, :] @ residual)
    other = (wave.conj()[..., None, :] @ residual)[..., 0, :]
    background = residual - wave[..., None] * other[..., None, :]

    # One exponentially decaying step, estimated from two preceding
    # half-window intervals (32 ms each at 16 kHz). Never predict growth.
    power = abs(other) ** 2
    total = power.sum(-2)
    noise = (abs(background) ** 2).sum((-3, -2))
    start, middle, end = total[..., -9], total[..., -5], total[..., -1]
    predicted = middle * middle / (maximum(start, middle) + 1e-20)
    past = slice(None, x.shape[-1] // 2)
    earlier = total[..., past].mean(-1)

    # A rising, broadband residual should separate from the falling
    # primary in both its envelope and its complex spectrum.
    main = (abs(primary) ** 2).sum(-2)
    cross = abs((primary.conj() * other).sum(-1)).sum(-1)
    valid = (
        (earlier > 2 * maximum(middle, noise[..., past].mean(-1)))
        & (end > middle)
        & (main[..., -1] < main[..., -5])
        & (end - predicted > 2 * noise[..., -1])
        & (end**2 > 4 * (power[..., -1] ** 2).sum(-1))
        & (4 * cross**2 < main.sum(-1) * total.sum(-1))
    )
    return valid * (end - predicted - noise[..., -1]) / (end + 1e-20)


def _continuation_score(support, clear, rise, low, broad, chance, transverse):
    earlier = support[:, : support.shape[-1] // 2]
    # Half a 1024-sample window occupies four 128-sample hops.
    fresh = earlier.shape[-1] + 4
    bins = np.flatnonzero(low & rise[:, 4:].any(-1))
    if not len(bins) or earlier.any(-1).sum() <= 4:
        return 0
    if not broad and bins[-1] - bins[0] <= 4:
        return 0
    past = max(earlier.sum() / clear[:, : earlier.shape[-1]].sum() - chance, 0)
    now = max(support[:, fresh:].sum() / clear[:, fresh:].sum() - chance, 0)
    return np.sqrt(past * now) * transverse**2


def _residual_peak(
    peak, evidence, near, agreement, rising, transverse, cutoff, threshold
):
    """Confirm a weak peak on recent, coherent arrivals across frequencies."""
    index = agreement.argmax()
    strength = agreement[index]
    if strength <= 0:
        return None
    spectrum, steering, _, coherence, winner, eligible, low, active = evidence
    clear = eligible & (coherence >= cutoff)
    support = clear & np.isin(winner, near[index])
    half = support.shape[-1] // 2
    earlier, recent = support[:, :half], support[:, half:]
    rise = recent & rising[:, half:]
    if not support[low].any():
        return None
    broad = recent.any(-1).sum() > 4
    growing = broad and recent.sum() > earlier.sum() and rise.any()
    if not growing or strength < threshold:
        strength = _continuation_score(
            support,
            clear,
            rise,
            low,
            broad,
            len(near[index]) / len(near),
            transverse[index],
        )
    if strength < threshold:
        if len(spectrum) < 4 or support.shape[-1] < 9 or earlier[low].any(-1).sum() < 2:
            return None
        unit = steering[low] / np.sqrt(len(spectrum))
        strength = _renewal_score(
            spectrum[:, low].transpose(1, 0, 2),
            unit[:, :, peak],
            unit[:, :, index],
            np.maximum,
        )
        if strength < threshold:
            return None
    # Check for a copy across all active bands, including high-band witnesses.
    x = spectrum[:, active].transpose(1, 0, 2)
    scale = np.sqrt(len(spectrum))
    anchor = steering[active, :, peak] / scale
    other = steering[active, :, index] / scale
    primary = (anchor.conj()[:, None] @ x)[:, 0]
    if _delayed_copy(x, anchor, primary, other):
        return None
    return index, float(strength)


def _independent_peak(peak, evidence, energy_floor):
    """Look for changing channel ratios even when both waves share every band."""
    spectrum, steering, total, _, _, _, low, active = evidence
    low = low & active
    if not low.any():
        return None
    x = spectrum[:, low].transpose(1, 0, 2)
    unit = steering[low] / np.sqrt(len(spectrum))
    anchor = unit[:, :, peak]
    primary = (anchor.conj()[:, None] @ x)[:, 0]
    off_axis = x - anchor[..., None] * primary[:, None]
    # Fit a fixed complex transfer per microphone and frequency. A steady
    # reflected path is also predictable from the primary beam.
    power = (np.abs(primary) ** 2).sum(-1)
    transfer = (x @ primary.conj()[..., None]) / np.maximum(power[:, None, None], 1e-20)
    residual = x - transfer * primary[:, None]
    energy = (np.abs(residual) ** 2).sum((1, 2))
    change = energy.sum()
    # Require more effective bins than the main lobe of one Hann-windowed tone.
    if change <= energy_floor * total[low].sum() or change**2 <= 4 * (energy @ energy):
        return None

    # The residual is orthogonal to the anchor. Normalize each steering
    # vector by its length after removing the same component.
    overlap = (anchor.conj()[:, None] @ unit)[:, 0]
    norm = 1 - np.abs(overlap) ** 2
    covariance = residual @ residual.conj().transpose(0, 2, 1)
    fit = (unit.conj() * (covariance @ unit)).sum(1).real
    fit = np.where(norm > 1e-12, fit / np.maximum(norm, 1e-12), 0)
    scores = np.clip(fit, 0, energy[:, None]).sum(0)
    index = scores.argmax()
    outside = (np.abs(off_axis) ** 2).sum()
    if scores[index] <= 0.5 * outside:
        return None

    if _delayed_copy(x, anchor, primary, unit[:, :, index]):
        return None
    return index, float(scores[index] / outside)


def _delayed_copy(x, anchor, primary, candidate):
    # Two-wave least squares without dividing by the near-singular Gram
    # determinant. Reject copies at delays retaining at least half the frames.
    other = (candidate.conj()[:, None] @ x)[:, 0]
    dot = (anchor.conj() * candidate).sum(-1, keepdims=True)
    first, second = primary - dot * other, other - dot.conj() * primary
    frames = first.shape[-1]
    for lag in range(frames // 2 + 1):
        a, b = first[:, : frames - lag], second[:, lag:]
        cross = np.abs((a.conj() * b).sum(-1)).sum()
        scale = np.vdot(a, a).real * np.vdot(b, b).real
        if cross**2 >= 0.5 * max(scale, 1e-20):
            return True
    return False


class GroupSparseCovariance:
    def __init__(
        self,
        threshold=0.025,
        regularization=0.03,
        energy_floor=0.0001,
        *,
        spatial_coherence_threshold=None,
        peak_contrast: bool = False,
        dynamic: bool = False,
    ):
        from isaac_audio_sensors.core.plugins.multisource import (
            validate_spatial_coherence_threshold,
        )

        validate_spatial_coherence_threshold(
            spatial_coherence_threshold, peak_contrast=peak_contrast
        )
        self.peak_contrast = peak_contrast
        self.dynamic = dynamic
        self.spatial_coherence_threshold = spatial_coherence_threshold
        self.threshold = threshold
        self.regularization = regularization
        self.energy_floor = energy_floor

    def localize(self, samples, positions, sample_rate):
        samples, positions = _validate_doa_inputs(samples, positions, sample_rate)
        vectors, near, bins, frequencies = spatial_grid(positions, sample_rate)
        x = _stft(samples, NFFT, 128)[:, bins]
        microphones, _, snapshots = x.shape
        power = np.mean(np.abs(x) ** 2, axis=(0, 2))
        active = power > max(power.max() * self.energy_floor, 1e-20)
        diagnostic = {}
        evidence = None
        if self.spatial_coherence_threshold is not None:
            steering = steering_matrix(positions, vectors, frequencies)
            total = (np.abs(x) ** 2).sum(axis=0)
            projection = np.zeros_like(total)
            if self.peak_contrast:
                winner = np.zeros(total.shape, dtype=np.intp)
            # Bound the temporary grid workspace for nonplanar arrays too.
            for start in range(0, len(vectors), 64):
                response = np.einsum(
                    "fmg,mft->fgt", steering[:, :, start : start + 64].conj(), x
                )
                squared = np.abs(response) ** 2
                best = squared.max(axis=1)
                if self.peak_contrast:
                    winner = np.where(
                        best > projection, start + squared.argmax(1), winner
                    )
                projection = np.maximum(projection, best)
            coherent = projection / np.maximum(microphones * total, 1e-20)
            energetic = total > max(total.max() * self.energy_floor, 1e-20)
            keep = (coherent >= self.spatial_coherence_threshold) & energetic
            if self.peak_contrast:
                evidence = (
                    x,
                    steering,
                    total,
                    coherent,
                    winner,
                    energetic & active[:, None],
                    frequencies < spatial_sampling_limit(positions),
                    active,
                )
            active = active & keep.any(axis=-1)
            x = x * keep[None]
            diagnostic["coherent_tf_fraction"] = float(keep.mean())
            # Keep original power and snapshot normalization. Conditional
            # renormalization amplifies rare reflected/noisy bins into events.
        active = np.flatnonzero(active)
        if not len(active):
            return self.events(vectors, np.zeros(len(vectors)), near, diagnostic)
        active = active[
            np.unique(np.linspace(0, len(active) - 1, min(len(active), 48)).astype(int))
        ]
        x = x[:, active] / np.sqrt(power[active])[None, :, None]
        frequencies = frequencies[active]
        if self.spatial_coherence_threshold is None:
            steering = steering_matrix(positions, vectors, frequencies)
        else:
            steering = steering[active]
        dictionary = covariance_dictionary(positions, frequencies, steering)
        covariance = x.transpose(1, 0, 2) @ x.transpose(1, 2, 0).conj() / snapshots
        covariance = covariance.reshape(len(frequencies), microphones**2) / microphones
        observed = np.concatenate([covariance.real, covariance.imag], axis=1)
        coefficients, solver_diagnostic = fit_groups(
            dictionary, observed, self.regularization * np.sqrt(len(frequencies))
        )
        diagnostic.update(solver_diagnostic)
        diagnostic["frequency_bins"] = len(frequencies)
        found, diagnostic = self.events(
            vectors, coefficients[:, :-2].mean(axis=0), near, diagnostic, evidence
        )
        if self.dynamic and microphones == 4 and len(vectors) == 72 and len(found):
            quiet, moving, end = dynamic_doa.refine(
                np, samples[None], evidence[1], vectors, found[:1], *dynamic_doa.TABLES
            )
            if quiet[0]:
                found = found[:0]
                diagnostic.update(status="no_events", scores=[], reason="quiet_tail")
            elif len(found) == 1 and moving[0]:
                found = end
                diagnostic["motion_refined"] = True
        return found, diagnostic

    def events(self, vectors, histogram, near, diagnostics, evidence=None):
        # Float32 reduction order can break ties across the same peak plateau.
        histogram = np.asarray(histogram, dtype=np.float64)
        smooth = _smooth(histogram, near)
        if evidence is not None:
            backed = smooth >= self.threshold
            recent, scores, broad = _recent_votes(
                evidence, near, self.spatial_coherence_threshold
            )
            current = (recent > 0) & (scores.max() >= self.threshold)
            if not backed.any() and broad:
                histogram, smooth = recent, scores
        found, strengths = select_peaks(vectors, smooth, self.threshold)
        refinement = histogram
        if evidence is not None and len(found):
            peak = smooth.argmax()
            scores, refinement, support, agreement, rising, transverse = (
                _contrast_votes(
                    vectors,
                    peak,
                    backed,
                    current,
                    self.spatial_coherence_threshold,
                    evidence,
                    near,
                )
            )
            extra, scores = select_peaks(
                vectors,
                scores,
                self.threshold,
                supported=np.array([support[n].any() for n in near]),
            )
            found = np.concatenate((found[:1], extra))
            strengths = np.concatenate((strengths[:1], scores))
        # A centroid avoids quantization without adding another DOA estimator.
        for i, v in enumerate(found):
            selected = vectors @ v >= np.cos(np.radians(SMOOTHING_DEG))
            weights = histogram if i == 0 else refinement
            center = weights[selected] @ vectors[selected]
            found[i] = center / max(np.linalg.norm(center), 1e-20)
        diagnostic = dict(
            status="events" if len(found) else "no_events",
            scores=strengths.tolist(),
            **diagnostics,
        )
        # Refinement can bring formerly distinct grid peaks into the same lobe.
        selected = []
        # select_peaks already sorts by strength. Keep the primary first.
        for index in range(len(found)):
            if all(found[index] @ found[j] < np.cos(np.radians(30)) for j in selected):
                selected.append(index)
        diagnostic["scores"] = [diagnostic["scores"][i] for i in selected]
        found = found[selected]
        if evidence is not None and len(found):
            candidates = []
            if current.any():
                candidates.append(_independent_peak(peak, evidence, self.energy_floor))
            candidates.append(
                _residual_peak(
                    peak,
                    evidence,
                    near,
                    agreement,
                    rising,
                    transverse,
                    self.spatial_coherence_threshold,
                    self.threshold,
                )
            )
            for candidate in candidates:
                if candidate is None:
                    continue
                index, score = candidate
                if np.all(found @ vectors[index] < np.cos(np.radians(30))):
                    found = np.vstack((found, vectors[index]))
                    diagnostic["scores"].append(score)
        return found, diagnostic


def _dereverberate(samples, sample_rate, taps=6):
    from nara_wpe.wpe import build_y_tilde, get_power_inverse, hermite
    from scipy.signal import istft, stft

    _, _, spectrum = stft(
        np.asarray(samples, dtype=np.float64),
        fs=sample_rate,
        nperseg=256,
        noverlap=192,
        boundary="zeros",
        padded=True,
    )
    spectrum = spectrum.transpose(1, 0, 2)
    delayed = build_y_tilde(spectrum, taps=taps, delay=2)
    result = spectrum
    for _ in range(3):
        weight = np.sqrt(get_power_inverse(result))[..., None]
        design = hermite(delayed) * weight
        observed = hermite(spectrum) * weight
        # Normal equations square conditioning and can miss singular channels.
        tolerance = max(design.shape[-2:]) * np.finfo(design.real.dtype).eps
        q, r = np.linalg.qr(design, mode="reduced")
        solution = np.linalg.pinv(r, rcond=tolerance) @ (hermite(q) @ observed)
        result = spectrum - hermite(solution) @ delayed
    _, processed = istft(
        result.transpose(1, 0, 2),
        fs=sample_rate,
        nperseg=256,
        noverlap=192,
        boundary=True,
    )
    processed = np.ascontiguousarray(processed[:, : samples.shape[-1]])
    if not np.isfinite(processed).all():
        raise ValueError("Non-finite dereverberation output")
    return processed


class WpeSparseCovariance:
    """Fit current supplied past audio without accumulating overlapping windows."""

    def __init__(
        self,
        threshold=0.025,
        taps=6,
        regularization=0.03,
        *,
        spatial_coherence_threshold=None,
        peak_contrast: bool = False,
    ):
        self.taps = taps
        self.spatial = GroupSparseCovariance(
            threshold,
            regularization,
            spatial_coherence_threshold=spatial_coherence_threshold,
            peak_contrast=peak_contrast,
        )

    def localize(self, samples, positions, sample_rate):
        processed = _dereverberate(samples, sample_rate, self.taps)[:, -12000:]
        return self.spatial.localize(processed, positions, sample_rate)
