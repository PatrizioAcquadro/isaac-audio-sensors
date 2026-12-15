"""Live Lab development checks for selective reset, independent PCM and clocks.

Run with Isaac Lab from the checkout. This is a correctness probe, never a timer.
"""

from __future__ import annotations

import argparse
import math
import os
import traceback
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import numpy as np

from tools.validation.audio_runtime_performance import acoustic_rooms, gpu_lock, write

# A stays unchanged. B moves during sound. C restarts off the 6-tick boundary.
POSITIONS = {"A": (1.5, 0.5, 1.2), "B": (-0.5, 2, 1.2), "C": (1, -1.5, 1.2)}
BREAK = 49
TICKS = 108


def make_sensor(
    sim_utils, args, cleanup, root, count, lane, source_id, *, reverse=False
):
    import torch

    from examples.isaac_lab.indoor_single_voice import INDOOR_TEST_NOISE, NOMINAL_SQUARE
    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.lab import (
        AudioArraySensor,
        AudioArraySensorCfg,
        EntityBindingCfg,
        SourceEntityCfg,
    )
    from tools.smoke.live_isaac_lab_audio_smoke import _create_env_prims, _entity_scene

    _create_env_prims(sim_utils, root, count)
    entities = _entity_scene(
        torch, [(0, 0, 1.2)] * count, list(POSITIONS.values())[:count]
    )
    sources = [
        SourceEntityCfg(
            entity_name="speaker",
            source_id=source_id,
            audio_asset_path=str(args.asset),
            duration_s=None,
            loop_count=-1,
        )
    ]
    if args.second_asset:
        entities["other_voice"] = _entity_scene(
            torch, [(0, 0, 1.2)] * count, [(-1, 1, 1.2)] * count
        )["speaker"]
        sources.append(
            SourceEntityCfg(
                entity_name="other_voice",
                audio_asset_path=str(args.second_asset),
                duration_s=None,
                loop_count=-1,
                gain_db=-9,
            )
        )
    sessions = None
    options = {}
    if lane != "analytic":
        config, sessions = acoustic_rooms(
            count,
            args.geometry_library,
            args.specular_library,
            3,
            Path("examples/isaac_lab/indoor_single_voice_room.usda"),
        )
        for session in sessions:
            cleanup.callback(session.close)
        options.update(
            backend="geometry_acoustics",
            geometry_config=config,
        )
        if lane == "native":
            options["effects"] = INDOOR_TEST_NOISE
    sensor_order = NOMINAL_SQUARE[::-1] if reverse else NOMINAL_SQUARE
    sensor = AudioArraySensor(
        AudioArraySensorCfg(
            prim_path=root + "/env_[0-9]+/Audio",
            update_period=0.1,
            audio_history_samples=1600,
            energy_threshold_dbfs=-60,
            doa_enabled=True,
            max_observations=32,
            max_doa_candidates=2,
            localization_context_s=0.2,
            localization_dereverberation=False,
            localization_spatial_coherence=0.98,
            **options,
        )
    ).bind_entities(
        entities,
        EntityBindingCfg(
            environment=free_field_environment(environment_id="development"),
            microphones=sensor_order,
            source_entities=tuple(sources),
        ),
        acoustic_scenes=sessions,
    )
    return sensor, entities, sensor_order


def fields(data):
    return {k: getattr(data, k).cpu().numpy().copy() for k in data.__dataclass_fields__}


def snapshot(sensor):
    values = fields(sensor.data)
    status = sensor.processing_status
    for key in (
        "elapsed_s",
        "last_processed_s",
        "context_samples",
        "activity_detected",
        "discontinuity",
        "discontinuity_count",
    ):
        values[key] = status[key].cpu().numpy().copy()
    values["cursor"] = status["acquired_samples"].cpu().numpy()
    values["consumed"] = status["observation_end_sample"].cpu().numpy()
    values["window_start"] = status["observation_start_sample"].cpu().numpy()
    values["window_valid"] = status["observation_valid"].cpu().numpy()
    return values


