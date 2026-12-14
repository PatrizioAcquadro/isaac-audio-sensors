"""Capture review must preserve raw timing and surface bad evidence."""

import numpy as np
import pytest

sf = pytest.importorskip("soundfile")
signal = pytest.importorskip("scipy.signal")

from tools.validation.capture_check import inspect_capture, playback  # noqa: E402


def test_bookends_and_raw_mapping(tmp_path):
    rng = np.random.default_rng(52)
    prefix = tmp_path / "prefix.wav"
    ref = tmp_path / "extended.wav"
    path = tmp_path / "take.wav"
    x = np.zeros(15 * 48000)
    x[48000:96000] = rng.normal(0, 0.08, 48000)
    x[144000:240000] = rng.normal(0, 0.08, 96000)
    sf.write(prefix, x, 48000)
    playback(prefix, ref)
    full, _ = sf.read(ref)
    np.testing.assert_array_equal(full[: len(x)], sf.read(prefix)[0])
    y = signal.resample_poly(full, 1, 3)
    raw = rng.normal(0, 0.0002, (25 * 16000, 6))
    for channel, delay in enumerate((3, 3, 0, 0), 2):
        start = 16000 + delay
        raw[start : start + len(y), channel] += y
    sf.write(path, raw, 16000)
    result = inspect_capture(path, 25, ref, 0)
    assert not result["repeat"] and not result["review"]
    assert [m["origin"] for m in result["markers"]] == [16001, 16001]
    raw[:, [2, 4]] = raw[:, [4, 2]]
    raw[0, 3] = -1
    raw[800:1600] = 0
    sf.write(path, raw, 16000)
    result = inspect_capture(path, 25, ref, 0)
    assert "digital endpoint" in result["repeat"]
    assert "flat channel or gap" in result["repeat"]
    assert any("order" in reason for reason in result["review"])
    with pytest.raises(ValueError, match="duration"):
        inspect_capture(path, 26, ref, 0)
