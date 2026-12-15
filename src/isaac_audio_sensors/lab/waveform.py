"""Owned reads from the entity sensor's existing contiguous CUDA history."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from weakref import ref

import torch

from isaac_audio_sensors.core.microphone_array import microphone_layout
from isaac_audio_sensors.lab.audio_array_sensor_data import _validate_capacity


class AcquisitionFault(IntEnum):
    """Per-environment acquisition status, separate from observations."""

    OK = 0
    POSE_GAP = 1
    INVALID_POSE = 2
    INVALID_BLOCK = 3
    PARTIAL_CHANNELS = 4


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioBatch:
    """Received float32 PCM [environment, microphone, sample], valid prefix first.

    All tensors are owned by the caller. Sample ranges are half-open and
    episode-local. stream_start_sample counts across resets, including gaps.
    Loss immediately precedes that position. History snapshots have no reader
    cursor, so freshness is undefined and reader loss is zero.
    """

    samples: torch.Tensor
    sample_rate_hz: int
    microphone_ids: tuple[str, ...]
    microphone_positions_m: tuple[tuple[float, float, float], ...]
    channel_validity: torch.Tensor
    episode_id: torch.Tensor
    start_sample: torch.Tensor
    end_sample: torch.Tensor
    stream_start_sample: torch.Tensor
    acquired_samples: torch.Tensor
    elapsed_s: torch.Tensor
    discontinuity: torch.Tensor
    lost_samples: torch.Tensor
    overflow_samples: torch.Tensor
    fresh: torch.Tensor | None

    @property
    def valid_samples(self) -> torch.Tensor:
        return self.end_sample - self.start_sample

    @property
    def start_time_s(self) -> torch.Tensor:
        return self.start_sample.double() / self.sample_rate_hz

    @property
    def end_time_s(self) -> torch.Tensor:
        return self.end_sample.double() / self.sample_rate_hz


class AudioReader:
    """Independent forward cursor. Obtain one with sensor.audio_reader()."""

    def __init__(self, history: _AudioHistory):
        self._history = ref(history)
        self._next = history.offset + history.backend.cursor
        self._episode = history.episode.clone()
        self._breaks = history.backend.discontinuity_count.clone()

    def read(self, max_samples: int | None = None) -> AudioBatch:
        """Consume up to max_samples per row, oldest retained samples first."""
        history = self._history()
        if history is None:
            raise RuntimeError("Audio reader expired. Create one after initialization.")
        return history.read(max_samples, self)


class _AudioHistory:
    def __init__(self, backend, capacity: int):
        self.backend = backend
        self.capacity = capacity
        self.episode = torch.zeros_like(backend.cursor)
        self.offset = torch.zeros_like(backend.cursor)
        cfg = backend.binding.cfg
        microphones = cfg.microphones or microphone_layout(cfg.microphone_layout)
        self.ids = tuple(m.mic_id for m in microphones)
        self.positions = tuple(tuple(m.relative_position_m) for m in microphones)
        self.indices = torch.arange(capacity, device=backend.device)

    def reset(self, ids):
        # Preserve the exact unread extent even across multiple missed resets.
        self.offset[ids] += self.backend.cursor[ids]
        self.episode[ids] += 1

    def read(
        self, width: int | None = None, reader: AudioReader | None = None
    ) -> AudioBatch:
        if width is None:
            width = self.capacity
        _validate_capacity(width, "max_samples")
        if not 1 <= width <= self.capacity:
            raise ValueError(f"max_samples must be in [1, {self.capacity}].")
        backend = self.backend
        p = backend.perception
        acquired = backend.cursor
        segment = acquired - p.samples
        if reader is None:
            start = (acquired - width).maximum(segment)
            lost = torch.zeros_like(start)
            overflow = torch.zeros_like(start)
            boundary = (start == segment) & (
                (self.episode > 0) | (backend.discontinuity_count > 0)
            )
        else:
            requested = reader._next - self.offset
            available = requested.maximum(segment)
            start = available.maximum(acquired - self.capacity)
            overflow = start - available
            lost = start - requested
            boundary = (
                (reader._episode != self.episode)
                | (reader._breaks != backend.discontinuity_count)
                | (lost > 0)
            )
        end = (start + width).minimum(acquired)
        length = end - start
        # History is right-aligned. Gather directly into a caller-owned block,
        # without a device-to-host length query or copying the whole history.
        offsets = self.indices[:width]
        indices = (p.history.shape[-1] + start - acquired)[:, None] + offsets
        samples = p.history.gather(
            2,
            indices.clamp_max_(p.history.shape[-1] - 1)[:, None].expand(
                -1, len(self.ids), -1
            ),
        )
        samples.masked_fill_((offsets >= length[:, None])[:, None], 0)
        present = length > 0
        batch = AudioBatch(
            samples=samples,
            sample_rate_hz=backend.rate,
            microphone_ids=self.ids,
            microphone_positions_m=self.positions,
            channel_validity=present[:, None] & p.channel_validity,
            episode_id=self.episode.clone(),
            start_sample=start,
            end_sample=end,
            acquired_samples=acquired.clone(),
            stream_start_sample=self.offset + start,
            elapsed_s=backend.time.clone(),
            discontinuity=boundary,
            lost_samples=lost,
            overflow_samples=overflow,
            fresh=present if reader is not None else None,
        )
        if reader is not None:
            reader._next = self.offset + end
            reader._episode.copy_(self.episode)
            reader._breaks.copy_(backend.discontinuity_count)
        return batch
