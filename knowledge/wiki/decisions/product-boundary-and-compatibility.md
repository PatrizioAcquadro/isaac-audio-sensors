# Product Boundary and Compatibility

## Decision

`isaac-audio-sensors` is a reusable robot-audition SDK, not a robot task, acquisition campaign, downstream policy, or scientific evidence repository.

The maintained product owns simulator-independent audio contracts and backends, calibration contracts, generic recording/replay, Isaac Sim integration, Isaac Lab observations, the Kit extension, small examples/fixtures, and release tooling.

Robot-specific mounts, assets, adapters, policies, task orchestration, acceptance criteria, datasets, holdouts, and experiment evidence remain with their owning downstream project.

## Current Compatibility Line

The SDK follows package major version 3. Only `__version__` is exposed at
the package root. Import each service from its owner under `isaac_audio_sensors`.

| Module | Responsibility |
| --- | --- |
| `core` | Array and source specifications, propagation, perception and frames |
| `recording` | Sessions, datasets, validation, recovery, splits and replay |
| `isaac` | Stage discovery, live sensors and Replicator capture |
| `lab` | Array sensor, configuration, observations and entity bindings |
| `kit` | Extension controller |
| `schemas.generate` | JSON schema generation and export |

[Public surface tests](../../../tests/contract/test_public_surface.py) check
the exact exports and import isolation. [[topics/public-contracts-and-recording#Versioned Schemas|Serialized contracts]]
have independent versions. The CLI consumes the same services as Python callers.

## Consumer readiness migration

For integrations predating this compatibility line, update producers as well as readers.

- **Configuration.** Select `analytic_acoustics` for analytic propagation and put solver settings under `[audio.analytic_acoustics]`. Configure the estimator separately. Move directivity to `AudioSourceSpec.directivity` and `MicrophoneSpec.directivity`. Remove `[audio.effects.directivity]`. If a frequency response is still needed, specify `audio.effects.channel_response.<mic>.frequency_response` explicitly.
- **Occlusion.** Supply per-microphone maps and optional band rows to `SourceOcclusion`. Remove aggregate, model, hit-path and material fields. Use `unknown_material_loss_db` for Isaac fallback loss and remove total-loss caps.
- **Signal production.** Implement `propagate(scene, array_id, time_window)` using the array state in `AudioSceneSnapshot`. Pass the returned `MicrophoneSignalBlock` directly to recorders or to `write_signal_block(*, frame_id, block)`. To produce frames, use `core.simulation.simulate_frame()` with an explicit perception pipeline.
- **Lab.** Supply `array_ids` for reference mode and `EntityBindingCfg.microphones` for custom entity geometry.

| Consumer assumption | Required adoption |
| --- | --- |
| Published package equals this checkout | Select the matching 3.0.0 package/source revision. The local verified Sim/Lab combination is recorded in [[experiments/consumer-audio-operating-envelope|7.1 evidence]], not a blanket version promise. |
| Frame v3 or unavailable confidence encoded as zero | Read/write `ias.audio_sensor_frame.v4`; preserve null confidence. Manifest v4, frame-record v2 and calibration v1 remain independent. Older frame versions are rejected; preserve archived originals rather than relabeling their schemas. |
| Source-conditioned detections or stable source IDs | Consume `AudioObservation`. Signal-derived observation IDs are frame-local event identities, not persistent tracks, source identities or class labels. Association stays downstream. |
| Six legacy Lab tensors, event RMS or zero meaning unavailable | Consume the current observed tensors with every corresponding mask and truncation count. Null confidence maps to zero with a false confidence mask; a measured zero keeps a true mask. Do not choose ambiguity candidates as selected directions. |
| An implicit detector, sample rate or estimator | Configure `energy_threshold_dbfs` and `doa_enabled` explicitly. Sample rate belongs to the array / `EntityBindingCfg`; the current CUDA entity path requires 16 kHz and explicit audio assets. Capacity does not select or constrain the true source count. |
| Imports or device fallback before simulator setup | Import Lab classes after `AppLauncher`; use the active simulation CUDA device and the supported optional dependencies. There is no implicit CPU fallback for CUDA entity inference. |
| Bearings/timestamps are immediately actionable global state | Bearings use array-local clockwise `[0,360)` degrees, +X forward / +Y right / +Z up. Core poses use meters and XYZW; entity bindings declare quaternion order/frame. Preserve acquisition windows, elapsed sample clocks and warm-up/discontinuity semantics. Frame timestamps derive from window start; observation freshness is distinct from perceptual response. |

[[topics/isaac-lab-integration|Lab Integration]] owns exact tensor fields and
masking/scaling. [[topics/public-contracts-and-recording|Public Contracts]] owns
serialization, confidence and coordinate semantics. Task-specific calibration,
head-pose association, queues, dependency pins and adapter migration remain
consumer-owned; SDK 7.1 does not certify those paths.

See [direction estimation](../topics/direction-estimation.md#configure-a-profile) for optional localization profiles
and [[experiments/consumer-audio-dynamic-quality|dynamic quality]] for the measured accuracy, startup, lag and cost of each choice.

## Stable Promises

The v3 line promises the documented semantic import boundary, signal block, observed sensor frame, dataset-manifest, and calibration-profile contracts; the exact four-value entity directivity contract; amplitude `gain_db` semantics; snapshot-authoritative `propagate(scene, array_id, time_window)` signal production; deterministic Core propagation and optional [closed-room solvers](../topics/acoustic-modeling.md#choose-a-propagation-model); generic plugin contracts; package JSON/JSONL; generic recording/replay; supported lazy Isaac Sim and Isaac Lab paths; and the Kit extension as the reference UX.

Compatible releases preserve required fields, meanings, units, provenance values, coordinate convention, ambiguity representation, stable producer identifiers, sector behavior, and named diagnostic namespaces.

Bug fixes, stricter invalid-input rejection, additive optional fields/diagnostics, and new optional capabilities are compatible when existing readers and configurations retain their documented meaning.

## Non-Promises

The package does not promise a downstream robot or project as a release gate, real hardware benchmarks, automatic calibration, complete L3/L4 realism, production perception, mandatory ROS 2 integration, or sim-to-real transfer.

Simulation validation cannot be promoted to a physical claim without measurements, calibration evidence, controlled data, and an explicit validation protocol.

Optional Replicator, room-acoustics, Isaac, Kit, GPU, and pack capabilities do not become core import dependencies.

## Breaking Changes

Removing or renaming stable public fields, changing their semantics, changing units/provenance/coordinates/ambiguity/sector meaning, or silently changing a serialized shape is breaking and requires a new schema or major compatibility decision.

Version 3 intentionally removes `audio.effects.directivity`, its pattern/frequency-point records, Lab `microphone_relative_offsets_m`, `RoomAcousticsSpec`, `AudioSceneSnapshot.room`, `[room]`, parallel sample-rate inputs, `max_events`, `AudioDetection`, source-conditioned detection assembly, and frame v1/v2. Consumers must migrate to entity-owned directivity, `EntityBindingCfg.microphones`, `AcousticEnvironmentSpec`, `AudioSceneSnapshot.environment`, `[environment]`, array-owned sample rates, `MicrophoneSignalBlock`, `AudioObservation`, output-only `max_observations`, and the current observed frame contract. The subsequent nullable-confidence migration requires frame v4. No alias, fallback parser, or parallel runtime implementation is retained.

Experimental or private names may change with clear release notes, but downstream project-specific surfaces are not preserved through permanent shims.

## Maintenance removals in 3.0

Unused lower-level conveniences are removed without aliases: `gcc_phat_delay`,
`estimate_tdoa_matrix`, `rms_by_channel`, `validate_tdoa_array`, `layout_rank_xy`,
`angular_error_deg`, and the `core.fidelity` metadata module. Use
`estimate_tdoa_diagnostics` for waveform-derived pair delays and peaks, the
maintained estimator for geometry admission, and `layout_rank_xyz` for spatial
rank. `active_sources` remains available to downstream scene consumers.

Capability discovery retains the base Analytic level and reports optional room,
codec, and configured Geometry capabilities directly. It no longer advertises
the speculative L4 level or a separate unavailable L3 placeholder. Model scope
and qualification limits belong to the canonical acoustic topics and status,
not a parallel prose catalog embedded in Python. Frame v4, manifest v4,
frame-record v2, and calibration v1 are unchanged.

USD adapters now use `GetAttributes`, `GetAttribute`, `CreateAttribute`,
`GetTypeName`, `SetTypeName`, and stage prim methods. Dictionary-backed fake
fields are no longer a production interface; host tests implement the same USD
methods. Authored IAS metadata and lazy optional-runtime imports remain supported.

## Consequences

The core stays portable and testable, optional runtimes remain lazy, downstream ownership is explicit, and release archives can be audited against one generic product boundary.

Consumers must maintain their own adapters and validation, and physical or task-level readiness must be reported separately from package correctness.
