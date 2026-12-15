"""Topology-routed analytic acoustic propagation."""

from __future__ import annotations

import math
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import numpy as np

from isaac_audio_sensors.core.acoustics.environments import (
    world_to_environment_point,
)
from isaac_audio_sensors.core.acoustics.materials import (
    MATERIAL_BAND_CENTERS_HZ,
    resolve_material_coefficients,
)
from isaac_audio_sensors.core.backends._analytic.arrival import (
    ArrivalStream,
    emission_samples,
    moving_pair,
    pair_gain,
    retarded_path,
)
from isaac_audio_sensors.core.backends._analytic.block import assemble_signal_block
from isaac_audio_sensors.core.backends._analytic.preparation import (
    PreparedRoomFrame,
    prepare_room_frame,
)
from isaac_audio_sensors.core.backends._analytic.rendering import (
    BAND_FILTER_HALF_SAMPLES,
    RenderedRoom,
    _apply_band_attenuation,
    apply_room_effects,
    render_room,
)
from isaac_audio_sensors.core.backends._analytic.signals import (
    _scheduled_window_signal,
    convolve_emission,
)
from isaac_audio_sensors.core.constants import DEFAULT_SPEED_OF_SOUND_MPS, EPSILON
from isaac_audio_sensors.core.directivity import (
    DIRECTIVITY_MODE,
    microphone_world_orientation,
    pair_directivity_gain,
)
from isaac_audio_sensors.core.effects.chain import ChannelEffectsChain
from isaac_audio_sensors.core.effects.config import EffectsConfig
from isaac_audio_sensors.core.effects.validation import UnsupportedEffectError
from isaac_audio_sensors.core.exceptions import OptionalDependencyUnavailable
from isaac_audio_sensors.core.math_utils import (
    norm,
    rotate_vector_by_quaternion,
    subtract,
)
from isaac_audio_sensors.core.motion import WindowMotionPlan
from isaac_audio_sensors.core.motion.doppler import source_doppler_factor
from isaac_audio_sensors.core.types import (
    AcousticEnvironmentSpec,
    AudioSceneSnapshot,
    AudioTimeWindow,
    MicrophoneSignalBlock,
)

ANALYTIC_SOLVER_BY_ENVIRONMENT = {
    "free_field": "free_field_direct",
    "half_space": "half_space_image_source",
    "shoebox": "pyroom_shoebox",
    "polygon_prism": "pyroom_polygon_prism",
}
_CORE_SOLVERS = frozenset({"free_field_direct", "half_space_image_source"})
_CORE_PROVIDER = SimpleNamespace(__version__="core")


