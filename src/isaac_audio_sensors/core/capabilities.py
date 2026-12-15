"""Deterministic capability discovery with dependency provenance."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from isaac_audio_sensors.core.plugins.pyroomacoustics import (
    _import_supported_pyroomacoustics,
)
from isaac_audio_sensors.core.plugins.registry import get_default_registry

_BUNDLED_ROOT = Path(__file__).resolve().parents[1] / "_bundled"


@dataclass(frozen=True, slots=True)
class CapabilityStatus:
    """Availability and provenance for one fidelity level or optional feature."""

    capability_id: str
    kind: str
    fidelity_level: str
    status: str
    origin: str
    missing_dependencies: tuple[str, ...]
    actionable_message: str

    @property
    def available(self) -> bool:
        return self.status == "available"

    def to_dict(self) -> dict[str, object]:
        return {
            "capability_id": self.capability_id,
            "kind": self.kind,
            "fidelity_level": self.fidelity_level,
            "status": self.status,
            "origin": self.origin,
            "missing_dependencies": list(self.missing_dependencies),
            "actionable_message": self.actionable_message,
        }


@dataclass(frozen=True, slots=True)
class CapabilityReport:
    """Frozen, deterministically ordered process capability report."""

    fidelity_levels: tuple[CapabilityStatus, ...]
    optional_features: tuple[CapabilityStatus, ...]

    @property
    def capabilities(self) -> tuple[CapabilityStatus, ...]:
        return self.fidelity_levels + self.optional_features

    def get(self, capability_id: str) -> CapabilityStatus:
        for capability in self.capabilities:
            if capability.capability_id == capability_id:
                return capability
        raise KeyError(capability_id)

    def to_dict(self) -> dict[str, object]:
        return {
            "fidelity_levels": [item.to_dict() for item in self.fidelity_levels],
            "optional_features": [item.to_dict() for item in self.optional_features],
        }


def _is_under(origin: str, root: Path) -> bool:
    try:
        Path(origin).resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return False
    return True


def _module_origins(module: ModuleType) -> tuple[str, ...]:
    origin = getattr(module, "__file__", None)
    if isinstance(origin, str):
        return (origin,)
    paths = getattr(module, "__path__", None)
    return tuple(str(path) for path in paths) if paths is not None else ()


def _probe_optional(
    *,
    capability_id: str,
    kind: str,
    fidelity_level: str,
    dependencies: tuple[str, ...],
) -> CapabilityStatus:
    modules: list[ModuleType] = []
    failures: dict[str, str] = {}
    for dependency in dependencies:
        try:
            if dependency == "pyroomacoustics":
                module, _ = _import_supported_pyroomacoustics()
            else:
                module = importlib.import_module(dependency)
            if dependency == "auditok" and not callable(getattr(module, "split", None)):
                raise RuntimeError("Expected auditok.split")
            if dependency == "nara_wpe.wpe":
                for name in ("build_y_tilde", "get_power_inverse", "hermite"):
                    if not callable(getattr(module, name, None)):
                        raise RuntimeError(f"Expected nara_wpe.wpe.{name}")
            if dependency == "soundfile":
                codec = capability_id.removeprefix("waveform_export_").upper()
                if codec not in module.available_formats():
                    raise RuntimeError(f"libsndfile lacks {codec} support")
            modules.append(module)
        except Exception as exc:  # A broken binary must not hide unrelated features.
            failures[dependency] = f"{type(exc).__name__}: {exc}"
    if failures:
        requirement = (
            "auditok>=0.5.2,<0.6"
            if capability_id == "auditok"
            else "isaac-audio-sensors[room]"
        )
        details = ", ".join(f"{name} ({error})" for name, error in failures.items())
        return CapabilityStatus(
            capability_id=capability_id,
            kind=kind,
            fidelity_level=fidelity_level,
            status="unavailable",
            origin="absent",
            missing_dependencies=tuple(failures),
            actionable_message=(
                f"{details}. In standalone Python run python -m pip install "
                f'"{requirement}". In Isaac check the audio dependency path.'
            ),
        )

    origins = tuple(origin for module in modules for origin in _module_origins(module))
    bundled = bool(origins) and all(
        _is_under(origin, _BUNDLED_ROOT) for origin in origins
    )
    return CapabilityStatus(
        capability_id=capability_id,
        kind=kind,
        fidelity_level=fidelity_level,
        status="available",
        origin="bundled" if bundled else "external",
        missing_dependencies=(),
        actionable_message="",
    )


def _base_level(level: str, public_name: str) -> CapabilityStatus:
    return CapabilityStatus(
        capability_id=level,
        kind="fidelity_level",
        fidelity_level=level,
        status="available",
        origin="bundled",
        missing_dependencies=(),
        actionable_message=f"{public_name} is provided by the bundled base.",
    )


def discover_capabilities() -> CapabilityReport:
    """Discover bundled, external, and absent capabilities."""

    backend_declarations = get_default_registry().declarations("propagation_backend")
    optional_backends = tuple(
        _probe_optional(
            capability_id=declaration.plugin_id,
            kind="backend",
            fidelity_level=declaration.fidelity_level or "",
            dependencies=declaration.required_dependencies,
        )
        for declaration in backend_declarations
        if declaration.required_dependencies
    )
    waveform_wav = _probe_optional(
        capability_id="waveform_export_wav",
        kind="waveform_export",
        fidelity_level="L2",
        dependencies=("soundfile",),
    )
    waveform_flac = _probe_optional(
        capability_id="waveform_export_flac",
        kind="waveform_export",
        fidelity_level="L2",
        dependencies=("soundfile",),
    )
    analytic_closed_rooms = _probe_optional(
        capability_id="analytic_acoustics_closed_rooms",
        kind="backend_feature",
        fidelity_level="L2",
        dependencies=("pyroomacoustics",),
    )

    return CapabilityReport(
        fidelity_levels=(_base_level("L2", "analytic_acoustics"),),
        optional_features=(
            *optional_backends,
            CapabilityStatus(
                capability_id="geometry_acoustics",
                kind="backend",
                fidelity_level="L3",
                status="configuration_required",
                origin="external",
                missing_dependencies=(),
                actionable_message=(
                    "Prepare a USD scene in Python or Kit and configure qualified "
                    "Steam/PRA libraries. Optional NLOS/diffuse require their "
                    "native extensions; availability is checked per session."
                ),
            ),
            _probe_optional(
                capability_id="auditok",
                kind="activity_detector",
                fidelity_level="L2",
                dependencies=("auditok",),
            ),
            analytic_closed_rooms,
            _probe_optional(
                capability_id="wpe",
                kind="dereverberation",
                fidelity_level="L2",
                dependencies=("nara_wpe.wpe", "scipy.signal"),
            ),
            waveform_wav,
            waveform_flac,
        ),
    )


__all__ = ["CapabilityReport", "CapabilityStatus", "discover_capabilities"]
