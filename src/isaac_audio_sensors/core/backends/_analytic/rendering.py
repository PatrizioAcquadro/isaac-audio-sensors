"""PyRoom adapter, analytic rendering, and RIR setup."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from isaac_audio_sensors.core.acoustics.environments import (
    world_to_environment_point,
)
from isaac_audio_sensors.core.acoustics.materials import (
    MATERIAL_BAND_CENTERS_HZ,
    resolve_material_coefficients,
)
from isaac_audio_sensors.core.acoustics.occlusion import (
    occlusion_band_attenuation_db,
    occlusion_per_mic_extra_gain_db,
)
from isaac_audio_sensors.core.backends._analytic.arrival import (
    moving_pair,
    moving_room_premix,
)
from isaac_audio_sensors.core.backends._analytic.preparation import (
    PreparedRoomFrame,
)
from isaac_audio_sensors.core.backends._analytic.signals import (
    _ScheduledSignal,
    convolve_emission,
)
from isaac_audio_sensors.core.effects.chain import ChannelEffectsChain
from isaac_audio_sensors.core.effects.config import EffectsConfig
from isaac_audio_sensors.core.gain import db_to_amplitude_gain
from isaac_audio_sensors.core.microphone_array import (
    microphone_world_positions,
)
from isaac_audio_sensors.core.motion import (
    WindowMotionPlan,
)
from isaac_audio_sensors.core.types import (
    AcousticEnvironmentSpec,
    AudioSourceSpec,
    AudioTimeWindow,
    MicrophoneArraySpec,
)

BAND_FILTER_HALF_SAMPLES = 8192


@dataclass(slots=True)
class RenderedRoom:
    """Per-source stems and final microphone mixture for one receiver window."""

    premix: np.ndarray
    mixture: np.ndarray
    direct_premix: np.ndarray | None = None
    indirect_premix: np.ndarray | None = None
    tail_samples: int = 0
    scheduled: tuple[_ScheduledSignal, ...] = ()
    effect_diagnostics: dict[str, Any] = field(default_factory=dict)
    discontinuity: bool = False

    @classmethod
    def empty(cls, prepared: PreparedRoomFrame) -> RenderedRoom:
        shape = (len(prepared.mic_ids), prepared.window_sample_count)
        premix = np.zeros((len(prepared.active), *shape))
        result = cls(premix=premix, mixture=np.zeros(shape))
        if prepared.scene.occlusion:
            result.direct_premix = np.zeros_like(premix)
            result.indirect_premix = np.zeros_like(premix)
        return result


def render_room(
    prepared: PreparedRoomFrame,
    *,
    speed_of_sound_mps: float,
    window_motion: WindowMotionPlan | None,
    trajectories: dict,
    room_cache: dict,
) -> RenderedRoom:
    """Refresh geometry per segment while keeping one absolute emission clock."""

    if prepared.segments_per_window == 1:
        moving = any(
            moving_pair(trajectories, source.source_id, prepared.sensor.array_id)
            for source in prepared.active
        )
        return _render_room_window(
            prepared, speed_of_sound_mps, trajectories if moving else None, room_cache
        )

    assert window_motion is not None
    result = RenderedRoom.empty(prepared)
    window = prepared.time_window
    for index, segment in enumerate(window_motion.segments):
        # The outer segments also cover the guard samples for channel filters.
        start = window.start_time_s if index == 0 else segment.start_time_s
        end = (
            window.end_time_s
            if index == prepared.segments_per_window - 1
            else segment.end_time_s
        )
        array_motion = segment.entities[prepared.sensor.array_id]
        sensor = replace(
            prepared.sensor, position_world=array_motion.midpoint_position_world_m
        )
        sources = tuple(
            replace(
                source,
                position_world=motion.midpoint_position_world_m,
                velocity_world_mps=motion.velocity_world_mps,
            )
            if (motion := segment.entities.get(source.source_id)) is not None
            else source
            for source in prepared.active
        )
        offset = round((start - window.start_time_s) * prepared.sample_rate_hz)
        frame = replace(
            prepared,
            sensor=sensor,
            active=sources,
            nominal_window_start_sample=prepared.nominal_window_start_sample + offset,
            window_sample_count=round((end - start) * prepared.sample_rate_hz),
            time_window=replace(window, start_time_s=start, end_time_s=end),
            microphone_positions_world=microphone_world_positions(sensor),
        )
        part = _render_room_window(frame, speed_of_sound_mps, trajectories, None)
        span = slice(offset, offset + frame.window_sample_count)
        result.premix[:, :, span] += part.premix
        if result.direct_premix is not None:
            result.direct_premix[:, :, span] += part.direct_premix
            result.indirect_premix[:, :, span] += part.indirect_premix
        result.tail_samples = part.tail_samples
    return result


def _render_room_window(
    prepared: PreparedRoomFrame,
    speed_of_sound_mps: float,
    trajectories: dict | None,
    cache: dict | None,
) -> RenderedRoom:
    """Use the same room and clock for the mixture and its direct-path control."""

    environment = prepared.scene.environment
    sensor = prepared.sensor
    sources = prepared.active
    rate = prepared.sample_rate_hz
    pra = prepared.pra
    positions = {
        **{f"source:{s.source_id}": s.position_world for s in sources},
        **{f"mic:{k}": v for k, v in prepared.microphone_positions_world.items()},
    }

    def response(order: int, ray_tracing: bool):
        key = (
            repr(environment),
            rate,
            speed_of_sound_mps,
            order,
            prepared.air_absorption,
            ray_tracing,
            tuple(positions.items()),
        )
        if cache is not None and key in cache:
            return cache[key]
        room = _build_pyroom_room(
            pra=pra,
            environment=environment,
            sample_rate_hz=rate,
            speed_of_sound_mps=speed_of_sound_mps,
            max_order=order,
            air_absorption=prepared.air_absorption,
            ray_tracing=ray_tracing,
        )
        local = _world_to_environment_positions(
            environment=environment, positions=positions, room=room
        )
        # PyRoom supplies impulse responses. The SDK owns emission and convolution.
        for source in sources:
            room.add_source(local[f"source:{source.source_id}"])
        mics = np.asarray([local[f"mic:{mid}"] for mid in prepared.mic_ids]).T
        room.add_microphone_array(pra.MicrophoneArray(mics, fs=rate))
        room.compute_rir()
        if cache is not None:
            cache[key] = room
            if len(cache) > 4:
                del cache[next(iter(cache))]
        return room

    def simulate(room):
        return _simulate_premix(
            room,
            sources=sources,
            sensor=sensor,
            time_window=prepared.time_window,
            trajectories=trajectories,
            environment=environment,
            speed_of_sound_mps=speed_of_sound_mps,
        )

    room = response(prepared.max_order, prepared.ray_tracing)
    full = simulate(room)
    direct = indirect = None
    if prepared.scene.occlusion:
        if prepared.max_order or prepared.ray_tracing:
            direct = simulate(response(0, False))
            indirect = full - direct
        else:
            direct = full.copy()
            indirect = np.zeros_like(full)
    if trajectories is None:
        # Moving paths already include directivity at the retarded source pose.
        for si, source in enumerate(sources):
            for mi, mic in enumerate(sensor.microphones):
                gain = prepared.directivity_gain(source, mic)
                full[si, mi] *= gain
                if direct is not None:
                    direct[si, mi] *= gain
                    indirect[si, mi] *= gain
    return RenderedRoom(
        premix=full,
        direct_premix=direct,
        indirect_premix=indirect,
        mixture=np.zeros(full.shape[1:]),
        tail_samples=max(len(ir) for row in room.rir for ir in row),
    )


def apply_room_effects(
    prepared: PreparedRoomFrame,
    rendered: RenderedRoom,
    *,
    effects: EffectsConfig,
    effects_chain: ChannelEffectsChain,
    backend_id: str,
    runtime_profile: str,
    crop_start: int = 0,
) -> None:
    """Apply stem effects, sum the room, then process the complete mixture."""

    if prepared.active:
        for index, source in enumerate(prepared.active):
            occlusion = prepared.scene.occlusion_for(
                prepared.sensor.array_id,
                source.source_id,
            )
            if occlusion is None:
                continue
            if rendered.direct_premix is None or rendered.indirect_premix is None:
                raise ValueError(
                    f"{backend_id} requires separated propagation stems when "
                    "SourceOcclusion is present."
                )
            per_mic_gain_db = occlusion_per_mic_extra_gain_db(
                occlusion,
                prepared.mic_ids,
            )
            for mic_index, mic_id in enumerate(prepared.mic_ids):
                band = occlusion_band_attenuation_db(occlusion, mic_id)
                direct = rendered.direct_premix[index, mic_index]
                if band is not None and any(value != 0.0 for value in band[1]):
                    attenuated_direct = _apply_band_attenuation(
                        direct,
                        sample_rate_hz=prepared.sample_rate_hz,
                        band_centers_hz=band[0],
                        band_attenuation_db=band[1],
                    )
                elif per_mic_gain_db[mic_id] != 0.0:
                    attenuated_direct = direct * db_to_amplitude_gain(
                        per_mic_gain_db[mic_id],
                        f"occlusion_gain_delta_db.{mic_id}",
                    )
                else:
                    continue
                rendered.premix[index, mic_index] = (
                    attenuated_direct + rendered.indirect_premix[index, mic_index]
                )
        for mic_index, microphone in enumerate(prepared.sensor.microphones):
            rendered.premix[:, mic_index] *= db_to_amplitude_gain(
                microphone.gain_db,
                f"MicrophoneSpec[{microphone.mic_id!r}].gain_db",
            )
        if effects.channel_response.enabled:
            for index in range(len(prepared.active)):
                processed, diagnostics = effects_chain.apply_premix(
                    rendered.premix[index],
                    mic_ids=prepared.mic_ids,
                    sample_rate_hz=prepared.sample_rate_hz,
                    frame_id=prepared.frame_id,
                    backend_id=backend_id,
                    runtime_profile=runtime_profile,
                    microphone_self_noise_db=prepared.microphone_self_noise_db,
                )
                rendered.premix[index] = processed
                if diagnostics:
                    rendered.effect_diagnostics.update(diagnostics)
        stop = crop_start + prepared.window_sample_count
        rendered.premix = rendered.premix[:, :, crop_start:stop]
        if rendered.direct_premix is not None:
            rendered.direct_premix = rendered.direct_premix[:, :, crop_start:stop]
        if rendered.indirect_premix is not None:
            rendered.indirect_premix = rendered.indirect_premix[:, :, crop_start:stop]
        summed = np.sum(rendered.premix, axis=0)
        if summed.shape[1] >= prepared.window_sample_count:
            rendered.mixture = summed
        else:
            rendered.mixture[:, : summed.shape[1]] = summed
    else:
        if effects.channel_response.enabled:
            rendered.mixture, diagnostics = effects_chain.apply_premix(
                rendered.mixture,
                mic_ids=prepared.mic_ids,
                sample_rate_hz=prepared.sample_rate_hz,
                frame_id=prepared.frame_id,
                backend_id=backend_id,
                runtime_profile=runtime_profile,
                microphone_self_noise_db=prepared.microphone_self_noise_db,
            )
            if diagnostics:
                rendered.effect_diagnostics.update(diagnostics)
        rendered.mixture = rendered.mixture[
            :, crop_start : crop_start + prepared.window_sample_count
        ]

    if effects.noise.enabled or effects.electronics.enabled:
        rendered.mixture, diagnostics = effects_chain.apply_mixture(
            rendered.mixture,
            mic_ids=prepared.mic_ids,
            sample_rate_hz=prepared.sample_rate_hz,
            frame_id=prepared.frame_id,
            backend_id=backend_id,
            runtime_profile=runtime_profile,
            nominal_window_start_sample=prepared.nominal_window_start_sample,
            observed_sample_count=prepared.window_sample_count,
            microphone_self_noise_db=prepared.microphone_self_noise_db,
        )
        if diagnostics:
            rendered.effect_diagnostics.update(diagnostics)


def _build_shoebox_room(
    *,
    pra: Any,
    environment: AcousticEnvironmentSpec,
    sample_rate_hz: int,
    max_order: int,
    air_absorption: bool,
    ray_tracing: bool,
) -> Any:
    by_id = {surface.surface_id: surface for surface in environment.surfaces}
    materials = {
        pyroom_name: _pyroom_material(
            pra,
            by_id[surface_id].absorption,
            application=f"surface {surface_id!r}",
        )
        for pyroom_name, surface_id in {
            "west": "wall_x_min",
            "east": "wall_x_max",
            "south": "wall_y_min",
            "north": "wall_y_max",
            "floor": "floor",
            "ceiling": "ceiling",
        }.items()
    }
    return pra.ShoeBox(
        environment.dimensions_m,
        fs=sample_rate_hz,
        materials=materials,
        max_order=max_order,
        air_absorption=air_absorption,
        ray_tracing=ray_tracing,
    )


def _build_pyroom_room(
    *,
    pra: Any,
    environment: AcousticEnvironmentSpec,
    sample_rate_hz: int,
    speed_of_sound_mps: float,
    max_order: int,
    air_absorption: bool,
    ray_tracing: bool,
) -> Any:
    if environment.kind == "shoebox":
        room = _build_shoebox_room(
            pra=pra,
            environment=environment,
            sample_rate_hz=sample_rate_hz,
            max_order=max_order,
            air_absorption=air_absorption,
            ray_tracing=ray_tracing,
        )
    elif environment.kind == "polygon_prism":
        room = _build_polygon_room(
            pra=pra,
            environment=environment,
            sample_rate_hz=sample_rate_hz,
            max_order=max_order,
            air_absorption=air_absorption,
            ray_tracing=ray_tracing,
        )
    else:
        raise ValueError(
            f"PyRoom solver does not support environment.kind={environment.kind!r}."
        )
    _set_pyroom_sound_speed(room, speed_of_sound_mps)
    return room


def _set_pyroom_sound_speed(room: Any, speed_of_sound_mps: float) -> None:
    """Set one room's sound speed without mutating PyRoom global state."""

    room.set_sound_speed(float(speed_of_sound_mps))
    actual = getattr(room, "c", None)
    if actual is None or not np.isclose(
        float(actual),
        float(speed_of_sound_mps),
        rtol=0.0,
        atol=1e-12,
    ):
        raise ValueError(
            "The selected PyRoom provider cannot apply speed_of_sound_mps via "
            "Room.set_sound_speed()."
        )


