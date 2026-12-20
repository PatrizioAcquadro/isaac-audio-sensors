# Isaac Sim and Kit

## Live Stage Integration

`IsaacAudioArraySensor` in `isaac_audio_sensors.isaac.sensor` binds an explicit array on a live stage or discovers authored sources and arrays from configured USD roots. There is no offline `from_config()` path. The standard sensor pipeline requires an explicit `energy_threshold_dbfs`, resolves Auditok internally, and accepts `doa_enabled=False`. A caller injecting a custom `AudioPerceptionPipeline` must omit the threshold and cannot enable the standard DOA path.

Discovery uses `ias:*` metadata, compatible native sound attributes, USD type/name signals, child microphone prims, optional object/base context, filters, and deterministic preference rules.

Source `ias:directivity` resolves into `AudioSourceSpec.directivity`; child-microphone `ias:directivity` resolves into `MicrophoneSpec.directivity`. Only `omni`, `cardioid`, `supercardioid`, and `figure_eight` are accepted. Unknown values and missing required source-world or microphone-relative orientations propagate as errors even during ordinary non-strict candidate scanning; they are never downgraded to omni.

The pose resolver prefers `UsdGeom` world-transform APIs and falls back to authored `ias:` positions, orientations, and simple `xformOp` parent stacks for import-safe tests and duck-typed stages.

Import-safe world bounds and environment-absorption helpers live in `isaac_audio_sensors.isaac.usd_bounds`. `isaac_audio_sensors.isaac.environment_resolution` converts manual inputs, anchors, and marked USD candidates into the same `AcousticEnvironmentSpec` used by Core; the Isaac sensor and Kit share that resolver.

Each emitted frame can carry `stage_snapshot` diagnostics for selected prims, discovery reasons, pose provenance, time code, source/array/microphone transforms, and optional object/base context.

## NVIDIA Audio Schema Bridge

The public helpers remain `create_sound_prim` and `create_listener_prim`, but they author only NVIDIA's current `OmniSound` and `OmniListener` types. Updating a deprecated `Sound` or `Listener` prim through these helpers retypes it to the current schema. Discovery checks the current types first and still reads both deprecated aliases for existing stages.

The SDK-facing source arguments stay in ergonomic units. `spatial` maps to `auralMode`; `AudioSourceSpec.loop_count` maps to `loopCount`, where `-1` is infinite, `0` is one play, and positive values are additional repeats. The legacy authoring argument `loop` remains available for the `0`/`-1` cases, but conflicting combinations are rejected. Nominal dB amplitude gain maps through the shared fail-closed conversion to positive linear `gain`, and source seconds map through the stage time-code rate to `startTime` and optional `endTime`. Robot-mounted listeners author `orientationFromView=false` by default. Microphone arrays remain `Xform` prims with `ias:*` metadata and microphone children; an `OmniListener` is only an optional Kit Audio bridge.

Real audio assets author both native `filePath` and `ias:audio_asset_path`. SDK-generated identifiers such as `generated://pulse` author only `ias:audio_asset_path` because Kit Audio cannot play them as files. Discovery applies configurable `ias`, native USD, and default precedence, converts native time codes, loop count, and linear gain back into the portable contract, treats negative native `startTime` as disabled, and rejects non-positive native gain when no finite `ias:gain_db` value takes precedence. `auralMode=nonSpatial` sources are omitted from physical-sensor discovery with an explicit diagnostic, including during strict candidate scans, because they do not represent spatial emitters whose poses should propagate to individual microphones. Explicitly selecting one as a physical source remains an error.

For closed-topology `analytic_acoustics`, a file-backed source repeats its decoded content up to the requested `loop_count` within the authoritative `duration_s` derived from `endTime`; any remaining finite window is silent. Infinite loops fill that window and therefore remain bounded. `generated://` sources stay duration-driven and do not acquire file-loop semantics.

The Kit extension declares `omni.usd.schema.audio` directly. Discovery-cache invalidation includes `auralMode`, `loopCount`, and `endTime`, and `discovery.py` is the sole stage-to-source reader.

