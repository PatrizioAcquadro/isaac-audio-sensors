import numpy as np
import pytest

from tools.validation.indoor_comparison import (
    HOP,
    metrics,
    reflection_inputs,
    score_predictions,
)
from tools.validation.indoor_runtime_quality import channel_power


def test_channel_shared_gain_preserves_residual_and_flags_missing_direct():
    rng = np.random.default_rng(71)
    room, direct, noise = rng.normal(0, 0.015, (3, 4, 3 * HOP)).astype("float32")
    direct[:, -HOP:] = 0
    received = room + noise
    residual = received - room
    data = dict(
        samples=received,
        received_power=channel_power(room).max(0)[:, None],
        direct_power=channel_power(direct).max(0)[:, None],
        noise_power=channel_power(residual).max(0),
    )
    cases, info = reflection_inputs(data, room, direct)
    assert info["unmatched_steps"] == [3]
    np.testing.assert_array_equal(cases["room"], received)
    np.testing.assert_array_equal(cases["direct"], direct + residual)
    np.testing.assert_array_equal(cases["matched"][:, -HOP:], residual[:, -HOP:])
    np.testing.assert_allclose(
        cases["matched"] - residual, direct * np.repeat(info["gains"], HOP), atol=1e-8
    )
    with pytest.raises(ValueError, match="noise_power"):
        reflection_inputs(dict(data, noise_power=np.zeros(3)), room, direct)


def test_duplicates_and_quiet_extras_exclude_unresolved_tails():
    pytest.importorskip("scipy.optimize")
    data = dict(
        directions=np.array([[[1.0, 0, 0]]] * 4),
        noise_power=np.ones(4),
        direct_power=np.array([[2], [0], [0], [2]]),
        received_power=np.array([[2], [0], [2], [2]]),
        scheduled_count=np.ones(4),
    )
    predictions = [
        dict(
            time_s=i * 0.1,
            activity=True,
            diagnostic={"status": "events"},
            ambiguity_count=0,
            observations_truncated=0,
            directions=[[1, 0, 0], [0, 1, 0]] if i < 4 else [[0, 1, 0]],
        )
        for i in range(1, 5)
    ]
    result = metrics(score_predictions(predictions, data))
    assert (result["active"], result["unresolved"], result["quiet"]) == (2, 1, 1)
    assert result["multiple_peak_windows"] == result["duplicate_peaks"] == 1
    assert result["active_extras"] == result["quiet_extras"] == 2
    assert result["misses"] == 1
    predictions[1]["time_s"] += 1 / 16000
    with pytest.raises(ValueError, match="timestamp"):
        score_predictions(predictions, data)