def _build_polygon_room(
    *,
    pra: Any,
    environment: AcousticEnvironmentSpec,
    sample_rate_hz: int,
    max_order: int,
    air_absorption: bool,
    ray_tracing: bool,
) -> Any:
    floor = next(surface for surface in environment.surfaces if surface.role == "floor")
    ceiling = next(
        surface for surface in environment.surfaces if surface.role == "ceiling"
    )
    walls = tuple(surface for surface in environment.surfaces if surface.role == "wall")
    floor_vertices = tuple(floor.vertices_local_m)
    floor_z = {round(vertex[2], 12) for vertex in floor_vertices}
    ceiling_z = {round(vertex[2], 12) for vertex in ceiling.vertices_local_m}
    if floor_z != {0.0} or len(ceiling_z) != 1:
        raise ValueError(
            "polygon_prism PyRoom routing requires a local z=0 floor and one "
            "horizontal ceiling."
        )
    height = float(next(iter(ceiling_z)))
    if height <= 0.0 or len(walls) != len(floor_vertices):
        raise ValueError(
            "polygon_prism PyRoom routing requires one wall per floor edge and "
            "a positive ceiling height."
        )
    ceiling_xy = {(round(x, 12), round(y, 12)) for x, y, _z in ceiling.vertices_local_m}
    floor_xy = {(round(x, 12), round(y, 12)) for x, y, _z in floor_vertices}
    if ceiling_xy != floor_xy:
        raise ValueError(
            "polygon_prism floor and ceiling must have the same local XY footprint."
        )
    _validate_simple_polygon_xy(floor_vertices)
    wall_by_edge = _validated_prism_walls(
        walls,
        floor_vertices=floor_vertices,
        height=height,
    )
    ordered_vertices = floor_vertices
    if _signed_polygon_area_xy(ordered_vertices) < 0.0:
        ordered_vertices = tuple(reversed(ordered_vertices))
    ordered_walls = tuple(
        wall_by_edge[
            frozenset(
                {
                    (left[0], left[1]),
                    (right[0], right[1]),
                }
            )
        ]
        for left, right in zip(
            ordered_vertices,
            ordered_vertices[1:] + ordered_vertices[:1],
            strict=True,
        )
    )
    corners = np.asarray([(x, y) for x, y, _z in ordered_vertices], dtype=float).T
    wall_materials = [
        _pyroom_material(
            pra,
            wall.absorption,
            application=f"surface {wall.surface_id!r}",
        )
        for wall in ordered_walls
    ]
    room = pra.Room.from_corners(
        corners,
        fs=sample_rate_hz,
        max_order=max_order,
        materials=wall_materials,
        air_absorption=air_absorption,
        ray_tracing=ray_tracing,
    )
    room.extrude(
        height,
        materials={
            "floor": _pyroom_material(
                pra,
                floor.absorption,
                application=f"surface {floor.surface_id!r}",
            ),
            "ceiling": _pyroom_material(
                pra,
                ceiling.absorption,
                application=f"surface {ceiling.surface_id!r}",
            ),
        },
    )
    return room


