"""Optional scalar event localization with explicit stereo ambiguity."""

from __future__ import annotations

import math
from numbers import Real

import numpy as np

from isaac_audio_sensors.core.constants import DEFAULT_RUNTIME_PROFILE
from isaac_audio_sensors.core.exceptions import OptionalDependencyUnavailable
from isaac_audio_sensors.core.plugins.adapters import _validate_doa_inputs
from isaac_audio_sensors.core.plugins.standard_doa import MaintainedDoaEstimator
from isaac_audio_sensors.core.types import DoaEstimate

# Fixed reference settings shared by NumPy, Torch and the fused planar fit.
SPARSE_ITERATIONS = 100
SPARSE_PENALTY = 0.03
PEAK_THRESHOLD = 0.025
PEAK_SEPARATION_DEG = 20
ENERGY_FLOOR = 1e-4
WPE_TAPS = 6


def localization_context_samples(duration_s: float) -> int:
    """Bound 16 kHz localization contexts; reject silent coercion of config."""
    if isinstance(duration_s, bool) or not isinstance(duration_s, Real):
        raise TypeError("localization context must be a real number.")
    if not math.isfinite(duration_s) or not 0.15 <= duration_s <= 0.75:
        raise ValueError("localization context must be between 0.15 and 0.75 s.")
    return round(duration_s * 16000)


def validate_spatial_coherence_threshold(
    threshold: float | None, *, peak_contrast: bool = False
) -> None:
    """Optional squared plane-wave coherence; never a source-count prior."""
    if not isinstance(peak_contrast, bool):
        raise TypeError("peak_contrast must be a boolean.")
    if threshold is None:
        if peak_contrast:
            raise ValueError("Peak contrast requires a spatial coherence threshold.")
        return
    if isinstance(threshold, bool) or not isinstance(threshold, Real):
        raise TypeError("spatial coherence threshold must be a real number or None.")
    if not math.isfinite(threshold) or not 0 < threshold <= 1:
        raise ValueError("spatial coherence threshold must be in (0, 1].")
    if peak_contrast and threshold == 1:
        raise ValueError("Peak contrast requires spatial coherence below 1.")


def validate_localization(
    context_s: float,
    dereverberation_enabled: bool,
    spatial_coherence_threshold: float | None,
    *,
    peak_contrast: bool,
    dynamic: bool,
    adaptive: bool = False,
) -> int:
    """Validate a scalar or Lab profile and return its context at 16 kHz."""
    samples = localization_context_samples(context_s)
    if not isinstance(dereverberation_enabled, bool):
        raise TypeError("dereverberation_enabled must be a boolean.")
    validate_spatial_coherence_threshold(
        spatial_coherence_threshold, peak_contrast=peak_contrast
    )
    if not isinstance(adaptive, bool):
        raise TypeError("adaptive must be a boolean.")
    if adaptive and not dynamic:
        raise ValueError("Adaptive localization requires dynamic localization.")
    if not isinstance(dynamic, bool):
        raise TypeError("dynamic must be a boolean.")
    if dynamic and (not peak_contrast or dereverberation_enabled or samples != 3200):
        raise ValueError(
            "Dynamic localization requires peak contrast, 0.2 s context and WPE off."
        )
    return samples


