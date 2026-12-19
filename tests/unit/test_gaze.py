"""Decision boundaries independent of Isaac or label data."""

import time

import numpy as np
import pytest

from examples.isaac_lab.gaze import WIDTH, decide, observation, reader, regions


def test_projection():
    left, right, center = regions([30, 330, 0, 55, -55, 180])
    assert left[0] < center[0] < right[0]
    assert left[0] + right[2] == center[0] + center[2] == WIDTH
    assert regions([-54.99])[0][2] == WIDTH


def test_masks_and_capacity():
    data = dict(
        observation_mask=np.array([[True, False]]),
        doa_mask=np.array([[True, False]]),
        bearing_deg_mask=np.array([[True, False]]),
        ambiguity_mask=np.array([[False, False]]),
        observations_truncated=np.array([0]),
        candidate_bearings_truncated=np.array([[0, 0]]),
        bearing_deg=np.array([[0.0, 80.0]]),
    )
    assert observation(data, 0) == [0.0]
    data["ambiguity_mask"][0, 0] = True
    assert observation(data, 0) is None
    data["ambiguity_mask"][0, 0] = False
    data["observations_truncated"][0] = 1
    assert observation(data, 0) is None


def test_age_and_reset():
    packet = (1, 7, 266, [0])
    assert decide(4, 7, packet, 3)["boxes"]
    assert decide(4, 7, packet, 1)["reason"] == "expired"
    assert decide(5, 7, packet, 3)["reason"] == "expired"
    assert decide(5, 7, packet, None)["boxes"]
    assert decide(5, 8, packet, None) == dict(reason="reset", boxes=[])
    with pytest.raises(ValueError):
        decide(1, 7, packet, None)


def test_wall_clock_advances_without_producer():
    with reader() as pipe:
        pipe.recv()
        pipe.send((time.perf_counter(), 2, [1], [None], False))
        assert pipe.poll(2)
        assert pipe.recv()["choices"]["latest"][0]["reason"] == "missing"
        for i in (1, 2):
            pipe.send([(i, 1, 16000 * i // 60, [0])])
        assert len(pipe.recv()) == 2


def test_scores_count_distinct_centers_and_ignore_inactive_sources():
    from tools.validation.phase5.gaze import hits

    boxes = regions([30, 30, -30])
    assert hits(boxes, [143, 337], {0}) == {0}
    assert hits(boxes, [143, 337], {0, 1}) == {0, 1}
    assert not hits(boxes, [143, 337], set())


def test_ideal_reader_keeps_errors_and_cannot_see_labels():
    from tools.validation.phase5.gaze import replay

    trace = {
        "discontinuity": np.zeros((2, 1), bool),
        "episode_id": np.ones((2, 1), int),
        "end_sample": np.array([[266], [533]]),
        "observation_mask": np.ones((2, 1, 1), bool),
        "doa_mask": np.ones((2, 1, 1), bool),
        "bearing_deg_mask": np.ones((2, 1, 1), bool),
        "bearing_deg": np.array([[[30.0]], [[-30.0]]]),
        "ambiguity_mask": np.zeros((2, 1, 1), bool),
        "observations_truncated": np.zeros((2, 1), int),
        "candidate_bearings_truncated": np.zeros((2, 1, 1), int),
    }
    decision = replay(trace, 0, 2, 1, 1)
    assert decision["boxes"] == regions([30])
    trace["left"] = trace["right"] = np.full((2, 1, 7), np.nan)
    assert decision == replay(trace, 0, 2, 1, 1)
    trace["observation_mask"][0] = False
    assert replay(trace, 0, 2, 1, None)["reason"] == "empty"


def test_cue_response_excludes_guesses_and_late_crops():
    from tools.validation.phase5.gaze import response

    early = dict(tick=12, age=1, applied_ms=1.0)
    late = dict(tick=14, age=1, applied_ms=80.0)
    rows = [(early, {0}), (late, {0})]
    cue = response(rows, 0, 12, 18, True)
    assert cue["before_offset"] and cue["informed"]
    assert not cue["informed_before_offset"]
    assert response(rows, 1, 12, 18, True)["missed"]
    assert response(rows, 0, 10, 12, True)["missed"]
