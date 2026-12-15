"""Signal separation operates on received audio, independently of event counts."""

import numpy as np
import pytest

from isaac_audio_sensors.core.beamforming import suppress_planar_direction

ARRAY = np.array([[-1, -1, 0], [-1, 1, 0], [1, 1, 0], [1, -1, 0]]) * 0.033


@pytest.mark.parametrize("postfilter", [False, True])
def test_preserves_quieter_wave_when_suppressing_dominant_direction(postfilter):
    # Disjoint lines make it possible to compare the output against the
    # actual target waveform. Neither direction is given to a detector.
    time = np.arange(12800) / 16000

    def plane(hz, azimuth):
        az = np.deg2rad(azimuth)
        delay = ARRAY @ [np.cos(az), np.sin(az), 0] / 343
        return np.sin(2 * np.pi * hz * (time + delay[:, None]))

    primary = plane(1150, 35) * 0.2
    target = plane(2025, 155) * 0.025
    mixed = primary + target
    batch = np.stack([mixed, np.zeros_like(mixed)])
    result = suppress_planar_direction(batch, ARRAY, [35, 0], postfilter=postfilter)
    assert result.shape == (2, 1600)
    assert not np.any(result[1])
    expected = target[0, -1600:]
    assert np.linalg.norm(result[0] - expected) < 0.3 * np.linalg.norm(expected)
    # Relabeling the other mics and adding older history do not alter the block.
    permutation = [0, 2, 1, 3]
    np.testing.assert_allclose(
        suppress_planar_direction(
            np.pad(mixed[permutation], ((0, 0), (37, 0))),
            ARRAY[permutation],
            -325,
            postfilter=postfilter,
        ),
        result[0],
        atol=1e-9,
    )


def test_suppression_requires_valid_history_and_geometry():
    x = np.zeros((4, 12800))
    for samples, m, az in [
        (x[:, 1:], ARRAY, 0),
        (x, ARRAY[:3], 0),
        (x, ARRAY, np.nan),
        (x, ARRAY * [1, 0, 1], 30),
        (x, ARRAY + [[0, 0, 0.02], [0, 0, 0], [0, 0, 0], [0, 0, 0]], 30),
        (x, ARRAY, [0, 90]),
        (x + np.nan, ARRAY, 0),
    ]:
        with pytest.raises(ValueError):
            suppress_planar_direction(samples, m, az)
