"""CUDA development controls for overlap and motion outside the public SDK."""

from __future__ import annotations

import time

import torch

from isaac_audio_sensors.lab._torch_localizer import TorchEventLocalizer
from isaac_audio_sensors.lab._torch_perception import TorchPerception
from tools.validation import lab_perception as evaluation

# Match the two existing 200 ms reference profiles. The other four variants
# factor time-frequency weighting and selection of up to 48 bands.
PROFILES = ("off", "hard", "bands_only", "mask_only", "soft", "soft_fixed")


def soft_power(coherence, energetic, threshold):
    """Limit the residual power fraction, then apply the existing energy floor."""
    residual = (1 - coherence).clamp_min(1 - threshold)
    return (1 - threshold) / residual * energetic


class ComparisonLocalizer(TorchEventLocalizer):
    """Change only weights and band eligibility before the original sparse fit."""

    def __init__(self, positions, profile):
        if profile not in PROFILES[2:]:
            raise ValueError(profile)
        self.profile = profile
        super().__init__(
            positions,
            device="cuda:0",
            context_duration_s=0.2,
            dereverberation_enabled=False,
            spatial_coherence_threshold=0.98,
        )

    def _weights(self, coherence, energetic, active):
        cutoff = self.spatial_coherence_threshold
        hard = energetic & (coherence >= cutoff)
        if self.profile in ("bands_only", "soft_fixed"):
            active = active & hard.any(dim=-1)
        if self.profile == "bands_only":
            return torch.ones_like(energetic), active
        if self.profile == "mask_only":
            return hard, active
        weight = soft_power(coherence, energetic, cutoff)
        if self.profile == "soft":
            active = active & energetic.any(dim=-1)
        # The covariance contains the square of the amplitude multiplier.
        return weight.sqrt(), active


def make_perception(positions, profile):
    """Include the historical long-context control outside the weighting sweep."""
    if profile not in (*PROFILES, "wpe") or not torch.cuda.is_available():
        raise ValueError("A known development profile and CUDA are required")
    pipeline = TorchPerception(
        num_envs=1,
        positions=positions,
        threshold_dbfs=-60,
        doa_enabled=profile in ("off", "hard", "wpe"),
        max_observations=32,
        max_doa_candidates=2,
        device="cuda:0",
        localization_context_s=0.75 if profile == "wpe" else 0.2,
        localization_dereverberation=profile == "wpe",
        localization_spatial_coherence=0.98 if profile == "hard" else None,
    )
    if pipeline.localizer is None:
        pipeline.localizer = ComparisonLocalizer(positions, profile)
    if pipeline.localizer.three_d:
        raise ValueError("This comparison scores planar bearings only")
    return pipeline


