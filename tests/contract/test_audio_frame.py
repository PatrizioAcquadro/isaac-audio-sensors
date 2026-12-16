from __future__ import annotations

import json
from dataclasses import fields, replace
from pathlib import Path

import pytest

from isaac_audio_sensors.core.constants import (
    DOA_FIELDS,
    FRAME_TOP_LEVEL_FIELDS,
    FRAME_UNITS,
    OBSERVATION_FIELDS,
    POSE3D_FIELDS,
)
from isaac_audio_sensors.core.io.traces import (
    append_frame_jsonl,
    frame_from_trace_dict,
    frame_to_trace_dict,
    write_frame_trace,
)
from isaac_audio_sensors.core.types import (
    AudioObservation,
    AudioSensorFrame,
    DoaEstimate,
    ObservationOrigin,
    Pose3D,
)

TRACE_DIR = Path("examples/traces")


def test_serialized_fields_match_frame_dataclasses() -> None:
    payload = frame_to_trace_dict(_contract_frame())

    assert set(payload) == set(FRAME_TOP_LEVEL_FIELDS)
    assert set(payload["observations"][0]) == set(OBSERVATION_FIELDS)
    assert set(payload["observations"][0]["doa"]) == set(DOA_FIELDS)
    assert set(payload["array_pose"]) == set(POSE3D_FIELDS)
    assert set(field.name for field in fields(AudioSensorFrame)) == set(
        FRAME_TOP_LEVEL_FIELDS
    )
    assert set(field.name for field in fields(AudioObservation)) == set(
        OBSERVATION_FIELDS
    )


def test_v4_examples_round_trip_through_trace_writers(tmp_path: Path) -> None:
    payloads = []
    paths = [*TRACE_DIR.glob("*.json"), *TRACE_DIR.glob("*.ndjson")]
    assert {path.suffix for path in paths} == {".json", ".ndjson"}
    for path in paths:
        output = tmp_path / path.name
        text = path.read_text(encoding="utf-8")
        multiline = path.suffix == ".ndjson"
        write = append_frame_jsonl if multiline else write_frame_trace
        for record in text.splitlines() if multiline else [text]:
            payload = json.loads(record)
            assert payload["schema_version"] == "ias.audio_sensor_frame.v4"
            write(frame_from_trace_dict(payload), output)
            payloads.append(payload)
        assert output.read_bytes() == path.read_bytes()

    assert any(not payload["observations"] for payload in payloads)
    assert any(
        observation["doa"] is None
        for payload in payloads
        for observation in payload["observations"]
    )
    assert any(
        observation["doa"] is not None
        and observation["doa"]["estimated_bearing_deg"] is None
        for payload in payloads
        for observation in payload["observations"]
    )


def test_observation_origin_and_score_validation() -> None:
    assert tuple(origin.value for origin in ObservationOrigin) == (
        "signal_derived",
        "external_system",
    )
    with pytest.raises(ValueError, match="origin"):
        _observation(origin="oracle")
    assert _observation(detection_score=3.5).detection_score == 3.5
    assert _observation(detection_score=-2.0).detection_score == -2.0
    for invalid in (float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="detection_score"):
            _observation(detection_score=invalid)


def test_observation_doa_states_and_diagnostics_copy() -> None:
    diagnostics = {"window_energy": 2.0}
    absent = _observation(diagnostics=diagnostics)
    diagnostics["window_energy"] = 9.0
    assert absent.doa is None
    assert absent.diagnostics == {"window_energy": 2.0}

    resolved = _observation(
        doa=DoaEstimate(
            estimated_bearing_deg=30.0,
            candidate_bearing_deg=(30.0,),
            bearing_confidence=0.8,
        )
    )
    unresolved_doa = DoaEstimate(
        estimated_bearing_deg=None,
        candidate_bearing_deg=(45.0, 315.0),
        bearing_confidence=0.0,
        ambiguity_class="two_mic_front_back",
        ambiguity_reason="two compatible bearings",
    )
    unresolved = _observation(doa=unresolved_doa)
    assert resolved.doa is not None and resolved.doa.estimated_bearing_deg == 30.0
    assert unresolved.doa is unresolved_doa


def test_observation_contract_excludes_privileged_fields() -> None:
    removed = {
        "source_id",
        "source_pose",
        "class_label",
        "audio_asset_path",
        "ground_truth_bearing_deg",
        "ground_truth_elevation_deg",
        "source_distance_m",
        "per_mic_delay_s",
        "per_mic_rms",
        "occluded",
    }
    assert removed.isdisjoint(OBSERVATION_FIELDS)
    payload = frame_to_trace_dict(_contract_frame())
    assert removed.isdisjoint(payload["observations"][0])


