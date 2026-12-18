from collections import Counter
from itertools import pairwise

import numpy as np

from tools.validation.phase5.paced import command, design, probe


def test_counterbalance_and_writer_is_the_only_toggle():
    a, b = (list(design(host, 4)) for host in ("elab1", "elab3"))
    assert len(a) == len(b) == 32
    transitions = Counter()
    for index in range(0, 32, 8):
        group = a[index : index + 8]
        assert len({r["seed"] for r in group}) == 1
        transitions.update(pairwise([c["rooms"] for c in group[::2]]))
        for one, two in zip(group, reversed(b[index : index + 8]), strict=True):
            assert dict(one, host="elab3") == two
        for left, right in zip(group[::2], group[1::2], strict=True):
            on, off = (left, right) if left["record"] else (right, left)
            assert command(on, "out") == command(off, "out") + ["--record"]
    assert len(transitions) == 12 and set(transitions.values()) == {1}
    assert len({r["seed"] for r in a}) == 4


def test_fresh_inputs_and_no_four_second_loop():
    x = probe(101, 0, 8)
    assert np.array_equal(x, probe(101, 0, 8))
    for y in [probe(102, 0, 8), probe(101, 1, 8)]:
        assert not np.array_equal(x, y)
    assert not np.array_equal(x[:64000], x[64000:])


def tiny_trace(n):
    mask = np.ones((n, 1, 2), bool)
    return {
        "bearing_deg_mask": mask,
        "bearing_deg": np.tile([100.0, 359.0], (n, 1, 1)),
        "truth": np.tile([19.0, 100.0], (n + 1, 1, 1)),
        "observation_mask": mask.copy(),
        "observations_truncated": np.zeros((n, 1), int),
        "ambiguity_mask": np.zeros_like(mask),
        "episode_id": np.zeros((n, 1), int),
    }


def test_permutation_wrap_truncation_and_missing_events():
    from tools.validation.phase5.deadlines import complete

    t = tiny_trace(5)
    t["observations_truncated"][1] = 1
    t["bearing_deg_mask"][2, 0, 0] = False
    t["ambiguity_mask"][3, 0, 1] = True
    t["bearing_deg"][4, 0, 1] = 358.99
    hits = complete(t, slice(None), t["truth"][1:])
    assert hits[:, 0].tolist() == [True, False, False, False, False]


def test_one_deadline_per_batch_and_not_product_of_marginals():
    from tools.validation.phase5.deadlines import PERIOD, joined, streak

    delay = np.array([[PERIOD, PERIOD, 20], [19, 20, 21]])
    hits = np.array([[True, True], [False, False]])
    row = joined(hits, delay, 1)
    assert row["sets"] == 4 and row["ready"] == 1
    assert row["correct_ready"] == row["correct_copied"] == 2
    assert row["correct_done"] == 0
    assert streak([True, False, True, True]) == 2


def test_latest_never_skips_bad_output_or_carries_across_a_reset():
    from tools.validation.phase5.deadlines import latest

    t = tiny_trace(65)
    due = np.arange(65, dtype=float)
    ready = due + 1
    t["observations_truncated"][60] = 1
    t["episode_id"][63:] += 1
    ready[62:] += 1
    hits, present, age = latest(t, ready, due)
    assert hits[:, 0].tolist() == [False, True, False, False]
    assert present[:, 0].tolist() == [True, True, False, False]
    assert age[:, 0].tolist() == [1, 1, 2, 2]


def test_identical_except_for_constant_episode_offset():
    from tools.validation.phase5.deadlines import same_fields

    a, b = tiny_trace(2), tiny_trace(2)
    b["episode_id"] += 4
    assert same_fields(a, b, 1) == []
    b["episode_id"][1] += 1
    b["bearing_deg"][1, 0, 1] += 1e-6
    assert set(same_fields(a, b, 1)) == {"episode_id", "bearing_deg"}


