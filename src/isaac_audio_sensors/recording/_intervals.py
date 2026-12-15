"""Exact joins between episode time and packed, non-overlapping shard PCM."""

import math
from collections.abc import Mapping
from typing import Any


def variable_intervals(config: Mapping[str, Any]) -> bool:
    enabled = config.get("variable_intervals", False)
    if type(enabled) is not bool:
        raise ValueError("variable_intervals must be a bool")
    if enabled and (
        "window_sample_count" in config
        or "hop_sample_count" in config
        or config.get("preserve_time_gaps")
    ):
        raise ValueError(
            "variable_intervals uses measured PCM only. Omit fixed window and hop "
            "counts and disable preserve_time_gaps."
        )
    return enabled


def sample_range(
    frame: Mapping[str, Any], previous_end: int, length: int
) -> tuple[int, int]:
    """Verify exact episode-local endpoints, including explicitly marked gaps."""
    rate = frame["sample_rate_hz"]
    start = round(frame["start_time_s"] * rate)
    end = round(frame["end_time_s"] * rate)
    if (
        abs(start / rate - frame["start_time_s"]) > math.ulp(start / rate)
        or abs(end / rate - frame["end_time_s"]) > math.ulp(end / rate)
        or length <= 0
        or end - start != length
    ):
        raise ValueError(
            "interval must have exact sample-clock endpoints and PCM length"
        )
    diagnostics = frame["diagnostics"]
    if start < previous_end:
        raise ValueError("overlapping or repeated sample interval")
    if start > previous_end and diagnostics["signal"]["discontinuity"] is not True:
        raise ValueError("sample gap requires a signal discontinuity")
    lab = diagnostics.get("lab")
    if (
        isinstance(lab, dict)
        and "start_sample" in lab
        and (lab["start_sample"], lab["end_sample"]) != (start, end)
    ):
        raise ValueError("Lab sample interval disagrees with frame")
    return start, end