def _pyroom_material(pra: Any, absorption: object, *, application: str) -> Any:
    if isinstance(absorption, str):
        resolution = resolve_material_coefficients(
            absorption,
            "absorption",
            application=application,
        )
        value: object = {
            "description": resolution.description,
            "coeffs": resolution.values,
            "center_freqs": MATERIAL_BAND_CENTERS_HZ,
        }
    elif isinstance(absorption, dict):
        try:
            pairs = sorted(
                (float(key), float(value)) for key, value in absorption.items()
            )
        except ValueError as exc:
            raise ValueError(
                f"{application} absorption mapping keys must be frequencies in Hz."
            ) from exc
        value = {
            "coeffs": [coefficient for _frequency, coefficient in pairs],
            "center_freqs": [frequency for frequency, _coefficient in pairs],
        }
    else:
        value = float(absorption)
    return pra.Material(value)


def _signed_polygon_area_xy(
    vertices: tuple[tuple[float, float, float], ...],
) -> float:
    return 0.5 * sum(
        left[0] * right[1] - right[0] * left[1]
        for left, right in zip(vertices, vertices[1:] + vertices[:1], strict=True)
    )


def _validate_simple_polygon_xy(
    vertices: tuple[tuple[float, float, float], ...],
) -> None:
    if len(vertices) < 3 or len({(x, y) for x, y, _z in vertices}) != len(vertices):
        raise ValueError(
            "polygon_prism PyRoom routing requires at least three distinct floor "
            "vertices."
        )
    if abs(_signed_polygon_area_xy(vertices)) <= 1e-9:
        raise ValueError("polygon_prism floor polygon has zero area.")
    for left_index in range(len(vertices)):
        a = vertices[left_index]
        b = vertices[(left_index + 1) % len(vertices)]
        for right_index in range(left_index + 1, len(vertices)):
            if right_index in {
                left_index,
                (left_index + 1) % len(vertices),
                (left_index - 1) % len(vertices),
            }:
                continue
            c = vertices[right_index]
            d = vertices[(right_index + 1) % len(vertices)]
            if _segments_cross_xy(a, b, c, d):
                raise ValueError("polygon_prism floor polygon must not self-intersect.")


