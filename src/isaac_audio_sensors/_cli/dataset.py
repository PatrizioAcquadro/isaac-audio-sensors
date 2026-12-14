"""Dataset CLI command adapters."""

from __future__ import annotations

import argparse

from isaac_audio_sensors._cli.output import _emit_report, _fail


def _dataset_report(args: argparse.Namespace) -> int:
    from isaac_audio_sensors.recording import DatasetLayoutError, validate_dataset

    stats_only = args.dataset_command == "stats"
    label = "dataset statistics" if stats_only else "dataset validation"
    try:
        report = validate_dataset(
            args.session_root,
            allow_incomplete=args.allow_incomplete,
            deep_audio=args.deep_audio,
        )
        stats = report.statistics
        counts = (
            f"episodes={stats.episode_count} shards={stats.shard_count} "
            f"frames={stats.frame_count}"
        )
        if stats_only:
            payload = stats.to_dict()
            summary = f"{label}: {counts}"
        else:
            payload = report.to_dict()
            summary = (
                f"{label} {report.status}: {counts} "
                f"errors={report.error_count} warnings={report.warning_count}"
            )
        _emit_report(payload, args.json_path, summary)
    except (DatasetLayoutError, OSError, ValueError) as exc:
        return _fail(label, exc)
    return 1 if report.status == "failed" else 0


def _dataset_split(args: argparse.Namespace) -> int:
    from isaac_audio_sensors.recording import (
        DatasetLayoutError,
        DatasetSplitError,
        apply_split_plan,
        build_split_plan,
        read_dataset_manifest,
        write_dataset_manifest,
        write_split_plan,
    )

    try:
        kind = {"tvt": "train_validation_test", "fit-holdout": "fit_holdout"}[args.kind]
        plan = build_split_plan(
            args.session_root,
            kind=kind,
            ratios=_parse_split_ratios(args.ratios),
            seed=args.seed,
            grouping_key=args.grouping_key,
        )
        manifest_path = args.session_root / "manifest.json"
        if args.out is not None and args.out.resolve() == manifest_path.resolve():
            raise DatasetSplitError("--out must not overwrite the dataset manifest.")
        updated = None
        if args.apply:
            updated = apply_split_plan(read_dataset_manifest(manifest_path), plan)
        if args.out is not None:
            write_split_plan(plan, args.out)
        if updated is not None:
            write_dataset_manifest(updated, manifest_path)
    except (DatasetLayoutError, DatasetSplitError, OSError, ValueError) as exc:
        return _fail("dataset split", exc)
    print(plan.plan_sha256)
    return 0


def _parse_split_ratios(text: str) -> dict[str, float]:
    from isaac_audio_sensors.recording import DatasetSplitError

    ratios: dict[str, float] = {}
    for item in text.split(","):
        if "=" not in item:
            raise DatasetSplitError(
                f"--ratios entry {item!r} must use partition=value syntax."
            )
        name, raw_value = (part.strip() for part in item.split("=", 1))
        if not name or not raw_value:
            raise DatasetSplitError(
                f"--ratios entry {item!r} must use partition=value syntax."
            )
        if name in ratios:
            raise DatasetSplitError(f"--ratios repeats partition {name!r}.")
        try:
            ratios[name] = float(raw_value)
        except ValueError as exc:
            raise DatasetSplitError(
                f"--ratios value for {name!r} must be numeric."
            ) from exc
    return ratios