class AnalyticAcoustics:
    """Deterministic propagation selected from the canonical environment."""

    backend_id = "analytic_acoustics"

    def __init__(
        self,
        *,
        speed_of_sound_mps: float = DEFAULT_SPEED_OF_SOUND_MPS,
        max_order: int = 0,
        air_absorption: bool = False,
        ray_tracing: bool = False,
        effects: EffectsConfig | None = None,
        runtime_profile: str = "waveform_fidelity",
        window_motion: WindowMotionPlan | None = None,
    ) -> None:
        if speed_of_sound_mps <= 0.0 or not math.isfinite(speed_of_sound_mps):
            raise ValueError("speed_of_sound_mps must be positive and finite.")
        if isinstance(max_order, bool) or not isinstance(max_order, int):
            raise TypeError("max_order must be an integer.")
        if max_order < 0:
            raise ValueError("max_order must be non-negative.")
        if not isinstance(air_absorption, bool):
            raise TypeError("air_absorption must be a boolean.")
        if not isinstance(ray_tracing, bool):
            raise TypeError("ray_tracing must be a boolean.")
        self.speed_of_sound_mps = float(speed_of_sound_mps)
        self.max_order = max_order
        self.air_absorption = air_absorption
        self.ray_tracing = ray_tracing
        self.effects = EffectsConfig() if effects is None else effects
        self.runtime_profile = runtime_profile
        self.window_motion = window_motion
        self.effects_chain = ChannelEffectsChain(self.effects)
        self._streams = {}
        self._reset_notice = False

    def reset(self) -> None:
        """Discard all arrival history at an explicit producer reset."""
        self._streams.clear()
        self._reset_notice = True

    @staticmethod
    def is_available() -> bool:
        """The Core direct and half-space solvers are always available."""

        return True

    @staticmethod
    def closed_rooms_available() -> bool:
        """Return whether the optional closed-room provider imports."""

        try:
            _import_pyroomacoustics()
        except ImportError:
            return False
        return True

    def propagate(
        self,
        scene: AudioSceneSnapshot,
        array_id: str,
        time_window: AudioTimeWindow,
    ) -> MicrophoneSignalBlock:
        """Produce the final observed microphone mixture for one time window."""

        prepared, rendered, solver_id = self._render_signal(
            scene,
            array_id,
            time_window,
        )
        return assemble_signal_block(
            prepared,
            rendered,
            backend_id=self.backend_id,
            solver_id=solver_id,
            core_solver=solver_id in _CORE_SOLVERS,
            effects=self.effects,
        )

    def _render_signal(
        self,
        scene: AudioSceneSnapshot,
        array_id: str,
        time_window: AudioTimeWindow,
    ) -> tuple[PreparedRoomFrame, RenderedRoom, str]:
        """Render and effect one mixture without constructing public observations."""

        stream_key = (scene.stage_id, array_id)
        first_use = stream_key not in self._streams
        stream = self._streams.setdefault(stream_key, ArrivalStream())
        scene, discontinuity = stream.prepare(
            scene,
            scene.array_by_id(array_id),
            time_window,
            self.window_motion,
            self.speed_of_sound_mps,
        )
        sensor = scene.array_by_id(array_id)
        environment = scene.environment
        if environment is None:
            raise ValueError(
                "analytic_acoustics requires AudioSceneSnapshot.environment."
            )
        solver_id = self._solver_for(environment)
        self._validate_solver_options(solver_id)
        if solver_id in _CORE_SOLVERS and self.effects.motion.segments_per_window > 1:
            raise UnsupportedEffectError(
                "R8.1 Core analytic solvers do not support "
                "audio.effects.motion.segments_per_window>1."
            )
        provider_factory = (
            (lambda: _CORE_PROVIDER)
            if solver_id in _CORE_SOLVERS
            else _import_pyroomacoustics
        )
        prepared = prepare_room_frame(
            scene,
            sensor,
            time_window,
            backend_id=self.backend_id,
            effects=self.effects,
            runtime_profile=self.runtime_profile,
            max_order=self.max_order,
            air_absorption=self.air_absorption,
            ray_tracing=self.ray_tracing,
            window_motion=self.window_motion,
            import_pyroomacoustics=provider_factory,
            allowed_environment_kinds=tuple(ANALYTIC_SOLVER_BY_ENVIRONMENT),
            per_surface_materials=True,
        )
        original_prepared = prepared
        guard = 0
        if self.effects.channel_response.enabled:
            from isaac_audio_sensors.core.effects.channel_response import (
                response_tap_count,
            )

            guard = response_tap_count(sensor.sample_rate_hz)
            guard += max(
                (
                    int(math.ceil(abs(m.delay_s or 0) * sensor.sample_rate_hz)) + 128
                    for m in (self.effects.channel_response.microphones or {}).values()
                ),
                default=0,
            )
        if any(o.per_mic_band_attenuation_db for o in (scene.occlusion or ())):
            guard += BAND_FILTER_HALF_SAMPLES
        if (
            solver_id == "half_space_image_source"
            and self.max_order
            and isinstance(scene.environment.surfaces[0].absorption, (dict, str))
        ):
            guard += BAND_FILTER_HALF_SAMPLES
        prefix = min(guard, prepared.nominal_window_start_sample)
        if guard:
            prepared = replace(
                prepared,
                time_window=AudioTimeWindow(
                    start_time_s=(prepared.nominal_window_start_sample - prefix)
                    / sensor.sample_rate_hz,
                    end_time_s=(
                        prepared.nominal_window_start_sample
                        + prepared.window_sample_count
                        + guard
                    )
                    / sensor.sample_rate_hz,
                    frame_index=time_window.frame_index,
                ),
                nominal_window_start_sample=prepared.nominal_window_start_sample
                - prefix,
                window_sample_count=prepared.window_sample_count + prefix + guard,
            )
        else:
            prefix = 0
        if solver_id in _CORE_SOLVERS:
            rendered = _render_core(
                prepared,
                speed_of_sound_mps=self.speed_of_sound_mps,
                trajectories=self._streams[(scene.stage_id, array_id)].trajectories,
                force_doppler_diagnostics=(
                    self.effects.motion.derive_velocity_from_poses
                ),
            )
        else:
            rendered = render_room(
                prepared,
                effects=self.effects,
                speed_of_sound_mps=self.speed_of_sound_mps,
                window_motion=self.window_motion,
                split_stems=bool(scene.occlusion),
                trajectories=self._streams[(scene.stage_id, array_id)].trajectories,
                room_cache=stream.rooms,
            )
        apply_room_effects(
            original_prepared,
            rendered,
            effects=self.effects,
            effects_chain=self.effects_chain,
            backend_id=self.backend_id,
            runtime_profile=self.runtime_profile,
            crop_start=prefix,
        )
        if prepared is not original_prepared:
            rendered.scheduled = tuple(
                _scheduled_window_signal(
                    source,
                    time_window=original_prepared.time_window,
                    sample_rate_hz=original_prepared.sample_rate_hz,
                )
                for source in original_prepared.active
            )
        prepared = original_prepared
        stream.tail_duration_s = max(
            (
                len(ir) / sensor.sample_rate_hz
                for row in (rendered.room.rir if rendered.room is not None else [])
                for ir in row
            ),
            default=0.0,
        )
        rendered.discontinuity = discontinuity or (first_use and self._reset_notice)
        return prepared, rendered, solver_id

    def _solver_for(self, environment: AcousticEnvironmentSpec) -> str:
        if environment.kind == "surface_set":
            raise UnsupportedEffectError(
                "analytic_acoustics does not support environment.kind='surface_set' "
                "in R8.3; use GeometryAcoustics when it becomes available."
            )
        try:
            return ANALYTIC_SOLVER_BY_ENVIRONMENT[environment.kind]
        except KeyError as exc:
            raise UnsupportedEffectError(
                f"Unsupported analytic environment topology {environment.kind!r}; "
                "use GeometryAcoustics."
            ) from exc

    def _validate_solver_options(self, solver_id: str) -> None:
        if solver_id == "free_field_direct" and self.max_order != 0:
            raise UnsupportedEffectError(
                "free_field analytic propagation requires max_order=0."
            )
        if solver_id == "half_space_image_source" and self.max_order not in {0, 1}:
            raise UnsupportedEffectError(
                "half_space analytic propagation supports max_order 0 or 1."
            )
        if solver_id in _CORE_SOLVERS and self.air_absorption:
            raise UnsupportedEffectError(
                "air_absorption is available only for PyRoom analytic solvers in R8.1."
            )
        if solver_id in _CORE_SOLVERS and self.ray_tracing:
            raise UnsupportedEffectError(
                "ray_tracing is available only for PyRoom analytic solvers."
            )