## Discovery Cache and Motion

Steady-state updates reuse discovered prim identities and re-read their current transforms; stage notices invalidate the cache when relevant prims or properties change.

`rediscover()` is the explicit recovery path, while a configuration flag can force full discovery each update when a dynamic authoring workflow needs it.

Pose history derives bounded velocities and resets on lifecycle discontinuities, stale timestamps, or teleport-like changes according to configured policy.

Lazy timeline time, update subscriptions, and reset subscriptions share one Isaac lifecycle helper. Environment resolution belongs to stage-snapshot helpers and is cached until array motion or relevant bounds, transform, marker, or acoustic-material changes invalidate it. Occlusion pair comparison, refresh reasons, and material diagnostics stay inside the occlusion module.

## Occlusion and Visualization

Optional PhysX all-hit segment queries compute per-source/per-microphone occlusion and nominal or authored whole-partition transmission. Solid-collider traversal and requested-but-unavailable capture are corrected; see [[implementation_phases/r8-analytic-acoustics-backend#Pre-07.2 Follow-up — Live Occlusion Correctness|the bounded live qualification]]. Injected raycasters now return complete hit sequences through `raycast_all`. Missing support stops capture; Kit clears current instruments and finalizes active guided recording as incomplete.

RMS instruments consume the complete observed microphone mixture. Nullable confidence displays `N/A`; measured zero remains zero. The compass shows simultaneous events in frame-local colors and unresolved bearing alternatives as dashed rays. It does not track identities or color events by simulation truth. Independent elevation alternatives appear in current-event details. A separate geometry label reports blocked/total direct paths. Frame-age warnings remain distinct from causal context and perceptual response delay. Provider diagnostics belong to [[implementation_phases/r10-geometry-acoustics-integration|08.3/R10.3]], and effect controls to [[implementation_phases/09-practical-realism-and-randomization|Phase 09]].

Visualization is represented first as pure structured debug primitives, then rendered through lazy debug draw or persistent session-layer USD geometry when available.

The latest frame registry supports Kit instruments, Script Nodes, and the optional OmniGraph node without coupling the core frame contract to a GUI.

## Extension Lifecycle

Extract the complete ZIP into a directory named `isaac_audio_sensors.omni`.
Add its **parent** to Extension Manager search paths. Enable **Isaac Audio
Sensors** and open **Window → Isaac Audio Sensors**. Start a fresh process
without a separately loaded SDK. For source development use the checkout's
`exts/` directory with the [Isaac audio dependencies](getting-started.md).
Keep just one copy discoverable. [Validate local loading](validation-and-release.md#live-runtime-gates)
separately from registry availability.

The action ID is `isaac_audio_sensors.omni::toggle_window`; the default shortcut is `Ctrl+Alt+A` when the optional Kit hotkey service is available.

The extension imports without `omni`, `pxr`, CUDA, Torch, Replicator, or a display; live APIs are resolved only inside the operations that require them.

The entrypoint exposes its `controller` and has no duplicate sensor, authoring, export, or Replicator proxies. The controller composes internal lifecycle, authoring, sensor-session, recording-workflow, Kit Audio, Replicator, and configuration services; those services reference their controller or sibling owner explicitly, without dynamic attribute lookup. The window and sections only render state and invoke controller actions.

Shutdown independently cancels an active recording as incomplete, releases Kit Audio capture and listener state, stops Sensor WAV audition, Replicator, and the sensor, clears debug/frame state, detaches workflow/window callbacks, and releases update, stage, reset, hotkey, menu, and action registrations even if one cleanup fails. Opening, closing, or replacing a stage also releases the Kit Audio resources and
the Geometry sensor/session in dependency order. Widget teardown leaves the
controller-owned acoustic session alive. See [[topics/geometry-acoustics#Python and Kit operating workflow|Geometry operation]]
for provider controls and separate simulation diagnostics.

## Kit Scene Audition and Mix Capture

`OmniSound` remains the single NVIDIA stage representation of a passive source, while discovery converts it to `AudioSourceSpec` for the selected sensor backend. The Kit Audio service is a separate audition bridge: it never becomes a sensor backend and never writes `AudioSensorFrame`, recordings, datasets, Replicator output, or Isaac Lab observations.

`Activate Array Listener` reuses only a direct array child whose local transform is static identity, whose `orientationFromView` is false, and whose optional `ias:array_id` matches the array. A global, offset, view-oriented, animated, reset-stack, or mismatched listener is preserved but not reused. When no compatible child exists, the service creates a temporary child in the USD session layer, so it follows the array pose without changing the saved stage. Activation retries Hydra registration for a bounded number of Kit updates. Restore and cleanup reactivate the previous listener only while the managed listener is still active; a user-selected replacement is preserved.

`Start Kit Mix Capture` and `Stop Kit Mix Capture` own one capture streamer and use the current Kit timeline without starting, stopping, or repositioning it. Capture is refused unless the stage has a file-backed `OmniSound` that Kit reports as playable. Stop performs `stop_capture -> wait_for_capture -> destroy_capture_streamer`, then verifies the real WAV, rejects empty or silent output, and reports its actual path, channel count, sample rate, and duration. Files live under `build/validation/isaac_audio_sensors/kit_audio_captures/` by default. Concurrent third-party capture streamers are intentionally unsupported because Kit can restart and overwrite other streamers when one starts or stops.

The UI permanently labels this path `Kit listener/device mix — qualitative, not microphone-array channels`. Its channels and format belong to the active audio device and speaker layout. Sensor WAV playback remains a separate microphone-array operation.

## Native Kit Window

The native `omni.ui` window has four top-level areas: Guided Workflow, Acoustic Scene, Live Monitor, and Advanced Tools. Guided and Live Monitor are open on first use; Acoustic Scene and Advanced Tools are closed. Guided and Advanced are mutually exclusive accordions; Live Monitor remains independently available as the primary operating surface.

![Isaac Audio Sensors native Kit window](../../../exts/isaac_audio_sensors.omni/data/preview.png)

The fixed status strip remains visible below the scrollable content. Its priority is error, recording, active or stale-frame warning, last operational action, then ready. Errors identify the affected section and field or action with a direct recovery instruction. View code reads controller state and invokes controller actions only. It does not access USD, files, or recording internals directly.

## Guided Workflow

The panel expands the current step and shows the next action. Use Back
to revise settings. A blocked step shows the problem and how to recover.

| Step | What happens |
| --- | --- |
| Setup | Apply a preset with explicit `manual_free_field` and bind the scene. |
| Validate | Check the stage, backend, device, sources, array, environment, attachment and calibration. Refresh stale capability information. |
| Run | Start the same sensor used by Live Monitor. |
| Inspect | Review the frame and accept it before recording. |
| Record | Start recording, then choose **Stop & Finalize** or **Cancel**. A simulator reset starts a new episode. Partial and failed sessions stay incomplete. |
| Export | Validate the recording, apply any requested split and list the exported files. |

The local collapse preference lives at
`/persistent/exts/isaac_audio_sensors.omni/ui/guided_collapsed` and stays
outside exported configuration. Guided opens by default, including when
`carb.settings` is unavailable. Set `guided_mode_enabled=False` to hide it.

### Headless recording

With an active Isaac Sim stage, pass an `ExtensionController` to
`isaac_audio_sensors.kit.headless.HeadlessGuidedSession`. The CLI adapter
creates its own controller. To run the workflow from the initialized
simulator process, use an exported Kit configuration summary and fresh
output directories.

```python
from isaac_audio_sensors.cli import main

result = main([
    "guided", "run-headless", "settings.json",
    "--session-dir", "build/session",
    "--export-dir", "build/export",
    "--frames", "40", "--json", "-",
])
```

Use `--seconds` in place of `--frames` for a duration. The adapter returns
zero on success. The [standalone CLI](getting-started.md#first-cli-workflow)
uses a separate TOML scene for analytic simulation.

## Live Monitor

Live Monitor shows sensor state, producer, frame freshness, observation count, and waveform availability on separate rows. Frame freshness uses an internal monotonic UI receipt clock, while the full frame ID and simulated timestamp remain in Advanced Tools. One compact contextual button starts or stops the sensor.

The GUI stores one complete current frame; metadata, mixture RMS and observed events derive from it. Current details show every retained event, activity, localization availability, sample rate, reported method/role, causal context and truncation. Missing diagnostics remain unavailable rather than being interpreted as silence. New GUI arrays default to 16 kHz; existing arrays, applied profiles and imported rates remain explicit. DOA activation is still optional. Stereo and other supported planar rates retain their separate single-event role.

Up to eight mixture RMS meters use a `-60 ... 0 dBFS` scale. History retains at most 50 observed events and shows its latest three entries, independently of the current frame. Repeated reads do not append duplicate events; an empty current frame clears its directions. Reset, reconfiguration, close and capture failure invalidate current data and episode history. Configuration import restores settings but never revives exported observations.

## Advanced Tools

Advanced Tools contains the specialist controls for stage and selection, array, source, sensor settings and debug, acoustic environment, Sensor WAV output, Kit scene audition, Replicator, export, and configuration. The environment section selects `unconfigured`, `manual_free_field`, `anchor`, or `auto`, exposes the anchor and containment tolerance where applicable, and retains the three PyRoom solver settings. `unconfigured` blocks validation and sensor start; there is no array-centered fallback. Stage binding uses one `Bind selection as` selector and `Bind Selected`; position authoring uses a preset selector and `Apply Position Preset`. Known profiles and rigs are selected with combo boxes and validated by Apply rather than duplicate selection buttons.

Numeric settings use drag widgets, including the required finite `Activity dBFS` threshold; DOA is a default-off Boolean control. Enumerated choices use combo boxes, and string fields remain limited to identifiers, paths, and free text. Configuration import parses all fields into a candidate before closing the live session or applying state. Invalid input, including malformed recorder counters or overlay entries, leaves the current configuration and session intact. Scalar fields share one import/export definition. Color styling distinguishes editable, action-populated, read-only, and invalid fields. All maintained controller capabilities remain reachable here without duplicating lifecycle controls that are simultaneously visible in Live Monitor.

Replicator controls the optional Omniverse writer; Export writes the latest frame, JSONL streams, and reusable `ias.omni_extension_binding.v7` configuration. Binding v7 requires exact Auditok `activity_detection` plus `direction_estimation: {"enabled": bool}` and retains the analytic solver, environment, and provenance sections. It serializes neither an estimator ID nor ambiguity policy. Binding v6 and older inputs are rejected without compatibility parsers.

Viewport follow-selection and live pose synchronization let manipulator edits update the selected stage entities without copying transforms into task-specific code.

## OmniGraph and Replicator

When `omni.graph.core` is available, the extension registers `isaac_audio_sensors.omni.IsaacAudioSensorFrame` version 2 through `og.register_node_type` without `.ogn` code generation.

The node publishes the latest frame ID, timestamp, observation count, first observed bearing/sector, microphone IDs/RMS, and JSON payload, optionally filtered by array key.

Replicator integration is a lazy Isaac bridge used by the extension; core frames, package JSON/JSONL writers, the base sensor capture path, and Isaac Lab do not require it. The registered writer receives frames directly from extension updates. `Start Replicator` enables frame dispatch only after writer initialization succeeds. `Stop Replicator` clears Enable and active recording before stopping the writer, retaining output settings, counters, and artifacts; sensor acquisition and the timeline continue independently. Repeated Stop is safe, and Start re-enables recording for the next session. Failed Start or Stop leaves dispatch disabled and reports the action error. Manually enabling dispatch without starting a recorder still reports the missing-start error. The v1 payload and configuration retain `annotator_name` as compatibility metadata, but no runtime annotator is registered.

Kit services own profile libraries, validation, output paths, and application persistence. The sensor-session service appends JSONL only for new frames and may inject a constructed core `WaveformSink`; the live sensor uses and closes that sink without knowing UI paths or output modes. The sensor also retains the exact latest signal block independently. Guided dataset recording consumes that block directly, so it neither rereads a WAV nor depends on Sensor WAV output being enabled. Its session channel order comes from the captured frame, preserving the producer's PCM-row and microphone-geometry correspondence. USD child discovery can have a different order from the named layout; quad child prims use `front, left, rear, right`. Recording requires a captured frame, and subsequent channel-order changes still fail the recorder's contract checks.

## Troubleshooting

If there is no stage or selection, create/open a stage and refresh before authoring; every prim path must be absolute.

If discovery is empty, verify the selected roots and authored metadata, then run rediscovery; if a moved prim does not change a frame, verify live pose sync, cache invalidation, and the stage time code.

If start/update fails, read the exact validation finding for backend, dependency, device, array geometry, source, environment mode/resolution, or output path instead of changing unrelated settings. Marked candidates require `ias:environment_kind` plus `ias:environment_id`; use an explicit anchor when automatic selection is ambiguous.

If overlays or OmniGraph are unavailable, distinguish optional Kit-service absence from sensor failure; frame JSON and structured diagnostics remain the primary contract.

If Replicator is unavailable, use package JSON/JSONL or the generic session recorder; a Replicator blocker must not be reported as a core package failure.

If Kit mix capture is refused, verify that at least one `OmniSound` has a real `filePath` and has finished loading. `generated://` sources are valid for SDK backends but are not playable Kit assets. Treat the captured WAV only as a qualitative active-listener/device mix; use Sensor WAV output for microphone-array channels.

Forced updates on a paused timeline can repeat the same signal window. The common pipeline treats those repeats as discontinuities: repeated 50 ms snapshots cannot satisfy Auditok's 100 ms minimum activity. Advance sample time contiguously for streaming activity; inactive snapshots still update microphone meters and preserve genuine earlier activity in UI history.

## Acoustic scene preparation

The **Acoustic Scene** section imports the open composed stage and supports
multiple-object selection, inclusion/exclusion, material coefficients,
construction grouping, defaults, name associations and Undo/Redo. It shares
`AcousticSceneSession` with Python and writes corrections to the current USD
edit target. Save the stage normally to persist edits. The panel refreshes
prepared geometry/poses at 10 Hz; it does not start geometry-backed audio.

The preparation editor uses the same collapsible-section pattern and field
styling as Advanced Tools. Scene roots can be populated from Stage/viewport
selection, or cleared with Entire stage. Object rows distinguish inclusion,
motion and material origin; clicking a name replaces selection and +/- extends
it. Filters expose selected, dynamic, excluded and fallback objects. Component
selection shows effective descendant materials, including per-face differences.

Coefficient fields follow selection, show Mixed when values/frequencies differ,
and retain pending inputs while unrelated UI updates occur. Each family has its
own frequencies. Apply edited coefficients validates the whole pending edit
before writing only changed families. An empty field does not silently erase an
override; Reset explicitly removes that family's local coefficients. Restore
automatic material clears all local acoustic material overrides. Assign preset
replaces those overrides with the chosen preset; documented scattering can be
assigned independently. Sources and effective Steam values are a separate
read-only section. Legacy nominal presets are visibly labelled and retained.

Structures and acoustic geometry offers grouping without reparenting and a
selection-based proxy workflow: remember selected proxy targets, select the
owner, then assign. These USD relationship edits use the same Undo/Redo command
as material changes, including Undo/Redo after import roots change.
Instance proxies still require authoring at the instance
root or source material. Issues and provider separates geometry verification
from audio production. All sections operate through the shared session service.


Preparation works without the native library; geometry verification is separate
from audio production. See [[topics/geometry-acoustics|Geometry Acoustics]] for
Python usage, pinned native builds, metadata, operating controls, and limitations.

## Version Notes

- 2026-10-08: Configuration import is transactional; USD adapters use standard methods. Prior changes and migrations are recorded in the changelog and [[decisions/product-boundary-and-compatibility|compatibility decision]].
