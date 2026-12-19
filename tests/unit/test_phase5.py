"""Guard independent units, evidence accounting and matched design."""

from collections import Counter, defaultdict

import pytest

from tools.validation.phase5.analysis import cost, paired, paired_interval, summary
from tools.validation.phase5.common import attempt, check_attempts, read
from tools.validation.phase5.live import plan


def test_alternating_comparison_and_separate_endurance():
    cases = list(plan("A", 3, 60, True))
    assert Counter(r["arm"] for r in cases) == {
        "release": 6,
        "filtered": 6,
        "unfiltered": 3,
        "adaptive": 3,
        "adaptive-yaw": 3,
        "endurance": 1,
    }
    assert cases[-1]["seconds"] == 600
    for hz in (15, 30):
        order = [
            r["arm"]
            for r in cases
            if r["camera"] == hz and r["arm"] in ("release", "filtered")
        ]
        assert order[:2] == order[2:4][::-1] == order[4:]
    assert len(list(plan("D", 3, 30))) == 30


def test_failed_evidence_survives_and_counts_against_cost(tmp_path):
    folder = tmp_path / "attempt"
    with attempt(folder, study="D", room="native", arm="adaptive", envs=2) as r:
        r.update(gpu_s=20, batch="test")
        raise RuntimeError("isolation")
    failed = read(folder / "attempt.json")
    assert failed["status"] == "failed" and "isolation" in failed["error"]
    with pytest.raises(FileExistsError), attempt(folder):
        pass
    with pytest.raises(SystemExit, match="unusable"):
        check_attempts(tmp_path)
    success = dict(failed, status="measured", gpu_s=40)
    assert list(cost([failed, success]))[0]["valid_per_gpu_hour"] == 60


def test_pair_before_resampling_reused_inputs_and_keep_rooms_separate():
    tables = defaultdict(list)
    for room in ("free", "native"):
        for i, cluster in enumerate(["same", "same", "other"]):
            for arm in ["adaptive", "adaptive-yaw"]:
                status = "contaminated" if i == 2 and room == "free" else "measured"
                tables["motion"].append(
                    defaultdict(
                        lambda: None,
                        batch="pilot",
                        condition="weak",
                        motion="joint",
                        room=room,
                        arm=arm,
                        status=status,
                        example=i,
                        cluster=cluster,
                        rate=float(i == 2 and arm == "adaptive-yaw"),
                    )
                )
    free, native = list(paired(tables))
    assert free["clusters"] == 1 and free["pairs"] == 2 and free["lower"] is None
    assert native["clusters"] == 2 and native["pairs"] == 3 and native["mean"] == 0.5
    assert native["lower"] is native["upper"] is None
    assert (native["minimum"], native["maximum"]) == (0, 1)
    assert paired_interval({i: [1] for i in range(8)})["lower"] == 1


def test_unavailable_is_a_miss_and_an_unresolved_tail_is_not_quiet():
    r = dict(
        fully_resolvable=True,
        received_count=1,
        expected=1,
        errors=[],
        misses=1,
        extras=0,
        detected=0,
        exact=False,
        available=False,
        ambiguity_count=0,
    )
    tail = dict(r, fully_resolvable=False, exact=None)
    wrong = dict(r, errors=[90], extras=1, available=True)
    hit = dict(r, errors=[12], misses=0, exact=True, available=True)
    result = summary([r, tail, wrong, hit])
    assert result["matched_p95_deg"] == 12 and result["active"] == 3
    assert result["misses"] == 2 and result["extras"] == 1 and result["quiet"] == 0
    assert result["gap_ms"] == 100 and result["rate"] == 1 / 3


def test_reversed_synthetic_voices_form_one_group():
    from tools.validation.phase5.common import voice_group

    assert voice_group(0) == voice_group(2) != voice_group(1)
    assert paired_interval({i: [i] for i in range(3)})["lower"] is None


def test_level_error_does_not_reward_the_reference_channel():
    from tools.validation.phase5.analysis import level_mae

    assert level_mae([0, 3, -2, 0], [0, 1, -1, 0]) == 1