class _CoreRoom:
    def __init__(self, rir: list[list[np.ndarray]]) -> None:
        self.rir = rir


def _render_core(
    prepared: PreparedRoomFrame,
    *,
    speed_of_sound_mps: float,
    force_doppler_diagnostics: bool,
    trajectories: dict,
) -> RenderedRoom:
    mic_count = len(prepared.mic_ids)
    mixture = np.zeros((mic_count, prepared.window_sample_count), dtype=float)
    if not prepared.active:
        return RenderedRoom(
            room=None,
            scheduled=(),
            doppler_factors={},
            premix=np.zeros((0, mic_count, prepared.window_sample_count), dtype=float),
            direct_premix=np.zeros(
                (0, mic_count, prepared.window_sample_count), dtype=float
            ),
            indirect_premix=np.zeros(
                (0, mic_count, prepared.window_sample_count), dtype=float
            ),
            mixture=mixture,
            source_environment_positions={},
            microphone_environment_positions={},
            effect_diagnostics={},
            segment_factor_rows=(),
        )
    environment = prepared.scene.environment
    source_positions = {
        source.source_id: world_to_environment_point(environment, source.position_world)
        for source in prepared.active
    }
    microphone_positions = {
        mic_id: world_to_environment_point(environment, position)
        for mic_id, position in prepared.microphone_positions_world.items()
    }
    if environment.kind == "half_space":
        _validate_half_space_positions(
            environment,
            source_positions=source_positions,
            microphone_positions=microphone_positions,
        )
    scheduled_list = []
    doppler_factors: dict[str, float] = {}
    for source in prepared.active:
        signal = _scheduled_window_signal(
            source,
            time_window=prepared.time_window,
            sample_rate_hz=prepared.sample_rate_hz,
        )
        factor = source_doppler_factor(
            source,
            prepared.sensor,
            speed_of_sound_mps=speed_of_sound_mps,
        )
        if factor is None and force_doppler_diagnostics:
            factor = 1.0
        if factor is not None:
            doppler_factors[source.source_id] = factor
        scheduled_list.append(signal)
    scheduled = tuple(scheduled_list)
    rir_stems = [
        [
            _core_rir_stems(
                environment,
                source_position=source_positions[source.source_id],
                microphone_position=microphone_positions[mic_id],
                sample_rate_hz=prepared.sample_rate_hz,
                speed_of_sound_mps=speed_of_sound_mps,
                max_order=prepared.max_order,
            )
            for source in prepared.active
        ]
        for mic_id in prepared.mic_ids
    ]
    direct_rir = [
        [stems[0] for stems in microphone_stems] for microphone_stems in rir_stems
    ]
    indirect_rir = [
        [stems[1] for stems in microphone_stems] for microphone_stems in rir_stems
    ]
    rir = [[stems[2] for stems in microphone_stems] for microphone_stems in rir_stems]
    max_length = prepared.window_sample_count
    premix = np.zeros((len(prepared.active), mic_count, max_length), dtype=float)
    direct_premix = np.zeros_like(premix)
    indirect_premix = np.zeros_like(premix)
    for source_index, _signal in enumerate(scheduled):
        for mic_index in range(mic_count):
            source = prepared.active[source_index]
            source_trajectory = trajectories[("source", source.source_id)]
            array_trajectory = trajectories[("array", prepared.sensor.array_id)]
            moving = moving_pair(
                trajectories, source.source_id, prepared.sensor.array_id
            )
            if moving:
                times = (
                    prepared.nominal_window_start_sample
                    + np.arange(prepared.window_sample_count)
                ) / prepared.sample_rate_hz
                microphone = prepared.sensor.microphones[mic_index]
                receiver = array_trajectory.receiver_at(
                    times, microphone.relative_position_m
                )
                emission, distance, direction = retarded_path(
                    times,
                    receiver,
                    source_trajectory,
                    speed_of_sound_mps,
                    prepared.sample_rate_hz,
                )
                direct = emission_samples(source, emission, prepared.sample_rate_hz) / (
                    4 * np.pi * distance
                )
                # Directional gain below is evaluated on the retarded direct path.
                direct_gain = pair_gain(
                    source,
                    microphone,
                    source_trajectory,
                    array_trajectory,
                    emission,
                    times,
                    direction,
                )
                direct *= direct_gain
                indirect = np.zeros_like(direct)
                if environment.kind == "half_space" and prepared.max_order:
                    normal = np.asarray(
                        rotate_vector_by_quaternion(
                            (0.0, 0.0, 1.0), environment.world_pose.orientation_xyzw
                        )
                    )
                    origin = np.asarray(environment.world_pose.position_m)

                    def mirror(points, origin=origin, normal=normal):
                        return (
                            points - 2 * ((points - origin) @ normal)[:, None] * normal
                        )

                    emission, distance, _ = retarded_path(
                        times,
                        receiver,
                        source_trajectory,
                        speed_of_sound_mps,
                        prepared.sample_rate_hz,
                        transform=mirror,
                    )
                    indirect = emission_samples(
                        source, emission, prepared.sample_rate_hz
                    ) / (4 * np.pi * distance)
                    indirect = _apply_reflection_absorption(
                        indirect,
                        absorption=environment.surfaces[0].absorption,
                        sample_rate_hz=prepared.sample_rate_hz,
                        application="floor",
                    ) * pair_gain(
                        source,
                        microphone,
                        source_trajectory,
                        array_trajectory,
                        emission,
                        times,
                        receiver - source_trajectory.at(emission),
                    )
                # Static directivity is applied below only to stationary pairs.
            else:
                direct = convolve_emission(
                    source,
                    direct_rir[mic_index][source_index],
                    prepared.time_window,
                    prepared.sample_rate_hz,
                )
                indirect = convolve_emission(
                    source,
                    indirect_rir[mic_index][source_index],
                    prepared.time_window,
                    prepared.sample_rate_hz,
                )
                microphone = prepared.sensor.microphones[mic_index]
                gain = pair_directivity_gain(
                    source_pattern=source.directivity,
                    microphone_pattern=microphone.directivity,
                    source_position_world=source.position_world,
                    source_orientation_world_xyzw=source.orientation_world_quat,
                    microphone_position_world=prepared.microphone_positions_world[
                        microphone.mic_id
                    ],
                    microphone_orientation_world_xyzw=microphone_world_orientation(
                        prepared.sensor.orientation_world_quat,
                        microphone.relative_orientation_quat,
                    ),
                )
                direct *= gain
                indirect *= gain
            convolved = direct + indirect
            premix[source_index, mic_index, : convolved.size] = convolved
            direct_premix[source_index, mic_index, : direct.size] = direct
            indirect_premix[source_index, mic_index, : indirect.size] = indirect
    effect_diagnostics = {
        "directivity": {
            "mode": DIRECTIVITY_MODE,
            "source_pattern": {
                source.source_id: source.directivity.value for source in prepared.active
            },
            "microphone_patterns": {
                microphone.mic_id: microphone.directivity.value
                for microphone in prepared.sensor.microphones
            },
        },
        "source_nominal_gain_db": {
            source.source_id: source.gain_db for source in prepared.active
        },
        "microphone_nominal_gain_db": {
            microphone.mic_id: microphone.gain_db
            for microphone in prepared.sensor.microphones
        },
    }
    return RenderedRoom(
        room=_CoreRoom(rir),
        scheduled=scheduled,
        doppler_factors=doppler_factors,
        premix=premix,
        direct_premix=direct_premix,
        indirect_premix=indirect_premix,
        mixture=mixture,
        source_environment_positions=source_positions,
        microphone_environment_positions=microphone_positions,
        effect_diagnostics=effect_diagnostics,
        segment_factor_rows=(),
    )