def _segments_cross_xy(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    c: tuple[float, float, float],
    d: tuple[float, float, float],
) -> bool:
    def orientation(
        left: tuple[float, float, float],
        middle: tuple[float, float, float],
        right: tuple[float, float, float],
    ) -> float:
        return (middle[1] - left[1]) * (right[0] - middle[0]) - (
            middle[0] - left[0]
        ) * (right[1] - middle[1])

    return (
        orientation(a, b, c) * orientation(a, b, d) < 0.0
        and orientation(c, d, a) * orientation(c, d, b) < 0.0
    )


def _validated_prism_walls(
    walls: tuple[Any, ...],
    *,
    floor_vertices: tuple[tuple[float, float, float], ...],
    height: float,
) -> dict[frozenset[tuple[float, float]], Any]:
    expected_edges = {
        frozenset({(left[0], left[1]), (right[0], right[1])})
        for left, right in zip(
            floor_vertices,
            floor_vertices[1:] + floor_vertices[:1],
            strict=True,
        )
    }
    wall_by_edge: dict[frozenset[tuple[float, float]], Any] = {}
    for wall in walls:
        vertices = tuple(wall.vertices_local_m)
        bottom = {(x, y) for x, y, z in vertices if abs(z) <= 1e-9}
        top = {(x, y) for x, y, z in vertices if abs(z - height) <= 1e-9}
        if len(vertices) != 4 or len(bottom) != 2 or bottom != top:
            raise ValueError(
                f"polygon_prism wall {wall.surface_id!r} must be one vertical "
                "quad spanning the floor and ceiling."
            )
        edge = frozenset(bottom)
        if edge not in expected_edges or edge in wall_by_edge:
            raise ValueError(
                f"polygon_prism wall {wall.surface_id!r} does not map uniquely "
                "to a floor edge."
            )
        wall_by_edge[edge] = wall
    if set(wall_by_edge) != expected_edges:
        raise ValueError("polygon_prism requires exactly one wall per floor edge.")
    return wall_by_edge