def capture(pair, names, *, move=False, reset=False, deferred=False, slot=0):
    """Save only valid PCM, excluding per-row padding, plus the tensor readouts."""

    sensor, entities, order = pair
    speakers = entities["speaker"].data.root_state_w
    speakers[:, :3] = speakers.new_tensor([POSITIONS[n] for n in names])

    def place_second(tick):
        if "other_voice" in entities:
            positions = []
            for n in names:
                age = tick - BREAK if reset and n == "C" and tick >= BREAK else tick
                angle = "ABC".index(n) * 2 + age / 120
                positions.append((1.8 * math.cos(angle), 1.8 * math.sin(angle), 1.2))
            entities["other_voice"].data.root_state_w[:, :3] = speakers.new_tensor(
                positions
            )

    place_second(0)
    sensor.reset()
    reader = sensor.audio_reader()
    initial = sensor.read_audio()
    if initial.microphone_ids != tuple(
        m.mic_id for m in order
    ) or initial.microphone_positions_m != tuple(m.relative_position_m for m in order):
        raise ValueError("Microphone identifiers and positions disagree")
    if initial.valid_samples.any() or initial.samples.any():
        raise ValueError("Reset retained microphone samples")
    blocks = {n: [] for n in names}
    records = []
    # Native effects key their random stream by stage ID. Reproduce the
    # physical slot only in a solo reference, leaving live batches untouched.
    if slot:
        backend = sensor._entity_backend
        snapshots = backend.snapshots

        def matched_slot():
            (single,) = snapshots()
            return [replace(single, stage_id=f"geometry-env-{slot}")]

        backend.snapshots = matched_slot
    try:
        for tick in range(TICKS):
            place_second(tick)
            if tick == BREAK:
                if move:
                    speakers[names.index("B"), :2] = speakers.new_tensor([-1.6, -0.4])
                if reset:
                    idx = names.index("C")
                    sensor.reset([idx])
                    now = snapshot(sensor)
                    for k, v in now.items():
                        for j, n in enumerate(names):
                            if j == idx:
                                if np.any(v[j] != (k == "discontinuity")):
                                    raise ValueError(f"{n} reset did not clear {k}")
                            elif not np.array_equal(v[j], records[-1][k][j]):
                                raise ValueError(
                                    f"{n} changed on neighbor reset in {k}"
                                )
            sensor.update(1 / 60)
            block = reader.read(267)
            if block.lost_samples.any() or not block.channel_validity.all():
                raise ValueError(f"Lost audio or invalid channels at tick {tick + 1}")
            for j, n in enumerate(names):
                restart = int(reset and n == "C" and tick >= BREAK)
                age = tick + 1 - restart * BREAK
                size = int(block.valid_samples[j])
                if (
                    block.episode_id[j] != initial.episode_id[j] + restart
                    or block.start_sample[j] != (age - 1) * 16000 // 60
                    or block.end_sample[j] != age * 16000 // 60
                    or block.samples[j, :, size:].any()
                ):
                    raise ValueError(f"{n} invalid PCM interval at tick {tick + 1}")
                blocks[n].append(block.samples[j, :, :size].cpu().numpy())
            if tick in (0, 47, 49, 60, 107):
                if reader.read(1).fresh.any():
                    raise ValueError("Duplicate PCM")
                recent = sensor.read_audio()
                for j, n in enumerate(names):
                    length = int(recent.valid_samples[j])
                    tail = np.concatenate(blocks[n], axis=1)[:, -length:]
                    np.testing.assert_array_equal(
                        recent.samples[j, :, :length].cpu(), tail
                    )
            if deferred and tick + 1 in range(43, 60):
                continue
            state = snapshot(sensor)
            if tick in (0, 47, 49, 60, 107):
                again = snapshot(sensor)
                for key in state:
                    if not np.array_equal(again[key], state[key]):
                        raise ValueError(
                            f"Repeated read changed {key} at tick {tick + 1}"
                        )
            records.append(state)
    finally:
        if slot:
            backend.snapshots = snapshots
    result = {}
    for j, n in enumerate(names):
        values = {k: np.stack([r[k][j] for r in records]) for k in records[0]}
        values["lengths"] = np.array([b.shape[1] for b in blocks[n]])
        values["pcm"] = np.concatenate(blocks[n], axis=1)
        result[n] = values
    return result