def test_missing_tick_is_not_dropped():
    import pytest

    from tools.validation.phase5.deadlines import PERIOD, validate_ticks

    x = np.tile(np.arange(1, 5)[:, None] * PERIOD, (1, 7))
    validate_ticks(x, 4)
    with pytest.raises(ValueError):
        validate_ticks(x[[0, 2, 3]], 4)
    x[3, 3] = x[2, 3]
    with pytest.raises(ValueError):
        validate_ticks(x, 4)


def test_second_cycle_inverts_writer_order_in_every_position():
    cases = list(design("elab1", 8))
    for a, b in zip(cases[:32], cases[32:], strict=True):
        assert a["rooms"] == b["rooms"] and a["record"] != b["record"]
        assert a["seed"] != b["seed"]


def test_repeat_only_after_technical_contamination(tmp_path):
    import pytest

    from tools.validation.phase5.common import save
    from tools.validation.phase5.paced import contaminated

    cases = list(design("elab1", 1))[:2]
    for i, case in enumerate(cases):
        folder = tmp_path / f"{i:03}"
        (folder / "run/paced0").mkdir(parents=True)
        save(folder / "attempt.json", dict(**case, status="gate_failed"))
    assert not contaminated(tmp_path, cases)
    source = tmp_path / "001"
    save(source / "attempt.json", dict(**cases[1], status="contaminated"))
    save(
        source / "run/paced0/result.json",
        dict(clock_errors=0, missed=0, gpu=dict(clean=False)),
    )
    assert contaminated(tmp_path, cases) == [(tmp_path / "001-repeat", cases[1])]
    (tmp_path / "001-repeat").mkdir()
    with pytest.raises(FileExistsError):
        contaminated(tmp_path, cases)


def test_interleaved_profiles_keep_inputs_and_balance_rate_order(tmp_path):
    from tools.validation.phase5.paced import interleave, lower_rate

    high = list(design("elab3"))
    low = lower_rate(high)
    top, bottom = tmp_path / "high", tmp_path / "low"
    jobs = list(interleave([(top, high), (bottom, low)]))
    assert len(jobs) == 48
    assert [c for path, c in jobs if path.parent == top] == high
    assert list(interleave([(bottom, low)])) == [
        (p, c) for p, c in jobs if p.parent == bottom
    ]
    assert Counter(p.parent for p, _ in jobs[::4]) == {top: 6, bottom: 6}
    for rooms in (4, 6, 7, 8):
        assert {p.parent for p, c in jobs[::4] if c["rooms"] == rooms} == {top, bottom}
    for a, b in zip(high, low, strict=True):
        args = command(a, "here")
        args[args.index("--hz") + 1] = "20"
        args[args.index("--camera-hz") + 1] = "15"
        assert args == command(b, "here")
        assert dict(a, observation_hz=20, camera_hz=15) == b


def test_lower_rate_reads_use_observation_poses_and_episode_ids():
    from tools.validation.phase5.deadlines import latest

    # 23 observations at ticks 3, 6, ..., 69. The two queries are at 66 and 69.
    trace = tiny_trace(23)
    trace["truth"] = np.zeros((70, 1, 2))
    trace["truth"][[66, 69]] = [19, 100]
    trace["episode_id"] = np.zeros((69, 1), int)
    trace["episode_id"][67:] = 1
    due = np.arange(1, 24) * 50.0
    hits, present, age = latest(trace, due + 50, due, 20)
    assert hits[:, 0].tolist() == present[:, 0].tolist() == [True, False]
    assert age[:, 0].tolist() == [1, 1]


