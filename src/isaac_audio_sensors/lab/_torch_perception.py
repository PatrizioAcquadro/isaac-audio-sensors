"""Device-resident causal mixture context and observation projection."""

from __future__ import annotations

import numpy as np
import torch

from isaac_audio_sensors.core.plugins import _adaptive_localization as recent
from isaac_audio_sensors.core.plugins import _broadband_pair
from isaac_audio_sensors.core.plugins import _dynamic_localization as dynamic_doa
from isaac_audio_sensors.lab._torch_localizer import (
    TorchEventLocalizer,
    paired_response,
)
from isaac_audio_sensors.lab.audio_array_sensor_data import AudioArraySensorData

_TONE_SAMPLES = 8000  # 20 consecutive 25 ms slices at 16 kHz.


def _rotating_tone(samples, yaw, localizer, window):
    """Pool a continuous spectral line in the current array frame."""
    yaw = yaw[:, -_TONE_SAMPLES:]
    frames = samples[:, :, -_TONE_SAMPLES:].reshape(len(samples), 4, -1, 400)
    spectrum = torch.fft.rfft(frames * window, 512)[..., 10:193]
    power = spectrum.abs().square().sum(1)
    band = power[:, -1].argmax(1)
    rows = torch.arange(len(samples), device=samples.device)
    wave = spectrum[rows, :, :, band].transpose(1, 2)
    energy = wave.abs().square().sum(2)
    # Require the current line in every contributing slice. Reject weak
    # ringing, and stop at the first earlier break or invalid orientation.
    delta = yaw[:, 199::400] - yaw[:, -1:]
    valid = (energy > 0.25 * power.sum(2)) & (
        energy > 0.05 * energy.amax(1, keepdim=True)
    )
    # A tilted acquisition can fall between slice centers at 60 Hz.
    level = torch.isfinite(yaw.reshape(len(samples), -1, 400)).all(-1)
    valid &= level
    keep = valid.flip(1).cumprod(1).flip(1)
    scores = (wave @ localizer.steering[::2][band].conj()).abs().square()
    rays = localizer.vectors[scores.argmax(2)]
    # Near a reversal many adjacent slices see the same reflected field.
    # Weight by angular coverage with a one-degree floor for slow motion.
    angle = delta.nan_to_num().double()
    c, s = angle.cos(), angle.sin()
    arc = (c.diff().square() + s.diff().square()).sqrt()
    arc = torch.cat((arc[:, :1], arc), 1)
    weight = (arc + np.deg2rad(1)) * keep
    x, y = rays[..., 0], rays[..., 1]
    u = ((c * x - s * y) * weight).sum(1)
    v = ((s * x + c * y) * weight).sum(1)
    length = torch.sqrt(u.square() + v.square())
    direction = torch.stack((u, v, torch.zeros_like(u)), 1) / length[:, None].clamp_min(
        1e-12
    )
    count = keep.sum(1)
    rotating = (count >= 4) & (((1 - c) * keep).amax(1) >= 1 - np.cos(np.pi / 36))
    concentrated = length > np.cos(np.pi / 6) * weight.sum(1)

    # Prefer the leading wavefront before room reflections build up, only
    # when its time agrees with the start of this same continuous line.
    node, clear, first = recent._arrival(
        torch, samples[:, :, -_TONE_SAMPLES:].double(), localizer.steering[::2]
    )
    age = _TONE_SAMPLES - first
    clear &= (age - count * 400).abs() <= 400
    clear &= age <= 400 * level.flip(1).cumprod(1).sum(1)
    turn = (yaw[rows, first] - yaw[:, -1]).double().nan_to_num()
    c, s = turn.cos(), turn.sin()
    x, y, z = localizer.vectors[node].unbind(1)
    onset = torch.stack((c * x - s * y, s * x + c * y, z), 1)
    return torch.where(clear[:, None], onset, direction), rotating & (
        clear | concentrated
    )


