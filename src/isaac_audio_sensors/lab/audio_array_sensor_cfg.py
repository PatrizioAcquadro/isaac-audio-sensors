"""Isaac Lab audio sensor configuration."""

from __future__ import annotations

import math
from numbers import Real

from isaaclab.sensors import SensorBaseCfg
from isaaclab.utils.configclass import configclass

from isaac_audio_sensors.core.backends.base import registered_backend_ids
from isaac_audio_sensors.core.constants import DEFAULT_SPEED_OF_SOUND_MPS
from isaac_audio_sensors.core.effects import EffectsConfig
from isaac_audio_sensors.core.plugins.multisource import validate_localization
from isaac_audio_sensors.lab.audio_array_sensor import AudioArraySensor
from isaac_audio_sensors.lab.audio_array_sensor_data import _validate_capacity


@configclass
class AudioArraySensorCfg(SensorBaseCfg):
    """Configuration for fixed-shape Isaac Lab audio observations."""

    class_type: type[AudioArraySensor] = AudioArraySensor
    backend: str = "analytic_acoustics"
    geometry_config: object | None = None
    max_observations: int = 1
    max_doa_candidates: int = 2
    energy_threshold_dbfs: float | None = None
    doa_enabled: bool = False
    localization_context_s: float = 0.75
    localization_dereverberation: bool = True
    localization_spatial_coherence: float | None = None
    speed_of_sound_mps: float = DEFAULT_SPEED_OF_SOUND_MPS
    analytic_max_order: int = 0
    analytic_air_absorption: bool = False
    analytic_ray_tracing: bool = False
    effects: EffectsConfig = EffectsConfig()
    localization_peak_contrast: bool = False
    localization_dynamic: bool = False
    localization_adaptive: bool = False
    audio_history_samples: int = 0
    localization_yaw_compensation: bool = False
    geometry_workers: int = 0

    def validate_config(self) -> None:
        if not str(self.prim_path).strip():
            raise ValueError("prim_path must be non-empty.")
        if not math.isfinite(float(self.update_period)) or self.update_period < 0.0:
            raise ValueError("update_period must be finite and non-negative.")
        if self.backend not in registered_backend_ids():
            raise ValueError(f"Unknown backend {self.backend!r}.")
        _validate_capacity(self.geometry_workers, "geometry_workers")
        if self.geometry_workers and self.backend != "geometry_acoustics":
            raise ValueError("geometry_workers requires geometry_acoustics.")
        _validate_capacity(self.max_observations, "max_observations")
        _validate_capacity(self.max_doa_candidates, "max_doa_candidates")
        _validate_capacity(self.audio_history_samples, "audio_history_samples")
        if self.audio_history_samples > 16000:
            raise ValueError("audio_history_samples cannot exceed 16000 (one second).")
        if self.energy_threshold_dbfs is not None:
            if isinstance(self.energy_threshold_dbfs, bool) or not isinstance(
                self.energy_threshold_dbfs, Real
            ):
                raise TypeError("energy_threshold_dbfs must be a real number.")
            if not math.isfinite(float(self.energy_threshold_dbfs)):
                raise ValueError("energy_threshold_dbfs must be finite.")
        if not isinstance(self.doa_enabled, bool):
            raise TypeError("doa_enabled must be a boolean.")
        validate_localization(
            self.localization_context_s,
            self.localization_dereverberation,
            self.localization_spatial_coherence,
            peak_contrast=self.localization_peak_contrast,
            dynamic=self.localization_dynamic,
            adaptive=self.localization_adaptive,
        )
        if not isinstance(self.localization_yaw_compensation, bool):
            raise TypeError("localization_yaw_compensation must be a boolean.")
        if self.localization_yaw_compensation and not self.localization_adaptive:
            raise ValueError("Yaw compensation requires adaptive localization.")
        if self.localization_adaptive and not self.doa_enabled:
            raise ValueError("Adaptive localization requires DOA.")
        if (
            not math.isfinite(float(self.speed_of_sound_mps))
            or self.speed_of_sound_mps <= 0.0
        ):
            raise ValueError("speed_of_sound_mps must be positive and finite.")
        if (
            isinstance(self.analytic_max_order, bool)
            or not isinstance(self.analytic_max_order, int)
            or self.analytic_max_order < 0
        ):
            raise ValueError("analytic_max_order must be a non-negative integer.")
        if not isinstance(self.analytic_air_absorption, bool):
            raise TypeError("analytic_air_absorption must be a boolean.")
        if not isinstance(self.analytic_ray_tracing, bool):
            raise TypeError("analytic_ray_tracing must be a boolean.")
        if not isinstance(self.effects, EffectsConfig):
            raise TypeError("effects must be an EffectsConfig.")
        if self.debug_vis:
            raise NotImplementedError(
                "AudioArraySensor has no debug visualization implementation."
            )