def restart_reference(solo):
    """Use a fresh prefix for the selected row, including its first reset notice."""
    return {
        k: np.concatenate(
            (v[..., : BREAK * 16000 // 60], v[..., : (TICKS - BREAK) * 16000 // 60]),
            axis=1,
        )
        if k == "pcm"
        else np.concatenate((v[:BREAK], v[: TICKS - BREAK]))
        for k, v in solo.items()
    }


def compare(expected, actual, *, tolerance=0.0):
    """Keep the earliest divergent step and field for this logical environment."""
    first = None
    maximum = 0.0
    for key, ref in expected.items():
        value = actual[key]
        if value.shape != ref.shape or value.dtype != ref.dtype:
            return dict(
                first=dict(
                    field=key, expected=list(ref.shape), actual=list(value.shape)
                )
            )
        if key == "bearing_deg":
            mask = expected["bearing_deg_mask"]
            error = np.abs((value.astype(float) - ref + 180) % 360 - 180)
            maximum = float(error[mask].max(initial=0))
            mismatch = np.where(mask, ~(error <= tolerance), value != ref)
        else:
            mismatch = value != ref
        if not mismatch.any():
            continue
        if key == "pcm":
            sample, channel = map(int, np.argwhere(mismatch.T)[0])
            step = (
                int(
                    np.searchsorted(
                        np.cumsum(expected["lengths"]), sample, side="right"
                    )
                )
                + 1
            )
            location = (channel, sample)
        else:
            location = tuple(map(int, np.argwhere(mismatch)[0]))
            step = location[0] + 1
        if first is None or step < first["step"]:
            first = dict(
                step=step,
                field=key,
                index=location,
                expected=ref[location].item(),
                actual=value[location].item(),
            )
    return dict(first=first, max_direction_difference_deg=maximum)


def replay(trace, sensor, reset):
    """Re-ingest one saved stream without any source state or scoring metadata."""
    import torch

    p = sensor._entity_backend.perception
    ids = sensor._entity_backend.ids
    p.reset(ids)
    start = 0
    rows = []
    names = tuple(sensor.data.__dataclass_fields__)
    for i, count in enumerate(trace["lengths"]):
        if reset and i == BREAK:
            p.reset(ids)
        end = start + int(count)
        block = torch.as_tensor(trace["pcm"][None, :, start:end], device=sensor.device)
        p.ingest(ids, block, ids.new_tensor([count]))
        start = end
        age = i + 1 if not reset or i < BREAK else i + 1 - BREAK
        if age == 1:
            previous = {k: np.zeros_like(trace[k][0]) for k in names}
        if age % 6 == 0:
            previous = {k: v[0] for k, v in fields(p.observations(ids)).items()}
        rows.append(
            dict(
                previous,
                activity_detected=p.active.cpu().numpy()[0],
                consumed=p.last_processed.cpu().numpy()[0],
            )
        )
    return {k: np.stack([r[k] for r in rows]) for k in rows[0]}


def check_clock(trace, restart):
    age = np.arange(1, TICKS + 1)
    if restart:
        age[BREAK:] -= BREAK
    cursor = age * 16000 // 60
    processed = age // 6 * 1600
    for key, expected in (
        ("lengths", cursor - (age - 1) * 16000 // 60),
        ("cursor", cursor),
        ("consumed", processed),
        ("context_samples", cursor.clip(max=3200)),
        ("elapsed_s", age / 60),
        ("last_processed_s", processed / 16000),
    ):
        delta = np.abs(trace[key] - expected)
        bad = delta > (1e-12 if key.endswith("_s") else 0)
        if bad.any():
            return dict(field=key, step=int(np.flatnonzero(bad)[0]) + 1)
    if (
        not np.isfinite(trace["pcm"]).all()
        or not trace["bearing_deg_mask"].any()
        or trace["pcm"].shape != (4, int(trace["lengths"].sum()))
    ):
        return dict(field="missing finite audio or valid direction")
    return None


def boundaries(sensor):
    """Exact sample edges, partial forced delivery, a lost interval and recovery."""
    sensor.reset()
    results = []
    for label, dt, force in (
        ("zero", 0, False),
        ("half", 0.5, False),
        ("one", 0.5, True),
        ("partial", 799, True),
        ("below", 1599, False),
        ("due", 1, False),
        *[(f"contiguous{i}", 1600, False) for i in range(7)],
        ("gap", 1601, False),
        ("first", 266, False),
        ("context", 1334, False),
        ("recovered", 1600, False),
        ("continued", 1600, False),
    ):
        sensor.update(dt / 16000, force_recompute=force)
        s = snapshot(sensor)
        results.append(
            dict(
                label=label,
                dt_samples=dt,
                force=force,
                events=int(s["observation_mask"].sum()),
                **{
                    k: s[k][0].item()
                    for k in (
                        "elapsed_s",
                        "last_processed_s",
                        "cursor",
                        "consumed",
                        "context_samples",
                        "activity_detected",
                        "discontinuity",
                        "discontinuity_count",
                    )
                },
            )
        )
    return results


def check_boundaries(rows, *, native):
    elapsed = processed = available = 0
    notices = 0
    for row in rows:
        label = row["label"]
        step = row["dt_samples"]
        elapsed += step
        if label == "gap":
            available = 0
            notices += 1
        else:
            available += step
        if row["force"] or elapsed - processed >= 1600:
            processed = elapsed
        if label == "one" and native:
            notices += 1
        notice = label == "gap" or (native and label in ("one", "first"))
        if row["discontinuity"] != notice:
            return dict(
                label=label,
                field="discontinuity",
                expected=notice,
                actual=row["discontinuity"],
            )
        expected = dict(
            cursor=int(elapsed),
            consumed=int(processed),
            context_samples=min(3200, int(available)),
            discontinuity_count=notices,
        )
        for k, v in expected.items():
            if row[k] != v:
                return dict(label=label, field=k, expected=v, actual=row[k])
        if (
            abs(row["elapsed_s"] - elapsed / 16000) > 1e-12
            or abs(row["last_processed_s"] - processed / 16000) > 1e-12
        ):
            return dict(label=label, field="timestamps")
        if label == "gap" and row["activity_detected"]:
            return dict(label=label, field="gap visibility")
        if label in ("gap", "first", "context") and row["events"]:
            return dict(label=label, field="stale direction")
        if label in ("contiguous6", "recovered", "continued") and not row["events"]:
            return dict(label=label, field="missing direction")
    return None


def exercise(sensors, directory, lane):
    solo, batch, renamed, reversed_channels = sensors

    def reference(name, order="ABC", *, move=False):
        return capture(
            solo, name, move=move, slot=order.index(name) if lane == "native" else 0
        )[name]

    refs = {name: reference(name) for name in POSITIONS}
    moved = reference("B", move=True)
    if np.array_equal(moved["pcm"], refs["B"]["pcm"]):
        raise ValueError("Pose perturbation had no effect")
    if any(
        np.array_equal(refs[a]["pcm"], refs[b]["pcm"]) for a, b in ("AB", "AC", "BC")
    ):
        raise ValueError("Duplicate environment inputs")
    checks = {}
    normal = capture(batch, "ABC")
    for name, t in normal.items():
        checks["solo-" + name] = compare(refs[name], t, tolerance=0.1)
    for label, pair, names in (
        ("reverse", batch, "CBA"),
        ("hidden-id", renamed, "ABC"),
    ):
        for name, t in capture(pair, names).items():
            if lane == "native" and names.index(name) != "ABC".index(name):
                checks[f"{label}-{name}"] = compare(
                    reference(name, names), t, tolerance=0.1
                )
            else:
                checks[f"{label}-{name}"] = compare(normal[name], t)
    for name, t in capture(reversed_channels, "ABC").items():
        t["pcm"] = t["pcm"][::-1]
        checks["channels-" + name] = compare(normal[name], t, tolerance=0.1)
    changed = capture(batch, "ABC", move=True)
    for name, t in changed.items():
        checks["pose-" + name] = compare(
            moved if name == "B" else normal[name],
            t,
            tolerance=0.1 if name == "B" else 0,
        )
    combined = capture(batch, "ABC", move=True, reset=True)
    counts = {}
    for name, t in combined.items():
        np.savez(directory / f"{name}.npz", **t)
        restart = name == "C"
        ref = restart_reference(refs[name]) if restart else changed[name]
        # After C resets, active batch sizes can differ even for A and B.
        checks["reset-" + name] = compare(ref, t, tolerance=0.1)
        checks["clock-" + name] = dict(first=check_clock(t, restart))
        if not t["activity_detected"][BREAK - 1]:
            checks["clock-" + name]["first"] = dict(field="inactive at intervention")
        with np.load(directory / f"{name}.npz") as saved:
            offline = replay(dict(saved), solo[0], restart)
        checks["replay-" + name] = compare(
            {k: t[k] for k in offline}, offline, tolerance=0.1
        )
        counts[name] = dict(
            samples_per_channel=int(t["pcm"].shape[1]),
            events_before_break=int(t["observation_mask"][BREAK - 1].sum()),
            active_reads_before_break=int(t["activity_detected"][5:BREAK:6].sum()),
            fresh_reads=int(np.count_nonzero(np.diff(t["consumed"], prepend=0) > 0)),
            valid_directions=int(
                t["bearing_deg_mask"][np.diff(t["consumed"], prepend=0) > 0].sum()
            ),
            resets=int(restart),
            notices=np.flatnonzero(t["discontinuity"]).tolist(),
        )
    delayed = capture(solo, "A", deferred=True)["A"]
    expected = {
        k: v if k in ("pcm", "lengths") else np.concatenate((v[:42], v[59:]))
        for k, v in refs["A"].items()
    }
    checks["deferred-A"] = compare(expected, delayed)
    edge = boundaries(solo[0])
    checks["boundaries-A"] = dict(
        first=check_boundaries(edge, native=lane != "analytic")
    )
    return dict(
        checks=checks,
        streams=counts,
        boundaries=edge,
        passed=all(r["first"] is None for r in checks.values()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", type=Path, required=True)
    parser.add_argument("--second-asset", type=Path, help="Add a moving second voice")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--geometry-library", type=Path)
    parser.add_argument("--specular-library", type=Path)
    args = parser.parse_args()
    if bool(args.geometry_library) != bool(args.specular_library):
        parser.error("Supply both native libraries or neither")
    args.out.mkdir(parents=True, exist_ok=False)
    results = {}
    with gpu_lock(Path("/tmp/isaac-audio-sensors-gpu.lock")):
        from isaaclab.app import AppLauncher

        root = os.getenv("ISAAC_SHARED_KIT_ROOT")
        app = AppLauncher(
            headless=True, kit_args=f"--portable-root {root}" if root else ""
        ).app
        status = 1
        try:
            import isaaclab.sim as sim_utils
            import torch

            if not torch.cuda.is_available():
                raise RuntimeError("Live isolation requires CUDA")
            with ExitStack() as cleanup:
                sim = sim_utils.SimulationContext(
                    sim_utils.SimulationCfg(device="cuda:0", dt=1 / 60)
                )
                cleanup.callback(sim.clear_instance)
                cleanup.callback(sim.stop)
                lanes = {}
                for name in (
                    ("analytic", "native", "native_no_noise")
                    if args.geometry_library
                    else ("analytic",)
                ):
                    lanes[name] = [
                        make_sensor(
                            sim_utils,
                            args,
                            cleanup,
                            f"/World/{name}_{role}",
                            count,
                            name,
                            source,
                            reverse=role == "channels",
                        )
                        for role, count, source in (
                            ("solo", 1, "speaker"),
                            ("batch", 3, "speaker"),
                            ("renamed", 3, "other"),
                            ("channels", 3, "speaker"),
                        )
                    ]
                sim.reset()
                for name, sensors in lanes.items():
                    for sensor, _, _ in sensors:
                        if hasattr(sensor._entity_backend, "close"):
                            cleanup.callback(sensor._entity_backend.close)
                    directory = args.out / name
                    directory.mkdir()
                    try:
                        results[name] = exercise(sensors, directory, name)
                    except Exception:
                        results[name] = dict(passed=False, error=traceback.format_exc())
                    write(args.out / "report.json", results)
                status = int(not all(r["passed"] for r in results.values()))
        finally:
            app.close(exit_code=status)
        return status


if __name__ == "__main__":
    raise SystemExit(main())
