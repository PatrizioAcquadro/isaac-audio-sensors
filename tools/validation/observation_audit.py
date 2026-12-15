"""Read public Core and Lab direction evidence without filling absent scores."""

from __future__ import annotations

import numpy as np

from tools.validation.lab_perception import direction, score


def core_events(observations):
    """One record per occupied slot, including observations without DOA."""
    events = []
    for observation in observations:
        doa = observation.doa
        events.append(
            dict(
                doa=doa is not None,
                detection_score=observation.detection_score,
                bearing_deg=doa.estimated_bearing_deg if doa else None,
                elevation_deg=doa.estimated_elevation_deg if doa else None,
                bearing_confidence=doa.bearing_confidence if doa else None,
                ambiguous=bool(doa and doa.ambiguity_class is not None),
                candidate_bearing_deg=list(doa.candidate_bearing_deg) if doa else [],
                candidate_elevation_deg=(
                    list(doa.candidate_elevation_deg) if doa else []
                ),
            )
        )
    return events


def lab_events(fields, index):
    """Read one environment from NumPy observation fields or a saved timeline.

    Use an integer for one batch or (step, environment) for a recording.
    Return truncation counts separately so missing slots remain observable.
    """
    events = []
    truncated = {"observations": int(fields["observations_truncated"][index])}
    for axis in ("bearings", "elevations"):
        counts = fields[f"candidate_{axis}_truncated"][index]
        truncated[axis] = int(counts.sum())
    for slot in np.flatnonzero(fields["observation_mask"][index]):
        key = (*np.atleast_1d(index), slot)
        item = dict(
            doa=bool(fields["doa_mask"][key]),
            ambiguous=bool(fields["ambiguity_mask"][key]),
        )
        for name in (
            "detection_score",
            "bearing_deg",
            "elevation_deg",
            "bearing_confidence",
        ):
            item[name] = (
                float(fields[name][key]) if fields[name + "_mask"][key] else None
            )
        for name in ("candidate_bearing_deg", "candidate_elevation_deg"):
            item[name] = fields[name][key][fields[name + "_mask"][key]].tolist()
        events.append(item)
    return events, truncated


def stereo_evidence(positions, truth_deg, events):
    """Audit a single horizontal source on a horizontal two-mic baseline.

    A correct pair covers both mirror solutions one-to-one. A single selected
    bearing is unsupported by delay alone when the two acceptance arcs are
    disjoint. Near endfire the 20-degree scoring gate cannot separate them.
    """
    first, second = np.asarray(positions)
    x, y, z = second - first
    if z != 0 or not np.hypot(x, y):
        raise ValueError("Expected a nonzero horizontal microphone baseline")
    if len(events) > 1:
        raise ValueError("Expected a single-observation stereo estimator")
    mirror = 2 * np.degrees(np.arctan2(y, x)) - truth_deg
    separation = abs((mirror - truth_deg + 180) % 360 - 180)
    event = events[0] if events else None
    candidates = event["candidate_bearing_deg"] if event else []
    selected = event is not None and event["bearing_deg"] is not None
    rays = [direction(angle) for angle in candidates]
    truth = [direction(truth_deg), direction(mirror)]
    return dict(
        separation_deg=float(separation),
        distinct=bool(separation > 40),
        selected=selected,
        unjustified=bool(selected and separation > 40),
        absent=event is None,
        unresolved=event is not None and not selected and not candidates,
        compatible=bool(score(rays, truth[:1])["matched"]),
        pair=not selected and len(candidates) == 2,
        both=not selected and score(rays, truth)["exact"],
    )