def test_frame_policy_and_observation_overflow() -> None:
    with pytest.raises(ValueError, match="schema_version"):
        _minimal_frame(schema_version="ias.audio_sensor_frame.v2")
    with pytest.raises(ValueError, match="channel_validity"):
        _minimal_frame(channel_validity={})
    with pytest.raises(ValueError, match="channel_validity"):
        _minimal_frame(channel_validity={"front": 1})
    changed_units = dict(FRAME_UNITS)
    changed_units["position"] = "ft"
    with pytest.raises(ValueError, match="stable unit values"):
        _minimal_frame(units=changed_units)
    with pytest.raises(ValueError, match="provenance"):
        _minimal_frame(provenance="private_capture")

    frame = _minimal_frame(start_time_s=1.234, end_time_s=1.334)
    assert frame.timestamp_ms == 1_234
    with pytest.raises(TypeError, match="timestamp_ms"):
        _minimal_frame(timestamp_ms=99)
    observation = _contract_frame().observations[0]
    with pytest.raises(ValueError, match="exceeds max_observations"):
        replace(
            _contract_frame(),
            observations=(
                observation,
                replace(observation, observation_id="observation_2"),
            ),
        )


def test_trace_reader_rejects_v2_extra_fields_and_bad_timestamp() -> None:
    payload = frame_to_trace_dict(_contract_frame())
    payload["timestamp_ms"] += 1
    with pytest.raises(ValueError, match=r"round\(start_time_s"):
        frame_from_trace_dict(payload)

    payload = frame_to_trace_dict(_contract_frame())
    payload["schema_version"] = "ias.audio_sensor_frame.v2"
    with pytest.raises(ValueError, match="schema_version"):
        frame_from_trace_dict(payload)

    payload = frame_to_trace_dict(_contract_frame())
    payload["observations"][0]["source_id"] = "speaker"
    with pytest.raises(ValueError, match="extra=.*source_id"):
        frame_from_trace_dict(payload)


def _observation(**overrides: object) -> AudioObservation:
    values: dict[str, object] = {
        "observation_id": "observation_1",
        "origin": ObservationOrigin.SIGNAL_DERIVED,
        "detector_id": "fake_activity",
    }
    values.update(overrides)
    return AudioObservation(**values)


def _contract_frame() -> AudioSensorFrame:
    return AudioSensorFrame(
        frame_id="contract",
        frame_name="contract/frame",
        producer_id="analytic_acoustics",
        array_id="rig_front",
        channel_validity={"front": True, "right": True},
        array_pose=Pose3D(position_m=(0.0, 0.0, 0.0)),
        start_time_s=0.0,
        end_time_s=0.1,
        sample_rate_hz=48_000,
        frame_index=0,
        max_observations=1,
        observations=(
            _observation(
                doa=DoaEstimate(
                    estimated_bearing_deg=0.0,
                    candidate_bearing_deg=(0.0,),
                    bearing_confidence=1.0,
                )
            ),
        ),
    )


def _minimal_frame(**overrides: object) -> AudioSensorFrame:
    values: dict[str, object] = {
        "frame_id": "frame",
        "producer_id": "analytic_acoustics",
        "array_id": "rig",
        "channel_validity": {"front": True},
        "start_time_s": 0.0,
        "end_time_s": 0.1,
        "sample_rate_hz": 48_000,
        "frame_index": 0,
    }
    values.update(overrides)
    return AudioSensorFrame(**values)


@pytest.mark.parametrize("confidence", [None, 0.0, 0.7])
def test_confidence_availability_survives_json(confidence):
    frame = _contract_frame()
    observation = replace(
        frame.observations[0],
        doa=DoaEstimate(estimated_bearing_deg=20, bearing_confidence=confidence),
    )
    frame = replace(frame, observations=(observation,))
    payload = json.loads(json.dumps(frame_to_trace_dict(frame)))
    assert payload["observations"][0]["doa"]["bearing_confidence"] == confidence
    assert frame_from_trace_dict(payload) == frame
    payload["schema_version"] = "ias.audio_sensor_frame.v3"
    with pytest.raises(ValueError, match="schema_version"):
        frame_from_trace_dict(payload)


def test_moving_mount_pose_survives_exact_trace_round_trip():
    # A float32 yaw from the Lab mount at the first 30 Hz read.
    pose = Pose3D(
        position_m=(0.1, 0.0, 0.15),
        orientation_xyzw=(0, 0, 0.010903547517955303, 0.9999405741691589),
    )
    frame = replace(_contract_frame(), array_pose=pose)
    payload = frame_to_trace_dict(frame)
    assert frame_to_trace_dict(frame_from_trace_dict(payload)) == payload
