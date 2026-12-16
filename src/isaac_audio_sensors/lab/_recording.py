"""Host conversion of a synchronized Lab observation and its received PCM."""

from __future__ import annotations

import numpy as np
import torch

from isaac_audio_sensors.core.types import (
    AudioObservation,
    AudioSensorFrame,
    AudioTimeWindow,
    DoaEstimate,
    MicrophoneSignalBlock,
    ObservationOrigin,
    Pose3D,
)


def _observation(row, slot):
    def scalar(key):
        return float(row[key][slot]) if row[key + "_mask"][slot] else None

    def candidates(key):
        return tuple(row[key][slot][row[key + "_mask"][slot]].tolist())

    doa = None
    if row["doa_mask"][slot]:
        doa = DoaEstimate(
            estimated_bearing_deg=scalar("bearing_deg"),
            estimated_elevation_deg=scalar("elevation_deg"),
            bearing_confidence=scalar("bearing_confidence"),
            candidate_bearing_deg=candidates("candidate_bearing_deg"),
            candidate_elevation_deg=candidates("candidate_elevation_deg"),
            ambiguity_class="ambiguous" if row["ambiguity_mask"][slot] else None,
        )
    return AudioObservation(
        observation_id=f"event-{slot}",
        origin=ObservationOrigin.SIGNAL_DERIVED,
        detector_id="lab",
        detection_score=scalar("detection_score"),
        doa=doa,
    )


def recording_frame(sensor, env_id, frame_index, expected_start_sample):
    """Convert only a complete, current interval. Never align by wall time."""
    history = sensor._require_history()
    if type(env_id) is not int or not 0 <= env_id < len(history.episode):
        raise ValueError("env_id must select one environment.")
    data = sensor.data
    backend = history.backend
    perception = backend.perception
    # Take one clock snapshot. A complete current interval is always the
    # rightmost part of this row's history, including after a segment break.
    cursor, count, first, last, episode, breaks = torch.stack(
        [
            v[env_id]
            for v in (
                backend.cursor,
                perception.samples,
                perception.window_start,
                perception.last_processed,
                history.episode,
                backend.discontinuity_count,
            )
        ]
    ).tolist()
    start = cursor - count + first
    end = cursor - count + last
    if start == end or end != cursor:
        raise ValueError("No current observation window. Wait for a fresh observation.")
    if start != expected_start_sample:
        raise ValueError(f"Expected sample {expected_start_sample}, got {start}.")
    if end - start > history.capacity:
        raise ValueError("Increase audio_history_samples to retain a complete window.")
    ids = history.ids
    valid = tuple(perception.channel_validity[env_id].tolist())
    # Blocking transfers complete before constructing owned host values.
    pcm = perception.history[env_id, :, -(end - start) :].cpu().numpy()
    window = AudioTimeWindow.from_samples(
        start,
        end,
        sample_rate_hz=backend.rate,
        frame_index=frame_index,
    )
    block = MicrophoneSignalBlock(
        samples=pcm,
        microphone_ids=ids,
        microphone_positions_m=history.positions,
        array_id="array",
        sample_rate_hz=backend.rate,
        time_window=window,
        clock_domain="simulation",
        discontinuity=first == 0 and (episode > 0 or breaks > 0),
        channel_validity=valid,
        # A final acquisition flag cannot speak for earlier ticks in the window.
        channel_clipping=(None if sensor.cfg.effects.electronics.enabled else False,)
        * len(ids),
        producer_id=sensor.cfg.backend,
        provenance="isaac_live",
    )
    row = {k: getattr(data, k)[env_id].cpu().numpy() for k in data.__dataclass_fields__}
    rms = np.sqrt(np.mean(np.square(block.samples, dtype=float), axis=1))
    frame = AudioSensorFrame(
        frame_id=f"lab-{env_id}-{episode}-{start}",
        producer_id=block.producer_id,
        array_id=block.array_id,
        array_pose=Pose3D(
            position_m=backend._array_positions[env_id].tolist(),
            orientation_xyzw=backend._array_quats[env_id].tolist(),
        ),
        sample_rate_hz=block.sample_rate_hz,
        channel_validity=dict(zip(ids, valid, strict=True)),
        start_time_s=window.start_time_s,
        end_time_s=window.end_time_s,
        frame_index=frame_index,
        provenance="isaac_live",
        max_observations=len(row["observation_mask"]),
        observations=tuple(
            _observation(row, slot) for slot in np.flatnonzero(row["observation_mask"])
        ),
        aggregate_per_mic_rms={
            mic: float(rms[i]) for i, mic in enumerate(ids) if valid[i]
        },
        diagnostics={
            "signal": block.signal_diagnostics(),
            "lab": {
                "episode_id": episode,
                "acquisition_time_s": float(backend.time[env_id]),
                **(
                    {"yaw_compensation": True}
                    if perception.yaw_history is not None
                    else {}
                ),
                "start_sample": start,
                "end_sample": end,
                **{k: v.tolist() for k, v in row.items() if k.endswith("_truncated")},
            },
        },
    )
    return frame, block
