"""Focused CLI adapter tests."""

from __future__ import annotations

import json
import shutil
from importlib.resources import files
from pathlib import Path

import pytest

from isaac_audio_sensors.cli import main
from isaac_audio_sensors.recording import (
    read_dataset_manifest,
    read_split_plan,
    validate_dataset,
)

CONFIG = Path("examples/configs/isaac_audio_sensors_demo.toml")
REFERENCE = Path("tests/fixtures/recording/session")


def test_core_commands_render_service_results(tmp_path, capsys):
    assert main(["validate-config", str(CONFIG)]) == 0
    config = json.loads(capsys.readouterr().out)
    assert config["scene_id"] == "demo_audio_lab"
    assert config["sources"] == ["speaker_front_right", "speaker_left"]

    trace_path = tmp_path / "frame.json"
    assert (
        main(
            [
                "simulate",
                str(CONFIG),
                "--backend",
                "analytic_acoustics",
                "--array-id",
                "rig_front",
                "--energy-threshold-dbfs",
                "-60",
                "--out",
                str(trace_path),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == json.loads(trace_path.read_text())
    frame = json.loads(trace_path.read_text())
    assert frame["producer_id"] == "analytic_acoustics"
    assert len(frame["observations"]) == 1
    observation = frame["observations"][0]
    assert observation["origin"] == "signal_derived"
    assert observation["detector_id"] == "auditok"
    assert observation["detection_score"] is None
    assert observation["doa"] is None
    assert "source_id" not in observation
    detector_diagnostics = observation["diagnostics"]["activity_detector"]
    assert detector_diagnostics["threshold_dbfs"] == -60.0
    assert detector_diagnostics["margin_db"] > 0.0
    assert frame["diagnostics"]["analytic_solver"] == {
        "solver_id": "free_field_direct",
        "provider": "core",
        "provider_version": "core",
        "environment_kind": "free_field",
    }

    schema_path = tmp_path / "frame.schema.json"
    assert main(["export-schema", "--out", str(schema_path)]) == 0
    assert json.loads(capsys.readouterr().out) == {"wrote": str(schema_path)}
    packaged = files("isaac_audio_sensors.schemas").joinpath(
        "audio_sensor_frame.v4.schema.json"
    )
    assert schema_path.read_bytes() == packaged.read_bytes()

    assert main(["capabilities", "--json"]) == 0
    capabilities = json.loads(capsys.readouterr().out)
    assert capabilities["fidelity_levels"]


def test_zero_observation_cap_keeps_active_soundscape(capsys):
    assert (
        main(
            [
                "simulate",
                str(CONFIG),
                "--energy-threshold-dbfs",
                "-60",
                "--max-observations",
                "0",
            ]
        )
        == 0
    )
    frame = json.loads(capsys.readouterr().out)

    assert frame["observations"] == []
    assert any(value > 0.0 for value in frame["aggregate_per_mic_rms"].values())
    assert frame["diagnostics"]["perception"]["activity_detected"] is True


def test_simulate_requires_a_finite_explicit_threshold(capsys):
    with pytest.raises(SystemExit):
        main(["simulate", str(CONFIG)])
    assert "--energy-threshold-dbfs" in capsys.readouterr().err

    assert (
        main(
            [
                "simulate",
                str(CONFIG),
                "--energy-threshold-dbfs",
                "nan",
            ]
        )
        == 1
    )
    assert "energy_threshold_dbfs" in capsys.readouterr().err


def test_simulate_higher_threshold_is_inactive(capsys):
    assert (
        main(
            [
                "simulate",
                str(CONFIG),
                "--energy-threshold-dbfs",
                "-50",
            ]
        )
        == 0
    )
    frame = json.loads(capsys.readouterr().out)
    assert frame["observations"] == []
    assert frame["diagnostics"]["perception"]["activity_detected"] is False


def test_simulate_enable_doa_routes_the_two_microphone_array(capsys):
    assert (
        main(
            [
                "simulate",
                str(CONFIG),
                "--array-id",
                "rig_stereo",
                "--energy-threshold-dbfs",
                "-60",
                "--enable-doa",
            ]
        )
        == 0
    )
    frame = json.loads(capsys.readouterr().out)

    observation = frame["observations"][0]
    assert observation["doa"] is not None
    assert observation["diagnostics"]["doa_estimator"]["selection"] == {
        "policy": "maintained_roles_v1",
        "role": "two_microphone_ambiguity",
        "selected_estimator_id": "tdoa_least_squares",
    }


@pytest.mark.parametrize("command", ["validate", "stats"])
def test_dataset_json_file_preserves_summary(command, tmp_path, capsys):
    out = tmp_path / "report.json"
    args = ["dataset", command, str(REFERENCE)]
    if command == "validate":
        args.append("--deep-audio")
    assert main([*args, "--json", str(out)]) == 0
    assert "frames=" in capsys.readouterr().out
    assert main([*args, "--json", "-"]) == 0
    assert json.loads(capsys.readouterr().out) == json.loads(out.read_text())


def test_dataset_commands_delegate_to_recording_services(tmp_path, capsys):
    assert main(["dataset", "validate", str(REFERENCE), "--json", "-"]) == 0
    assert json.loads(capsys.readouterr().out) == validate_dataset(REFERENCE).to_dict()

    assert main(["dataset", "stats", str(REFERENCE), "--json", "-"]) == 0
    assert json.loads(capsys.readouterr().out) == (
        validate_dataset(REFERENCE).statistics.to_dict()
    )

    assert main(["dataset", "validate", str(tmp_path / "missing")]) == 1
    assert "dataset validation failed" in capsys.readouterr().err


def test_dataset_split_requires_explicit_apply(tmp_path, capsys):
    root = tmp_path / "session"
    shutil.copytree(REFERENCE, root)
    manifest = root / "manifest.json"
    original = manifest.read_bytes()
    plan_path = tmp_path / "split.json"
    split_args = [
        "dataset",
        "split",
        str(root),
        "--kind",
        "tvt",
        "--ratios",
        "train=0.5,test=0.5",
        "--seed",
        "7",
        "--out",
        str(plan_path),
    ]
    with pytest.raises(SystemExit) as error:
        main([*split_args, "--a"])
    assert error.value.code == 2
    assert not plan_path.exists()
    assert main(split_args) == 0
    assert capsys.readouterr().out.strip() == read_split_plan(plan_path).plan_sha256
    assert manifest.read_bytes() == original

    assert main([*split_args, "--apply"]) == 0
    assert read_dataset_manifest(manifest).splits

    assert (
        main(
            [
                "dataset",
                "split",
                str(root),
                "--kind",
                "fit-holdout",
                "--ratios",
                "fit=0.5,holdout=0.5",
                "--seed",
                "7",
                "--apply",
            ]
        )
        == 1
    )
    assert "plan-level artifact" in capsys.readouterr().err


def test_guided_command_renders_expected_failure(tmp_path, capsys):
    config = tmp_path / "missing.json"
    args = [
        "guided",
        "run-headless",
        str(config),
        "--session-dir",
        str(tmp_path / "session"),
        "--export-dir",
        str(tmp_path / "export"),
        "--frames",
        "1",
        "--json",
    ]
    assert main([*args, "-"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "failed"
    assert payload["error_type"] == "HeadlessWorkflowError"
    assert payload["error"].startswith("setup:")

    assert main([*args, str(tmp_path / "missing" / "report.json")]) == 1
    errors = capsys.readouterr().err
    assert "guided headless run failed" in errors
    assert "writing guided report failed" in errors
