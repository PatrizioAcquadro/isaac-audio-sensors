"""Reliability accounting for projected observations and stereo mirror pairs."""

import numpy as np
import pytest

from tools.validation.observation_audit import lab_events, stereo_evidence


def test_masks_distinguish_missing_confidence_zero_and_padding():
    occupied = np.array([[True, True, False]])
    fields = dict(
        observation_mask=occupied,
        doa_mask=occupied,
        ambiguity_mask=np.zeros_like(occupied),
        observations_truncated=np.array([1]),
        candidate_bearings_truncated=np.array([[0, 1, 0]]),
        candidate_elevations_truncated=np.array([[0, 0, 0]]),
    )
    for name in (
        "bearing_deg",
        "elevation_deg",
        "detection_score",
        "bearing_confidence",
    ):
        fields[name] = np.zeros(occupied.shape)
        fields[name + "_mask"] = occupied.copy()
    fields["bearing_confidence_mask"][0, 0] = False
    for name in ("candidate_bearing_deg", "candidate_elevation_deg"):
        fields[name] = np.zeros((1, 3, 2))
        fields[name + "_mask"] = np.zeros((1, 3, 2), dtype=bool)
    fields["candidate_bearing_deg_mask"][0, 1, 0] = True
    events, loss = lab_events(fields, 0)
    assert [e["bearing_confidence"] for e in events] == [None, 0.0]
    assert events[1]["candidate_bearing_deg"] == [0.0]
    assert events[1]["candidate_elevation_deg"] == []
    assert loss == dict(observations=1, bearings=1, elevations=0)


def test_stereo_compatibility_is_not_unique_resolution():
    pytest.importorskip("scipy")
    mics = [[0, -0.033, 0], [0, 0.033, 0]]
    event = dict(candidate_bearing_deg=[150, 30], bearing_deg=None)
    pair = stereo_evidence(mics, 30, [event])
    assert pair["compatible"] and pair["both"] and not pair["selected"]
    event["candidate_bearing_deg"] = [30, 35]
    assert not stereo_evidence(mics, 30, [event])["both"]
    event.update(bearing_deg=30, candidate_bearing_deg=[30])
    assert stereo_evidence(mics, 30, [event])["unjustified"]
    assert not stereo_evidence(mics, 90, [event])["distinct"]
    assert stereo_evidence(mics, 30, [])["absent"]