class MaintainedEventLocalizer:
    """Localize independent frame events; retain no source identities.

    WPE/group-sparse covariance supports the bounded 16 kHz indoor reference
    for relatively stable sources. Default memory is 750 ms; a shorter context
    can be selected explicitly for dynamic listening. WPE may be disabled for
    a direct-covariance free-field profile. Context is not response latency.
    Optional plane-wave coherence selection reduces reflected events; overlapping
    voices may lose support. With peak_contrast=True, a coherent rise or
    independent changes in channel ratios can reveal another direction.
    Recent coherent waves can support steady speech or supply a missing primary.
    Use with 0.2 s, no WPE and coherence 0.98 for the indoor speech pilot.
    With dynamic=True, four-channel planar arrays also check for motion
    and a return to the noise floor using the last 200 ms of received audio.
    In AudioPerceptionPipeline with standard Auditok timing, a coherent
    late arrival can activate a 100 ms read after context warm-up.
    Other layouts retain their existing localization behavior unless
    adaptive=True is also set. This experimental 16 kHz extension uses
    recent steered power and reports per-direction support, including on
    noncoplanar arrays. Horizontal stereo reports two unselected rays.
    Standard Auditok reads at 10, 20, 30 or 60 Hz use current-block energy.
    Physical recordings and arbitrary rooms are unqualified.
    Legacy stereo and other planar rates retain the single-event role.
    All dependencies remain lazy.
    """

    consumer_jump_threshold_deg = 150.0
    consumer_confirmation_tolerance_deg = 30.0

    def __init__(
        self,
        *,
        runtime_profile: str = DEFAULT_RUNTIME_PROFILE,
        context_duration_s: float = 0.75,
        dereverberation_enabled: bool = True,
        spatial_coherence_threshold: float | None = None,
        peak_contrast: bool = False,
        dynamic: bool = False,
        adaptive: bool = False,
    ) -> None:
        self.context_samples = validate_localization(
            context_duration_s,
            dereverberation_enabled,
            spatial_coherence_threshold,
            peak_contrast=peak_contrast,
            dynamic=dynamic,
            adaptive=adaptive,
        )
        self.dereverberation_enabled = dereverberation_enabled
        self.spatial_coherence_threshold = spatial_coherence_threshold
        self.peak_contrast = peak_contrast
        self.dynamic = dynamic
        self.adaptive = adaptive
        self.consumer_context_duration_s = self.context_samples / 16000
        self._stereo = MaintainedDoaEstimator(runtime_profile=runtime_profile)
        self._spatial = None

    def reset(self) -> None:
        self._spatial = None

    def consumer_history_samples(self, sample_rate_hz: int) -> int:
        """Optional past evidence is separate from the required fit window."""
        if self.adaptive and sample_rate_hz == 16000:
            from ._adaptive_localization import HISTORY_SAMPLES

            return HISTORY_SAMPLES
        return 0

    def consumer_context_duration_s_for(
        self, sample_rate_hz: int, channel_count: int
    ) -> float:
        """Keep the existing single-event context for stereo/other rates."""
        return (
            0.25
            if channel_count == 2 or sample_rate_hz != 16000
            else self.consumer_context_duration_s
        )

    def localize(
        self,
        samples: np.ndarray,
        microphone_positions_m: np.ndarray,
        sample_rate_hz: int,
        *,
        array_yaw_rad: np.ndarray | None = None,
    ) -> tuple[tuple[DoaEstimate, ...], dict[str, object]]:
        """Optionally align intermittent speech using level-array yaw per sample.

        Positive yaw is counterclockwise. Mark unavailable or tilted samples
        with NaN. Estimates remain relative to the array at the end of the read.
        """
        values, positions = _validate_doa_inputs(
            samples, microphone_positions_m, sample_rate_hz
        )
        rank = np.linalg.matrix_rank(positions - positions[0])
        if array_yaw_rad is not None:
            if (
                not self.adaptive
                or sample_rate_hz != 16000
                or len(positions) != 4
                or rank != 2
                or np.ptp(positions[:, 2]) > 1e-9
            ):
                raise ValueError(
                    "Yaw compensation requires an adaptive 16 kHz level quad."
                )
            array_yaw_rad = np.asarray(array_yaw_rad, dtype=float)
            if array_yaw_rad.shape != (values.shape[1],):
                raise ValueError("Provide one array yaw per audio sample.")
        if self.adaptive:
            from . import _adaptive_localization as recent

            if sample_rate_hz != 16000:
                return (), {
                    "status": "unavailable",
                    "reason": "unsupported_sample_rate",
                }
            if len(positions) == 2:
                try:
                    tables = recent.stereo_tables(positions)
                except ValueError:
                    return (), {
                        "status": "unavailable",
                        "reason": "unsupported_geometry",
                    }
                if values.shape[1] < 4000:
                    return (), {
                        "status": "unavailable",
                        "reason": "insufficient_context",
                    }
                pair, ok = recent.stereo(np, values[None], *tables)
                events = (
                    (
                        DoaEstimate(
                            estimated_bearing_deg=None,
                            candidate_bearing_deg=tuple(pair[0]),
                            ambiguity_class="ambiguous_mirror",
                            ambiguity_reason="horizontal_baseline",
                            bearing_confidence=0.0,
                        ),
                    )
                    if ok[0]
                    else ()
                )
                return events, {
                    "status": "events" if events else "no_events",
                    "dynamic": True,
                    "adaptive": True,
                    "doa_estimator": "stereo_steered_power",
                    "role": "stereo",
                    "resolved": False,
                }
        if len(positions) == 2 or (sample_rate_hz != 16000 and rank == 2):
            estimate, diagnostics = self._stereo.estimate(
                values[:, -round(0.25 * sample_rate_hz) :], positions, sample_rate_hz
            )
            return (estimate,), {
                **diagnostics,
                "status": "events",
                "single_event_policy": True,
                "localization_scope": "single_event",
            }
        if rank < 2 or (
            rank == 2
            and not np.allclose(positions[:, 2], positions[0, 2], rtol=0, atol=1e-9)
        ):
            return (), {"status": "unavailable", "reason": "unsupported_geometry"}
        if sample_rate_hz != 16000:
            return (), {"status": "unavailable", "reason": "unsupported_sample_rate"}
        if values.shape[1] < self.context_samples:
            return (), {"status": "unavailable", "reason": "insufficient_context"}
        if self._spatial is None:
            try:
                from isaac_audio_sensors.core.plugins._multisource_sparse import (
                    GroupSparseCovariance,
                    WpeSparseCovariance,
                )
                from isaac_audio_sensors.core.plugins.pyroomacoustics import (
                    _import_supported_pyroomacoustics,
                )

                _import_supported_pyroomacoustics()
                if self.dereverberation_enabled:
                    from nara_wpe.wpe import wpe_v7  # noqa: F401
            except ImportError as exc:
                raise OptionalDependencyUnavailable(
                    "Multisource DOA requires isaac-audio-sensors[room]."
                ) from exc
            self._spatial = (
                WpeSparseCovariance(
                    spatial_coherence_threshold=self.spatial_coherence_threshold,
                    peak_contrast=self.peak_contrast,
                )
                if self.dereverberation_enabled
                else GroupSparseCovariance(
                    spatial_coherence_threshold=self.spatial_coherence_threshold,
                    peak_contrast=self.peak_contrast,
                    dynamic=self.dynamic,
                )
            )
        if self.adaptive and rank == 2 and len(positions) == 4:
            values = recent.suppress_echo(np, values[None])[0]
        directions, diagnostics = self._spatial.localize(
            values[:, -self.context_samples :], positions, sample_rate_hz
        )
        if self.adaptive:
            from . import _broadband_pair
            from ._multisource_sparse import direction_grid

            vectors, _ = direction_grid(rank == 3)
            grid = recent.steering(positions, vectors)
            found = np.zeros((1, max(2, len(directions)), 3))
            if len(directions):
                found[0, : len(directions)] = directions
            mask = np.arange(found.shape[1])[None] < len(directions)
            found, mask, confidence = recent.refine(
                np,
                values[None],
                grid,
                vectors,
                np.hanning(400),
                found,
                mask,
                three_d=rank == 3,
                vote_window=np.hanning(512),
                yaw=None if array_yaw_rad is None else array_yaw_rad[None],
                field=recent.field_matrix(positions) if rank == 3 else None,
                pairs=_broadband_pair.table(tuple(map(tuple, positions)))
                if rank == 2 and len(positions) == 4
                else None,
            )
            directions = found[mask]
        events = tuple(
            DoaEstimate(
                bearing_confidence=float(confidence[0, index])
                if self.adaptive
                else None,
                estimated_bearing_deg=float(np.degrees(np.arctan2(v[1], v[0]))),
                estimated_elevation_deg=(
                    float(np.degrees(np.arctan2(v[2], np.linalg.norm(v[:2]))))
                    if rank == 3
                    else None
                ),
            )
            for index, v in enumerate(directions)
        )
        return events, {
            **diagnostics,
            "status": "events" if events else "no_events",
            "doa_estimator": (
                "wpe_group_sparse_covariance"
                if self.dereverberation_enabled
                else "group_sparse_covariance"
            ),
            "role": "3d" if rank == 3 else "planar",
            "event_confidence_available": self.adaptive,
            **({"adaptive": True} if self.adaptive else {}),
            "temporal_policy": "causal_window_event_set",
            "qualification_scope": (
                "simulated_indoor_stable_sources"
                if self.context_samples == 12000
                and self.dereverberation_enabled
                and self.spatial_coherence_threshold is None
                else "configured_localization_experimental"
            ),
            "context_duration_s": self.consumer_context_duration_s,
            "dereverberation_enabled": self.dereverberation_enabled,
            "spatial_coherence_threshold": self.spatial_coherence_threshold,
            **({"peak_contrast": True} if self.peak_contrast else {}),
            **(
                {"dynamic": bool(self.adaptive or (len(positions) == 4 and rank == 2))}
                if self.dynamic
                else {}
            ),
        }
