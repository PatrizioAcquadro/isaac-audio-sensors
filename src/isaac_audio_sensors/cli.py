"""Command line interface for isaac-audio-sensors."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from isaac_audio_sensors import __version__
from isaac_audio_sensors._cli.commands import (
    _capabilities,
    _export_schema,
    _simulate,
    _validate_config,
)
from isaac_audio_sensors._cli.dataset import (
    _dataset_report,
    _dataset_split,
)
from isaac_audio_sensors._cli.guided import _guided_run_headless


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    return args.handler(args)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="isaac-audio-sensors")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)

    validate = commands.add_parser(
        "validate-config",
        help="Check a scene configuration and list its arrays and sources.",
    )
    validate.add_argument("config", type=Path)
    validate.set_defaults(handler=_validate_config)

    simulate = commands.add_parser(
        "simulate", help="Simulate one time window and print its frame as JSON."
    )
    simulate.add_argument("config", type=Path)
    simulate.add_argument("--backend")
    simulate.add_argument("--array-id")
    simulate.add_argument("--start-time-s", type=float, default=0.0)
    simulate.add_argument("--end-time-s", type=float, default=1.0)
    simulate.add_argument(
        "--energy-threshold-dbfs",
        type=float,
        required=True,
        help="Activity threshold in dBFS, for example -60.",
    )
    simulate.add_argument(
        "--enable-doa", action="store_true", help="Estimate direction of arrival."
    )
    simulate.add_argument("--max-observations", type=int)
    simulate.add_argument("--out", type=Path)
    simulate.set_defaults(handler=_simulate)

    schema = commands.add_parser("export-schema", help="Write a public JSON schema.")
    schema.add_argument(
        "--schema",
        choices=("frame", "dataset-manifest", "calibration-profile"),
        default="frame",
    )
    schema.add_argument("--out", type=Path)
    schema.set_defaults(handler=_export_schema)

    capabilities = commands.add_parser(
        "capabilities", help="Show available features and missing dependencies."
    )
    capabilities.add_argument("--json", action="store_true")
    capabilities.set_defaults(handler=_capabilities)

    dataset = commands.add_parser(
        "dataset", help="Inspect or partition a recorded session."
    )
    dataset_commands = dataset.add_subparsers(dest="dataset_command", required=True)

    for name, description in (
        ("validate", "Check session integrity and report any errors."),
        ("stats", "Print session statistics as JSON."),
    ):
        report = dataset_commands.add_parser(name, help=description)
        report.add_argument("session_root", type=Path)
        report.add_argument("--allow-incomplete", action="store_true")
        if name == "validate":
            report.add_argument("--deep-audio", action="store_true")
        report.add_argument(
            "--json",
            dest="json_path",
            default="-" if name == "stats" else None,
            help="Write JSON to a file or use - for stdout.",
        )
        report.set_defaults(handler=_dataset_report, deep_audio=False)

    dataset_split = dataset_commands.add_parser(
        "split",
        allow_abbrev=False,
        help="Plan a split without changing the manifest by default.",
    )
    dataset_split.add_argument("session_root", type=Path)
    dataset_split.add_argument("--kind", choices=("tvt", "fit-holdout"), required=True)
    dataset_split.add_argument(
        "--ratios",
        required=True,
        help="Positive ratios totaling 1, e.g. train=0.8,test=0.2.",
    )
    dataset_split.add_argument("--seed", type=int, required=True)
    dataset_split.add_argument("--grouping-key")
    dataset_split.add_argument(
        "--out", type=Path, help="Write the split plan to this file."
    )
    dataset_split.add_argument(
        "--apply", action="store_true", help="Update manifest.json (tvt only)."
    )
    dataset_split.set_defaults(handler=_dataset_split)

    guided = commands.add_parser("guided", help="Run the guided recording workflow.")
    guided_commands = guided.add_subparsers(required=True)
    guided_run = guided_commands.add_parser(
        "run-headless", help="Record and export a session without the Kit UI."
    )
    guided_run.add_argument("config", type=Path)
    guided_run.add_argument("--session-dir", type=Path, required=True)
    guided_run.add_argument("--export-dir", type=Path, required=True)
    duration = guided_run.add_mutually_exclusive_group()
    duration.add_argument("--frames", type=int)
    duration.add_argument("--seconds", type=float)
    guided_run.add_argument("--json", dest="json_path")
    guided_run.set_defaults(handler=_guided_run_headless)
    return parser
