"""Isolated native geometry PCM feeding the maintained CUDA perception."""

from dataclasses import replace

import numpy as np
import torch

from isaac_audio_sensors.core.backends._analytic.signals import waveform_batch
from isaac_audio_sensors.core.backends.base import get_backend
from isaac_audio_sensors.core.microphone_array import create_microphone_array
from isaac_audio_sensors.core.types import (
    AudioSceneSnapshot,
    AudioSourceSpec,
    AudioTimeWindow,
)
from isaac_audio_sensors.lab._entity_audio import initialize_perception
from isaac_audio_sensors.lab.entity_binding import _source_id
from isaac_audio_sensors.lab.waveform import AcquisitionFault


class GeometryEntityAudio:
    def __init__(self, binding, cfg, sessions):
        self.binding, self.device = binding, binding.device
        self.rate = binding.cfg.sample_rate_hz
        if torch.device(self.device).type != "cuda":
            raise ValueError("Geometry Lab perception requires CUDA.")
        initialize_perception(self, binding, cfg)
        self.producers = []
        try:
            for session in sessions:
                self.producers.append(
                    get_backend(
                        "geometry_acoustics",
                        acoustic_scene=session,
                        geometry_config=cfg.geometry_config,
                        effects=cfg.effects,
                        speed_of_sound_mps=cfg.speed_of_sound_mps,
                    )
                )
        except Exception:
            self.close()
            raise
        self.array = create_microphone_array(
            array_id="array",
            prim_path="/Array",
            layout_name=binding.cfg.microphone_layout or "quad_front",
            sample_rate_hz=self.rate,
        )
        if binding.cfg.microphones is not None:
            self.array = replace(self.array, microphones=binding.cfg.microphones)

        self.mic_ids = tuple(m.mic_id for m in self.array.microphones)
        self.validity = [(True,) * binding.num_mics] * binding.num_envs
        self.channel_clipping = [(None,) * binding.num_mics] * binding.num_envs

    def snapshots(self):
        pose = self.binding.pose_batch(self.ids, device=self.device)
        self._array_positions = pose.array_positions
        self._array_quats = pose.array_quats_xyzw
        ap, aq, sp, sq = [
            v.detach().cpu().numpy()
            for v in (
                pose.array_positions,
                pose.array_quats_xyzw,
                pose.source_positions,
                pose.source_quats_xyzw,
            )
        ]
        result = []
        for env in range(self.binding.num_envs):
            if not all(np.isfinite(v[env]).all() for v in (ap, aq, sp, sq)):
                result.append(None)
                continue
            array = replace(
                self.array, position_world=ap[env], orientation_world_quat=aq[env]
            )
            sources = tuple(
                AudioSourceSpec(
                    source_id=_source_id(c),
                    prim_path=f"/Source{i}",
                    class_label="audio",
                    audio_asset_path=c.audio_asset_path,
                    position_world=sp[env, i],
                    orientation_world_quat=sq[env, i],
                    start_time_s=c.start_time_s,
                    duration_s=c.duration_s,
                    gain_db=c.gain_db,
                    loop_count=c.loop_count,
                    directivity=c.directivity,
                )
                for i, c in enumerate(self.binding._source_cfgs)
            )
            result.append(
                AudioSceneSnapshot(
                    stage_id=f"geometry-env-{env}",
                    arrays=(array,),
                    sources=sources,
                    environment=self.binding.cfg.environment,
                )
            )
        return result

    @waveform_batch()
    def acquire(self, end_times):
        end = torch.floor(end_times * self.rate + 1e-7).long()
        counts = end - self.cursor
        if (counts < 0).any():
            raise ValueError("Geometry entity time moved backwards without reset.")
        missing = end_times - self.time > 0.1 + 1e-9
        self.perception.discontinuity.copy_(missing)
        # A jump can be hours long. Never allocate its discarded PCM span.
        starts = self.cursor.tolist()
        ends = end.tolist()
        gaps = missing.tolist()
        maximum = max(
            (b - a for a, b, gap in zip(starts, ends, gaps, strict=True) if not gap),
            default=0,
        )
        reset_ids = []
        self.channel_clipping = [(None,) * len(self.mic_ids)] * len(starts)
        if maximum or any(gaps):
            with torch.profiler.record_function("audio.geometry"):
                snapshots = self.snapshots()
            values = np.zeros((len(starts), len(self.mic_ids), maximum), np.float32)
            for i, (snapshot, producer) in enumerate(
                zip(snapshots, self.producers, strict=True)
            ):
                if ends[i] == starts[i]:
                    continue
                if gaps[i]:
                    fault = AcquisitionFault.POSE_GAP
                elif snapshot is None:
                    fault = AcquisitionFault.INVALID_POSE
                else:
                    fault = AcquisitionFault.OK
                    window = AudioTimeWindow(
                        start_time_s=starts[i] / self.rate,
                        end_time_s=ends[i] / self.rate,
                        frame_index=starts[i],
                    )
                    with torch.profiler.record_function("audio.native_pcm"):
                        block = producer.propagate(snapshot, "array", window)
                    if (
                        block is None
                        or block.time_window != window
                        or block.sample_rate_hz != self.rate
                        or block.array_id != "array"
                        or block.microphone_ids != self.mic_ids
                        or not any(block.channel_validity)
                    ):
                        fault = AcquisitionFault.INVALID_BLOCK
                if fault:
                    producer.reset()
                    counts[i] = 0
                    self.discontinuity_count[i] += (self.fault[i] == 0) | (
                        self.fault[i] == AcquisitionFault.PARTIAL_CHANNELS
                    )
                    self.fault[i] = fault
                    reset_ids.append(i)
                    continue

                changed = block.channel_validity != self.validity[i]
                if block.discontinuity or changed:
                    # A producer restart after a gap belongs to that same break.
                    if starts[i] == 0 or self.perception.samples[i] > 0:
                        self.discontinuity_count[i] += 1
                    reset_ids.append(i)
                if changed:
                    self.validity[i] = block.channel_validity
                    self.perception.channel_validity[i] = torch.as_tensor(
                        block.channel_validity, device=self.device
                    )
                self.fault[i] = (
                    AcquisitionFault.OK
                    if all(block.channel_validity)
                    else AcquisitionFault.PARTIAL_CHANNELS
                )
                self.channel_clipping[i] = block.channel_clipping
                values[i, :, : ends[i] - starts[i]] = block.samples
                if not all(block.channel_validity):
                    values[i, ~np.asarray(block.channel_validity)] = 0
            if reset_ids:
                self.perception.reset(reset_ids)
            if maximum:
                with torch.profiler.record_function("audio.transfer_and_ingest"):
                    self.perception.ingest(
                        self.ids,
                        torch.as_tensor(values, device=self.device),
                        counts,
                        array_quats_xyzw=self._array_quats
                        if self.perception.yaw_history is not None
                        else None,
                    )
        self.cursor.copy_(end)
        self.time.copy_(end_times)
        return reset_ids or None

    def observations(self, ids):
        return self.perception.observations(ids, episode_cursor=self.cursor)

    def reset(self, ids):
        for i in ids.cpu().tolist():
            self.producers[i].reset()
            self.validity[i] = (True,) * len(self.mic_ids)
            self.channel_clipping[i] = (None,) * len(self.mic_ids)
        self.perception.channel_validity[ids] = True
        self.fault[ids] = 0
        self.cursor[ids] = 0
        self.time[ids] = 0
        self.discontinuity_count[ids] = 0
        self.perception.reset(ids)

    def close(self):
        for producer in self.producers:
            producer.close()
