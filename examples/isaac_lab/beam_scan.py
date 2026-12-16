"""A small, deliberately single-source alternative to the SDK event localizer."""

import numpy as np

from isaac_audio_sensors.core import ActivityDecision, DoaEstimate


class EnergyGate:
    """Current interval, -60 dBFS on at least one channel."""

    detector_id = "interval_rms"

    def reset(self):
        pass

    def detect(self, samples, sample_rate_hz):
        return ActivityDecision(active=bool((samples**2).mean(-1).max() >= 1e-6))


class BeamScan:
    """Delay-and-sum power on a horizontal grid, with no pose or source input."""

    def __init__(self, positions, rate):
        xyz = np.asarray(positions)
        stereo = len(xyz) == 2
        if rate != 16000 or len(xyz) not in (2, 4) or np.ptp(xyz[:, 2]) != 0:
            raise ValueError("Use a horizontal stereo pair or planar quad at 16 kHz")
        if np.linalg.matrix_rank(xyz - xyz[0]) != (1 if stereo else 2):
            raise ValueError("Degenerate microphone layout")
        self.positions = xyz
        self.consumer_context_duration_s = 0.25 if stereo else 0.2
        self.width = round(rate * self.consumer_context_duration_s)
        if stereo:
            x, y, _ = xyz[1] - xyz[0]
            axis = np.degrees(np.arctan2(y, x))
            delta = np.arange(181)
            self.rays = np.stack([axis + delta, axis - delta], axis=1) % 360
        else:
            self.rays = np.arange(360)[:, None]
        theta = np.radians(self.rays[:, 0])
        delays = np.stack([np.cos(theta), np.sin(theta)], 1) @ xyz[:, :2].T / 343
        # Sample the band every ~40 Hz. Undo the advance at the nearer mic.
        self.band = slice(
            round(300 * self.width / rate),
            round(4000 * self.width / rate),
            round(40 * self.width / rate),
        )
        hz = np.fft.rfftfreq(self.width, 1 / rate)[self.band]
        self.weights = np.exp(-2j * np.pi * delays[..., None] * hz).astype(np.complex64)

    def power(self, spectrum, weights):
        """Same calculation on NumPy or Torch, [batch, mic, bin] → [batch, ray]."""
        beams = (spectrum[:, None, :, self.band] * weights).sum(2)
        return (abs(beams) ** 2).mean(-1)

    def localize(self, samples, microphone_positions_m, sample_rate_hz):
        """Public Core EventLocalizer. The pipeline maintains causal history."""
        if (
            sample_rate_hz != 16000
            or samples.shape[1] != self.width
            or not np.array_equal(microphone_positions_m, self.positions)
        ):
            return (), {
                "status": "unavailable",
                "reason": "incomplete_or_changed_array",
            }
        power = self.power(np.fft.rfft(samples[None]), self.weights)
        rays = self.rays[power.argmax()].tolist()
        estimate = (
            DoaEstimate(estimated_bearing_deg=rays[0])
            if len(rays) == 1
            else DoaEstimate(
                estimated_bearing_deg=None,
                candidate_bearing_deg=tuple(rays),
                ambiguity_class="ambiguous_mirror",
            )
        )
        return (estimate,), {"status": "events"}

    def cuda(self, device):
        """Build a batched consumer once. No Core plugin runs on the GPU implicitly."""
        import torch

        weights = torch.as_tensor(self.weights, device=device)
        rays = torch.as_tensor(self.rays, device=device)

        def predict(interval, context):
            # The SDK zero-pads the suffix. Normalize by received length only.
            rms = (
                interval.samples.square().sum(-1)
                / interval.valid_samples[:, None].clamp_min(1)
            ).sqrt()
            ready = (
                interval.fresh
                & (interval.lost_samples == 0)
                & interval.channel_validity.all(1)
                & (interval.episode_id == context.episode_id)
                & (interval.end_sample == context.end_sample)
                & (context.valid_samples == self.width)
                & context.channel_validity.all(1)
            )
            power = self.power(torch.fft.rfft(context.samples), weights)
            valid = ready & (rms.amax(1) >= 1e-3)
            return rays[power.argmax(1)], valid, rms, ready

        return predict
