"""Fixed-shape Isaac Lab audio array sensor."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

import torch
import warp as wp
from isaaclab.sensors import SensorBase

from isaac_audio_sensors.core.effects import EffectsConfig
from isaac_audio_sensors.core.types import AudioSceneSnapshot
from isaac_audio_sensors.lab.audio_array_sensor_data import AudioArraySensorData
from isaac_audio_sensors.lab.entity_binding import EntityBinding, EntityBindingCfg
from isaac_audio_sensors.lab.reference_backend import ReferenceBackend
from isaac_audio_sensors.lab.waveform import AudioBatch, AudioReader, _AudioHistory

if TYPE_CHECKING:
    from isaac_audio_sensors.core.types import AudioSensorFrame, MicrophoneSignalBlock
    from isaac_audio_sensors.lab.audio_array_sensor_cfg import AudioArraySensorCfg


class AudioArraySensor(SensorBase):
    """Convert entity tensors or pure snapshots into batched RL observations."""

    def __init__(self, cfg: AudioArraySensorCfg) -> None:
        self._history: _AudioHistory | None = None
        self._data: AudioArraySensorData | None = None
        self._entity_binding: EntityBinding | None = None
        self._deferred_binding: tuple[object, EntityBindingCfg] | None = None
        self._entity_backend = None
        self._acoustic_scenes = None
        self._reference_backend: ReferenceBackend | None = None
        self._audio_time: torch.Tensor | None = None
        self._audio_last_update: torch.Tensor | None = None
        self._audio_compensation: torch.Tensor | None = None
        super().__init__(cfg)

    @property
    def data(self) -> AudioArraySensorData:
        if not self.is_initialized or self._data is None:
            raise RuntimeError("AudioArraySensor is not initialized.")
        self._update_outdated_buffers()
        return self._data

    def _require_history(self) -> _AudioHistory:
        if not self.is_initialized:
            raise RuntimeError("AudioArraySensor is not initialized.")
        if self._history is None:
            raise RuntimeError("Set audio_history_samples > 0 before binding entities.")
        return self._history

    def read_audio(self, max_samples: int | None = None) -> AudioBatch:
        """Snapshot recent received samples without polling observations."""
        return self._require_history().read(max_samples)

    def audio_reader(self) -> AudioReader:
        """Subscribe to new audio starting at the current acquisition endpoint."""
        return AudioReader(self._require_history())

    def recording_frame(
        self, env_id: int, *, frame_index: int, expected_start_sample: int
    ) -> tuple[AudioSensorFrame, MicrophoneSignalBlock]:
        """Copy a current observation window to the host for SessionRecorder.

        Supply the next expected episode sample (zero at reset). Cached,
        missing, skipped and overwritten windows raise instead of padding.
        """
        from isaac_audio_sensors.lab._recording import recording_frame

        return recording_frame(self, env_id, frame_index, expected_start_sample)

    def update(self, dt: float, force_recompute: bool = False) -> None:
        """Advance a double-precision episode clock; reads consume only past audio."""
        if not math.isfinite(dt) or dt < 0:
            raise ValueError("dt must be finite and non-negative.")
        if not self.is_initialized:
            return
        assert self._audio_time is not None
        assert self._audio_last_update is not None
        increment = dt - self._audio_compensation
        updated = self._audio_time + increment
        self._audio_compensation.copy_((updated - self._audio_time) - increment)
        self._audio_time.copy_(updated)
        if self._entity_backend is not None:
            invalidated = self._entity_backend.acquire(self._audio_time)
            if invalidated is not None:
                # A break can precede the next scheduled policy read.
                self._data.reset(invalidated)
        super().update(dt, force_recompute=False)
        elapsed = self._audio_time - self._audio_last_update
        due = (elapsed > 0) & (elapsed + 1e-9 >= float(self.cfg.update_period))
        if force_recompute:
            due = elapsed > 0
        wp.to_torch(self._is_outdated).copy_(due)
        if force_recompute:
            self._update_outdated_buffers()

    def bind_entities(
        self, scene: object, cfg: EntityBindingCfg, *, acoustic_scenes=None
    ) -> AudioArraySensor:
        """Bind the batched entity/tensor execution path."""

        if self.is_initialized:
            raise RuntimeError(
                "Bind AudioArraySensor before simulation initialization."
            )
        if self.cfg.energy_threshold_dbfs is None:
            raise ValueError("energy_threshold_dbfs is required by the entity binding.")
        # Lab assets create their state views at physics initialization.
        # Already available tensor scenes still receive immediate validation.
        names = [cfg.robot_entity_name, *(s.entity_name for s in cfg.source_entities)]
        defer = any(
            getattr(scene[name], "is_initialized", True) is False for name in names
        )
        self._deferred_binding = (scene, cfg) if defer else None
        self._entity_binding = None if defer else EntityBinding(scene, cfg)
        self._acoustic_scenes = acoustic_scenes
        self._reference_backend = None
        self._validate_bound_runtime()
        return self

    def bind_reference(
        self,
        snapshots: Sequence[AudioSceneSnapshot],
        array_ids: Sequence[str],
    ) -> AudioArraySensor:
        """Bind the scalar core backend to pure snapshots."""

        if self.is_initialized:
            raise RuntimeError(
                "Bind AudioArraySensor before simulation initialization."
            )
        if self.cfg.energy_threshold_dbfs is None:
            raise ValueError(
                "energy_threshold_dbfs is required by the reference binding."
            )
        if self.cfg.localization_yaw_compensation:
            raise ValueError("Yaw compensation requires bind_entities().")
        if self.cfg.audio_history_samples:
            raise ValueError(
                "Live audio requires bind_entities(). The scalar reference renders "
                "on observation reads. Use Core simulate_frame() for scalar PCM."
            )
        self._reference_backend = ReferenceBackend(
            backend_id=self.cfg.backend,
            speed_of_sound_mps=float(self.cfg.speed_of_sound_mps),
            analytic_max_order=int(self.cfg.analytic_max_order),
            analytic_air_absorption=bool(self.cfg.analytic_air_absorption),
            analytic_ray_tracing=bool(self.cfg.analytic_ray_tracing),
            max_observations=self.cfg.max_observations,
            max_doa_candidates=self.cfg.max_doa_candidates,
            energy_threshold_dbfs=float(self.cfg.energy_threshold_dbfs),
            doa_enabled=bool(self.cfg.doa_enabled),
            localization_context_s=self.cfg.localization_context_s,
            localization_dereverberation=self.cfg.localization_dereverberation,
            localization_spatial_coherence=self.cfg.localization_spatial_coherence,
            localization_peak_contrast=self.cfg.localization_peak_contrast,
            localization_dynamic=self.cfg.localization_dynamic,
            localization_adaptive=self.cfg.localization_adaptive,
            effects=self.cfg.effects,
            snapshots=snapshots,
            array_ids=array_ids,
        )
        self._entity_binding = None
        self._deferred_binding = None
        self._entity_backend = None
        self._validate_bound_runtime()
        return self

    def reset(
        self,
        env_ids: Sequence[int] | None = None,
        env_mask: wp.array | None = None,
    ) -> None:
        mask = self._resolve_indices_and_mask(env_ids, env_mask)
        super().reset(env_mask=mask)
        mask_torch = wp.to_torch(mask)
        if self._data is not None:
            self._data.reset(mask_torch)
        if self._audio_time is not None:
            self._audio_time[mask_torch] = 0
            self._audio_last_update[mask_torch] = 0
            self._audio_compensation[mask_torch] = 0
        if self._entity_backend is not None:
            ids = torch.nonzero(mask_torch).flatten()
            if self._history is not None:
                self._history.reset(ids)
            self._entity_backend.reset(ids)
        if self._reference_backend is not None:
            env_ids_torch = torch.nonzero(
                mask_torch,
                as_tuple=False,
            ).squeeze(-1)
            self._reference_backend.reset(env_ids_torch)

    def _invalidate_initialize_callback(self, event):
        if hasattr(self._entity_backend, "close"):
            self._entity_backend.close()
        self._entity_backend = None
        self._history = None
        super()._invalidate_initialize_callback(event)

    def _initialize_impl(self) -> None:
        super()._initialize_impl()
        if self._deferred_binding is not None:
            self._entity_binding = EntityBinding(*self._deferred_binding)
        self._validate_bound_runtime(runtime_ready=True)
        self._data = AudioArraySensorData.allocate(
            num_envs=self._num_envs,
            max_observations=self.cfg.max_observations,
            max_doa_candidates=self.cfg.max_doa_candidates,
            device=self.device,
        )
        self._audio_time = torch.zeros(
            self._num_envs, dtype=torch.float64, device=self.device
        )
        self._audio_last_update = torch.zeros_like(self._audio_time)
        self._audio_compensation = torch.zeros_like(self._audio_time)
        if self._entity_binding is not None:
            from isaac_audio_sensors.lab._entity_audio import EntityAudioBackend

            if self.cfg.backend == "geometry_acoustics":
                from isaac_audio_sensors.lab._geometry_audio import GeometryEntityAudio

                self._entity_backend = GeometryEntityAudio(
                    self._entity_binding, self.cfg, self._acoustic_scenes
                )
            else:
                self._entity_backend = EntityAudioBackend(
                    self._entity_binding, self.cfg
                )

            if self.cfg.audio_history_samples:
                self._history = _AudioHistory(
                    self._entity_backend, self.cfg.audio_history_samples
                )

    def _update_buffers_impl(self, env_mask: wp.array) -> None:
        if self._data is None:
            raise RuntimeError("AudioArraySensor buffers are not initialized.")
        env_ids = torch.nonzero(wp.to_torch(env_mask), as_tuple=False).squeeze(-1)
        if env_ids.numel() == 0:
            return
        assert self._audio_time is not None
        timestamps = self._audio_time.index_select(0, env_ids)
        if self._entity_binding is not None:
            assert self._entity_backend is not None
            observations = self._entity_backend.observations(env_ids)
        else:
            assert self._reference_backend is not None
            observations = self._reference_backend.observations(
                env_ids=env_ids,
                timestamps_s=timestamps,
                update_period=float(self.cfg.update_period),
                device=self.device,
            )
        self._data.write(env_ids, observations)
        self._audio_last_update[env_ids] = timestamps

    @property
    def processing_status(self) -> dict[str, object]:
        """Timing and acoustic availability diagnostics, separate from policy data."""
        if self._audio_time is None:
            raise RuntimeError("AudioArraySensor is not initialized.")
        result = {
            "elapsed_s": self._audio_time.clone(),
            "last_processed_s": self._audio_last_update.clone(),
            "path": (
                "native_geometry_cuda_perception"
                if self.cfg.backend == "geometry_acoustics"
                else "cuda_free_field"
            )
            if self._entity_backend is not None
            else "scalar",
        }
        if self._entity_backend is not None:
            p = self._entity_backend.perception
            cursor = self._entity_backend.cursor
            segment = cursor - p.samples
            result.update(
                acquired_samples=cursor.clone(),
                acquisition_fault=self._entity_backend.fault.clone(),
                channel_validity=p.channel_validity & (p.samples > 0)[:, None],
                observation_start_sample=segment + p.window_start,
                observation_end_sample=segment + p.last_processed,
                observation_valid=p.last_processed > p.window_start,
                context_samples=p.samples.clamp(
                    max=p.localizer.context_samples if p.localizer else 12000
                ).clone(),
                activity_detected=p.active.clone(),
                localization_dynamic=bool(
                    p.localizer and (p.adaptive or p.localizer.dynamic)
                ),
                localization_adaptive=p.adaptive,
                localization_yaw_compensation=p.yaw_history is not None,
                discontinuity=p.discontinuity.clone(),
                discontinuity_count=self._entity_backend.discontinuity_count.clone(),
            )
            if hasattr(self._entity_backend, "channel_clipping"):
                result["channel_clipping"] = tuple(
                    self._entity_backend.channel_clipping
                )
        elif self._reference_backend is not None:
            from copy import deepcopy

            result["perception"] = deepcopy(self._reference_backend.processing_status)
        return result

    def _validate_bound_runtime(self, *, runtime_ready: bool = False) -> None:
        if self._entity_binding is None and self._reference_backend is None:
            if runtime_ready or self.is_initialized:
                raise RuntimeError(
                    "Call bind_entities() or bind_reference() before initialization."
                )
            return
        if self._entity_binding is not None:
            if self.cfg.backend == "geometry_acoustics":
                if self.cfg.geometry_config is None or self._acoustic_scenes is None:
                    raise ValueError(
                        "Geometry binding requires geometry_config and acoustic_scenes."
                    )
                if len(self._acoustic_scenes) != self._entity_binding.num_envs:
                    raise ValueError(
                        "Provide one isolated acoustic scene per environment."
                    )
                if len({id(s) for s in self._acoustic_scenes}) != len(
                    self._acoustic_scenes
                ):
                    raise ValueError(
                        "Geometry environments must own independent acoustic sessions."
                    )
                owned = set()
                for session in self._acoustic_scenes:
                    session.refresh()
                    geometry = {(id(session.stage), path) for path in session.objects}
                    if owned & geometry:
                        raise ValueError(
                            "Geometry environment sessions overlap acoustic geometry."
                        )
                    owned.update(geometry)
            elif self.cfg.backend != "analytic_acoustics":
                raise ValueError("Entity binding supports only analytic_acoustics.")
            if (
                self.cfg.backend == "analytic_acoustics"
                and self._entity_binding.cfg.environment.kind != "free_field"
            ):
                raise ValueError(
                    "Entity-bound analytic_acoustics supports only an explicit "
                    "free_field environment."
                )
            if (
                self.cfg.backend == "analytic_acoustics"
                and self.cfg.effects != EffectsConfig()
            ):
                raise ValueError("Entity binding requires effects to be disabled.")
            if (
                self.cfg.analytic_max_order != 0
                or self.cfg.analytic_air_absorption
                or self.cfg.analytic_ray_tracing
            ):
                raise ValueError(
                    "Entity-bound free_field analytic_acoustics requires max_order=0 "
                    "with air absorption and ray tracing disabled."
                )
        if runtime_ready or self.is_initialized:
            if self._bound_num_envs() != self._num_envs:
                raise ValueError(
                    f"Binding has {self._bound_num_envs()} environments; "
                    f"SensorBase resolved {self._num_envs}."
                )
            if (
                self._entity_binding is not None
                and self._entity_binding.device != self.device
            ):
                raise ValueError(
                    f"Entity tensors are on {self._entity_binding.device}; "
                    f"sensor is on {self.device}."
                )

    def _bound_num_envs(self) -> int:
        if self._entity_binding is not None:
            return self._entity_binding.num_envs
        if self._reference_backend is not None:
            return self._reference_backend.num_envs
        return 0
