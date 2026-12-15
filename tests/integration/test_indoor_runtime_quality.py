"""Loaded quality must count absent estimates, extras and current directions."""

import wave

import numpy as np
import pytest

from examples.isaac_lab.indoor_probe import write_probe
from tools.validation.indoor_runtime_quality import POSITIONS, load_capture, score_live


def test_probe_has_two_repeatable_bursts_and_silence(tmp_path):
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    write_probe(a)
    write_probe(b)
    assert a.read_bytes() == b.read_bytes()
    with wave.open(str(a)) as stream:
        assert stream.getparams()[:4] == (1, 2, 16000, 64000)
        pcm = np.frombuffer(stream.readframes(64000), "<i2")
    first, second = pcm[8000:27200], pcm[36800:56000]
    assert not pcm[:8000].any()
    assert not pcm[27200:36800].any() and not pcm[56000:].any()
    assert second.std() / first.std() == pytest.approx(0.35, abs=1e-4)


def test_replay_checks_clocks_masks_and_reset_against_live(tmp_path):
    samples = np.zeros((4, 1600), dtype=np.float32)
    data = dict(
        samples=samples, positions=POSITIONS, sample_rate_hz=16000, azimuth_only=True
    )
    rows = [dict(tick=i, audio_s=(i + 1) / 60) for i in range(6)]
    rows[-1].update(
        sdk_ready_ms=3,
        processed_samples=1600,
        unprocessed_samples=0,
        events=0,
        bearings=[],
    )
    capture = dict(rows=rows, updates=1, audio_clock_samples=[1600])
    report = dict(
        measurement=capture,
        after_reset=capture,
        args=dict(seconds=0.1, reset_seconds=0.1),
    )
    mask = np.zeros((1, 1, 32), bool)
    fields = dict(
        bearing_deg_mask=mask,
        observation_mask=mask.copy(),
        doa_mask=mask,
        bearing_deg=np.zeros(mask.shape),
    )
    for name in ("observations", "reset-observations"):
        np.savez(tmp_path / f"{name}.npz", **fields)
    for name in ("received-pcm", "reset-pcm"):
        np.savez(tmp_path / f"{name}.npz", samples=samples)
    load_capture(tmp_path, report, data)
    report["args"]["adaptive_localization"] = True
    fields["bearing_confidence_mask"] = mask.copy()
    fields["bearing_confidence"] = np.zeros_like(mask, dtype=np.float32)
    for name in ("observations", "reset-observations"):
        np.savez(tmp_path / f"{name}.npz", **fields)
    load_capture(tmp_path, report, data)
    fields["bearing_confidence_mask"][0, 0, 0] = True
    np.savez(tmp_path / "observations.npz", **fields)
    with pytest.raises(ValueError, match="masks"):
        load_capture(tmp_path, report, data)
    fields["bearing_confidence_mask"][0, 0, 0] = False
    np.savez(tmp_path / "observations.npz", **fields)
    report["args"]["adaptive_localization"] = False
    rows[2]["audio_s"] = 0.1
    with pytest.raises(ValueError, match="timestamp"):
        load_capture(tmp_path, report, data)
    rows[2]["audio_s"] = 3 / 60
    fields["observation_mask"][0, 0, 0] = True
    np.savez(tmp_path / "observations.npz", **fields)
    with pytest.raises(ValueError, match="masks"):
        load_capture(tmp_path, report, data)
    fields["observation_mask"][0, 0, 0] = False
    np.savez(tmp_path / "observations.npz", **fields)
    samples[1, 0] = 0.2
    with pytest.raises(ValueError, match="live PCM"):
        load_capture(tmp_path, report, data)
    np.savez(tmp_path / "received-pcm.npz", samples=samples)
    with pytest.raises(ValueError, match="Reset PCM"):
        load_capture(tmp_path, report, data)


def test_live_quality_includes_misses_extras_and_original_audio_time():
    pytest.importorskip("scipy.optimize")
    data = dict(
        received_power=np.array([[1.0], [1.0], [0.0]]),
        direct_power=np.array([[1.0], [1.0], [0.0]]),
        directions=np.tile([[[1.0, 0.0, 0.0]]], (3, 1, 1)),
        noise_power=np.zeros(3),
        scheduled_count=np.ones(3),
    )
    report = dict(
        args=dict(context_s=0.2),
        measurement=dict(
            rows=[
                dict(
                    audio_s=t,
                    sdk_ready_ms=30.0,
                    deadline_to_sdk_ms=40.0,
                    activity_detected=a,
                )
                for t, a in [(0.8, True), (0.9, True), (1.0, False)]
            ]
        ),
    )
    outputs = dict(
        bearing_deg_mask=np.array([[[False, False]], [[True, True]], [[False, False]]]),
        bearing_deg=np.array([[[0.0, 0.0]], [[0.0, 90.0]], [[0.0, 0.0]]]),
        ambiguity_mask=np.zeros((3, 1, 2), dtype=bool),
        observations_truncated=np.zeros((3, 1), dtype=int),
    )
    rows = score_live(data, report, outputs)
    assert rows[0]["misses"] == 1 and rows[0]["exact"] is False
    assert rows[1]["extras"] == 1 and rows[1]["exact"] is False
    assert rows[2]["exact"] is True
    assert [r["time_s"] for r in rows] == [0.8, 0.9, 1.0]
