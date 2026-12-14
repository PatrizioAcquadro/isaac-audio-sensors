"""CLI output helpers."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def _emit_report(
    payload: dict, path: str | None, summary: str, *, error: bool = False
) -> None:
    """Reserve stdout for JSON when requested, otherwise show the summary."""
    if path == "-":
        _print_json(payload)
        return
    print(summary, file=sys.stderr if error else sys.stdout)
    if path is not None:
        Path(path).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def _fail(label: str, exc: BaseException) -> int:
    print(f"{label} failed: {exc}", file=sys.stderr)
    return 1
