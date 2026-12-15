"""Shared inputs for session writing, recovery, validation and learning tests."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from isaac_audio_sensors.core import AudioSensorFrame, AudioTimeWindow
from isaac_audio_sensors.recording import (
    AnnotationRecord,
    CreationProvenance,
    DeviceProvenance,
    FrameTruth,
    SessionRecorder,
    TruthEvent,
)
from tests.helpers import signal_block_for_frame


def recording_config(*, aligned: bool, dataset_id: str = "recording_test") -> dict:
    return {
        "backend_id": "tdoa_synthetic",
        "channel_order": ["front", "rear"],
        "dataset_id": dataset_id,
        "dtype": "float32",
        "hop_sample_count": 4,
        "runtime_profile": "waveform_fidelity",
        "sample_rate_hz": 48_000,
        "session_seed": 22,
        "shard_episode_aligned": aligned,
        "shard_max_frames": 3,
        "split_grouping_key": "scene_id",
        "window_sample_count": 6,
    }


def recorder_kwargs() -> dict:
    return {
        "creation": CreationProvenance(
            tool_name="recording_test",
            tool_version="1",
            backend_id="tdoa_synthetic",
            estimator_id="test",
        ),
        "device": DeviceProvenance(
            device_id="host",
            device_type="synthetic",
            platform="test",
            compute_device="cpu",
        ),
        "license": "CC0-1.0",
        "source": "recording test",
        "coordinate_frames": ("world", "array"),
        "time_base": "simulation_time",
        "creation_timestamp_ms": 1_767_225_600_000,
    }


def recording_frame(global_index: int, local_index: int) -> AudioSensorFrame:
    return AudioSensorFrame(
        frame_id=f"producer_{local_index}",
        frame_name=f"frame_{global_index}",
        start_time_s=local_index / 1_000,
        end_time_s=local_index / 1_000 + 6 / 48_000,
        sample_rate_hz=48_000,
        frame_index=local_index,
        producer_id="tdoa_synthetic",
        array_id="array",
        channel_validity={"front": True, "rear": True},
        provenance="synthetic/core",
        aggregate_per_mic_rms={"front": 0.1, "rear": 0.1},
        diagnostics={"index": global_index},
    )


def frame_audio(index: int) -> np.ndarray:
    return np.full((2, 6), index / 32, dtype=np.float32)


def supervision(frame, index):
    # Exercise unavailable, known-empty, and populated truth in the same session.
    annotation = AnnotationRecord(
        annotation_id=f"a{index}",
        label="reviewed",
        provenance="manual_annotation:reviewer",
    )
    if index % 3 == 0:
        return None, (annotation,)
    events = (
        ()
        if index % 3 == 1
        else (
            TruthEvent(
                source_id="authored",
                class_label="Speech",
                position_world_m=(1, 0, 0),
                orientation_world_xyzw=(0.1, 0.2, 0.3, 0.4),
                bearing_deg=0,
                elevation_deg=0,
                distance_m=1,
                prim_path="/World/Source",
                audio_asset_path="generated://tone",
                schedule_overlap=True,
                emission_rms=0.2,
                received_rms={mic: 0.1 for mic in frame.channel_validity},
            ),
        )
    )
    truth = FrameTruth(
        frame_id=frame.frame_id,
        array_id=frame.array_id,
        time_window=AudioTimeWindow(
            start_time_s=frame.start_time_s,
            end_time_s=frame.end_time_s,
            frame_index=frame.frame_index,
        ),
        sample_rate_hz=frame.sample_rate_hz,
        truth_events=events,
        mixture_residual_rms={mic: 0.01 for mic in frame.channel_validity},
    )
    if events:
        annotation = replace(annotation, source_id="authored")
    return truth, (annotation,)


def append_supervised(
    recorder, index, *, local_index=None, with_audio=True, is_reset=False
):
    frame = recording_frame(index, index if local_index is None else local_index)
    truth, annotations = supervision(frame, index)
    block = signal_block_for_frame(frame, frame_audio(index)) if with_audio else None
    result = recorder.append_frame(
        frame, block, truth=truth, annotations=annotations, is_reset=is_reset
    )
    assert result.accepted, result.reason
    return truth, annotations


def gap_configuration() -> dict:
    return dict(
        recording_config(aligned=False, dataset_id="time_gap_test"),
        channel_order=["mic"],
        preserve_time_gaps=True,
        sample_rate_hz=1_000,
        shard_max_frames=8,
    )


def gap_frame(index: int, timestamp_ms: int) -> AudioSensorFrame:
    return AudioSensorFrame(
        frame_id=f"frame_{index}",
        frame_name=f"frame_{index}",
        start_time_s=timestamp_ms / 1_000,
        end_time_s=timestamp_ms / 1_000 + 0.006,
        sample_rate_hz=1_000,
        frame_index=index,
        producer_id="tdoa_synthetic",
        array_id="array",
        channel_validity={"mic": True},
        provenance="synthetic/core",
        aggregate_per_mic_rms={"mic": 0.1},
        diagnostics={},
    )


def record_gap(root: Path) -> SessionRecorder:
    recorder = SessionRecorder(root, gap_configuration(), **recorder_kwargs())
    recorder.begin_episode("scene", "env", "scene")
    for index, timestamp in enumerate((0, 4, 12)):
        frame = gap_frame(index, timestamp)
        assert recorder.append_frame(
            frame,
            signal_block_for_frame(frame, np.ones((1, 6), dtype=np.float32)),
            is_reset=index == 0,
        ).accepted
    recorder.end_episode()
    recorder.finalize()
    return recorder


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def refresh_asset(root: Path, shard_id: str, name: str) -> None:
    shard_dir = root / "shards" / shard_id
    path = shard_dir / name
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    marker_path = shard_dir / "shard.complete.json"
    marker = read_json(marker_path)
    marker_entry = next(item for item in marker["files"] if item["path"] == name)
    marker_entry["bytes"] = path.stat().st_size
    marker_entry["sha256"] = digest
    write_json(marker_path, marker)
    manifest_path = root / "manifest.json"
    manifest = read_json(manifest_path)
    shard = next(item for item in manifest["shards"] if item["shard_id"] == shard_id)
    suffix = "frames" if name == "frames.jsonl" else "audio"
    asset = next(item for item in shard["assets"] if item["asset_id"].endswith(suffix))
    asset["sha256"] = digest
    write_json(manifest_path, manifest)


def mutate_record(
    root: Path, line_index: int, mutate, *, shard_id: str = "shard_00000"
) -> None:
    path = root / "shards" / shard_id / "frames.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    payload = json.loads(lines[line_index])
    mutate(payload)
    lines[line_index] = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    refresh_asset(root, shard_id, "frames.jsonl")
