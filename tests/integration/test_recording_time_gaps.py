"""Automatic time-gap placement tests."""

from __future__ import annotations

import numpy as np

from isaac_audio_sensors.recording import (
    SessionDataset,
    SessionRecorder,
    validate_dataset,
)
from tests.helpers import signal_block_for_frame
from tests.recording_helpers import (
    gap_configuration,
    gap_frame,
    mutate_record,
    record_gap,
    recorder_kwargs,
)


def test_recorder_owns_gap_diagnostics_and_sample_placement(tmp_path):
    recorder = record_gap(tmp_path / "gaps")
    dataset = SessionDataset.open(tmp_path / "gaps")
    records = list(dataset.iter_records())
    diagnostics = [item.frame.diagnostics["recording"]["time_gap"] for item in records]

    assert [item["inserted_silence_samples"] for item in diagnostics] == [0, 0, 4]
    assert recorder.time_gap_summary == {
        "gap_event_count": 1,
        "inserted_silence_samples": 4,
        "absorbed_drift_count": 0,
        "absorbed_drift_samples_signed": 0,
    }
    assert validate_dataset(tmp_path / "gaps").status == "passed"


def test_reset_starts_a_new_time_lattice(tmp_path):
    root = tmp_path / "reset"
    recorder = SessionRecorder(root, gap_configuration(), **recorder_kwargs())
    for episode in range(2):
        recorder.begin_episode("scene", f"env_{episode}", "scene")
        frame = gap_frame(episode, 0)
        assert recorder.append_frame(
            frame,
            signal_block_for_frame(frame, np.ones((1, 6), np.float32)),
            is_reset=True,
        ).accepted
        recorder.end_episode()
    recorder.finalize()

    diagnostics = [
        item.frame.diagnostics["recording"]["time_gap"]
        for item in SessionDataset.open(root).iter_records()
    ]
    assert [item["expected_start_time_s"] for item in diagnostics] == [None, None]


def test_tampered_gap_diagnostic_is_detected(tmp_path):
    root = tmp_path / "tampered"
    record_gap(root)

    def erase_gap(record):
        record["frame"]["diagnostics"]["recording"]["time_gap"][
            "inserted_silence_samples"
        ] = 0

    mutate_record(root, 2, erase_gap)
    report = validate_dataset(root)
    assert report.status == "failed"
    assert any(
        finding.code == "time_gap_metadata_mismatch" for finding in report.findings
    )