def activity(
    history, stream_end, current_start, threshold_dbfs, *, max_block_samples=1600
):
    """Replay the maintained 50/100/100 ms fixed-threshold token rule on CUDA."""
    window = 800
    start = ((current_start - 4000).clamp_min(0) // window) * window
    token_length = torch.zeros_like(stream_end)
    silence = torch.zeros_like(stream_end)
    token_end = start.clone()
    detected = torch.zeros_like(stream_end, dtype=torch.bool)
    samples = torch.arange(window, device=history.device)[None]
    for frame in range((4000 + 799 + max_block_samples + 799) // 800):
        offset = start + frame * window
        size = (stream_end - offset).clamp(min=0, max=window)
        indices = offset[:, None] + samples - stream_end[:, None] + history.shape[-1]
        values = history.gather(
            2,
            indices.clamp(0, history.shape[-1] - 1)[:, None].expand(
                -1, history.shape[1], -1
            ),
        )
        values = values * (samples < size[:, None])[:, None]
        power = values.double().square().sum(dim=-1) / size.clamp_min(1)[:, None]
        # Match Auditok's float32 PCM scaling and energy floor without overflow.
        energy = 10 * torch.log10(power.amax(dim=1).clamp_min((1e-10 / 32768) ** 2))
        valid = (energy >= threshold_dbfs) & (size > 0)
        closing = (token_length > 0) & ~valid & (silence >= 2) & (size > 0)
        detected |= closing & (token_length >= 2) & (token_end > current_start)
        token_length = torch.where(closing, 0, token_length)
        ongoing = (valid | (token_length > 0)) & ~closing & (size > 0)
        token_length += ongoing.long()
        silence = torch.where(valid | closing, 0, silence + ongoing.long())
        token_end = torch.where(ongoing, offset + size, token_end)
    detected |= (
        (token_length >= 2) & (token_length > silence) & (token_end > current_start)
    )
    return detected


def _canonical_bearing(degrees):
    # A tiny negative remainder or a float32 cast can round to exactly
    # 360. Match Core's half-open bearing convention before recording.
    return torch.where(degrees == 360, 0.0, degrees)


class _Stereo:
    context_samples = 4000
    dynamic = True
    three_d = False

    def __init__(self, positions, device):
        self.tables = tuple(
            torch.tensor(t, device=device)
            for t in recent.stereo_tables(np.asarray(positions, dtype=float))
        )

    def project(self, result, chunk, samples):
        pair, ok = recent.stereo(torch, samples.double(), *self.tables)
        if not result.observation_mask.shape[1]:
            result.observations_truncated[chunk] = ok.long()
            return
        for field in (
            result.observation_mask,
            result.doa_mask,
            result.ambiguity_mask,
            result.bearing_confidence_mask,
        ):
            field[chunk, 0] = ok
        keep = min(2, result.candidate_bearing_deg.shape[2])
        result.candidate_bearing_deg[chunk, 0, :keep] = (
            _canonical_bearing(pair[:, :keep].float()) * ok[:, None]
        )
        result.candidate_bearing_deg_mask[chunk, 0, :keep] = ok[:, None]
        result.candidate_bearings_truncated[chunk, 0] = ok.long() * (2 - keep)


class TorchPerception:
    """Per-environment context; no producer, scene or source metadata is accepted."""

    def __init__(
        self,
        *,
        num_envs,
        positions,
        threshold_dbfs,
        doa_enabled,
        max_observations,
        max_doa_candidates,
        device,
        window_samples=1600,
        localization_context_s=0.75,
        localization_dereverberation=True,
        localization_spatial_coherence=None,
        localization_peak_contrast=False,
        localization_dynamic=False,
        localization_adaptive=False,
        localization_yaw_compensation=False,
    ):
        self.device = device
        self.threshold = threshold_dbfs
        self.max_observations = max_observations
        self.max_candidates = max_doa_candidates
        self.window_samples = window_samples
        history_samples = (
            recent.HISTORY_SAMPLES if localization_adaptive and doa_enabled else 16000
        )
        self.history = torch.zeros(
            (num_envs, len(positions), max(history_samples, 4800 + window_samples)),
            device=device,
        )
        self.channel_validity = torch.ones(
            num_envs, len(positions), dtype=torch.bool, device=device
        )
        self.samples = torch.zeros(num_envs, dtype=torch.int64, device=device)
        self.window_start = torch.zeros_like(self.samples)
        self.last_processed = torch.zeros_like(self.samples)
        self.active = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.discontinuity = torch.zeros_like(self.active)
        self.yaw_history = None
        self._graph_yaw = None
        self._adaptive_graph = None
        if localization_yaw_compensation:
            if (
                not localization_adaptive
                or not doa_enabled
                or len(positions) != 4
                or np.ptp(np.asarray(positions)[:, 2]) > 1e-9
            ):
                raise ValueError(
                    "Yaw compensation requires four planar mics and adaptive mode."
                )
            self.yaw_history = self.history.new_full(
                (num_envs, recent.PARTNER_SAMPLES), torch.nan
            )
        self.adaptive = localization_adaptive
        if self.adaptive:
            from isaac_audio_sensors.core.plugins.multisource import (
                validate_localization,
            )

            validate_localization(
                localization_context_s,
                localization_dereverberation,
                localization_spatial_coherence,
                peak_contrast=localization_peak_contrast,
                dynamic=localization_dynamic,
                adaptive=True,
            )
            if doa_enabled and len(positions) == 2:
                self.localizer = _Stereo(positions, device)
                return
            self.vote_window = torch.tensor(np.hanning(512), device=device)
            self.short_window = torch.tensor(np.hanning(400), device=device)
        self.localizer = (
            TorchEventLocalizer(
                np.asarray(positions),
                device=device,
                context_duration_s=localization_context_s,
                dereverberation_enabled=localization_dereverberation,
                spatial_coherence_threshold=localization_spatial_coherence,
                peak_contrast=localization_peak_contrast,
                dynamic=localization_dynamic,
            )
            if doa_enabled
            else None
        )

        self.pairs = None
        if self.adaptive and self.localizer is not None and self.localizer.dynamic:
            self.pairs = tuple(
                torch.tensor(value, device=device)
                for value in _broadband_pair.table(tuple(map(tuple, positions)))
            )
        self.field = (
            torch.tensor(
                recent.field_matrix(np.asarray(positions, dtype=float)), device=device
            )
            if self.adaptive and self.localizer is not None and self.localizer.three_d
            else None
        )
        if (
            num_envs > 0
            and self.adaptive
            and self.history.is_cuda
            and self.localizer is not None
            and self.localizer.dynamic
        ):
            with torch.cuda.device(self.history.device):
                self._capture_adaptive()

    def _adaptive_directions(self, samples, yaw=None):
        if self.pairs is not None:
            samples = recent.suppress_echo(torch, samples)
        side = self.localizer.side
        tone_args = samples, yaw, self.localizer, self.short_window
        pending = (
            side.submit(_rotating_tone, *tone_args)
            if side and yaw is not None
            else None
        )
        # Both the motion quiet check and adaptive refinement use the last
        # four Hann slices on exactly the same frequency and bearing grid.
        recent_responses = None
        if self.localizer.dynamic and samples.is_cuda:
            recent_responses = recent.responses(
                torch,
                samples[:, :, -1600:].double(),
                self.localizer.steering[::2],
                self.short_window,
                paired_response=paired_response,
            )
        pending_pair = None
        if side and recent_responses is not None:
            pending_pair = side.submit(
                _broadband_pair.estimate,
                torch,
                samples[:, :, -3200:].double(),
                self.localizer.steering[::2],
                self.vote_window,
                recent_responses[1],
                recent_responses[3],
                self.pairs,
            )
        vectors, mask = self.localizer.localize(
            samples[:, :, -self.localizer.context_samples :],
            recent_power=recent_responses[2] if recent_responses is not None else None,
        )
        tone = None
        if yaw is not None:
            tone = pending() if pending else _rotating_tone(*tone_args)
        vectors, mask, confidence = recent.refine(
            torch,
            samples.double(),
            self.localizer.steering[::2],
            self.localizer.vectors,
            self.short_window,
            vectors.double(),
            mask,
            three_d=self.localizer.three_d,
            vote_window=self.vote_window,
            project=self.localizer.planar_projection,
            recent_responses=recent_responses,
            field=self.field,
            compensated_tone=tone,
            yaw=yaw,
            submit=side.submit if side else None,
            pairs=self.pairs,
            pending_pair=pending_pair,
        )
        return vectors.float(), mask, confidence

    @torch.no_grad()
    def _capture_adaptive(self):
        # Capture only the fixed-shape, stateless part. History, readiness,
        # reset and public output storage remain outside the graph.
        self.localizer.prepare_adaptive_capture()
        # Reuse one fixed workspace across chunks, including partial reads.
        # A larger capture grows the dense beam and sparse fit temporaries
        # even when only a single listener is active.
        rows = min(len(self.history), 32)
        self._adaptive_input = self.history.new_zeros(
            (rows, self.history.shape[1], recent.PARTNER_SAMPLES)
        )
        if self.yaw_history is not None:
            self._graph_yaw = torch.full_like(self.yaw_history[:rows], torch.nan)
        stream = torch.cuda.Stream(device=self.history.device)
        stream.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(stream):
            for _ in range(3):
                self._adaptive_directions(self._adaptive_input, self._graph_yaw)
        torch.cuda.current_stream().wait_stream(stream)
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph, stream=stream):
            self._adaptive_output = self._adaptive_directions(
                self._adaptive_input, self._graph_yaw
            )
        self._adaptive_graph = graph

    def reset(self, env_ids):
        self.history[env_ids] = 0
        if self.yaw_history is not None:
            self.yaw_history[env_ids] = torch.nan
        self.samples[env_ids] = 0
        self.window_start[env_ids] = 0
        self.last_processed[env_ids] = 0
        self.active[env_ids] = False
        self.discontinuity[env_ids] = True

    def ingest(self, env_ids, values, counts, *, array_quats_xyzw=None):
        """Append already received PCM; all padded samples are excluded."""
        if values.dtype != torch.float32 or values.device != self.history.device:
            raise ValueError("Mixtures must be float32 on the perception device.")
        if not torch.isfinite(values).all():
            raise ValueError("Mixtures must be finite.")
        if self.yaw_history is not None:
            if array_quats_xyzw is None:
                raise ValueError(
                    "Yaw compensation requires array orientation at acquisition."
                )
            x, y, z, w = array_quats_xyzw.unbind(-1)
            # Only level arrays support a horizontal yaw correction. A missing
            # or tilted interval invalidates overlapping motion estimates.
            yaw = (2 * torch.atan2(z, w)).masked_fill(
                (x.square() + y.square() > 1e-10)
                | ~torch.isfinite(array_quats_xyzw).all(1)
                | (z.square() + w.square() < 1e-10),
                torch.nan,
            )
            old = self.yaw_history[env_ids]
            index = (
                torch.arange(recent.PARTNER_SAMPLES, device=self.device)[None]
                + counts[:, None]
            )
            self.yaw_history[env_ids] = torch.where(
                index < recent.PARTNER_SAMPLES,
                old.gather(1, index.clamp_max(recent.PARTNER_SAMPLES - 1)),
                yaw[:, None],
            )
        combined = torch.cat([self.history[env_ids], values], dim=-1)
        index = (
            torch.arange(self.history.shape[-1], device=self.device)[None]
            + counts[:, None]
        )
        self.history[env_ids] = combined.gather(
            2, index[:, None].expand(-1, values.shape[1], -1)
        )
        self.samples[env_ids] += counts

    def observations(self, env_ids, *, episode_cursor=None):
        result = AudioArraySensorData.allocate(
            num_envs=len(env_ids),
            max_observations=self.max_observations,
            max_doa_candidates=self.max_candidates,
            device=self.device,
        )
        counts = self.samples[env_ids]
        sizes = ()
        if self.adaptive:
            sizes = {267: (266, 267), 533: (533, 534), 800: (800,), 1600: (1600,)}.get(
                self.window_samples, ()
            )
        rate = {267: 60, 533: 30}.get(self.window_samples)
        block_limit = self.window_samples
        width = block_limit
        if rate:
            # On deferred reads a fixed 267/534 samples can borrow the
            # previous tick's last sample. Anchor both edges to the episode.
            block_limit = (16000 + rate - 1) // rate
            end = counts if episode_cursor is None else episode_cursor[env_ids]
            # A delayed 30 Hz poll can end on an odd 60 Hz physics tick.
            tick = ((end + 1) * 60 - 1) // 16000
            width = torch.where(
                tick * 16000 // 60 == end,
                end - (tick - 60 // rate) * 16000 // 60,
                block_limit,
            )
        previous = self.last_processed[env_ids]
        current_start = previous.maximum(counts - width)
        self.window_start[env_ids] = torch.where(
            counts > previous, current_start, self.window_start[env_ids]
        )
        with torch.profiler.record_function("audio.detector"):
            length = counts - current_start
            # Skip the token scan when every row uses current-read energy.
            # Keep it for short partial blocks and custom cadences.
            if sizes and (length >= sizes[0]).all():
                active = torch.zeros_like(length, dtype=torch.bool)
            else:
                active = activity(
                    self.history[env_ids],
                    counts,
                    current_start,
                    self.threshold,
                    max_block_samples=block_limit,
                )
            if sizes:
                block = self.history[env_ids, :, -block_limit:].double()
                # Environments can be at different phases of the sample clock.
                for size in sizes:
                    active = torch.where(
                        length == size,
                        recent.current_activity(
                            torch,
                            block[:, :, -size:],
                            self.threshold,
                            self.channel_validity[env_ids],
                        ),
                        active,
                    )
            elif (
                isinstance(self.localizer, TorchEventLocalizer)
                and self.localizer.dynamic
                and self.window_samples == 1600
            ):
                block = self.history[env_ids, :, -1600:].double()
                candidates = (
                    ~active
                    & (counts >= self.localizer.context_samples)
                    & (counts - current_start == 1600)
                    & dynamic_doa.rising(torch, block, self.threshold)
                )
                rows = torch.nonzero(candidates).flatten()
                for chunk in rows.split(128):
                    if len(chunk):
                        active[chunk] = dynamic_doa.arrival_support(
                            torch,
                            block[chunk],
                            self.localizer.steering[::2],
                            self.localizer.dynamic_tables[0],
                        )
        active = torch.where(counts > previous, active, self.active[env_ids])
        self.active[env_ids] = active
        self.last_processed[env_ids] = counts
        if self.localizer is None:
            if self.max_observations:
                result.observation_mask[:, 0] = active
            else:
                result.observations_truncated[:] = active.long()
            return result
        # The fixed-geometry solver needs every microphone. Healthy channels
        # remain available to the activity detector and independent consumers.
        ready = active & (counts >= self.localizer.context_samples)
        ready &= self.channel_validity[env_ids].all(1)
        rows = torch.nonzero(ready).flatten()
        width = len(self._adaptive_input) if self._adaptive_graph is not None else 128
        for chunk in rows.split(width):
            if len(chunk) == 0:
                continue
            size = self.localizer.context_samples
            if self.adaptive and (
                isinstance(self.localizer, _Stereo) or self.localizer.three_d
            ):
                size = recent.HISTORY_SAMPLES
            elif self.adaptive and self.history.shape[1] == 4:
                size = recent.PARTNER_SAMPLES
            samples = self.history[env_ids[chunk], :, -size:]
            if isinstance(self.localizer, _Stereo):
                self.localizer.project(result, chunk, samples)
                continue
            yaw = (
                self.yaw_history[env_ids[chunk]]
                if self.yaw_history is not None
                else None
            )
            if not self.adaptive:
                vectors, mask = self.localizer.localize(samples)
            elif self._adaptive_graph is None:
                vectors, mask, confidence = self._adaptive_directions(samples, yaw)
            else:
                # Pack only ready rows. Every solve and convergence flag is
                # independent. Never project padding or carry it into history.
                n = len(chunk)
                self._adaptive_input[:n].copy_(samples)
                if n < len(self._adaptive_input):
                    self._adaptive_input[n:].zero_()
                if yaw is not None:
                    self._graph_yaw[:n].copy_(yaw)
                self._adaptive_graph.replay()
                vectors, mask, confidence = (v[:n] for v in self._adaptive_output)
            with torch.profiler.record_function("audio.projection"):
                found = mask.sum(dim=-1)
                result.observations_truncated[chunk] = (
                    found - self.max_observations
                ).clamp_min(0)
                keep = min(self.max_observations, mask.shape[1])
                mask = mask[:, :keep]
                v = vectors[:, :keep]
                result.observation_mask[chunk, :keep] = mask
                result.doa_mask[chunk, :keep] = mask
                result.bearing_deg_mask[chunk, :keep] = mask
                result.bearing_deg[chunk, :keep] = (
                    _canonical_bearing(
                        torch.rad2deg(torch.atan2(v[..., 1], v[..., 0])).remainder(360)
                    )
                    * mask
                )
                if self.adaptive:
                    result.bearing_confidence_mask[chunk, :keep] = mask
                    result.bearing_confidence[chunk, :keep] = (
                        confidence[:, :keep].float() * mask
                    )
                if self.localizer.three_d:
                    result.elevation_deg_mask[chunk, :keep] = mask
                    result.elevation_deg[chunk, :keep] = (
                        torch.rad2deg(
                            torch.atan2(
                                v[..., 2], torch.linalg.vector_norm(v[..., :2], dim=-1)
                            )
                        )
                        * mask
                    )
        return result
