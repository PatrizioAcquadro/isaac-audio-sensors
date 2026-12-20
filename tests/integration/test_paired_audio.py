"""Check the historical scalar scoring contract independently of any capture."""

import json

import numpy as np
import pytest

pytest.importorskip("pyroomacoustics")
pytest.importorskip("soundfile")

import soundfile as sf

from tools.validation.paired_audio import (
    RATE,
    mix_ambient,
    paired,
    replay,
    summarize,
)


def test_paired_replay_preserves_delays_decisions_and_clock_origin(tmp_path):
    rng = np.random.default_rng(41)
    pulse = rng.normal(0, 0.008, RATE)
    sim = np.zeros((2 * RATE, 4))
    for i, lag in enumerate((3, 3, 0, 0)):
        start = RATE // 2 + lag
        sim[start : start + RATE, i] = pulse
    real = 1.5 * sim + rng.normal(0, 0.001, sim.shape)
    for name, x in (("recorded", real), ("simulated", sim)):
        sf.write(tmp_path / f"{name}.wav", x, RATE, subtype="FLOAT")
    spec = dict(
        recorded="recorded.wav",
        simulated="simulated.wav",
        timed_bursts=True,
        segments=[[0, 0.5, None], [0.5, 1.5, 0], [1.5, 2, None]],
        recorded_timestamps_ms=list(range(100, 2100, 50)),
        recorded_origin_s=0.1,
    )
    path = tmp_path / "pair.json"
    path.write_text(json.dumps(spec))
    pair = paired(path)
    assert pair["recorded"]["blocks"][0]["timestamp_ms"] == 100
    first, burst, tail = pair["recorded"]["segments"]
    assert first["active"] == 0
    assert burst["active"] == 19 and burst["crossings"] == 20
    assert burst["onset_ms"] == 100 and tail["extras"] == 2
    assert pair["simulated"]["segments"][1]["misses"] == 20
    assert burst["signal"]["pair_samples"] == pytest.approx(
        [0, -3, -3, -3, -3, 0], abs=0.05
    )
    assert pair["simulated"]["segments"][0]["signal"]["pair_samples"] == [None] * 6


def test_invalid_samples_do_not_become_quiet_or_retimed():
    x = np.zeros((1600, 4))
    rows = replay(x, validity=[[False] * 4, [True] * 4])
    assert rows[0]["active"] is None and not rows[0]["activity_mask"]
    assert summarize(rows, 0, 0.05)["coverage"] is None
    with pytest.raises(ValueError, match="timestamps"):
        replay(x, [0, 100])
    with pytest.raises(ValueError, match="mask"):
        replay(x, validity=[[True] * 3] * 2)
    with pytest.raises(ValueError, match="complete"):
        replay(x[:-1])
    with pytest.raises(ValueError, match="Incomplete"):
        summarize(rows, 0.001, 0.099)
    x[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        replay(x)


def test_ambient_preserves_order_and_level():
    noise = np.arange(8).reshape(2, 4) * 0.003
    mixed = mix_ambient(np.zeros((5, 4)), noise)
    np.testing.assert_array_equal(mixed, noise[[0, 1, 0, 1, 0]])
    with pytest.raises(ValueError, match="channel"):
        mix_ambient(mixed, noise[:, :2])


def test_wrapped_angle_at_gate():
    rows = replay(np.zeros((800, 4)))
    rows[0].update(active=True, bearing_deg=355, bearing_mask=True)
    assert summarize(rows, 0, 0.05, 15)["misses"] == 0
    result = summarize(rows, 0, 0.05, 15.1)
    assert result["misses"] == result["extras"] == 1
