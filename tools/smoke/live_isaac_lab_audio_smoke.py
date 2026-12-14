"""Live CUDA gate for Isaac Lab audio observations."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
import traceback
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--perf-envs", type=int, default=16)
    parser.add_argument("--perf-steps", type=int, default=5)
    parser.add_argument("--perf-substeps", type=int, default=1)
    parser.add_argument("--localization-context-s", type=float, default=0.75)
    parser.add_argument("--no-localization-wpe", action="store_true")
    parser.add_argument("--perf-reference-check", action="store_true")
    parser.add_argument("--perf-reference-steps", type=int, default=1)
    parser.add_argument("--perf-budget-ms", type=float, default=None)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("build/validation/isaac_audio_sensors/isaac_lab_live_smoke.json"),
    )
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--perf-sources", type=int, choices=(1, 2), default=2)
    parser.add_argument(
        "--perf-layout",
        choices=("quad_front", "triangle", "square", "raised", "tetra"),
        default="quad_front",
    )
    parser.add_argument("--geometry-library", type=Path)
    parser.add_argument("--geometry-indoor", action="store_true")
    parser.add_argument("--geometry-combined", action="store_true")
    parser.add_argument("--geometry-screen", action="store_true")
    parser.add_argument("--specular-library", type=Path)
    args = parser.parse_args()
    if args.geometry_combined and not (
        args.geometry_library and args.specular_library and args.perf_reference_check
    ):
        parser.error(
            "Combined geometry requires both native libraries "
            "and --perf-reference-check."
        )
    screen_geometry = args.geometry_screen or args.geometry_combined
    if args.perf_envs < 1 or args.perf_steps < 1 or args.perf_substeps < 1:
        parser.error(
            "Performance checks require an environment and positive steps/substeps."
        )
    evidence = {"status": "started", "phase": "app_launcher"}
    _write_evidence(args.out, evidence)

    from isaaclab.app import AppLauncher

    launcher = AppLauncher(headless=True)
    simulation_app = launcher.app
    simulation_context = None
    acoustic_sessions = []
    gate_exit_code = 0
    try:
        evidence["phase"] = "runtime_imports"
        _write_evidence(args.out, evidence)
        import isaaclab.sim as sim_utils
        import numpy as np
        import torch
        from isaaclab.sensors import SensorBase, SensorBaseCfg
        from isaaclab.sim import SimulationContext

        if not torch.cuda.is_available():
            raise RuntimeError(
                "CUDA is unavailable; the Isaac Lab gate cannot use CPU."
            )
        gpu_name = torch.cuda.get_device_name(0)
        evidence.update({"phase": "scene_setup", "gpu": gpu_name})
        _write_evidence(args.out, evidence)

        from isaac_audio_sensors.core.acoustics import free_field_environment
        from isaac_audio_sensors.lab import (
            AudioArraySensor,
            AudioArraySensorCfg,
            EntityBindingCfg,
            SourceEntityCfg,
        )

        if not issubclass(AudioArraySensor, SensorBase):
            raise RuntimeError("AudioArraySensor does not inherit SensorBase.")
        if not issubclass(AudioArraySensorCfg, SensorBaseCfg):
            raise RuntimeError("AudioArraySensorCfg does not inherit SensorBaseCfg.")

        simulation_context = SimulationContext(sim_utils.SimulationCfg(device="cuda:0"))
        _create_env_prims(sim_utils, "/World/reference", 2)
        _create_env_prims(sim_utils, "/World/perf", args.perf_envs)
        evidence["phase"] = "sensor_setup"
        _write_evidence(args.out, evidence)

        from multisource_reference import reference_scenes

        source_scenes = reference_scenes(args.out.parent / "multisource_signals")
        asset = source_scenes[1].sources[0].audio_asset_path
        entity_scene = _entity_scene(
            torch,
            ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
            ((4.0, 0.0, 0.0), (0.0, 4.0, 0.0)),
        )
        array_ids, snapshots = _reference_scenes()
        sensor_pairs = []
        for backend_id in ("analytic_acoustics",):
            entity_sensor = AudioArraySensor(
                AudioArraySensorCfg(
                    prim_path="/World/reference/env_[0-9]+/AudioSensor",
                    backend=backend_id,
                    max_observations=2,
                    energy_threshold_dbfs=-60.0,
                    update_period=0.1,
                )
            ).bind_entities(
                entity_scene,
                EntityBindingCfg(
                    environment=free_field_environment(
                        environment_id="lab_parity_free_field"
                    ),
                    source_entities=(
                        SourceEntityCfg(
                            entity_name="speaker",
                            audio_asset_path=asset,
                            duration_s=None,
                            loop_count=-1,
                        ),
                    ),
                ),
            )
            reference_sensor = AudioArraySensor(
                AudioArraySensorCfg(
                    prim_path="/World/reference/env_[0-9]+/AudioSensor",
                    backend=backend_id,
                    max_observations=2,
                    update_period=0.05,
                    energy_threshold_dbfs=-60.0,
                    doa_enabled=True,
                )
            ).bind_reference(snapshots, array_ids)
            sensor_pairs.append((backend_id, entity_sensor, reference_sensor))

        rng = np.random.default_rng(72)
        angles = rng.uniform(-np.pi, np.pi, args.perf_envs)
        radii = rng.uniform(1.5, 3.0, args.perf_envs)
        heights = (
            radii * np.tan(rng.uniform(-np.pi / 6, np.pi / 6, args.perf_envs))
            if args.perf_layout in ("raised", "tetra")
            else np.zeros_like(radii)
        )
        perf_scene = _entity_scene(
            torch,
            tuple((0.0, 0.0, 0.0) for _ in range(args.perf_envs)),
            tuple(
                (float(r * np.cos(a)), float(r * np.sin(a)), float(z))
                for r, a, z in zip(radii, angles, heights, strict=True)
            ),
        )
        perf_sources = [
            SourceEntityCfg(
                entity_name="speaker",
                audio_asset_path=asset,
                duration_s=None,
                gain_db=6.0 if screen_geometry else 0.0,
                loop_count=-1,
            )
        ]
        if args.perf_sources == 2:
            state = perf_scene["speaker"].data.root_state_w.clone()
            x, y = state[:, 0].clone(), state[:, 1].clone()
            state[:, 0], state[:, 1] = -y, x
            perf_scene["second_speaker"] = SimpleNamespace(
                data=SimpleNamespace(root_state_w=state)
            )
            perf_sources.append(
                SourceEntityCfg(
                    entity_name="second_speaker",
                    audio_asset_path=source_scenes[1].sources[1].audio_asset_path,
                    duration_s=None,
                    gain_db=6.0 if screen_geometry else 0.0,
                    loop_count=-1,
                )
            )
        perf_microphones = None
        if args.perf_layout != "quad_front":
            layout_index = ("triangle", "square", "raised", "tetra").index(
                args.perf_layout
            )
            perf_microphones = source_scenes[layout_index].arrays[0].microphones
        preparation_started = time.perf_counter()
        geometry_config = None
        if args.geometry_library:
            from isaac_audio_sensors.isaac.acoustic_scene import (
                GeometryAcousticsConfig,
                PRADiffuseConfig,
                SteamNLOSConfig,
            )

            if screen_geometry:
                perf_scene["robot"].data.root_state_w[:, :3] = torch.tensor(
                    (-2, 0, 1.2), device="cuda:0"
                )
                perf_scene["speaker"].data.root_state_w[:, :3] = torch.tensor(
                    (2, 0, 1.2), device="cuda:0"
                )
                if args.perf_sources == 2:
                    perf_scene["second_speaker"].data.root_state_w[:, :3] = (
                        torch.tensor((2, -0.8, 1.2), device="cuda:0")
                    )

            geometry_config = GeometryAcousticsConfig(
                library_path=str(args.geometry_library),
                specular_library_path=str(args.specular_library)
                if args.specular_library
                else "",
                reflection_order=1
                if screen_geometry
                else (3 if args.geometry_indoor else 0),
                max_delay_s=0.1 if screen_geometry else 1.0,
                nlos=SteamNLOSConfig(probe_spacing_m=0.5)
                if args.geometry_combined
                else None,
                diffuse=PRADiffuseConfig(rays=4096, surface_spacing_m=0.5)
                if args.geometry_combined
                else None,
                diagnostics=args.geometry_combined,
            )
            acoustic_sessions = _geometry_sessions(
                args.perf_envs,
                indoor=args.geometry_indoor,
                combined=screen_geometry,
            )
        perf_sensor = AudioArraySensor(
            AudioArraySensorCfg(
                prim_path="/World/perf/env_[0-9]+/AudioSensor",
                backend="geometry_acoustics"
                if geometry_config
                else "analytic_acoustics",
                geometry_config=geometry_config,
                max_observations=3,
                energy_threshold_dbfs=-60.0,
                doa_enabled=True,
                update_period=0.1,
                localization_context_s=args.localization_context_s,
                localization_dereverberation=not args.no_localization_wpe,
            )
        ).bind_entities(
            perf_scene,
            EntityBindingCfg(
                environment=free_field_environment(
                    environment_id="lab_performance_free_field"
                ),
                source_entities=tuple(perf_sources),
                microphones=perf_microphones,
            ),
            acoustic_scenes=acoustic_sessions if geometry_config else None,
        )

        preparation_ms = (time.perf_counter() - preparation_started) * 1000
        multisource_scenes = source_scenes
        multisource_scenes = (multisource_scenes[1], multisource_scenes[3])
        multisource_ids = tuple(
            scene.arrays[0].array_id for scene in multisource_scenes
        )
        multisource_sensor = AudioArraySensor(
            AudioArraySensorCfg(
                prim_path="/World/reference/env_[0-9]+/AudioSensor",
                backend="analytic_acoustics",
                max_observations=3,
                update_period=0.05,
                energy_threshold_dbfs=-60.0,
                doa_enabled=True,
            )
        ).bind_reference(multisource_scenes, multisource_ids)

        simulation_context.reset()
        evidence["phase"] = "observed_reference"
        _write_evidence(args.out, evidence)
        from isaac_audio_sensors.core.backends.base import get_backend
        from isaac_audio_sensors.core.perception import (
            _build_standard_perception_pipeline,
        )
        from isaac_audio_sensors.core.simulation import simulate_frame
        from isaac_audio_sensors.core.types import AudioTimeWindow
        from isaac_audio_sensors.lab import AudioArraySensorData

        scalar_backend = get_backend("analytic_acoustics")
        scalar_pipelines = [
            _build_standard_perception_pipeline(
                energy_threshold_dbfs=-60.0, doa_enabled=True
            )
            for _ in snapshots
        ]
        reference_parity = {}
        for backend_id, entity_sensor, reference_sensor in sensor_pairs:
            resolved = False
            for tick in range(6):
                entity_sensor.update(0.05, force_recompute=True)
                reference_sensor.update(0.05, force_recompute=True)
                entity_data = entity_sensor.data
                reference_data = reference_sensor.data
                _assert_contract(entity_data, num_envs=2, max_observations=2)
                _assert_contract(reference_data, num_envs=2, max_observations=2)
                if tick >= 1 and not entity_data.observation_mask[:, 0].all():
                    raise RuntimeError(
                        "Entity PCM activity did not reach observations."
                    )
                frames = [
                    simulate_frame(
                        scalar_backend,
                        snapshot,
                        array_id,
                        AudioTimeWindow(
                            start_time_s=tick * 0.05,
                            end_time_s=(tick + 1) * 0.05,
                            frame_index=tick,
                        ),
                        perception=pipeline,
                    )[0]
                    for snapshot, array_id, pipeline in zip(
                        snapshots, array_ids, scalar_pipelines, strict=True
                    )
                ]
                expected = AudioArraySensorData.from_observations(
                    [frame.observations for frame in frames],
                    max_observations=2,
                    device="cuda:0",
                )
                _assert_same(torch, reference_data, expected)
                if tick >= 1 and not reference_data.observation_mask[:, 0].all():
                    raise RuntimeError("Reference activity never reached the tensors.")
                if tick == 1 and (
                    reference_data.bearing_deg_mask.any()
                    or not reference_data.ambiguity_mask[:, 0].all()
                ):
                    raise RuntimeError("DOA warm-up did not remain unresolved.")
                resolved |= bool(reference_data.bearing_deg_mask.any())
            if not resolved:
                raise RuntimeError("Reference DOA never resolved after warm-up.")
            reference_parity[backend_id] = True

        reset_sensor = sensor_pairs[-1][2]
        reset_data = reset_sensor.data
        untouched = {
            name: getattr(reset_data, name)[0].clone()
            for name in reset_data.__dataclass_fields__
        }
        untouched_index = reset_sensor._audio_time[0].clone()
        reset_sensor.reset([1])
        for name, expected in untouched.items():
            torch.testing.assert_close(getattr(reset_data, name)[0], expected)
            if getattr(reset_data, name)[1].any():
                raise RuntimeError(f"Partial reset did not clear {name}.")
        reset_data = reset_sensor.data
        for name, expected in untouched.items():
            torch.testing.assert_close(getattr(reset_data, name)[0], expected)
        torch.testing.assert_close(reset_sensor._audio_time[0], untouched_index)
        if reset_data.observation_mask[1].any():
            raise RuntimeError("Reset did not clear the detector's minimum context.")
        reset_sensor.update(0.1, force_recompute=True)
        reset_data = reset_sensor.data
        if (
            not reset_data.observation_mask[1, 0]
            or reset_data.bearing_deg_mask[1].any()
        ):
            raise RuntimeError("Reset reference did not restart active DOA warm-up.")
        if not reset_data.doa_mask[1, 0] or not reset_data.ambiguity_mask[1, 0]:
            raise RuntimeError("Reset reference lost unresolved DOA evidence.")
        reset_sensor.update(1.1, force_recompute=True)
        if reset_sensor.data.observation_mask.any():
            raise RuntimeError("Reference activity did not clear after source end.")

        evidence["phase"] = "multisource_reference"
        _write_evidence(args.out, evidence)
        multi_pipelines = [
            _build_standard_perception_pipeline(
                energy_threshold_dbfs=-60, doa_enabled=True
            )
            for _ in multisource_scenes
        ]
        multi_compute_ms = []
        for tick in range(18):
            started = time.perf_counter()
            multisource_sensor.update(0.05, force_recompute=True)
            data = multisource_sensor.data
            torch.cuda.synchronize()
            multi_compute_ms.append((time.perf_counter() - started) * 1000)
            frames = [
                simulate_frame(
                    scalar_backend,
                    scene,
                    array_id,
                    AudioTimeWindow(
                        start_time_s=tick * 0.05,
                        end_time_s=(tick + 1) * 0.05,
                        frame_index=tick,
                    ),
                    perception=pipeline,
                )[0]
                for scene, array_id, pipeline in zip(
                    multisource_scenes, multisource_ids, multi_pipelines, strict=True
                )
            ]
            expected = AudioArraySensorData.from_observations(
                [frame.observations for frame in frames],
                max_observations=3,
                device="cuda:0",
            )
            _assert_same(torch, data, expected)
            if tick < 14:
                if data.observation_mask.any():
                    raise RuntimeError("Multisource warm-up invented an event.")
                continue
            if not torch.equal(
                data.observation_mask.sum(dim=1), torch.tensor([2, 2], device="cuda:0")
            ):
                raise RuntimeError(
                    "Distinct simultaneous events did not reach both Lab environments."
                )
            if data.detection_score_mask.any() or data.ambiguity_mask.any():
                raise RuntimeError(
                    "Global activity or ambiguous candidates became individual events."
                )
            if (
                data.elevation_deg_mask[0].any()
                or not data.elevation_deg_mask[1, :2].all()
            ):
                raise RuntimeError(
                    "Planar and rank-3 elevation observability were mixed."
                )
            if data.observation_mask[:, 2].any() or data.bearing_deg[:, 2].any():
                raise RuntimeError("Padding is not empty and finite.")
            for capacity in (0, 1):
                capped = AudioArraySensorData.from_observations(
                    [frame.observations for frame in frames],
                    max_observations=capacity,
                    device="cuda:0",
                )
                if not (capped.observations_truncated == 2 - capacity).all():
                    raise RuntimeError("Multisource truncation was hidden.")
        retained = multisource_sensor.data.bearing_deg[0].clone()
        multisource_sensor.reset([1])
        torch.testing.assert_close(multisource_sensor.data.bearing_deg[0], retained)
        if multisource_sensor.data.observation_mask[1].any():
            raise RuntimeError("Multisource partial reset retained old events.")
        for _ in range(15):
            multisource_sensor.update(0.05, force_recompute=True)
        if not multisource_sensor.data.observation_mask[1, :2].all():
            raise RuntimeError(
                "Reset multisource environment did not recover its events."
            )

        warmup_started = time.perf_counter()
        for _ in range(10):
            _advance_audio(perf_sensor, args.perf_substeps)
        torch.cuda.synchronize()
        warmup_ms = (time.perf_counter() - warmup_started) * 1000
        before = perf_sensor._audio_last_update.clone()
        for _ in range(6):
            perf_sensor.update(1 / 60)
        torch.testing.assert_close(perf_sensor._audio_last_update, before)
        data = perf_sensor.data
        torch.testing.assert_close(perf_sensor._audio_last_update, before + 0.1)
        samples_before_read = perf_sensor._entity_backend.perception.samples.clone()
        _assert_same(torch, data, perf_sensor.data)
        torch.testing.assert_close(
            perf_sensor._entity_backend.perception.samples, samples_before_read
        )
        evidence["phase"] = "performance"
        _write_evidence(args.out, evidence)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        import resource

        cpu_started = time.process_time()
        step_ms = []
        for _ in range(args.perf_steps):
            started = time.perf_counter()
            _advance_audio(perf_sensor, args.perf_substeps)
            torch.cuda.synchronize()
            step_ms.append((time.perf_counter() - started) * 1000)
        cpu_seconds = time.process_time() - cpu_started
        rss_peak_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        mean_ms = statistics.mean(step_ms)
        _assert_contract(perf_sensor.data, num_envs=args.perf_envs, max_observations=3)
        pcm_peak = float(perf_sensor._entity_backend.perception.history.abs().max())
        if geometry_config and (not np.isfinite(pcm_peak) or pcm_peak <= 1e-8):
            raise RuntimeError(
                "Geometry benchmark did not produce finite received PCM."
            )
        # Occluded geometry may cause perceptual abstention; compare the same PCM
        # with the scalar reference instead of requiring a free-field event count.
        if not perf_sensor.data.observation_mask.any() and not (
            geometry_config and args.perf_reference_check
        ):
            raise RuntimeError(
                "Active perception benchmark returned only empty observations."
            )
        if args.perf_budget_ms is not None and mean_ms >= args.perf_budget_ms:
            raise RuntimeError(
                f"Mean step time {mean_ms:.3f} ms exceeds requested budget."
            )
        stages = {}
        if args.profile:
            with torch.profiler.profile(
                activities=[
                    torch.profiler.ProfilerActivity.CPU,
                    torch.profiler.ProfilerActivity.CUDA,
                ]
            ) as profile:
                _advance_audio(perf_sensor, args.perf_substeps)
                torch.cuda.synchronize()
            stages = {
                event.key: {
                    "cpu_total_ms": event.cpu_time_total / 1000
                    if event.cpu_time_total
                    else None,
                    "cuda_total_ms": event.device_time_total / 1000,
                }
                for event in profile.key_averages()
                if event.key.startswith("audio.")
            }
        quality = _entity_quality(torch, perf_sensor, perf_scene, args.perf_sources)
        # Snapshot memory before the optional, untimed scalar verification.
        peak_allocated_mib = torch.cuda.max_memory_allocated() / 2**20
        if geometry_config:
            np.savez_compressed(
                args.out.with_suffix(".pcm.npz"),
                samples=perf_sensor._entity_backend.perception.history[:, :, -12000:]
                .cpu()
                .numpy(),
                positions=perf_sensor._entity_binding.static.mic_offsets_local.cpu().numpy(),
            )
        reference_quality = None
        if args.perf_reference_check:
            checks = []
            for step in range(max(1, args.perf_reference_steps)):
                if step:
                    _advance_audio(perf_sensor, args.perf_substeps)
                checks.append(_entity_reference_parity(perf_sensor))
            differences = [
                x for c in checks for x in c.pop("direction_differences_deg")
            ]
            reference_quality = dict(
                observations_compared=len(checks) * args.perf_envs,
                count_agreement=sum(c["count_matches"] for c in checks)
                / (len(checks) * args.perf_envs),
                missing_events=sum(c["missing_events"] for c in checks),
                extra_events=sum(c["extra_events"] for c in checks),
                max_retained_direction_difference_deg=max(differences, default=0.0),
                retained_direction_difference_p95_deg=float(
                    np.percentile(differences, 95)
                )
                if differences
                else 0.0,
                checks=checks,
            )
            reference_quality["passed"] = (
                reference_quality["count_agreement"] >= 0.97
                and reference_quality["retained_direction_difference_p95_deg"] <= 5.0
            )
        evidence = {
            "status": "measured",
            "phase": "quality_and_reset",
            "gpu": gpu_name,
            "scalar_reference_parity": reference_parity,
            "multisource_planar_and_3d": True,
            "multisource_masks_capacity_and_partial_reset": True,
            "multisource_two_environment_update_ms": multi_compute_ms,
            "multisource_compute_device": (
                "CPU WPE/group-sparse covariance; CUDA tensor projection"
            ),
            "reference_activity_and_doa": True,
            "reference_warmup_and_silence": True,
            "performance_role": (
                "native_geometry_and_cuda_perception"
                if geometry_config
                else "active_cuda_free_field_waveforms_and_perception"
            ),
            "geometry_indoor": args.geometry_indoor,
            "geometry_combined": args.geometry_combined,
            "geometry_screen": screen_geometry,
            "source_gain_db": 6.0 if screen_geometry else 0.0,
            "partial_reset": False,
            "perf_envs": args.perf_envs,
            "perf_sources": args.perf_sources,
            "perf_layout": args.perf_layout,
            "perf_steps": args.perf_steps,
            "perf_substeps": args.perf_substeps,
            "localization_context_s": args.localization_context_s,
            "localization_dereverberation": not args.no_localization_wpe,
            "simulated_acquisition_hz": 10 * args.perf_substeps,
            "mean_ms_per_step": mean_ms,
            "warmup_ms": warmup_ms,
            "preparation_ms": preparation_ms,
            "received_pcm_peak": pcm_peak,
            "process_cpu_percent": cpu_seconds / (sum(step_ms) / 1000) * 100,
            "process_peak_rss_mib": rss_peak_mib,
            "reserved_vram_mib": torch.cuda.memory_reserved() / 2**20,
            "p95_ms_per_step": sorted(step_ms)[math.ceil(0.95 * len(step_ms)) - 1],
            "step_ms": step_ms,
            "profile_stages": stages,
            "entity_quality": quality,
            "entity_reference_parity": reference_quality,
            "quality_gate": (
                "reference_preservation" if args.perf_reference_check else "nominal"
            ),
            "input_randomization": (
                "bounded screen fixture with matched sources"
                if args.geometry_combined
                else "seed 72; 360-degree azimuth and 1.5-3 m range; "
                "raised/tetra elevation in [-30, 30] degrees"
            ),
            "peak_allocated_mib": peak_allocated_mib,
            "simulated_seconds_per_wall_second": 100.0 / mean_ms,
            "aggregate_env_updates_per_wall_second": args.perf_envs * 1000 / mean_ms,
            "aggregate_env_seconds_per_wall_second": args.perf_envs * 100 / mean_ms,
            "simulated_audio_hz": 10,
            "entity_observation_fraction": float(
                perf_sensor.data.observation_mask.any(dim=1).float().mean()
            ),
            "budget_ms_per_step": args.perf_budget_ms,
        }
        _write_evidence(args.out, evidence)
        if reference_quality is not None and not reference_quality["passed"]:
            raise RuntimeError(f"Reference preservation failed: {reference_quality}")
        if reference_quality is None and quality["complete_sets_within_20deg"] < 0.95:
            raise RuntimeError(f"Nominal free-field event-set gate failed: {quality}")
        sample_clock = perf_sensor._audio_time.clone()
        untouched = perf_sensor._entity_backend.perception.history[0].clone()
        untouched_observations = {
            name: getattr(perf_sensor.data, name)[0].clone()
            for name in perf_sensor.data.__dataclass_fields__
        }
        torch.cuda.synchronize()
        reset_started = time.perf_counter()
        reset_index = 1 if args.perf_envs > 1 else 0
        perf_sensor.reset([reset_index])
        torch.cuda.synchronize()
        evidence["single_environment_reset_ms"] = (
            time.perf_counter() - reset_started
        ) * 1000
        if perf_sensor.data.observation_mask[reset_index].any():
            raise RuntimeError("Entity reset retained old observations.")
        if args.perf_envs > 1:
            torch.testing.assert_close(perf_sensor._audio_time[0], sample_clock[0])
            torch.testing.assert_close(
                perf_sensor._entity_backend.perception.history[0], untouched
            )
            for name, expected in untouched_observations.items():
                torch.testing.assert_close(getattr(perf_sensor.data, name)[0], expected)
        if args.geometry_combined:
            _advance_audio(perf_sensor, args.perf_substeps)
            evidence["combined_isolation"] = _combined_isolation(perf_sensor)

        evidence.update(status="passed", phase="complete", partial_reset=True)
        _write_evidence(args.out, evidence)
        print(json.dumps(evidence, sort_keys=True))
        return 0
    except BaseException as exc:  # noqa: BLE001 - preserve gate diagnostics.
        gate_exit_code = 1
        evidence.update(
            {
                "status": "blocked",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
        _write_evidence(args.out, evidence)
        if isinstance(exc, KeyboardInterrupt):
            raise
        if isinstance(exc, SystemExit) and exc.code in (None, 0):
            raise RuntimeError("Isaac Lab exited before completing the gate.") from exc
        raise
    finally:
        if "perf_sensor" in locals() and hasattr(perf_sensor._entity_backend, "close"):
            perf_sensor._entity_backend.close()
        for session in acoustic_sessions:
            session.close()
        if simulation_context is not None:
            with suppress(Exception):
                simulation_context.stop()
            with suppress(Exception):
                simulation_context.clear_instance()
        simulation_app.close(exit_code=gate_exit_code)


def _advance_audio(sensor, substeps):
    """Advance 100 ms of audio; physics and policy learning are not timed here."""
    for step in range(substeps):
        sensor.update(0.1 / substeps, force_recompute=step == substeps - 1)


def _entity_reference_parity(sensor):
    """Untimed scalar check on identical PCM, preserving existing false events."""
    import numpy as np

    from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
    from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer

    backend = sensor._entity_backend
    history = backend.perception.history.cpu().numpy()
    samples = history[:, :, -12000:]
    positions = backend.binding.static.mic_offsets_local.cpu().numpy()
    data = sensor.data
    localizer = MaintainedEventLocalizer(
        context_duration_s=sensor.cfg.localization_context_s,
        dereverberation_enabled=sensor.cfg.localization_dereverberation,
    )
    counts, matches, errors = [], [], []
    missing = extra = 0
    for row, values in enumerate(samples):
        detector = AuditokActivityDetector(
            energy_threshold_dbfs=sensor.cfg.energy_threshold_dbfs
        )
        width = backend.perception.window_samples
        for start in range(0, history.shape[-1], width):
            decision = detector.detect(history[row, :, start : start + width], 16000)
        if bool(backend.perception.active[row]) != decision.active:
            raise RuntimeError("Scalar/CUDA activity differs on the same PCM.")
        events = (
            localizer.localize(values, positions, 16000)[0] if decision.active else ()
        )
        events = sorted(
            events,
            key=lambda event: (
                event.estimated_bearing_deg,
                event.estimated_elevation_deg or 0,
            ),
        )
        counts.append(len(events))
        valid = data.observation_mask[row]
        observed_count = int(valid.sum() + data.observations_truncated[row])
        matches.append(observed_count == len(events))
        missing += max(0, len(events) - observed_count)
        extra += max(0, observed_count - len(events))
        expected = events[: data.observation_mask.shape[1]]
        if len(expected) != int(valid.sum()):
            continue
        actual = np.radians(
            np.stack(
                [
                    data.bearing_deg[row, valid].cpu().numpy(),
                    data.elevation_deg[row, valid].cpu().numpy(),
                ],
                axis=-1,
            )
        )
        for (azimuth, elevation), event in zip(actual, expected, strict=True):
            ref_az, ref_el = np.radians(
                [event.estimated_bearing_deg, event.estimated_elevation_deg or 0]
            )
            cosine = np.cos(elevation) * np.cos(ref_el) * np.cos(
                azimuth - ref_az
            ) + np.sin(elevation) * np.sin(ref_el)
            errors.append(float(np.degrees(np.arccos(np.clip(cosine, -1, 1)))))
    maximum_error = max(errors, default=0)
    p95_error = float(np.percentile(errors, 95)) if errors else 0.0
    count_agreement = sum(matches) / len(samples)
    return {
        "environments": len(samples),
        "missing_events": missing,
        "extra_events": extra,
        "direction_differences_deg": errors,
        "count_matches": sum(matches),
        "count_agreement": count_agreement,
        "scalar_count_distribution": np.bincount(counts).tolist(),
        "max_retained_direction_difference_deg": maximum_error,
        "retained_direction_difference_p95_deg": p95_error,
        "direction_p95_tolerance_deg": 5.0,
        "passed": count_agreement >= 0.97 and p95_error <= 5.0,
    }


def _entity_quality(torch, sensor, scene, sources):
    """Evaluate nominal observed sets; scene truth never enters perception."""
    names = ("speaker", "second_speaker")[:sources]
    positions = torch.stack(
        [scene[name].data.root_state_w[:, :3] for name in names], dim=1
    )
    # This fixture mounts the array at the robot origin with identity rotation.
    receiver = scene["robot"].data.root_state_w[:, None, :3]
    expected = torch.nn.functional.normalize(positions - receiver, dim=-1)
    observed = sensor.data
    az, el = torch.deg2rad(observed.bearing_deg), torch.deg2rad(observed.elevation_deg)
    vectors = torch.stack(
        [torch.cos(az) * torch.cos(el), torch.sin(az) * torch.cos(el), torch.sin(el)],
        dim=-1,
    )
    difference = torch.rad2deg(
        torch.acos((vectors @ expected.transpose(-1, -2)).clamp(-1, 1))
    )
    valid = observed.observation_mask & observed.bearing_deg_mask
    difference = difference.masked_fill(~valid[..., None], torch.inf)
    errors = difference.amin(dim=1)
    counts = observed.observation_mask.sum(dim=1)
    # For one or two sources, covering both sides guarantees a distinct match
    # for every source. A single estimate between two nearby emitters cannot pass.
    within = difference <= 20
    complete = (
        (counts == sources)
        & within.any(dim=1).all(dim=1)
        & (within.any(dim=2).sum(dim=1) == sources)
    )
    finite = errors[torch.isfinite(errors)]
    return {
        "complete_sets_within_20deg": float(complete.float().mean()),
        "observed_count_distribution": torch.bincount(counts, minlength=4).tolist(),
        "nearest_direction_p95_deg": float(torch.quantile(finite, 0.95))
        if finite.numel()
        else None,
    }


def _combined_isolation(sensor):
    """Replay native PCM independently and test CUDA observations beside loud PCM."""
    import numpy as np
    import torch

    from isaac_audio_sensors.core.types import AudioTimeWindow
    from isaac_audio_sensors.isaac.acoustic_scene import GeometryAcoustics
    from isaac_audio_sensors.lab._torch_perception import TorchPerception

    backend = sensor._entity_backend
    snapshots = backend.snapshots()
    errors = []
    # Reversed evaluation order, including the independently restarted environment.
    for i in reversed(range(len(snapshots))):
        producer = backend.producers[i]
        assert producer.nlos and producer.diffuse_fields
        assert any(
            "selected" in states
            for stream in producer.streams.values()
            for states in stream["nlos"].states.values()
        )
        assert next(iter(producer.diffuse_fields.values())).diagnostics["modes"] > 0
        count = int(backend.cursor[i])
        reference = GeometryAcoustics(
            acoustic_scene=producer.session,
            geometry_config=producer.config,
            effects=producer.effects,
            speed_of_sound_mps=producer.speed,
        )
        try:
            block = reference.propagate(
                snapshots[i],
                "array",
                AudioTimeWindow(
                    start_time_s=0,
                    end_time_s=count / backend.rate,
                    frame_index=0,
                ),
            )
            size = min(count, backend.perception.history.shape[-1])
            actual = backend.perception.history[i, :, -size:].cpu().numpy()
            expected = block.samples[:, -size:]
            errors.append(float(np.max(abs(actual - expected))))
            np.testing.assert_allclose(actual, expected, atol=2e-7, rtol=2e-6)
        finally:
            reference.close()

    quiet = backend.perception.history[0:1, :, -12000:].clone()
    positions = backend.binding.static.mic_offsets_local.cpu().numpy()
    expected = None
    for quiet_index in (None, 0, 1):
        values = (
            quiet
            if quiet_index is None
            else torch.cat(
                (quiet, quiet * 1000) if quiet_index == 0 else (quiet * 1000, quiet)
            )
        )
        perception = TorchPerception(
            num_envs=len(values),
            positions=positions,
            threshold_dbfs=sensor.cfg.energy_threshold_dbfs,
            doa_enabled=True,
            max_observations=sensor.cfg.max_observations,
            max_doa_candidates=sensor.cfg.max_doa_candidates,
            device=backend.device,
            localization_context_s=sensor.cfg.localization_context_s,
            localization_dereverberation=sensor.cfg.localization_dereverberation,
        )
        ids = torch.arange(len(values), device=backend.device)
        perception.ingest(ids, values, torch.full_like(ids, values.shape[-1]))
        observations = perception.observations(ids)
        row = quiet_index or 0
        if expected is None:
            assert observations.observation_mask.any()
            expected = {
                name: getattr(observations, name)[0].clone()
                for name in observations.__dataclass_fields__
            }
        for name, value in expected.items():
            torch.testing.assert_close(getattr(observations, name)[row], value)
        if quiet_index is not None:
            perception.reset(ids[1 - row : 2 - row])
            after = perception.observations(ids[row : row + 1])
            for name, value in expected.items():
                torch.testing.assert_close(getattr(after, name)[0], value)
    return dict(
        reversed_native_replay_max_abs=errors,
        partial_reset_continuation=True,
        cuda_solo_reordered_loud_neighbor_db=60,
    )


def _geometry_sessions(count, *, indoor, combined=False):
    import omni.usd
    from pxr import Sdf, UsdGeom

    from isaac_audio_sensors.isaac.acoustic_scene import AcousticSceneSession

    stage = omni.usd.get_context().get_stage()
    sessions = []
    for env in range(count):
        root = f"/World/perf/env_{env}/Room"
        if combined:
            for name, position, scale in (
                ("Floor", (0, 0, -0.05), (6, 6, 0.1)),
                ("Screen", (0, 0, 1.5), (0.02, 1.2, 3)),
                ("RearWall", (0, 2, 1.5), (6, 0.02, 3)),
            ):
                cube = UsdGeom.Cube.Define(stage, f"{root}/{name}")
                cube.CreateSizeAttr(1.0)
                cube.AddTranslateOp().Set(position)
                cube.AddScaleOp().Set(scale)
                cube.GetPrim().CreateAttribute(
                    "ias:absorption", Sdf.ValueTypeNames.Float
                ).Set(0.4)
                cube.GetPrim().CreateAttribute(
                    "ias:scattering", Sdf.ValueTypeNames.Float
                ).Set(0.35)
        elif indoor:
            surfaces = [
                [(-5, -5, -2), (-5, 5, -2), (5, 5, -2), (5, -5, -2)],
                [(-5, -5, 4), (5, -5, 4), (5, 5, 4), (-5, 5, 4)],
                [(-5, -5, -2), (-5, -5, 4), (-5, 5, 4), (-5, 5, -2)],
                [(5, -5, -2), (5, 5, -2), (5, 5, 4), (5, -5, 4)],
                [(-5, -5, -2), (5, -5, -2), (5, -5, 4), (-5, -5, 4)],
                [(-5, 5, -2), (-5, 5, 4), (5, 5, 4), (5, 5, -2)],
            ]
            for i, points in enumerate(surfaces):
                mesh = UsdGeom.Mesh.Define(stage, f"{root}/Wall{i}")
                mesh.GetSubdivisionSchemeAttr().Set("none")
                mesh.GetPointsAttr().Set(points)
                mesh.GetFaceVertexCountsAttr().Set([4])
                mesh.GetFaceVertexIndicesAttr().Set([0, 1, 2, 3])
                mesh.GetPrim().CreateAttribute(
                    "ias:absorption", Sdf.ValueTypeNames.Double
                ).Set(0.4)
                mesh.GetPrim().CreateAttribute(
                    "ias:scattering", Sdf.ValueTypeNames.Double
                ).Set(0.0)
        else:
            marker = UsdGeom.Cube.Define(stage, f"{root}/Remote")
            marker.AddTranslateOp().Set((1000, 1000, -1000))
        sessions.append(AcousticSceneSession(stage, roots=(root,)))
    return sessions


def _write_evidence(path: Path, evidence: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")


def _assert_same(torch, actual, expected) -> None:
    for name in actual.__dataclass_fields__:
        torch.testing.assert_close(
            getattr(actual, name),
            getattr(expected, name),
            equal_nan=True,
            msg=name,
        )


def _create_env_prims(sim_utils, root: str, count: int) -> None:
    sim_utils.create_prim(root, "Xform")
    for env_id in range(count):
        sim_utils.create_prim(f"{root}/env_{env_id}", "Xform")


def _entity_scene(torch, robot_positions, source_positions):
    def entity(positions):
        state = torch.zeros((len(positions), 13), dtype=torch.float32, device="cuda:0")
        state[:, :3] = torch.tensor(positions, dtype=torch.float32, device="cuda:0")
        state[:, 3] = 1.0
        return SimpleNamespace(data=SimpleNamespace(root_state_w=state))

    class Scene(dict):
        pass

    return Scene(robot=entity(robot_positions), speaker=entity(source_positions))


def _reference_scenes():
    from isaac_audio_sensors.core.acoustics import free_field_environment
    from isaac_audio_sensors.core.microphone_array import create_microphone_array
    from isaac_audio_sensors.core.types import AudioSceneSnapshot, AudioSourceSpec

    arrays = tuple(
        create_microphone_array(
            array_id=f"array_{env_id}",
            prim_path=f"/World/array_{env_id}",
            layout_name="quad_front",
        )
        for env_id in range(2)
    )
    positions = ((4.0, 0.0, 0.0), (0.0, 4.0, 0.0))
    snapshots = tuple(
        AudioSceneSnapshot(
            stage_id=f"reference_{env_id}",
            arrays=(arrays[env_id],),
            sources=(
                AudioSourceSpec(
                    source_id="speaker",
                    prim_path=f"/World/speaker_{env_id}",
                    class_label="Sound",
                    audio_asset_path="generated://impulse",
                    position_world=positions[env_id],
                    orientation_world_quat=(0.0, 0.0, 0.0, 1.0),
                    start_time_s=0.0,
                    duration_s=1.0,
                    gain_db=0.0,
                ),
            ),
            environment=free_field_environment(
                environment_id=f"reference_{env_id}_free_field"
            ),
        )
        for env_id in range(2)
    )
    return tuple(array.array_id for array in arrays), snapshots


def _assert_contract(data, *, num_envs: int, max_observations: int) -> None:
    import torch

    from isaac_audio_sensors.lab import AudioArraySensorData

    expected = AudioArraySensorData.allocate(
        num_envs=num_envs, max_observations=max_observations, device="cuda:0"
    )
    for name in expected.__dataclass_fields__:
        value = getattr(data, name)
        template = getattr(expected, name)
        if value.shape != template.shape or value.dtype != template.dtype:
            raise RuntimeError(f"Invalid {name} contract.")
        if value.device != template.device:
            raise RuntimeError(f"{name} is not on the sensor CUDA device.")
        if not torch.isfinite(value).all():
            raise RuntimeError(f"{name} contains non-finite policy input.")
        if name.endswith("_mask") or name.endswith("_truncated"):
            continue
        if value[~getattr(data, name + "_mask")].any():
            raise RuntimeError(f"{name} contains nonzero padding.")


if __name__ == "__main__":
    raise SystemExit(main())
