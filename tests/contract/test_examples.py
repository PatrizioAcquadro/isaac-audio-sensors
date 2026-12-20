from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PUBLIC_EXAMPLES = (
    "examples/core/room_acoustics_demo.py",
    "examples/core/two_mic_ambiguity.py",
    "examples/core/learning_samples.py",
)


@pytest.mark.parametrize("relative_path", PUBLIC_EXAMPLES)
def test_public_example_runs_against_installed_package(relative_path):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [sys.executable, relative_path],
        cwd=REPOSITORY_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    if relative_path == "examples/core/two_mic_ambiguity.py":
        result = ast.literal_eval(completed.stdout.strip())
        assert result["estimated_bearing_deg"] is None
        assert result["candidate_bearing_deg"] == (0.0, 180.0)
    elif relative_path == "examples/core/learning_samples.py":
        result = ast.literal_eval(completed.stdout)
        assert result["policy_waveform_shape"] == (3, 2, 4800)
        assert result["supervised_frames"] == 3
        assert result["assignments"]["train"] != result["assignments"]["test"]


def test_replacement_scan_preserves_stereo_ambiguity(monkeypatch):
    import numpy as np

    monkeypatch.syspath_prepend(str(REPOSITORY_ROOT / "examples" / "isaac_lab"))
    from beam_scan import BeamScan, EnergyGate

    pair = ((0, -0.08, 0), (0, 0.08, 0))
    scan = BeamScan(pair, 16000)
    probe = np.random.default_rng(42).normal(0, 0.1, scan.width)
    samples = np.stack([probe, probe])
    assert not EnergyGate().detect(np.zeros_like(samples), 16000).active
    assert not scan.localize(samples[:, :-1], pair, 16000)[0]
    assert not scan.localize(samples[:1], pair[:1], 16000)[0]
    (event,), _ = scan.localize(samples, pair, 16000)
    assert event.estimated_bearing_deg is None
    assert event.bearing_confidence is None
    assert set(event.candidate_bearing_deg) == {0, 180}


def test_robot_replay_rejects_missing_and_unexpected_rows(monkeypatch, tmp_path):
    from argparse import Namespace

    monkeypatch.syspath_prepend(str(REPOSITORY_ROOT / "examples" / "isaac_lab"))
    from replay_robot_audio import evaluate

    args = Namespace(path=tmp_path)
    with pytest.raises(ValueError, match="Incomplete capture"):
        evaluate(args)
    for row in range(3):
        (tmp_path / f"row-{row}").mkdir()
    entries = [json.dumps({"row": row}) + "\n" for row in range(3)] * 120
    (tmp_path / "sync.jsonl").write_text("".join(entries) + '{"row": 3}\n')
    with pytest.raises(ValueError, match="three complete"):
        evaluate(args)


def test_lag_reader_axes_and_continuity(monkeypatch):
    import numpy as np

    monkeypatch.syspath_prepend(str(REPOSITORY_ROOT / "examples" / "isaac_lab"))
    from lag_reader import LagReader, lag

    from isaac_audio_sensors.core.microphone_array import microphone_layout

    early = np.random.default_rng(73).normal(0, 0.05, 266).astype("f")
    late = np.roll(early, 7)
    assert lag(late, early) == 7 and lag(early, late) == -7
    for layout in ("quad_cross", "stereo_y"):
        positions = [m.relative_position_m for m in microphone_layout(layout)]
        model = LagReader(positions, 16000)
        good = [True] * len(positions)
        for sign, bearing in ((1, 90), (-1, 270)):
            pcm = np.stack([early if sign * p[1] > 0 else late for p in positions])
            for i in range(4):
                state, rays = model.push(pcm, good, yaw=90, boundary=i == 0)
                if i < 3:
                    assert (state, rays) == ("abstain", [])
            if layout == "quad_cross":
                assert state == "bearing" and rays == pytest.approx([bearing])
            else:
                assert state == "alternatives" and len(rays) == 2
                assert all(abs(a - bearing) < 45 for a in rays)
            # A valid channel can carry silence. Its flat correlation
            # provides no delay even when another channel detects sound.
            quiet = pcm.copy()
            quiet[0] = 0
            assert model.push(quiet, good) == ("abstain", [])
            assert model.push(pcm, [False, *good[1:]]) == ("unavailable", [])
            assert model.push(pcm, good) == ("abstain", [])
            assert model.push(pcm[:, :0], good) == ("unavailable", [])
            assert model.push(pcm * 0, good) == ("silent", [])
