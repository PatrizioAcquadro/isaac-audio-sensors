"""Batched mixture-only adaptation of the maintained WPE/sparse localizer."""

from __future__ import annotations

import math

import numpy as np
import torch

from isaac_audio_sensors.core.plugins import _dynamic_localization as dynamic_doa
from isaac_audio_sensors.core.plugins.multisource import (
    ENERGY_FLOOR,
    PEAK_SEPARATION_DEG,
    PEAK_THRESHOLD,
    SPARSE_ITERATIONS,
    SPARSE_PENALTY,
    WPE_TAPS,
    validate_localization,
)


class _SideStream:
    """Fork independent reads and join their stream before consuming results."""

    def __init__(self, device):
        self.stream = torch.cuda.Stream(device=device)

    def submit(self, fn, *args, **kwargs):
        main = torch.cuda.current_stream(self.stream.device)
        self.stream.wait_stream(main)
        with torch.cuda.stream(self.stream):
            value = fn(*args, **kwargs)

        def join():
            main.wait_stream(self.stream)
            return value

        return join


def paired_response(spectrum, steering, weight):
    """Compute raw and reweighted steered powers with one complex projection."""
    # The same real weight applies to all microphones in a time-frequency
    # cell. It commutes with steering, and enters both powers squared.
    beam = torch.einsum("fmg,bmtf->btfg", steering.conj(), spectrum)
    level = beam.real.square() + beam.imag.square()
    energy = 4 * spectrum.abs().square().sum(1)
    scale = weight[:, 0].square()
    raw = level.sum(2) / energy.sum(2, keepdim=True).clamp_min(1e-20)
    weighted = (level * scale[..., None]).sum(2)
    return raw, weighted / (energy * scale).sum(2, keepdim=True).clamp_min(1e-20)


class _TransferGrid:
    """Static double-precision terms for a four-channel residual beam scan."""

    def __init__(self, unit):
        # s^H C s is the real inner product of C with s s^H. Cache the
        # steering outer products once, never the listener's covariance.
        atoms = unit[:, :, None] * unit[:, None].conj()
        self.atoms = torch.view_as_real(atoms).movedim(-1, 3).flatten(1, 3).contiguous()
        norm = 1 - (unit.mH @ unit).abs().square()
        self.scale = (
            torch.where(norm > 1e-12, norm.reciprocal(), 0).transpose(0, 1).contiguous()
        )

    def __call__(self, peak, covariance, energy):
        x = torch.view_as_real(covariance).flatten(2).transpose(0, 1)
        fit = torch.bmm(x, self.atoms).transpose(0, 1) * self.scale[peak]
        return fit.clamp_min(0).minimum(energy[..., None]).sum(1)


def dereverberate(samples: torch.Tensor) -> torch.Tensor:
    """NARA WPE with independent floors and rank-aware weighted least squares."""
    try:
        from nara_wpe.torch_wpe import build_y_tilde, hermite
    except (ImportError, OSError) as exc:
        from isaac_audio_sensors.core.exceptions import OptionalDependencyUnavailable

        raise OptionalDependencyUnavailable(
            "CUDA dereverberation requires nara-wpe==0.0.11 and Click on the "
            f"Isaac Python path ({exc}). Keep Isaac's CUDA PyTorch installed."
        ) from exc

    # Float32 WPE creates spurious events for near-degenerate 3D mixtures.
    samples = samples.double()
    batch, channels, length = samples.shape
    window = torch.hann_window(256, dtype=samples.dtype, device=samples.device)
    padded = torch.nn.functional.pad(samples, (0, (-length) % 64))
    spectrum = (
        torch.stft(
            padded.flatten(0, 1),
            256,
            64,
            window=window,
            center=True,
            pad_mode="constant",
            return_complex=True,
        )
        .reshape(batch, channels, 129, -1)
        .transpose(1, 2)
    )
    # SciPy's reference STFT uses spectrum scaling.
    spectrum = spectrum / window.sum()
    delayed = build_y_tilde(spectrum, taps=WPE_TAPS, delay=2)
    result = spectrum
    for _ in range(3):
        power = result.abs().square().mean(dim=-2)
        floor = 1e-10 * power.amax(dim=(-2, -1), keepdim=True)
        inverse = torch.where(floor > 0, power.maximum(floor).reciprocal(), 1.0)
        weight = inverse.sqrt().unsqueeze(-1)
        design = hermite(delayed) * weight
        observed = hermite(spectrum) * weight
        # Keep the original design's precision cutoff after reducing its size.
        tolerance = max(design.shape[-2:]) * torch.finfo(samples.dtype).eps
        q, r = torch.linalg.qr(design, mode="reduced")
        solution = torch.linalg.pinv(r, rtol=tolerance) @ (hermite(q) @ observed)
        result = spectrum - hermite(solution) @ delayed
    restored = torch.istft(
        (result * window.sum()).transpose(1, 2).reshape(batch * channels, 129, -1),
        256,
        64,
        window=window,
        center=True,
        length=padded.shape[-1],
    ).reshape(batch, channels, -1)[..., :length]
    if not torch.isfinite(restored).all():
        raise ValueError("Non-finite CUDA dereverberation output.")
    return restored


