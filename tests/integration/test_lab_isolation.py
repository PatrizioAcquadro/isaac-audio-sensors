"""A reset between updates changes both sample phase and observation cadence."""

import numpy as np

from tools.validation.lab_isolation import (
    BREAK,
    TICKS,
    check_clock,
    compare,
    restart_reference,
)


def test_mid_window_restart_and_first_bad_channel_sample():
    age = np.arange(1, TICKS + 1)
    end = age * 16000 // 60
    solo = dict(
        cursor=end,
        lengths=np.diff(end, prepend=0),
        consumed=age // 6 * 1600,
        context_samples=end.clip(max=3200),
        elapsed_s=age / 60,
        last_processed_s=(age // 6) / 10,
        pcm=np.zeros((4, end[-1]), np.float32),
        bearing_deg_mask=np.ones((TICKS, 1), bool),
    )
    trace = restart_reference(solo)
    assert check_clock(trace, True) is None
    assert trace["lengths"][BREAK] == 266 and trace["consumed"][BREAK] == 0
    assert trace["pcm"].shape[1] == end[-1] - 1
    actual = {k: v.copy() for k, v in trace.items()}
    actual["pcm"][0, -1] = 1
    actual["pcm"][3, end[BREAK - 1]] = 1
    actual["cursor"][BREAK + 4] += 1
    first = compare(trace, actual)["first"]
    assert first["field"] == "pcm" and first["index"] == (3, end[BREAK - 1])
    assert first["step"] == BREAK + 1
    assert check_clock(actual, True) == dict(field="cursor", step=BREAK + 5)


def test_only_available_bearings_have_a_circular_tolerance():
    ref = dict(
        bearing_deg=np.array([[359.99, 0.0]]),
        bearing_deg_mask=np.array([[True, False]]),
    )
    actual = dict(ref, bearing_deg=np.array([[0.01, 0.0]]))
    assert compare(ref, actual)["first"]["field"] == "bearing_deg"
    assert compare(ref, actual, tolerance=0.1)["first"] is None
    actual["bearing_deg"][0, 1] = 0.01
    assert compare(ref, actual, tolerance=0.1)["first"]["index"] == (0, 1)


def test_scalar_replay_uses_scoring_annotations_only_after_inference():
    import pytest

    pytest.importorskip("pyroomacoustics")
    from tools.validation import lab_perception as evaluation
    from tools.validation.indoor_runtime_quality import POSITIONS

    # One broadband wave along +X. Keep the exact same four received channels.
    noise = np.random.default_rng(11700).normal(0, 0.05, 8000)
    pcm = np.stack([np.roll(noise, int(x < 0) * 3) for x in POSITIONS[:, 0]])
    fixture = dict(
        positions=POSITIONS,
        samples=pcm,
        azimuth_only=True,
        received_power=np.ones((5, 1)),
        direct_power=np.ones((5, 1)),
        noise_power=np.zeros(5),
        scheduled_count=np.ones(5),
        directions=np.tile([[[1.0, 0.0, 0.0]]], (5, 1, 1)),
    )

    def replay(**changes):
        return evaluation.run_stream(
            {**fixture, **changes},
            localization_context_s=0.2,
            localization_dereverberation=False,
            localization_spatial_coherence=0.98,
        )

    reference = replay()
    relabeled = replay(directions=-fixture["directions"], scheduled_count=np.zeros(5))
    assert any(row["detected"] for row in reference)
    for a, b in zip(reference, relabeled, strict=True):
        assert a["truth"] != b["truth"]
        for k in (
            "activity",
            "directions",
            "detected",
            "ambiguity_count",
            "unresolved_observation_count",
            "observations_truncated",
            "time_s",
        ):
            assert a[k] == b[k]


def test_listener_parity_never_applies_angle_tolerance_to_pcm_or_padding():
    from tools.validation.listener_parity import compare_fields

    left = dict(
        bearing_deg=np.array([359.99, 0.0]),
        bearing_deg_mask=np.array([True, False]),
        bearing_confidence=np.array([0.5, 0.0]),
        bearing_confidence_mask=np.array([True, False]),
        pcm=np.array([0.0]),
    )
    right = {k: v.copy() for k, v in left.items()}
    right["bearing_deg"][0] = 0.01
    right["bearing_confidence"][0] += 1e-6
    assert not compare_fields(left, right)["failed"]
    right["bearing_deg"][1] = 360.0
    right["bearing_confidence"][0] += 1e-4
    right["pcm"][0] = 1e-9
    assert compare_fields(left, right)["failed"] == [
        "bearing_deg",
        "bearing_confidence",
        "pcm",
    ]
