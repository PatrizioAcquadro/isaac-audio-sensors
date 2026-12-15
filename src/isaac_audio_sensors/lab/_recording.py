"""Host conversion of a synchronized Lab observation and its received PCM."""

from __future__ import annotations

import numpy as np

from isaac_audio_sensors.core.types import (
    AudioObservation,
    AudioSensorFrame,
    AudioTimeWindow,
    DoaEstimate,
    MicrophoneSignalBlock,
    ObservationOrigin,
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
    status = sensor.processing_status
    start = int(status["observation_start_sample"][env_id])
    end = int(status["observation_end_sample"][env_id])
    if start == end or end != int(status["acquired_samples"][env_id]):
        raise ValueError("No current observation window. Wait for a fresh observation.")
    if start != expected_start_sample:
        raise ValueError(f"Expected sample {expected_start_sample}, got {start}.")
    if end - start > history.capacity:
        raise ValueError("Increase audio_history_samples to retain a complete window.")
    batch = sensor.read_audio(end - start)
    ids = batch.microphone_ids
    valid = tuple(batch.channel_validity[env_id].tolist())
    episode = int(batch.episode_id[env_id])
    window = AudioTimeWindow(
        start_time_s=start / batch.sample_rate_hz,
        end_time_s=end / batch.sample_rate_hz,
        frame_index=frame_index,
    )
    block = MicrophoneSignalBlock(
        samples=batch.samples[env_id].cpu().numpy(),
        microphone_ids=ids,
        microphone_positions_m=batch.microphone_positions_m,
        array_id="array",
        sample_rate_hz=batch.sample_rate_hz,
        time_window=window,
        clock_domain="simulation",
        discontinuity=bool(batch.discontinuity[env_id]),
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
                "start_sample": start,
                "end_sample": end,
                **{k: v.tolist() for k, v in row.items() if k.endswith("_truncated")},
            },
        },
    )
    return frame, block
