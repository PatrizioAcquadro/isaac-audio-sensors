"""Guided-workflow CLI command adapter."""

from __future__ import annotations

import argparse

from isaac_audio_sensors._cli.output import _emit_report, _fail


def _guided_run_headless(args: argparse.Namespace) -> int:
    from isaac_audio_sensors.kit.controller import ExtensionController
    from isaac_audio_sensors.kit.headless import (
        HeadlessGuidedSession,
        HeadlessWorkflowError,
    )

    try:
        payload = HeadlessGuidedSession(ExtensionController()).run_from_config(
            args.config,
            session_dir=args.session_dir,
            export_dir=args.export_dir,
            frames=args.frames,
            seconds=args.seconds,
        )
    except (HeadlessWorkflowError, OSError, ValueError) as exc:
        payload = {
            "status": "failed",
            "config": str(args.config),
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        summary = f"guided headless run failed: {exc}"
        failed = True
    else:
        summary = (
            "guided headless run passed: "
            f"frames={payload['recording_stats']['frames']} "
            f"export={payload['export_path']}"
        )
        failed = False
    try:
        _emit_report(payload, args.json_path, summary, error=failed)
    except OSError as exc:
        return _fail("writing guided report", exc)
    return int(failed)
