"""The offline ablations must retain the maintained detector and fitting rules."""

import numpy as np
import torch

from tools.validation.indoor_weighting import make_perception, replay, soft_power


def test_soft_weight_is_power_with_floor_and_no_gain():
    c = torch.tensor([0, 0.9, 0.98, 1, 1], dtype=torch.float64, device="cuda:0")
    energetic = torch.tensor([1, 1, 1, 1, 0], device=c.device, dtype=torch.bool)
    torch.testing.assert_close(
        soft_power(c, energetic, 0.98), c.new_tensor([0.02, 0.2, 1, 1, 0])
    )


def test_weighting_keeps_hard_bands_and_does_not_carry_history():
    positions = np.array(
        [[-0.033, -0.033, 0], [-0.033, 0.033, 0], [0.033, 0.033, 0], [0.033, -0.033, 0]]
    )
    samples = np.random.default_rng(47).normal(0, 0.02, (4, 4800)).astype("float32")
    # A 1 kHz plane wave from +X. Equal channel phases would describe a
    # source normal to the array, outside this horizontal steering grid.
    t = np.arange(4800) / 16000 + positions[:, :1] / 343
    samples += (0.2 * np.sin(2 * np.pi * 1000 * t)).astype("float32")
    hard = make_perception(positions, "hard")
    soft = make_perception(positions, "soft_fixed")
    h, s = hard.localizer, soft.localizer
    x, _, active = h._spectrum(
        torch.tensor(samples[None, :, -3200:], device="cuda:0").double()
    )
    c, energetic = h._coherence(x)
    mask, bands = h._weights(c, energetic, active)
    filtered = x * mask[:, None]
    weight, same_bands = s._weights(c, energetic, active)
    weighted = x * weight[:, None]
    torch.testing.assert_close(bands, same_bands)
    assert bands.any() and (active & ~bands).any()
    assert (
        filtered.abs().square().sum()
        < weighted.abs().square().sum()
        < x.abs().square().sum()
    )
    first = replay(soft, samples)
    assert first[0]["diagnostic"]["status"] == "unavailable"
    assert all(not row["activity"] for row in replay(soft, np.zeros_like(samples)))
    assert [r["directions"] for r in replay(soft, samples)] == [
        r["directions"] for r in first
    ]


def test_long_context_replay_does_not_report_warmup_as_available_silence():
    from tools.validation.indoor_runtime_quality import LAB_POSITIONS

    model = make_perception(LAB_POSITIONS, "wpe")
    assert model.localizer.dereverberation_enabled
    rows = replay(model, np.zeros((4, 12800), dtype=np.float32))
    assert [r["diagnostic"]["status"] for r in rows] == ["unavailable"] * 7 + [
        "no_events"
    ]
    assert not any(r["bearings"] or r["activity"] for r in rows)
