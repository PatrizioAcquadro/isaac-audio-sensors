"""Compare recorded Lab observations and a replacement on exactly the same PCM."""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from beam_scan import BeamScan, EnergyGate

from isaac_audio_sensors.core import (
    AudioPerceptionPipeline,
    MicrophoneArraySpec,
    MicrophoneSpec,
)
from isaac_audio_sensors.core.plugins import AuditokActivityDetector
from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer
from isaac_audio_sensors.recording import SessionDataset, validate_dataset


def pipelines(block, rerun):
    """Only the local layout is needed for inference. Never pass scene labels."""
    array = MicrophoneArraySpec(
        array_id=block.array_id,
        prim_path="/Array",
        position_world=(0, 0, 0),
        orientation_world_quat=(0, 0, 0, 1),
        sample_rate_hz=block.sample_rate_hz,
        microphones=tuple(
            MicrophoneSpec(mic_id=m, relative_position_m=p)
            for m, p in zip(
                block.microphone_ids, block.microphone_positions_m, strict=True
            )
        ),
    )
    models = dict(
        scan=AudioPerceptionPipeline(
            activity_detector=EnergyGate(),
            event_localizer=BeamScan(
                block.microphone_positions_m, block.sample_rate_hz
            ),
        )
    )
    if rerun:
        models["core"] = AudioPerceptionPipeline(
            activity_detector=AuditokActivityDetector(energy_threshold_dbfs=-60),
            event_localizer=MaintainedEventLocalizer(
                context_duration_s=0.2,
                dereverberation_enabled=False,
                spatial_coherence_threshold=0.98,
                peak_contrast=True,
                dynamic=True,
                adaptive=True,
            ),
        )
    return array, models


def estimates(path, rerun):
    report = validate_dataset(path, deep_audio=True)
    if report.error_count:
        raise ValueError(report.findings)
    dataset = SessionDataset.open(path)
    for episode, records in dataset.iter_episodes():
        resets = {r.frame_index for r in episode.reset_markers}
        for item in records:
            block = dataset.read_signal_block(item)
            if (
                item.dataset_frame_index == episode.start_frame
                or item.dataset_frame_index in resets
            ):
                array, models = pipelines(block, rerun)
            outputs = {"lab": item.frame}
            for name, model in models.items():
                outputs[name] = model.process(
                    block, array, frame_id=item.frame.frame_id
                )
            yield item, block, outputs


def rays(frame):
    """Keep one list per event. Two stereo alternatives are one event."""
    result = []
    for event in frame.observations:
        doa = event.doa
        if doa is None:
            result.append([])
        elif doa.estimated_bearing_deg is None:
            result.append(list(doa.candidate_bearing_deg))
        else:
            result.append([doa.estimated_bearing_deg])
    return result