def test_lower_rate_separates_observation_and_waveform_deadlines():
    from collections import defaultdict

    from tools.validation.phase5.deadlines import PERIOD, summarize

    trace = tiny_trace(24)
    trace["truth"] = np.repeat(trace["truth"][:1], 73, axis=0)
    trace["episode_id"] = np.zeros((72, 1))
    ticks = np.tile(np.arange(1, 73)[:, None] * PERIOD, (1, 7))
    ticks[62::3, 3:6] += np.array(
        [[49, 50, 51], [51, 52, 53], [49, 50, 50], [12, 13, 14]]
    )
    obs = ticks[2::3]
    delays = obs[:, 3:6] - obs[:, 6:7]
    cfg = dict(hz=20, camera_hz=15, envs=1, gpu="test", startup_s=1)
    result = dict(
        renders=18,
        hz=20,
        timing_pass=False,
        quality=dict(all_pass=True),
        realtime=False,
        close_ms=0,
        backlog=0,
        drift=0,
        over100=0,
        sdk=dict(p95=1),
        copy=dict(p95=1),
        record=dict(p95=1),
    )
    tables = defaultdict(list)
    summarize(
        tables,
        dict(record=True),
        (cfg, result, trace, np.ones((24, 1), bool), ticks, delays),
    )
    run = tables["runs"][0]
    assert (run["sets"], run["read_sets"], run["physics_ticks"]) == (4, 3, 12)
    assert (run["ready"], run["copied"], run["done"], run["finished_1tick"]) == (
        3,
        3,
        2,
        9,
    )
    assert sum(t["complete_fixed"] is None for t in tables["ticks"]) == 48
    assert [
        r["sets"]
        for r in tables["sweep"]
        if r["periods"] == 1 and r["scope"] == "fixed"
    ] == [4, 1, 3]


def test_lower_rate_checks_render_phase_and_all_append_ticks(tmp_path):
    import pytest

    from tools.validation.phase5.deadlines import PERIOD, check_sidecars, schedule
    from tools.validation.phase5.paced import lower_rate

    case = lower_rate(list(design("elab3", 1, 3)))[0]
    yaw = np.radians(schedule(case)[0][1:] / 2)
    np.save(
        tmp_path / "receiver_wz.npy",
        np.stack([np.cos(yaw), np.sin(yaw)], axis=2).astype("float32"),
    )
    frames = np.arange(1, 46)
    path = tmp_path / "renders.csv"
    np.savetxt(path, np.column_stack([frames * 4, frames]), delimiter=",")
    ticks = np.tile(np.arange(1, 181)[:, None] * PERIOD, (1, 7))
    ticks[::3, 5] += 10.0
    result = dict(copied=dict(n=40, p95=0), append_all_ticks=dict(n=120, p95=10))
    check_sidecars(tmp_path, case, result, ticks)
    result["append_all_ticks"]["n"] = 40
    with pytest.raises(ValueError, match="append_all_ticks"):
        check_sidecars(tmp_path, case, result, ticks)
    np.savetxt(path, np.column_stack([frames * 4 - 1, frames]), delimiter=",")
    with pytest.raises(ValueError, match="Render ticks"):
        check_sidecars(tmp_path, case, result, ticks)


def test_common_poses_charge_both_budgets_and_reject_changed_audio():
    import pytest

    from tools.validation.phase5.matched import ACQUISITION, paired_rates

    def sample(stride):
        trace = {k: np.zeros((66, 4)) for k in ACQUISITION}
        trace["observation_start_sample"] = np.arange(0, 66, stride)[:, None]
        trace["bearing_deg"] = np.zeros((66 // stride, 4, 2))
        hits = np.zeros((66 // stride, 4), bool)
        hits[63 // stride - 1] = True
        delays = np.full((66 // stride, 3), 51.0)
        delays[63 // stride - 1] = [16, 17, 50]
        return None, None, trace, hits, np.empty((66, 7)), delays

    a, b = sample(1), sample(3)
    b[3][-1, 0] = True
    b[3][-2, 1] = False
    counts = paired_rates(a, b)
    assert counts["sets"] == 8
    assert counts["observation_fields"] == 1 and not counts["changed_observations"]
    b[2]["bearing_deg"][-1, 0, 0] = 90
    assert paired_rates(a, b)["changed_observations"] == "bearing_deg"
    assert counts["lost"] == counts["gained"] == 1
    assert counts["fast_ready_1tick"] == 4
    assert counts["slow_ready_1tick"] == 3
    assert counts["fast_copied_1tick"] == 0
    assert counts["slow_done_3ticks"] == 3
    b[2]["pcm"][0, 0] = 0.01
    with pytest.raises(ValueError, match="pcm"):
        paired_rates(a, b)