def _apply_band_attenuation(
    waveform: np.ndarray,
    *,
    sample_rate_hz: int,
    band_centers_hz: tuple[float, ...],
    band_attenuation_db: tuple[float, ...],
) -> np.ndarray:
    """Apply the log-frequency gain curve as a fixed finite zero-phase FIR.

    Linear convolution avoids circular wraparound at each capture boundary.
    Callers supply BAND_FILTER_HALF_SAMPLES surrounding samples.
    """

    from isaac_audio_sensors.core.effects.channel_response import (
        _linear_convolve_compensated,
    )

    if not waveform.size or not band_centers_hz:
        return waveform
    centers = np.asarray(band_centers_hz, dtype=float)
    gains_db = -np.asarray(band_attenuation_db, dtype=float)
    half = BAND_FILTER_HALF_SAMPLES
    size = 8 * half
    frequencies = np.fft.rfftfreq(size, d=1.0 / float(sample_rate_hz))
    log_frequencies = np.log2(np.maximum(frequencies, centers[0] / 4.0))
    gain_curve = 10.0 ** (np.interp(log_frequencies, np.log2(centers), gains_db) / 20.0)
    centered = np.fft.fftshift(np.fft.irfft(gain_curve, n=size))
    taps = centered[size // 2 - half : size // 2 + half + 1] * np.hanning(2 * half + 1)
    return _linear_convolve_compensated(waveform, taps)


def _simulate_premix(
    room: Any,
    *,
    sources: tuple[AudioSourceSpec, ...],
    sensor: MicrophoneArraySpec,
    time_window: AudioTimeWindow,
    trajectories: dict | None,
    environment: AcousticEnvironmentSpec,
    speed_of_sound_mps: float,
) -> np.ndarray:
    """Return one sample-aligned receiver window per source and microphone."""

    mic_count = len(sensor.microphones)
    source_count = len(sources)
    if len(room.rir) != mic_count or any(len(row) != source_count for row in room.rir):
        raise ValueError("pyroomacoustics returned an unexpected mic RIR shape.")
    if any(
        np.asarray(ir).ndim != 1 or not len(ir) or not np.all(np.isfinite(ir))
        for row in room.rir
        for ir in row
    ):
        raise ValueError("pyroomacoustics returned an invalid RIR.")
    if trajectories is not None:
        return moving_room_premix(
            room,
            sources,
            sensor,
            environment,
            time_window,
            trajectories,
            speed_of_sound_mps,
        )
    return np.asarray(
        [
            [
                convolve_emission(
                    source, room.rir[mic][index], time_window, sensor.sample_rate_hz
                )
                for mic in range(mic_count)
            ]
            for index, source in enumerate(sources)
        ]
    )


def _world_to_environment_positions(
    *,
    environment: AcousticEnvironmentSpec,
    positions: dict[str, tuple[float, float, float]],
    room: Any,
) -> dict[str, tuple[float, float, float]]:
    """Transform world positions into a supported closed solver frame."""

    dimensions = environment.dimensions_m
    environment_positions: dict[str, tuple[float, float, float]] = {}
    for key, position in positions.items():
        environment_position = world_to_environment_point(environment, position)
        if environment.kind == "shoebox":
            assert dimensions is not None
            out_of_bounds = any(
                environment_position[axis] < 0.0
                or environment_position[axis] > dimensions[axis]
                for axis in range(3)
            )
            boundary = f"shoebox bounds [(0, 0, 0), {dimensions}]"
        else:
            if not hasattr(room, "is_inside"):
                raise ValueError(
                    "polygon_prism PyRoom routing requires room containment support."
                )
            out_of_bounds = not bool(room.is_inside(environment_position))
            boundary = "polygon-prism boundary"
        if out_of_bounds:
            prefix = (
                "outside shoebox environment"
                if environment.kind == "shoebox"
                else "outside polygon-prism environment"
            )
            raise ValueError(
                f"analytic_acoustics position {key!r} at world "
                f"{tuple(float(value) for value in position)} maps to local "
                f"{environment_position}, {prefix} {environment.environment_id!r} "
                f"{boundary}."
            )
        environment_positions[key] = (
            environment_position[0],
            environment_position[1],
            environment_position[2],
        )
    return environment_positions
