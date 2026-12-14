"""Endpoint geometry and time-domain controls for the indoor motion study."""

import math
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from examples.isaac_lab.indoor_probe import TRANSIENTS_MS, write_transients
from tools.validation.audio_runtime_performance import bearing_at, commanded_pose


def test_translation_changes_bearing_without_moving_the_world_source():
    args = SimpleNamespace(
        motion="translate",
        distance_m=2.25,
        translation_speed_m_s=1,
        source_speed_m_s=1,
        head_speed_deg_s=90,
    )
    t = 0.75 * math.pi / 2
    assert commanded_pose(t, args) == (0.0, 0.0, 0.75)
    assert bearing_at(t, args) == pytest.approx(-math.degrees(math.atan(1 / 3)))
    args.motion = "joint"
    angle, yaw, _ = commanded_pose(t, args)
    assert bearing_at(t, args) == angle - yaw
    args.motion = "combined"
    assert commanded_pose(t, args) == (angle, yaw, 0.75)
    theta = math.radians(angle)
    assert bearing_at(t, args) == pytest.approx(
        math.degrees(math.atan2(2.25 * math.sin(theta) - 0.75, 2.25 * math.cos(theta)))
        - yaw
    )


def test_abrupt_turns_hold_and_reverse_without_teleporting():
    args = SimpleNamespace(motion="turn", distance_m=2.25, head_speed_deg_s=300)
    for t, expected in [
        (1.2, 0),
        (1.3, -30),
        (1.4, -60),
        (1.9, -60),
        (2.1, -30),
        (2.2, 0),
        (7.05, 0),
    ]:
        assert bearing_at(t, args) == pytest.approx(expected)


def test_transients_have_exact_emitted_silences(tmp_path):
    path = tmp_path / "cues.wav"
    write_transients(path)
    with wave.open(str(path)) as f:
        assert f.getparams()[:4] == (1, 2, 16000, 128000)
        pcm = np.frombuffer(f.readframes(128000), dtype="<i2")
    mask = np.zeros(pcm.shape, bool)
    for start, stop in TRANSIENTS_MS:
        mask[16 * start : 16 * stop] = True
        assert pcm[16 * start : 16 * stop].any()
    assert not pcm[~mask].any()


def test_traced_translation_catches_a_speaker_following_the_receiver():
    from tools.validation.indoor_runtime_quality import check_poses

    args = SimpleNamespace(
        motion="translate",
        array_position=[1, 2, 3],
        distance_m=2.25,
        translation_speed_m_s=1,
    )
    row = dict(
        tick=70,
        audio_s=0.75 * math.pi / 2,
        receiver_xyz_wxyz=[1, 2.75, 3, 1, 0, 0, 0],
        source_xyz=[3.25, 2, 3],
    )
    check_poses(args, [row])
    row["source_xyz"][1] += 0.75
    with pytest.raises(ValueError, match="source_xyz.*tick 70"):
        check_poses(args, [row])


def trajectory(angles, bearings, *, unavailable=0):
    pytest.importorskip("scipy")
    from tools.validation.lab_perception import direction

    data = dict(
        directions=np.array([[direction(a or 0)] for a in angles]),
        received_power=np.array([[a is not None] for a in angles]),
        direct_power=np.array([[a is not None] for a in angles]),
        noise_power=np.zeros(len(angles)),
        scheduled_count=np.ones(len(angles)),
    )
    predictions = [
        dict(
            time_s=(i + 1) / 10,
            activity=bool(b),
            directions=[direction(x).tolist() for x in b],
            diagnostic={
                "status": "unavailable"
                if i < unavailable
                else "events"
                if b
                else "no_events"
            },
            ambiguity_count=0,
            observations_truncated=0,
        )
        for i, b in enumerate(bearings)
    ]
    return data, predictions


def test_endpoint_errors_keep_extra_and_stale_candidates_and_break_at_tails():
    from tools.validation.motion_response import analyze

    data, predictions = trajectory(
        [179, -179, -140, -140, None, 100, 100],
        [[], [179], [179], [-140, 179], [179], [-140], []],
        unavailable=1,
    )
    data["received_power"][4] = True
    predictions[1]["completion_delay_ms"] = 29
    result = analyze(data, predictions)
    assert result["all_windows"]["angular_p95"] > 20
    track = result["tracking"]
    assert track["valid_p95_deg"] == pytest.approx(1.9)
    assert track["longest_missing_ms"] == track["longest_incomplete_ms"] == 200
    assert track["stale_eligible_steps"] == [3, 4]
    assert track["stale_candidates"] == [
        dict(step=3, candidate=0, missed=True),
        dict(step=4, candidate=1, missed=False),
    ]
    first, second = result["direction_onsets"]
    assert (first["response_delay_ms"], first["scheduled_to_ready_ms"]) == (200, 229)
    assert second["response_delay_ms"] is None
    predictions[-1]["time_s"] += 0.1
    with pytest.raises(ValueError, match="timestamp"):
        analyze(data, predictions)


def test_burst_miss_cannot_borrow_from_restart_and_quiet_excludes_tail():
    from tools.validation.indoor_comparison import score_predictions
    from tools.validation.motion_response import cue_responses

    data, predictions = trajectory(
        [0, 0, None, None, None, 0], [[], [0], [0], [0], [], [0]], unavailable=1
    )
    data["received_power"][2] = True
    data["direct_power_10ms"] = np.zeros(60)
    for start, stop in ((2, 6), (16, 20), (52, 56)):
        data["direct_power_10ms"][start:stop] = 1
    data["received_power_10ms"] = data["direct_power_10ms"]
    data["noise_power_10ms"] = np.zeros(60)
    rows = score_predictions(predictions, data)
    a, b, c = cue_responses(rows, data, [(20, 60), (160, 200), (520, 560)])
    assert a["unavailable"] == 1 and a["correct_ms"] is None
    assert a["gap_reads"] == 0 and a["first_clear_ms"] is None
    assert b["correct_ms"] == 40 and b["first_clear_ms"] == 300
    assert b["tail_reads"] == b["tail_events"] == 1
    assert b["quiet_reads"] == 2 and b["quiet_events"] == 1
    assert c["correct_ms"] == 80 and not c["held_at_start"]
    rows[0]["activity"] = True
    assert cue_responses(rows, data, [(20, 60), (160, 200), (520, 560)])[1][
        "held_at_start"
    ]


def test_turn_recovery_at_stop_and_censoring_at_gap():
    from tools.validation.motion_response import analyze

    angles = [0] * 24
    angles[22] = None
    bearings = [[0] for _ in angles]
    bearings[13] = [0, 90]
    bearings[21] = [90]
    a, b, c, _ = analyze(*trajectory(angles, bearings), turns=True)["turns"]
    assert a["correct_ms"] == 0 and a["complete_ms"] == 100
    assert b["correct_ms"] is None and b["endpoints"] == 1
    assert c["endpoints"] == 0