def check_join(item, entry, block):
    lab = item.frame.diagnostics["lab"]
    reset = entry["row"] == 1 and item.dataset_frame_index >= 30
    context_samples = 4000 if len(block.microphone_ids) == 2 else 3200
    if (
        entry["index"] != item.dataset_frame_index
        or (entry["start"], entry["end"]) != item.episode_sample_range
        or entry["episode"] != lab["episode_id"]
        or entry["episode"] != int(reset)
        or item.frame.array_pose is None
        or entry["ready"]
        != (entry["end"] >= context_samples and all(block.channel_validity))
        or not math.isclose(
            lab["acquisition_time_s"], (item.frame.frame_index + 1) / 30
        )
        or entry["tick"] != 2 * (item.dataset_frame_index + 1)
        or entry["rgb"] != (entry["tick"] // 6 if entry["tick"] % 6 == 0 else None)
    ):
        raise ValueError(f"Audio, pose or image clock mismatch at {entry}")


def matched_audio(path, other):
    """Check the acquisition, leaving the two providers free to change the PCM."""
    left, right = SessionDataset.open(path), SessionDataset.open(other)
    for a, b in zip(left.iter_records(), right.iter_records(), strict=True):
        x, y = left.read_signal_block(a), right.read_signal_block(b)
        if (
            a.frame.array_pose != b.frame.array_pose
            or a.episode_sample_range != b.episode_sample_range
            or a.frame.diagnostics["lab"]["acquisition_time_s"]
            != b.frame.diagnostics["lab"]["acquisition_time_s"]
            or a.frame.diagnostics["lab"]["episode_id"]
            != b.frame.diagnostics["lab"]["episode_id"]
            or x.time_window != y.time_window
            or x.clock_domain != y.clock_domain
            or x.sample_rate_hz != y.sample_rate_hz
            or x.microphone_ids != y.microphone_ids
            or x.microphone_positions_m != y.microphone_positions_m
            or x.samples.shape != y.samples.shape
            or x.channel_validity != y.channel_validity
            or x.channel_clipping != y.channel_clipping
            or x.discontinuity != y.discontinuity
        ):
            raise ValueError(
                f"Unmatched acquisition at {path}, frame {a.dataset_frame_index}"
            )
        yield x.samples.astype(float) - y.samples


def evaluate(args):
    root = args.path
    sessions = (
        [root] if (root / "manifest.json").is_file() else sorted(root.glob("row-*"))
    )
    sync = defaultdict(list)
    if sessions == [root] and (args.score or args.against):
        raise ValueError("--score and --against require full robot run directories")
    if sessions != [root]:
        expected = [root / f"row-{i}" for i in range(3)]
        if sessions != expected or not (root / "sync.jsonl").is_file():
            raise ValueError(
                f"Incomplete capture at {root}. Expected row-0 through row-2 "
                "and sync.jsonl. Check the launcher log for SUMMARY."
            )
        with (root / "sync.jsonl").open() as stream:
            for entry in map(json.loads, stream):
                sync[entry["row"]].append(entry)
        if set(sync) != {0, 1, 2} or any(len(rows) != 120 for rows in sync.values()):
            raise ValueError("Expected three complete four-second sessions")
        for i in range(1, 41):
            image = np.load(root / f"rgb-{i:03}.npy", allow_pickle=False)
            if image.shape != (480, 640, 3) or not np.ptp(image):
                raise ValueError(f"Invalid RGB frame {i}")

    # Scoring is optional. Predictions and learner inputs never read references.
    references = {}
    if args.score:
        with (root / "reference.jsonl").open() as stream:
            references = {r["tick"]: r["speakers"] for r in map(json.loads, stream)}
        if (
            args.against
            and (root / "reference.jsonl").read_bytes()
            != (args.against / "reference.jsonl").read_bytes()
        ):
            raise ValueError("The two runs have different source trajectories")

    if args.against:
        total = size = 0
        for path in sessions:
            for delta in matched_audio(path, args.against / path.name):
                total += np.sum(delta**2)
                size += delta.size
        print(
            "Matched receiver samples", size, "RMS difference", math.sqrt(total / size)
        )

    counts = defaultdict(int)
    errors = defaultdict(list)
    for row, path in enumerate(sessions):
        index = -1
        for item, block, frames in estimates(path, args.core):
            index = item.dataset_frame_index
            results = {k: rays(f) for k, f in frames.items()}
            counts["frames"] += 1
            counts["samples_per_channel"] += block.samples.shape[1]
            counts["ambiguous"] += sum(
                bool(o.doa and o.doa.ambiguity_class) for o in item.frame.observations
            )
            counts["truncated"] += item.frame.diagnostics.get("lab", {}).get(
                "observations_truncated", 0
            )
            for name, events in results.items():
                counts[name + "_active"] += bool(events)
                counts[name + "_multiple"] += len(events) > 1
            if sync:
                entry = sync[row][index]
                check_join(item, entry, block)
                # Different FFT implementations can break near ties differently.
                live = [entry["scan"]] if entry["scan"] else []
                counts["scan_live_differences"] += results["scan"] != live
                if args.score:
                    score(
                        frames["lab"].array_pose,
                        references[entry["tick"]][row],
                        results,
                        errors,
                    )
            if row == 0 and index == args.index:
                print(
                    path.name,
                    index,
                    block.time_window,
                    block.microphone_ids,
                    block.samples.shape,
                    block.channel_validity,
                    results,
                    "Lab confidence",
                    [
                        o.doa.bearing_confidence if o.doa else None
                        for o in item.frame.observations
                    ],
                )
        if row == 0 and args.index is not None and not 0 <= args.index <= index:
            raise ValueError(f"Select an index from 0 to {index}")
        if sync and index + 1 != len(sync[row]):
            raise ValueError(f"Incomplete session {path}")
    print("SUMMARY", json.dumps(dict(counts)))
    for name, values in errors.items():
        print(
            name,
            len(values),
            "nearest ray error in degrees, p50 and p95",
            np.round(np.percentile(values, [50, 95]), 2),
        )


def score(pose, speaker, outputs, errors):
    """Score only shared windows with one directional event from every model."""
    if not all(len(events) == 1 and events[0] for events in outputs.values()):
        return
    x, y, _ = np.subtract(speaker, pose.position_m)
    _, _, z, w = pose.orientation_xyzw
    target = math.degrees(math.atan2(y, x) - 2 * math.atan2(z, w))
    for name, events in outputs.items():
        errors[name].append(
            min(abs((ray - target + 180) % 360 - 180) for ray in events[0])
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Run directory or one SDK session")
    parser.add_argument(
        "--against",
        type=Path,
        help="Check matched acquisition and compare PCM with another run",
    )
    parser.add_argument(
        "--core",
        action="store_true",
        help="Also recompute Core adaptive (quad requires the room extra)",
    )
    parser.add_argument(
        "--score",
        action="store_true",
        help="Evaluate against the run's separate speaker references",
    )
    parser.add_argument(
        "--index",
        type=int,
        help="Zero-based record to inspect in the first session",
    )
    evaluate(parser.parse_args())