@torch.no_grad()
def replay(pipeline, samples):
    """Sequential received-only replay. Reset at every clip boundary."""
    hop = evaluation.HOP
    if samples.shape != (4, (samples.shape[-1] // hop) * hop):
        raise ValueError("Expected a four-channel stream of whole 100 ms blocks")
    device = pipeline.device
    ids = torch.arange(1, device=device)
    count = torch.tensor([hop], device=device)
    stream = torch.as_tensor(samples, dtype=torch.float32, device=device)
    pipeline.reset(ids)
    rows = []
    for step, block in enumerate(stream.split(hop, dim=-1), 1):
        torch.cuda.synchronize()
        start = time.perf_counter()
        pipeline.ingest(ids, block[None], count)
        obs = pipeline.observations(ids)
        torch.cuda.synchronize()
        elapsed = (time.perf_counter() - start) * 1000
        mask = obs.bearing_deg_mask[0]
        if (
            not torch.equal(mask, obs.observation_mask[0])
            or not torch.equal(mask, obs.doa_mask[0])
            or int(pipeline.last_processed[0]) != step * hop
        ):
            raise ValueError(f"Unexpected mask or cursor at step {step}")
        bearings = obs.bearing_deg[0, mask].tolist()
        status = "events" if bearings else "no_events"
        rows.append(
            dict(
                time_s=step / 10,
                compute_ms=elapsed,
                bearings=bearings,
                directions=[evaluation.direction(b).tolist() for b in bearings],
                activity=bool(pipeline.active[0]),
                diagnostic={
                    "status": "unavailable"
                    if step * hop < pipeline.localizer.context_samples
                    else status
                },
                ambiguity_count=int(obs.ambiguity_mask.sum()),
                observations_truncated=int(obs.observations_truncated[0]),
            )
        )
    return rows


@torch.no_grad()
def diagnose_context(models, samples, stems, positions, directions):
    """Measure the exact single-array solver input. Stems never enter the fit.

    Inputs cover one 200 ms window. Source one is the designated quieter voice.
    Project onto its endpoint steering vector only after estimating the mask.
    """
    hard = models["hard"]
    device = hard.window.device
    mixture = torch.as_tensor(samples, device=device, dtype=torch.float64)[None]
    spectrum, power, active = hard._spectrum(mixture)
    isolated = hard._spectrum(
        torch.as_tensor(stems, device=device, dtype=torch.float64)
    )[0]
    if isolated.shape != (2, *spectrum.shape[1:]):
        raise ValueError("Expected two aligned isolated diagnostic stems")
    coherence, energetic = hard._coherence(spectrum)
    keep = (coherence >= hard.spatial_coherence_threshold) & energetic
    spectra = torch.cat((spectrum, isolated))
    energy = spectra.abs().square().sum(dim=1) * active[..., None]

    def fractions(mask):
        retained = (energy * mask).sum((1, 2))
        total = energy.sum((1, 2))
        return {
            name: float(x / y) if y > 0 else None
            for name, x, y in zip(
                ("mixture", "primary", "weak"), retained, total, strict=True
            )
        }

    result = dict(
        eligible_bands=int(active.sum()),
        hard_bands=int((active & keep.any(-1)).sum()),
        energy_floor_only=fractions(energetic),
        retained=fractions(keep),
    )
    positions = torch.as_tensor(positions, device=device, dtype=torch.float64)
    truth = torch.as_tensor(directions, device=device, dtype=torch.float64)
    m = len(positions)
    for name, model in models.items():
        histogram = model._fit(mixture).double()
        smooth = (histogram - histogram.mean(dim=1, keepdim=True)) @ model.smoothing.T
        near = model.vectors @ truth[1] >= torch.cos(truth.new_tensor(torch.pi / 9))
        if model.spatial_coherence_threshold is None:
            weighted, bands = spectra, active
        else:
            # Apply mixture-derived weights to the two diagnostic spectra.
            weights, bands = model._weights(coherence, energetic, active)
            weighted = spectra * weights[:, None]
        indices, valid, _ = model._bands(bands)
        idx = indices[valid]
        if not len(idx):
            result[name] = dict(bins=[], peak=float(smooth[0, near].max()))
            continue
        x = weighted[:, :, idx] / power[0, idx].sqrt()[None, None, :, None]
        x = x.transpose(1, 2)
        covariance = (x @ x.transpose(-1, -2).conj()) / x.shape[-1] / m
        # Check the diagnostic matrix against the actual CUDA Graph input.
        flat = covariance[0].flatten(1)
        observed = torch.cat((flat.real, flat.imag), dim=1).float()
        torch.testing.assert_close(
            observed, model._solver_inputs[2][valid], rtol=1e-6, atol=1e-7
        )
        frequency = model.bins[idx].double() * evaluation.FS / 1024
        steering = torch.exp(
            2j * torch.pi / 343 * frequency[:, None] * (positions @ truth[1])[None]
        )
        # Unit-norm quadratic form. Mixture covariance includes cross terms.
        projected = (
            (covariance @ steering[..., None]).squeeze(-1) * steering.conj()
        ).sum(-1).real / m
        trace = covariance.diagonal(dim1=-2, dim2=-1).real.sum(-1)
        result[name] = dict(
            bins=model.bins[idx].tolist(),
            peak=float(smooth[0, near].max()),
            mixture_trace=float(trace[0].mean()),
            weak_trace=float(trace[2].mean()),
            mixture_projection=float(projected[0].mean()),
            weak_projection=float(projected[2].mean()),
            mixture_off_diagonal=float((projected[0] - trace[0] / m).mean()),
            weak_off_diagonal=float((projected[2] - trace[2] / m).mean()),
        )
    return result