def _core_rir_stems(
    environment: AcousticEnvironmentSpec,
    *,
    source_position: tuple[float, float, float],
    microphone_position: tuple[float, float, float],
    sample_rate_hz: int,
    speed_of_sound_mps: float,
    max_order: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    direct_distance = norm(subtract(source_position, microphone_position))
    direct = _path_impulse(
        direct_distance,
        sample_rate_hz=sample_rate_hz,
        speed_of_sound_mps=speed_of_sound_mps,
    )
    if environment.kind == "free_field" or max_order == 0:
        return direct, np.zeros_like(direct), direct
    floor = environment.surfaces[0]
    image_source = (source_position[0], source_position[1], -source_position[2])
    reflected_distance = norm(subtract(image_source, microphone_position))
    reflected = _path_impulse(
        reflected_distance,
        sample_rate_hz=sample_rate_hz,
        speed_of_sound_mps=speed_of_sound_mps,
    )
    if isinstance(floor.absorption, (dict, str)):
        reflected = np.pad(reflected, (0, BAND_FILTER_HALF_SAMPLES))
    reflected = _apply_reflection_absorption(
        reflected,
        absorption=floor.absorption,
        sample_rate_hz=sample_rate_hz,
        application=f"surface {floor.surface_id!r}",
    )
    if not np.any(reflected):
        return direct, np.zeros_like(direct), direct
    combined = np.zeros(max(direct.size, reflected.size), dtype=float)
    combined[: direct.size] += direct
    combined[: reflected.size] += reflected
    return direct, reflected, combined


def _path_impulse(
    distance_m: float,
    *,
    sample_rate_hz: int,
    speed_of_sound_mps: float,
) -> np.ndarray:
    if distance_m <= EPSILON:
        raise ValueError(
            "analytic_acoustics requires distinct source and microphone positions."
        )
    delay_samples = distance_m / speed_of_sound_mps * sample_rate_hz
    lower = int(math.floor(delay_samples))
    fraction = delay_samples - lower
    impulse = np.zeros(lower + 2, dtype=float)
    amplitude = 1.0 / (4.0 * math.pi * distance_m)
    impulse[lower] = amplitude * (1.0 - fraction)
    impulse[lower + 1] = amplitude * fraction
    return impulse


def _apply_reflection_absorption(
    impulse: np.ndarray,
    *,
    absorption: float | dict[str, float] | str,
    sample_rate_hz: int,
    application: str,
) -> np.ndarray:
    if isinstance(absorption, str):
        coefficients = resolve_material_coefficients(
            absorption,
            "absorption",
            application=application,
        ).values
        centers = MATERIAL_BAND_CENTERS_HZ
    elif isinstance(absorption, dict):
        try:
            pairs = sorted(
                (float(key), float(value)) for key, value in absorption.items()
            )
        except ValueError as exc:
            raise ValueError(
                f"{application} absorption mapping keys must be frequencies in Hz."
            ) from exc
        centers = tuple(frequency for frequency, _value in pairs)
        coefficients = tuple(value for _frequency, value in pairs)
    else:
        return impulse * math.sqrt(max(0.0, 1.0 - float(absorption)))
    attenuation_db = tuple(
        -20.0 * math.log10(max(math.sqrt(1.0 - value), 1e-15)) for value in coefficients
    )
    return _apply_band_attenuation(
        impulse,
        sample_rate_hz=sample_rate_hz,
        band_centers_hz=centers,
        band_attenuation_db=attenuation_db,
    )


def _validate_half_space_positions(
    environment: AcousticEnvironmentSpec,
    *,
    source_positions: dict[str, tuple[float, float, float]],
    microphone_positions: dict[str, tuple[float, float, float]],
) -> None:
    for label, positions in (
        ("source", source_positions),
        ("microphone", microphone_positions),
    ):
        below = {
            identifier: position
            for identifier, position in positions.items()
            if position[2] < 0.0
        }
        if below:
            identifier, position = next(iter(below.items()))
            raise ValueError(
                f"analytic_acoustics {label} {identifier!r} maps to local "
                f"{position}, below half_space environment "
                f"{environment.environment_id!r}."
            )


def _import_pyroomacoustics() -> Any:
    try:
        from isaac_audio_sensors.core.plugins.pyroomacoustics import (
            _import_supported_pyroomacoustics,
        )

        return _import_supported_pyroomacoustics()[0]
    except RuntimeError as exc:
        raise OptionalDependencyUnavailable(
            "analytic_acoustics closed-room solvers require the optional 'room' "
            f"extra (pyroomacoustics, scipy, and soundfile). {exc}"
        ) from exc


__all__ = ["AnalyticAcoustics"]