class TorchEventLocalizer:
    """Same grids, frequency selection and event rules as the scalar reference.

    Geometry-only dictionaries are shared; mixture statistics and convergence
    are independent for every environment. No source state enters this class.
    """

    def __init__(
        self,
        positions: np.ndarray,
        *,
        device: str,
        context_duration_s: float = 0.75,
        dereverberation_enabled: bool = True,
        spatial_coherence_threshold: float | None = None,
        peak_contrast: bool = False,
        dynamic: bool = False,
    ) -> None:
        self.context_samples = validate_localization(
            context_duration_s,
            dereverberation_enabled,
            spatial_coherence_threshold,
            peak_contrast=peak_contrast,
            dynamic=dynamic,
        )
        self.peak_contrast = peak_contrast
        self.spatial_coherence_threshold = spatial_coherence_threshold
        self.dereverberation_enabled = dereverberation_enabled
        from isaac_audio_sensors.core.plugins._multisource_sparse import (
            SMOOTHING_DEG,
            covariance_dictionary,
            spatial_grid,
            spatial_sampling_limit,
            steering_matrix,
        )

        positions = np.asarray(positions, dtype=float)
        vectors, neighbors, bins, frequencies = spatial_grid(positions, 16000)
        self.three_d = np.linalg.matrix_rank(positions - positions[0]) == 3
        self.dynamic = dynamic and len(positions) == 4 and not self.three_d
        if self.dynamic:
            self.dynamic_tables = tuple(
                torch.tensor(t, device=device) for t in dynamic_doa.TABLES
            )
        self.vectors = torch.tensor(vectors, dtype=torch.float64, device=device)
        self.bins = torch.tensor(bins, device=device)
        # Build in reference precision once; runtime fitting uses float32.
        if self.peak_contrast:
            low = frequencies < spatial_sampling_limit(positions)
            self.low_bands = torch.tensor(low, device=device)
            self.low_count = int(low.sum())
        steering = steering_matrix(positions, vectors, frequencies)
        self.steering = (
            torch.tensor(steering, device=device)
            if spatial_coherence_threshold is not None
            else None
        )
        dictionary = covariance_dictionary(positions, frequencies, steering)
        self.dictionary = torch.tensor(dictionary, device=device)
        gram = self.dictionary @ self.dictionary.transpose(-1, -2)
        identity = torch.eye(gram.shape[-1], device=device)
        self.correction = self.dictionary.transpose(-1, -2) @ torch.linalg.inv(
            gram + identity
        )
        # Reference neighborhoods include exact boundary points in float64.
        smoothing = np.zeros((len(vectors), len(vectors)), dtype=np.float32)
        for row, adjacent in enumerate(neighbors):
            smoothing[row, adjacent] = 1
        from scipy.spatial import cKDTree

        near = np.zeros_like(smoothing, dtype=bool)
        for row, adjacent in enumerate(
            cKDTree(vectors).query_ball_point(vectors, 2 * np.sin(np.radians(8) / 2))
        ):
            near[row, adjacent] = True
        self.smoothing = torch.tensor(smoothing, dtype=torch.float64, device=device)
        self.near = torch.tensor(near, device=device)
        self.centroid = torch.tensor(
            # Match Core's matrix/vector reduction at exact 10-degree grid
            # boundaries. Matrix/matrix BLAS rounding changes two planar masks
            # and can move a centroid by degrees even with an identical fit.
            np.stack(
                [
                    vectors @ vector >= np.cos(np.radians(SMOOTHING_DEG))
                    for vector in vectors
                ]
            ).astype(np.float32),
            device=device,
        )
        # Match select_peaks' pairwise dot products. A single matrix product
        # can round exact 20-degree grid neighbors to the other side.
        dots = (vectors[:, None, None, :] @ vectors[None, :, :, None])[..., 0, 0]
        self.exclusion = torch.tensor(
            dots >= np.cos(np.radians(PEAK_SEPARATION_DEG)), device=device
        )
        self.window = torch.hann_window(
            1024, periodic=False, dtype=torch.float64, device=device
        )
        self._solver_graph = None
        self._planar_solve = None
        self._transfer_grid = None
        self.side = None
        self.planar_projection = None
        if self.window.is_cuda:
            self._initialize_solver_graph()
        # Initialize FFT/solver kernels before the first live utterance. This
        # stateless zero-context call does not enter acquisition/history or move
        # any clock; its cost belongs to sensor initialization.
        with torch.no_grad(), torch.profiler.record_function("audio.initialize"):
            self.localize(
                torch.zeros((1, len(positions), self.context_samples), device=device)
            )

    def _initialize_solver_graph(self):
        """Cache single-array solver dispatch; other batch sizes remain eager."""
        self._solver_inputs = (
            self.dictionary[:48][None].clone(),
            self.correction[:48][None].clone(),
            self.dictionary.new_zeros((1, 48, self.dictionary.shape[-2])),
            torch.ones((1, 48), dtype=torch.bool, device=self.window.device),
            torch.full((1,), 48, device=self.window.device),
        )
        stream = torch.cuda.Stream(device=self.window.device)
        stream.wait_stream(torch.cuda.current_stream(self.window.device))
        with torch.cuda.stream(stream):
            for _ in range(3):
                self._solve(*self._solver_inputs, capture=True)
        torch.cuda.current_stream(self.window.device).wait_stream(stream)
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph, stream=stream):
            self._solver_output = self._solve(*self._solver_inputs, capture=True)
        self._solver_graph = graph

    def prepare_adaptive_capture(self):
        """Warm up optional CUDA fusion before capturing the complete read."""
        from importlib.util import find_spec

        if (
            self.dynamic
            and torch.version.cuda
            and torch.cuda.get_device_capability(self.window.device)[0] >= 8
            and find_spec("triton") is not None
        ):
            from isaac_audio_sensors.lab._planar_solver import plane_waves, solve

            solve(*self._solver_inputs)
            self._planar_solve = solve
            self.side = _SideStream(self.window.device)
            self.planar_projection = plane_waves
            if self.low_count:
                self._transfer_grid = _TransferGrid(self.steering[: self.low_count] / 2)

    def localize(
        self, samples: torch.Tensor, *, recent_power=None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        if samples.shape[-1] < self.context_samples:
            raise ValueError("Insufficient localization context.")
        samples = samples[..., -self.context_samples :]
        with torch.profiler.record_function("audio.wpe"):
            processed = (
                dereverberate(samples)
                if self.dereverberation_enabled
                else samples.double()
            )
        with torch.profiler.record_function("audio.sparse"):
            evidence = None
            if self.peak_contrast:
                spectrum, power, active = self._spectrum(processed)
                coherence, energetic, winner, total = self._plane_waves(spectrum)
                evidence = (
                    spectrum,
                    total,
                    coherence,
                    winner,
                    energetic & active[..., None],
                    active,
                )
                weights, bands = self._weights(coherence, energetic, active)
                histogram = self._fit_bands(spectrum * weights[:, None], power, bands)
            else:
                histogram = self._fit(processed)
        with torch.profiler.record_function("audio.peaks"):
            directions, mask = self._events(histogram, evidence)
            if self.dynamic:
                quiet, moving, end = dynamic_doa.refine(
                    torch,
                    processed,
                    self.steering,
                    self.vectors,
                    directions[:, 0],
                    *self.dynamic_tables,
                    raw=recent_power,
                    paired_response=paired_response
                    if recent_power is not None
                    else None,
                )
                update = moving & (mask.sum(-1) == 1)
                directions[:, 0] = torch.where(update[:, None], end, directions[:, 0])
                mask &= ~quiet[:, None]
            return directions.float(), mask

    def _spectrum(self, samples):
        b, m, _ = samples.shape
        spectrum = torch.stft(
            samples.flatten(0, 1),
            1024,
            128,
            window=self.window,
            center=False,
            return_complex=True,
        ).reshape(b, m, 513, -1)[:, :, self.bins]
        power = spectrum.abs().square().mean(dim=(1, 3))
        active = power > (power.amax(dim=-1, keepdim=True) * ENERGY_FLOOR).clamp_min(
            1e-20
        )
        return spectrum, power, active

    def _plane_waves(self, spectrum):
        total = spectrum.abs().square().sum(dim=1)
        if self.planar_projection is not None and self.peak_contrast:
            projection, winner = self.planar_projection(spectrum, self.steering)
        else:
            projection = torch.zeros_like(total)
            winner = (
                torch.zeros_like(total, dtype=torch.long)
                if self.peak_contrast
                else None
            )
            for chunk, steering in enumerate(self.steering.split(64, dim=-1)):
                response = steering.conj().transpose(-1, -2)[None] @ spectrum.transpose(
                    1, 2
                )
                squared = response.abs().square()
                if self.peak_contrast:
                    best, index = squared.max(dim=-2)
                    winner = torch.where(best > projection, index + chunk * 64, winner)
                else:
                    best = squared.amax(dim=-2)
                projection = projection.maximum(best)
        coherent = projection / (spectrum.shape[1] * total).clamp_min(1e-20)
        energetic = total > (
            total.amax(dim=(-2, -1), keepdim=True) * ENERGY_FLOOR
        ).clamp_min(1e-20)
        return coherent, energetic, winner, total

    def _coherence(self, spectrum):
        return self._plane_waves(spectrum)[:2]

    def _weights(self, coherence, energetic, active):
        keep = (coherence >= self.spatial_coherence_threshold) & energetic
        # Preserve unmasked band power and the original snapshot divisor.
        return keep, active & keep.any(dim=-1)

    def _bands(self, active):
        count = active.sum(dim=-1)
        used = count.clamp(max=48)
        slots = torch.arange(48, device=active.device)[None]
        valid = slots < used[:, None]
        ranks = (slots * (count[:, None] - 1) / (used[:, None] - 1).clamp_min(1)).long()
        ordered = (
            torch.where(
                active,
                torch.arange(len(self.bins), device=active.device),
                len(self.bins),
            )
            .sort(dim=-1)
            .values
        )
        indices = ordered.gather(1, ranks.clamp(min=0, max=len(self.bins) - 1)).clamp(
            max=len(self.bins) - 1
        )
        return indices, valid, used

    def _fit(self, samples: torch.Tensor) -> torch.Tensor:
        spectrum, power, active = self._spectrum(samples)
        if self.spatial_coherence_threshold is not None:
            weights, active = self._weights(*self._coherence(spectrum), active)
            spectrum = spectrum * weights[:, None]
        return self._fit_bands(spectrum, power, active)

    def _fit_bands(self, spectrum, power, active):
        b, m = spectrum.shape[:2]
        indices, valid, used = self._bands(active)
        x = spectrum.gather(
            2, indices[:, None, :, None].expand(-1, m, -1, spectrum.shape[-1])
        )
        p = power.gather(1, indices).clamp_min(1e-20)
        x = x / p.sqrt()[:, None, :, None] * valid[:, None, :, None]
        covariance = (
            x.transpose(1, 2) @ x.transpose(1, 2).transpose(-1, -2).conj() / x.shape[-1]
        )
        covariance = covariance.reshape(b, 48, m * m) / m
        observed = torch.cat([covariance.real, covariance.imag], dim=-1).float()
        dictionary, correction = self.dictionary[indices], self.correction[indices]
        if active.is_cuda and torch.cuda.is_current_stream_capturing():
            if self._planar_solve is not None:
                z = self._planar_solve(dictionary, correction, observed, valid, used)
            else:
                z = self._solve(
                    dictionary, correction, observed, valid, used, capture=True
                )
        elif b == 1 and self._solver_graph is not None:
            for target, value in zip(
                self._solver_inputs,
                (dictionary, correction, observed, valid, used),
                strict=True,
            ):
                target.copy_(value)
            self._solver_graph.replay()
            z = self._solver_output
        else:
            z = self._solve(dictionary, correction, observed, valid, used)
        return z[:, :, :-2].sum(dim=1) / used.clamp_min(1)[:, None]

    @staticmethod
    def _solve(dictionary, correction, observed, valid, used, *, capture=False):
        z = dictionary.new_zeros((len(dictionary), 48, dictionary.shape[-1]))
        dual = torch.zeros_like(z)
        penalty = SPARSE_PENALTY * used.float().sqrt()[:, None, None]
        finished = used == 0
        for iteration in range(SPARSE_ITERATIONS):
            value = z - dual
            residual = observed - (dictionary @ value.unsqueeze(-1)).squeeze(-1)
            fitted = value + (correction @ residual.unsqueeze(-1)).squeeze(-1)
            candidate = (fitted + dual).clamp_min(0) * valid[..., None]
            norms = torch.linalg.vector_norm(candidate[:, :, :-2], dim=1, keepdim=True)
            candidate[:, :, :-2] *= (1 - penalty / norms.clamp_min(1e-20)).clamp_min(0)
            primal = torch.linalg.vector_norm(fitted - candidate, dim=(1, 2))
            change = torch.linalg.vector_norm(candidate - z, dim=(1, 2))
            tolerance = 1e-5 * torch.linalg.vector_norm(
                candidate, dim=(1, 2)
            ).clamp_min(1e-20)
            dual = torch.where(finished[:, None, None], dual, dual + fitted - candidate)
            z = torch.where(finished[:, None, None], z, candidate)
            if iteration > 20:
                finished |= primal.maximum(change) < tolerance
                # Captured execution freezes each converged row, then runs the
                # same no-ops to iteration 100 without a host synchronization.
                if not capture and finished.all():
                    break
        return z

    def _recent_votes(self, histogram, evidence):
        """Match the coherent low-band fallback and Hann bandwidth check in Core."""
        _, total, coherence, winner, eligible, _ = evidence
        late = slice(total.shape[-1] // 2, None)
        amplitude = total.sqrt() * eligible
        clear = coherence[:, :, late] >= self.spatial_coherence_threshold
        votes = amplitude[:, :, late] * clear * self.low_bands[:, None]
        index = winner[:, :, late].flatten(1)
        recent = torch.zeros_like(histogram).scatter_add_(1, index, votes.flatten(1))
        recent /= amplitude.sum((1, 2)).clamp_min(1e-20)[:, None]
        scores = self._smooth(recent)
        near = self.smoothing[scores.argmax(-1)].gather(1, index).bool()
        bands = (near.view_as(votes) & (votes > 0)).any(dim=-1)
        highest = torch.where(bands, self.bins, 0).amax(-1)
        lowest = torch.where(bands, self.bins, self.bins[-1]).amin(-1)
        return recent, scores, highest - lowest > 4

    def _contrast_votes(self, peak, backed, current, evidence):
        """Batched counterpart of Core's rising and sustained wave contrast."""
        spectrum, total, coherence, winner, eligible, _ = evidence
        anchor = self.steering.permute(2, 0, 1)[peak]
        response = (anchor.conj().unsqueeze(2) @ spectrum.transpose(1, 2)).squeeze(2)
        primary = response.abs().square() / (spectrum.shape[1] * total).clamp_min(1e-20)
        cutoff = self.spatial_coherence_threshold
        clear = coherence >= cutoff
        index = winner.flatten(1)
        backed = backed.gather(1, index).reshape_as(winner)
        usable = self.low_bands[:, None] | (clear & backed)
        contrast = (coherence - primary).clamp_min(0) * usable
        amplitude = total.sqrt()
        weight = (
            eligible
            * amplitude.sqrt()
            * (1 - cutoff)
            / (1 - coherence).clamp_min(1 - cutoff)
        )
        rise = torch.zeros_like(amplitude)
        rise[..., 2:] = (
            1 - amplitude[..., :-2] / amplitude[..., 2:].clamp_min(1e-20)
        ).clamp_min(0)

        def pool(values):
            return total.new_zeros(current.shape).scatter_add_(
                1, index, values.flatten(1)
            )

        attack = weight * rise
        votes = pool(attack * contrast) / attack.sum((1, 2)).clamp_min(1e-20)[:, None]
        cosine = self.vectors[peak] @ self.vectors.T
        transverse = (1 - (cosine / math.cos(math.radians(30))).square()).clamp_min(0)
        sustained = weight * (1 - rise)
        votes += (
            current
            * transverse
            * pool(sustained * contrast * self.low_bands[:, None])
            / sustained.sum((1, 2)).clamp_min(1e-20)[:, None]
        )
        residual = weight * (1 - primary).clamp_min(0) * self.low_bands[:, None]
        residual_votes = (
            pool(residual * contrast) / residual.sum((1, 2)).clamp_min(1e-20)[:, None]
        )
        scores = self._smooth(votes)
        agreement = (
            scores.clamp_min(0) * transverse * self._smooth(residual_votes).clamp_min(0)
        ).sqrt()
        rising = eligible & clear & (rise > 0)
        return (
            scores,
            pool(weight * contrast),
            pool(rising.double()),
            agreement,
            rising,
            transverse,
        )

    def _residual_peak(self, peak, evidence, agreement, rising, transverse):
        """Match Core's recent support and full-band delayed-copy checks."""
        spectrum, _, coherence, winner, eligible, active = evidence
        strength, index = agreement.max(-1)
        neighborhood = self.smoothing[index]
        near = neighborhood.gather(1, winner.flatten(1)).view_as(winner)
        clear = eligible & (coherence >= self.spatial_coherence_threshold)
        support = clear & near.bool()
        half = support.shape[-1] // 2
        earlier, recent = support[..., :half], support[..., half:]
        rise = recent & rising[..., half:]
        past_count = earlier.sum((1, 2))
        broad = recent.any(-1).sum(-1) > 4
        growing = (
            (strength >= PEAK_THRESHOLD) & (recent.sum((1, 2)) > past_count) & broad
        )

        # As in Core, exclude four overlapping hops from the continuation test.
        fresh = half + 4
        bands = rise[..., 4:].any(-1) & self.low_bands
        highest = torch.where(bands, self.bins, 0).amax(-1)
        lowest = torch.where(bands, self.bins, self.bins[-1]).amin(-1)
        chance = neighborhood.mean(-1)
        past = past_count / clear[..., :half].sum((1, 2)).clamp_min(1).double()
        now = (
            support[..., fresh:].sum((1, 2))
            / clear[..., fresh:].sum((1, 2)).clamp_min(1).double()
        )
        consistent = ((past - chance).clamp_min(0) * (now - chance).clamp_min(0)).sqrt()
        consistent *= transverse.gather(1, index[:, None]).squeeze(1).square()
        continuing = (
            (consistent >= PEAK_THRESHOLD)
            & (earlier.any(-1).sum(-1) > 4)
            & bands.any(-1)
            & (broad | (highest - lowest > 4))
        )
        valid = (
            (strength > 0)
            & (growing | continuing)
            & (support & self.low_bands[:, None]).any((1, 2))
            & rise.any((1, 2))
        )
        x = spectrum.transpose(1, 2) * active[..., None, None]
        steering = self.steering.permute(2, 0, 1)
        scale = math.sqrt(x.shape[2])
        anchor = steering[peak] / scale
        candidate = steering[index] / scale
        if spectrum.shape[1] >= 4 and spectrum.shape[-1] >= 9:
            from isaac_audio_sensors.core.plugins._multisource_sparse import (
                _renewal_score,
            )

            low = slice(self.low_count)
            # Keep the full low band for estimating background energy.
            renewed = _renewal_score(
                spectrum[:, :, low].transpose(1, 2),
                anchor[:, low],
                candidate[:, low],
                torch.maximum,
            )
            valid |= (
                (strength > 0)
                & (earlier[:, low].any(-1).sum(-1) >= 2)
                & (renewed >= PEAK_THRESHOLD)
            )
        primary = (anchor.conj().unsqueeze(2) @ x).squeeze(2)
        copy = self._delayed_copy(x, anchor, primary, candidate)
        return self.vectors[index], valid & ~copy

    @staticmethod
    def _delayed_copy(x, anchor, primary, candidate):
        """Linear lag correlation, normalized over the overlapping frames."""
        other = (candidate.conj().unsqueeze(2) @ x).squeeze(2)
        dot = (anchor.conj() * candidate).sum(-1, keepdim=True)
        first, second = primary - dot * other, other - dot.conj() * primary
        frames = first.shape[-1]
        lags = frames // 2 + 1
        size = 1 << (2 * frames - 2).bit_length()
        cross = torch.fft.fft(first, n=size).conj() * torch.fft.fft(second, n=size)
        corr = torch.fft.ifft(cross)[..., :lags].abs().sum(1)
        prefix = first.abs().square().sum(1).cumsum(-1).flip(-1)
        suffix = second.abs().square().sum(1).flip(-1).cumsum(-1).flip(-1)
        scale = prefix[:, :lags] * suffix[:, :lags]
        return (corr.square() >= 0.5 * scale.clamp_min(1e-20)).any(-1)

    def _independent_peak(self, peak, evidence):
        """Match Core's changing transfer fit on the unaliased frequency prefix."""
        spectrum, _, _, _, _, active = evidence
        low = slice(self.low_count)
        x = spectrum[:, :, low].transpose(1, 2) * active[:, low, None, None]
        unit = self.steering[low] / math.sqrt(x.shape[2])
        anchor = unit.permute(2, 0, 1)[peak]
        primary = (anchor.conj().unsqueeze(2) @ x).squeeze(2)
        off_axis = x - anchor[..., None] * primary[:, :, None]
        outside = off_axis.abs().square().sum((1, 2, 3))
        power = primary.abs().square().sum(-1)
        transfer = (x @ primary.conj().unsqueeze(-1)) / power.clamp_min(1e-20)[
            ..., None, None
        ]
        residual = x - transfer * primary[:, :, None]
        energy = residual.abs().square().sum((2, 3))
        change = energy.sum(-1)
        broad = change.square() > 4 * energy.square().sum(-1)
        significant = change > ENERGY_FLOOR * x.abs().square().sum((1, 2, 3))

        # Project steering vectors off the primary, bounding the 3D workspace.
        covariance = residual @ residual.mH
        if self._transfer_grid is not None:
            scores = self._transfer_grid(peak, covariance, energy)
        else:
            chunks = []
            for steering in unit.split(64, dim=-1):
                overlap = (anchor.conj().unsqueeze(2) @ steering).squeeze(2)
                norm = 1 - overlap.abs().square()
                fit = (steering.conj() * (covariance @ steering)).sum(2).real
                fit = torch.where(norm > 1e-12, fit / norm.clamp_min(1e-12), 0)
                chunks.append(fit.clamp_min(0).minimum(energy[..., None]).sum(1))
            scores = torch.cat(chunks, dim=-1)
        strength, index = scores.max(-1)
        candidate = unit.permute(2, 0, 1)[index]
        copy = self._delayed_copy(x, anchor, primary, candidate)
        return self.vectors[index], significant & broad & (
            strength > 0.5 * outside
        ) & ~copy

    def _smooth(self, histogram):
        smooth = histogram @ self.smoothing.T
        smooth -= histogram.mean(dim=1, keepdim=True) * self.smoothing.sum(dim=1)
        return smooth

    def _events(
        self, histogram: torch.Tensor, evidence=None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        histogram = histogram.double()
        smooth = self._smooth(histogram)
        batch, grid = histogram.shape
        directions = histogram.new_zeros((batch, grid, 3))
        occupied = torch.zeros_like(histogram, dtype=torch.bool)
        slot = 0
        if evidence is not None:
            backed = smooth >= PEAK_THRESHOLD
            recent, scores, broad = self._recent_votes(histogram, evidence)
            current = (recent > 0) & (scores.amax(-1, keepdim=True) >= PEAK_THRESHOLD)
            fallback = (~backed.any(-1) & broad)[:, None]
            histogram = torch.where(fallback, recent, histogram)
            smooth = torch.where(fallback, scores, smooth)
            strength, index = smooth.max(-1)
            anchor = index
            # Changing-transfer evidence needs the primary but does not
            # depend on the secondary votes or their peak suppression.
            pending = None
            if self.side is not None and self.low_count:
                pending = self.side.submit(self._independent_peak, anchor, evidence)
            centers = (histogram * self.centroid[index]) @ self.vectors
            directions[:, 0] = torch.nn.functional.normalize(centers, eps=1e-20)
            occupied[:, 0] = strength >= PEAK_THRESHOLD
            slot = 1
            smooth, histogram, support, agreement, rising, transverse = (
                self._contrast_votes(index, backed, current, evidence)
            )
        maxima = smooth[:, None, :].masked_fill(~self.near, -torch.inf).amax(dim=-1)
        eligible = (smooth >= PEAK_THRESHOLD) & (smooth >= maxima)
        if evidence is not None:
            eligible &= occupied[:, :1] & ((support @ self.smoothing.T) > 0)
        # During planar graph capture avoid host synchronization. Selected
        # nodes are at least four 5° cells apart, even at a rounded 20°
        # boundary, so at most 18 peaks can survive on the circle.
        capture = (
            grid == 72 and eligible.is_cuda and torch.cuda.is_current_stream_capturing()
        )
        first = slot
        if capture and self._planar_solve is not None:
            from isaac_audio_sensors.lab._planar_solver import select_peaks

            # Compute centroids once in parallel, then retain the original
            # sequential tie breaking and angular tests in a single kernel.
            weights = histogram[:, None] * self.centroid
            centers = weights @ self.vectors
            centers /= torch.linalg.vector_norm(
                centers, dim=-1, keepdim=True
            ).clamp_min(1e-20)
            cutoff = math.cos(math.radians(30))
            allowed = ((directions[:, :1] * centers).sum(-1) < cutoff) | ~occupied[
                :, :1
            ]
            separated = (centers[:, :, None] * centers[:, None]).sum(-1) < cutoff
            peaks, accepted = select_peaks(
                smooth, eligible, self.exclusion, centers, allowed, separated
            )
            directions[:, slot : slot + 18] = peaks
            occupied[:, slot : slot + 18] = accepted
            slot += 18
        while slot - first < 18 if capture else eligible.any():
            present = eligible.any(dim=-1)
            index = smooth.masked_fill(~eligible, -torch.inf).argmax(dim=-1)
            weights = histogram * self.centroid[index]
            centers = weights @ self.vectors
            centers /= torch.linalg.vector_norm(
                centers, dim=-1, keepdim=True
            ).clamp_min(1e-20)
            separate = (
                (directions * centers[:, None]).sum(dim=-1) < math.cos(math.radians(30))
            ) | ~occupied
            accepted = present & separate.all(dim=-1)
            directions[:, slot] = (
                torch.where(present[:, None], centers, 0.0) if capture else centers
            )
            occupied[:, slot] = accepted
            eligible &= ~self.exclusion[index] & present[:, None]
            slot += 1
        if evidence is not None and self.low_count:
            wave, independent = (
                pending() if pending else self._independent_peak(anchor, evidence)
            )
            for candidate, valid in (
                (wave, independent & current.any(-1)),
                self._residual_peak(anchor, evidence, agreement, rising, transverse),
            ):
                separate = (directions * candidate[:, None]).sum(-1) < math.cos(
                    math.radians(30)
                )
                directions[:, slot] = candidate
                occupied[:, slot] = (
                    occupied[:, 0] & valid & (separate | ~occupied).all(-1)
                )
                slot += 1
        # Match Core event order; policy capacity is applied only after discovery.
        bearing = torch.atan2(directions[..., 1], directions[..., 0]).remainder(
            2 * math.pi
        )
        elevation = torch.atan2(
            directions[..., 2], torch.linalg.vector_norm(directions[..., :2], dim=-1)
        )
        secondary = elevation.argsort(dim=-1, stable=True)
        primary = bearing.masked_fill(~occupied, torch.inf).gather(1, secondary)
        order = secondary.gather(1, primary.argsort(dim=-1, stable=True))
        return directions.gather(
            1, order[..., None].expand(-1, -1, 3)
        ), occupied.gather(1, order)
