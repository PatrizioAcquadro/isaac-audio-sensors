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
