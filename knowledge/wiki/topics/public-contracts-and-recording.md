# Public Contracts and Recording

## MicrophoneSignalBlock

`MicrophoneSignalBlock` is the simulator-independent runtime output of a propagation or capture producer. It is public from both `isaac_audio_sensors.core` and `isaac_audio_sensors.core.types` without making either import NumPy eagerly.

Every block contains a copied, C-contiguous, read-only `float32` matrix shaped `[microphone, sample]`; ordered, non-empty, unique `microphone_ids`; matching finite array-local `microphone_positions_m` in canonical meters; `array_id`; positive `sample_rate_hz`; an `AudioTimeWindow`; a named `clock_domain`; explicit Boolean `discontinuity`; Boolean `channel_validity` and Boolean-or-null `channel_clipping` per microphone; `producer_id`; provenance; and concise operational diagnostics. The sample axis must equal `max(1, round((end_time_s - start_time_s) * sample_rate_hz))`, and every sample must be finite. The analytic producer follows `MicrophoneArraySpec` order and marks all simulated channels valid.

The block is the final observed microphone mixture after propagation, directivity, occlusion, gain, and enabled effects. It has no source axis and contains no world/source geometry, pose, source identity, detections, stems, waveform paths, or serialized-schema representation. Source signals and stems may exist only inside a producer's private render.

Sample amplitude uses a digital reference of 1.0. Values beyond +/-1 remain unchanged; unit-reference dBFS is not measured dB SPL. `channel_clipping` reports known saturation anywhere in production of the returned samples: true means known clipping, false means known absence, and null means unknown. Final amplitude alone cannot establish earlier clipping. Analytic electronics checks saturation and quantizer limiting only within the returned window, excluding the private render tail; disabled electronics reports false.

`clock_domain` identifies the sample timeline, including its origin, independently of delivery time. The sample rate is nominal; producers report measured drift, buffer latency, nominal gains, calibration evidence, and applied corrections in producer-owned `diagnostics.acquisition`. Null acquisition means unknown, not zero drift, unity gain, or calibrated hardware. Analytic acquisition metadata labels drift as configured, exposes nominal microphone gains and applied channel corrections separately, and declares no measured calibration or delivery latency. This metadata never drives perception or applies corrections automatically. A producer must signal discontinuity for a restart or fault hidden by otherwise contiguous timestamps.

Native Geometry reports saturation and quantizer limiting on each returned
block. The [Lab diagnostics](isaac-lab-integration.md#acquisition-faults-and-recovery)
expose these flags at the acquisition rate independently of policy polling.

## AudioSensorFrame

Frame v4 makes `DoaEstimate.bearing_confidence` nullable, with default `None`. Null means unavailable; numeric zero is an available zero reliability score. This remains estimator-local, not a calibrated probability. The GUI displays unavailable confidence as `N/A`; NumPy learning and Lab buffers use zero padding with a false confidence mask independently of the direction mask. Recording and replay preserve null exactly. Frame v1-v3 inputs are rejected without compatibility readers; archived recordings retain their original version and are not rewritten. Dataset manifest v4 and frame-record v2 are unchanged.

`AudioSensorFrame` is the package-native sensor and trace contract with schema version `ias.audio_sensor_frame.v4`, independent from the Python package version.

Every frame identifies its producer, array, required time window, selected-array sample rate, ordered channel validity by microphone identifier, frame index, coordinate convention, units, provenance, output observation bound, observations, aggregate microphone RMS values, waveform paths, and diagnostics. Its serialized `timestamp_ms` is not an independent input: the model derives it exclusively as `int(round(start_time_s * 1000.0))`. `waveform_paths` contains references managed by recording services; perception itself writes no files and initializes the field empty.

Allowed provenance values remain `synthetic/core`, `room_acoustics`, `isaac_live`, `replay/trace`, and `physical_capture`. `room_acoustics` is historical serialized provenance, not a selectable runtime backend.

The serialized label is `x_forward_y_right_z_up_clockwise_bearing`.
It describes local `+X` forward, `+Y` right and `+Z` up, with clockwise
bearings in degrees. Positions use meters and orientations use XYZW
quaternions. Check the physical mount before using the label. The
[unreflected Lab binding](isaac-lab-integration.md#array-axes-in-lab)
measures positive angles toward local `+Y`, which is **left** on the
tested right-handed mount. The label alone would reverse steering on
that mount. Keep the original angles and metadata in archived data.

`AudioObservation` contains exactly `observation_id`, `origin`, `detector_id`, optional finite `detection_score`, optional `doa`, and non-privileged diagnostics. `ObservationOrigin` has only `signal_derived` and `external_system`. Observations contain no source identity, class, source pose, oracle geometry, asset reference, occlusion truth, or per-source delay/RMS. A missing DOA means localization was not run; a present unresolved `DoaEstimate` records that localization ran without a unique valid direction.

`ActivityDecision` is the non-serialized result of one detector update. It requires an exact Boolean `active`, accepts optional `activity_probability` only in `[0, 1]`, and copies its diagnostics. For pipeline-produced signal-derived observations, that probability is the sole `detection_score` meaning; detectors without a justified probability return `None` and report energy, threshold, or margin values only as diagnostics. The Boolean has no “not ready” interpretation, so a detector must not report `active=False` merely because calibration is incomplete.

`DoaEstimate.candidate_bearing_deg`, `ambiguity_class`, and `ambiguity_reason` preserve physically compatible direction evidence for downstream use. A two-microphone result may carry both azimuth candidates, no selected bearing or sector, and zero confidence. This includes energetic identical channels: zero TDOA yields the two physical bearings at 0 and 180 degrees, while true silence remains unresolved `low_information`. `bearing_confidence` is an estimator-local reliability ordering in `[0, 1]`, not a probability or a value comparable across estimators without calibration. Core configuration and APIs expose no ambiguity policy or contextual prior.

`AudioTimeWindow` contains only required `start_time_s`, `end_time_s`, and `frame_index`. `MicrophoneArraySpec.sample_rate_hz`, defaulting to 48 kHz, is the sole runtime sample-rate authority. `AudioSensorFrame.sample_rate_hz` is the output projection of the selected array value; neither `AudioTimeWindow`, `AudioSensorConfig`, nor `[audio]` carries another sample-rate field.

`AudioPerceptionPipeline.process()` accepts a `MicrophoneSignalBlock`, its exact `MicrophoneArraySpec`, frame identity, and optional typed external observations. It validates array ID, sample rate, microphone order, and geometry; passes only valid channels to the injected `ActivityDetector.detect()` in their original order; and skips perception when no channel is valid. The detector object supplies its own stable identifier and returns `ActivityDecision`; there is no parallel `detector_id` pipeline argument. Inactive output emits no observation. Without an event localizer, active output emits one `signal_derived` observation. An injected `event_localizer` instead emits a variable event sequence, runs with at least two valid channels, and leaves individual detection scores absent; Auditok activity stays global. Aggregate RMS always comes from the observed block, never scene/source truth.

For an injected single estimator, frame `perception.localization` reports
`events` and the post-policy `resolved` flag. An ambiguous or unstable
result keeps its reason without selecting a point. Missing context,
unsupported geometry or rate and insufficient channels are `unavailable`.
An inactive ready detector reports `no_events`. Per-observation diagnostics
retain the estimator details. This corrects the stale `not_run` status
observed in the [transfer study](../experiments/sdk-paper-transfer.md).

`DoaEstimator.estimate(samples, microphone_positions_m, sample_rate_hz)` returns
one `DoaEstimate` and diagnostics. It receives only read-only valid rows of the
combined block and corresponding array-local XYZ positions. The
[event localizer](#plugins-and-capabilities) can instead return a sequence.
Choose the [estimator and context](direction-estimation.md) to match geometry
and rate.

The pipeline retains causal audio through inactive ticks, estimates only on
active ticks and reports `unavailable` with `insufficient_context` until
the event localizer is ready. A completed empty decision is `no_events`.
Events sort by bearing, elevation and candidates. IDs are frame-local.

The single-event role retains an unresolved warm-up estimate. A resolved
jump of at least 150° triggers `temporal_instability`. The next active tick
must confirm the new lobe within 30°. Inactivity clears stable and pending
bearings while preserving audio history.

`AudioPerceptionPipeline.reset()` forwards reset to each injected stateful detector or estimator object exactly once by identity. Lifecycle owners still reset at episode and replay boundaries. One pipeline-owned continuity check now resets both plugins and all DOA context for declared faults, no valid channels, identity/clock/rate/layout changes, and gaps, overlaps, or backwards windows. A single `perception.reset_reason` records the first applicable cause. Timestamp comparison uses a small absolute/ULP tolerance, never a tolerance proportional to clock origin. Rigid array motion and provenance-only changes do not reset a contiguous signal. Missing channels retain their declared rows and validity masks; finite placeholder samples never enter perception.

Processing copies producer diagnostics and adds `signal` geometry, clock, discontinuity, clipping, and the unit amplitude reference beside `perception`. These namespaces survive ordinary frame recording/replay without a schema revision. Recorder `is_reset` and gap accounting remain caller/recorder-owned; pipeline resets do not invent recorder reset markers. No IO or calibration application occurs in perception.

Host processing duration, delivered-block-to-frame response, and delivery intervals belong in consumer reports, outside deterministic sensor frames. A common received-reference alignment permits comparison but does not establish physical emission time or absolute latency. [[implementation_phases/06-simulated-and-real-signal-parity|Subphase 06.3]] validates identical-sample observations and recording/replay across the maintained mono, stereo, and planar-array roles.

Signal-derived output precedes external observations in deterministic order. Observation IDs must be unique before `max_observations` is applied, and the cap never compares producer-specific scores. `None` is unlimited and zero preserves waveform and aggregate RMS, still advances stateful detection, and emits no observations. Subphase 03.3 injects the registered Auditok detector into maintained scalar consumers only when they own an explicit threshold. Direct callers of `simulate_frame()` and `AudioPerceptionPipeline`, including downstream detectorless compositions, remain fully explicit.

`SourceOcclusion` is the simulator-independent direct-path attenuation input. It requires array/source identity and exact blocked and broadband-attenuation maps for every microphone; optional spectral rows align with positive ordered band centers. Invalid identifiers, microphone coverage, non-finite or negative attenuation, inconsistent unblocked state, or row lengths fail closed. Per-record model, hit-path, and material fields have no aliases. Occlusion affects the rendered signal and aggregate RMS but is not copied into an observation as oracle truth.

### Adaptive event support

With [adaptive localization](direction-estimation.md#adaptive-localization),
`bearing_confidence` for a selected ray describes recent spatial support in the array frame. For a response B
at the nearest steering node and M valid microphones, planar support is
`clip((M B - 1)/(M - 1), 0, 1)`. This subtracts the expected incoherent
share of normalized steered power. For a 3D ray, subtract the largest
such support more than 45° away and clamp at zero. A competing reflection,
a second source or a broad vertical lobe can all reduce this margin. The
two scales differ. A zero margin still has a valid confidence mask.

Four recent 25 ms Hann slices use soft spectral whitening. The pool weights each slice by RMS and squared
excess coherence of its strongest unwhitened beam. A coherent reflection
or broad lobe can still produce a high score. A valid weak event can have
little support in the mixture. The score does not measure probability,
event count, identity, or confidence that every source was recovered.

A horizontal stereo result can carry two candidates in one `ambiguous_mirror`
event with numeric zero point confidence and no selected bearing. An absent
estimate stays absent. The available sample count can exceed the required
count. Use the context completion flag for readiness and inspect
`perception.localization` for effective settings. Detection scores remain
independent and optional.

With standard Auditok timing the adaptive pipeline uses the configured
energy threshold on current 50 ms slices of 50 or 100 ms blocks. On
266-, 267-, 533- and 534-sample blocks at 16 kHz it checks the whole
block. A shorter arrival can qualify if every valid channel reaches threshold in the same
10 ms slice. For a partial final slice the last 160 samples are
also checked, overlapping the preceding slice. No samples are borrowed
from the previous read. `detector_diagnostics.token_active` preserves the original
token decision. This can produce a new activity edge sooner, and can
end a token before its silence allowance expires. Other detector settings
retain their own decision. Always check activity and direction separately.

## Versioned Schemas

The shipped schemas are `ias.audio_sensor_frame.v4`, `ias.audio_dataset_manifest.v4`, and `ias.audio_calibration_profile.v1` under `src/isaac_audio_sensors/schemas/`. Dataset frame records are v2 and embed frame v4. Each frame record keeps supervision separate from its observations.

The three Python generators are authoritative. Checked package resources and exports from `write_json_schema` must remain byte-identical deterministic JSON; schema export never reads documentation files.

Generators are public under `isaac_audio_sensors.schemas.generate`; dataset manifests and their canonical `manifest_from_dict`, `manifest_to_dict`, `read_dataset_manifest`, and `write_dataset_manifest` services are public under `isaac_audio_sensors.recording`.

Package and schema versions advance independently. Frame v4 represents unavailable
bearing confidence as null. A measured zero remains a number. The schema version
changes when a serialized shape or meaning becomes incompatible.

## Configuration and Runtime Profiles

`AudioSensorConfig` validates simulator-independent scene, audio, source, array, environment, backend, runtime-profile, analytic-solver, and effects settings from TOML before simulation. Each `arrays.*.sample_rate_hz` value is a positive integer, defaults to 48 kHz, and effects are validated for every configured array rate. `[audio].sample_rate_hz` is rejected. `[audio.analytic_acoustics]` owns `max_order`, `air_absorption`, and `ray_tracing`; the removed `[audio.room_acoustics]` table has no parser. It validates meters and Z-up without storing fixed-value convention fields. Isaac Lab configuration belongs to `isaac_audio_sensors.lab.AudioArraySensorCfg`.

Sources and microphones own their directivity. TOML accepts only `omni`, `cardioid`, `supercardioid`, and `figure_eight`; non-omni sources require world orientation and non-omni microphones require relative orientation. `[audio.effects.directivity]` is an unknown key in v3 rather than a deprecated alias.

`waveform_fidelity` is the default runtime profile and permits waveform-producing behavior; `training_features` is a constrained feature-oriented profile and rejects incompatible waveform export. Core TOML no longer selects `doa_estimator`; an optional existing `DoaEstimator` is injected into `AudioPerceptionPipeline` with its detector.

Unknown backends, profiles, coordinate conventions, removed `tdoa_ambiguity_policy` or `doa_estimator` configuration, invalid time windows, invalid array geometry, and unsupported combinations fail closed. Signal propagation supports mono arrays because it performs no localization. Perception skips DOA below two valid channels; individual estimators retain their own geometry requirements.

## Plugins and Capabilities

Import-safe protocols define propagation backends, activity detectors, DOA estimators, event localizers, and audio feature extractors. `EventLocalizer.localize(samples, microphone_positions_m, sample_rate_hz)` returns `(sequence[DoaEstimate], diagnostics)`; diagnostics distinguish `events`, `no_events` and `unavailable`. Its injection is mutually exclusive with `doa_estimator`. Ambiguous candidates within one estimate are not separate events; no serialized schema changes are needed. Internal fitted strengths are diagnostic only, with no individual probability; the legacy sparse profiles leave `bearing_confidence` at its default `None` and report confidence availability as false. The adaptive profile reports the spatial support described above. `ActivityDetector` requires `detector_id`, `detect(samples, sample_rate_hz) -> ActivityDecision`, and `reset()`; detector state owns temporal smoothing and event boundaries.

The [localization study](../experiments/04-4-multisource-localization.md)
records the evidence for the mixture-only interface.

`AuditokActivityDetector` is public from `core.plugins` and requires `energy_threshold_dbfs`; its initial temporal defaults are 50 ms analysis, 100 ms minimum activity, and 100 ms maximum silence. It feeds Auditok 0.5.2 native-endian IEEE-754 float32 frames in sample-major/channel-interleaved order, not integer PCM. Auditok scales those samples by 32768, so IAS converts thresholds and energies by `20 log10(32768)` while keeping all public diagnostics in dBFS. The `any`-channel policy takes the maximum per-channel energy and avoids cross-channel cancellation.

The adapter reconstructs Auditok tokenization from bounded, analysis-window-aligned past context plus the current block. Its decision is active only when a token overlaps that block. `reset()` makes subsequent behavior equivalent to a fresh instance. Sample rate or channel-count changes fail until reset. Initial calibration is a separate pre-stream experiment. A resulting numeric threshold may construct the fixed detector. The candidate percentile, margin, floor, and duration are not public defaults.

With [[topics/direction-estimation#Dynamic localization|dynamic localization]]
and standard Auditok timing, `AudioPerceptionPipeline` can set
`perception.activity_detected` early for a coherent late arrival. It marks
`perception.detector_diagnostics.spatial_onset=True` on that read.
The adapter's token state stays unchanged. Calling the localizer directly
skips this pipeline check. Custom detectors keep their own decisions.

Every propagation backend implements `propagate(scene, array_id, time_window) -> MicrophoneSignalBlock`. The snapshot is the only array-state authority for simulated propagation; the identifier is a selector, and missing identifiers raise the clear `AudioSceneSnapshot.array_by_id()` error before rendering.

`core.simulation.simulate_frame()` is the public module-level composition boundary above the plugin protocol. It calls `propagate()` once, resolves the exact snapshot array, runs perception with deterministic frame identity, optionally passes the same block to a waveform sink, and returns the frame and block. It is not re-exported from the package root. `propagate()` itself performs no frame construction or persistence, and `AnalyticAcoustics` has no `simulate()` compatibility method.

`core.simulation.simulate_from_config()` is the higher-level maintained scalar entry point. It requires keyword-only `energy_threshold_dbfs`, accepts `doa_enabled=False`, resolves the standard pipeline internally, and returns the frame while leaving `AudioSensorConfig`, TOML, and the low-level composition contracts unchanged.

Capability declarations record identifiers, profiles, device support, `PluginDeclaration.output_contract`, determinism, dependencies, and provider provenance. Activity declarations require scalar `ActivityDecision` output and registry resolution rejects a detector whose instance identifier differs from its declaration. `get_backend()` is the sole public propagation-backend resolver, while `registered_backend_ids()` is the authoritative built-in backend inventory.

Registry resolution rejects duplicate declarations, unknown identifiers, unavailable dependencies, unsupported devices/profiles, factory results that do not satisfy `PropagationBackend`, and mismatched `backend_id` values. Dependency and capability checks occur before backend construction.

The built-in propagation registry contains only `analytic_acoustics`, and the built-in activity-detector registry contains only `auditok`; resolution requires `factory_kwargs={"energy_threshold_dbfs": ...}`. The DOA registry contains only `tdoa_least_squares` and optional `pyroomacoustics_srp`; removed IDs are unknown and have no aliases. `discover_capabilities()` reports each maintained level and optional feature as `bundled`, `external`, or `absent`. Standard Python installs Auditok with Core and resolves room, WPE and FLAC dependencies from the `room` extra. The [Kit archive](validation-and-release.md#offline-kit-archive) includes eight dependencies. Modules already loaded by the host can remain external.

## Trace IO

External physical producers use `provenance="physical_capture"`. Readers must support this provenance value. Device/file identity stays in acquisition diagnostics; replayed physical samples retain their acquisition origin. Physical sessions use manifest `time_base="monotonic"`, with the sample-clock domain separately recorded.

JSON frame files and JSONL streams use deterministic serialization and round-trip through the public frame model.

Readers require the exact v4 frame shape; writers emit that same deterministic shape. A reader reconstructs the frame from `start_time_s` and rejects any serialized `timestamp_ms` that does not equal the derived value. Frame v1-v3 compatibility parsing is absent from the current package. Recorded producer identifiers describe provenance but do not become runtime selectors.

Tracked v4 examples under `examples/traces/` cover a minimal zero-observation frame, one resolved observation, and external/unresolved observation records.

## Dataset Supervision

Subphase 05.1 provides `recording.FrameTruth`, `TruthEvent`, `AnnotationRecord`, and `simulate_dataset_frame()`. The dataset-owned simulation function returns observed frame, immutable signal block, and separate truth from one analytic render. Per-source identity, authored class, snapshot geometry, emission, received evidence, occlusion, and asset references never enter `AudioObservation`, signal blocks, or perception inputs.

Truth distinguishes missing supervision from a known empty scene. Observation and truth cardinalities are independent. Annotation provenance and explicit references belong beside the frame. Received RMS describes linear source stems before mixture effects; mixture residual RMS includes noise, electronics, and float32 conversion and is not a pure-noise or SNR estimate. No automatic audibility decision or matching is provided. Truth window fields match the frame exactly; received and residual maps cover the same microphone IDs. Scalar energy values are finite and nonnegative. Snapshot positions use world meters and XYZW orientation; bearing/elevation use the frame coordinate convention. Exact semantics and implementation status are owned by [[implementation_phases/05-ground-truth-and-learning-datasets|Plan 05]].

## Dataset Sessions

Manifest v4 preserves the stable acquisition `session_id` introduced in v3, defaulted from the initial `dataset_id` by the recorder and preserved by FLAC export. Optional episode `trajectory_id` and `source_asset_ids` are caller-declared global identities for learning splits; null assets mean unknown inventory, while an empty list means known empty. These fields survive recorder state v2 recovery. Frame-record v2 remains current; the later confidence-availability correction replaces sensor frame v3 with v4.

Manifest v4 removes episode `array_poses`, `labels`, and `visual_sync_asset_ids`, `ManifestPose`, and the `visual_sync` asset kind. Per-frame observations, truth, and annotations remain separate. Statistics no longer expose `label_counts`, `visual_sync_count`, JSON `labels`, or `modalities.visual_sync_count`; no replacement counters or label conversion are added.

The recording subsystem writes a finalized session with a root manifest, canonical session configuration, deterministic shard directories, frame records, audio payloads when enabled, and completion markers that bind promoted shard content.

The public recording surface contains the learning sample/dataset/collation APIs, manifest/provenance models, `AppendFrameResult`, `LoadedFrame`, `ReplayEvent`, split/statistics/validation reports, `SessionRecorder`, `SessionDataset`, replay, validation, FLAC export, manifest IO, and split-plan services. `DatasetLayoutError`, `DatasetSplitError`, and `SessionRecorderError` are the public failures; writer, checkpoint, carry, marker, planner, and filesystem details are internal.

`SessionRecorder.append_frame()` accepts one `AudioSensorFrame` and a `MicrophoneSignalBlock | None`, uses the frame timestamp for automatic time-gap diagnostics, and accepts keyword-only `is_reset=False`, `truth=None`, and `annotations=()`. Truth and annotation references are validated before frame state advances; invalid inputs follow existing drop accounting. The recorder verifies array, producer, sample rate, window, frame index, microphone order, channel validity, and session configuration before consuming the immutable samples. It does not require equal frame/block provenance because an Isaac-owned `isaac_live` frame may derive from an analytic producer block. `None` remains valid for metadata-only sessions, and hop/overlap carry remains recorder-owned. `cancel()` finalizes an incomplete session; class methods own resume and finalization recovery.

Every canonical `ias.dataset_frame_record.v2` row contains its dataset/episode identity, audio sample bounds, `frame`, nullable `truth`, and an `annotations` array. Truth contains a `truth_events` array independently of `frame.observations`. A known empty scene has a non-null truth record with no events; unavailable truth is null. `LoadedFrame` exposes `frame`, `truth`, and `annotations` separately. Replay preserves these fields and FLAC copies the JSONL rows unchanged. No per-source waveform is stored.

Durable staging and atomic promotion prevent a partial write from appearing as a completed shard. Manifest and split-plan writes are atomic, and manifest input must already match the canonical v4 representation rather than relying on type coercion.

`SessionDataset` verifies lifecycle, manifest/configuration agreement, completion markers, record order, audio joins, frame sample rate/channel IDs, exact reset alignment, and optional checksums before exposing records. The recorder also rejects channel-ID mismatches in metadata-only captures before advancing accepted frame state. Loader and validation call the same canonical frame-record parser directly. Replay uses the checked episode stream for timestamp, reset, and count guarantees. Corrupt or incomplete shards are not silently treated as valid data, and layout failures carry stable code, location, and detail fields.

Validation checks manifest/schema consistency, shard tiling and lifecycle, frame records, split-group isolation, waveform finiteness when requested, and preserved time-gap accounting.

Deterministic split planning keeps one split group together, statistics stream verified records, FLAC export is optional, and replay is ordered and read-only.

When comparing a float WAV session to its 16-bit FLAC export, cast the
integer output of `SessionDataset.read_frame_audio()` to float and divide
by 32,768 first. Check the manifest dtype before applying any scaling.
For learning, use the dataset API's normalized waveforms.

### Reusing a recording for perception

Use `dataset = SessionDataset.open(path)` and pass each record from
`dataset.iter_records()` to `dataset.read_signal_block(record)`. This restores
one immutable float32 mixture in manifest order. A loaded record belongs to
its session directory. Independent handles on that directory can share
records. Both audio readers reject a record loaded from a different directory,
even when all shard names and sample offsets match. It uses the original frame
window and provenance, local geometry, validity, clipping, sample clock and
discontinuity. Integer FLAC uses the same unit conversion as learning samples.
Reconstruction excludes observations, poses, acquisition diagnostics, truth
and annotations. Reset stateful estimators at episode starts and explicit
reset markers as well as signal breaks.

Both fixed and measured writers now retain the block's signal metadata and
reject conflicts. For older records without it, missing PCM or incompatible
metadata, reconstruction raises `DatasetLayoutError`. Use `read_frame_audio`
for raw samples and supply independently verified geometry if needed.

### Recording from Isaac Lab

Enable the [entity waveform history](isaac-lab-integration.md#received-audio-on-cuda)
and retain at least one complete detector interval. The
[live example](../../../examples/isaac_lab/live_waveform.py) uses 1,600 samples
per 10 Hz interval. Its [session helper](../../../examples/isaac_lab/recording_session.py)
configures aligned non-overlapping frames and opens them outside Isaac.

```python
# After begin_episode, start index and next_sample at zero for this row.
frame, signal = sensor.recording_frame(
    0, frame_index=index, expected_start_sample=next_sample
)
result = session.append_frame(frame, signal, is_reset=index == 0)
if not result.accepted:
    raise RuntimeError(result.reason)
next_sample = frame.diagnostics["lab"]["end_sample"]
index += 1
```

Call once per due observation, before the next physics update. This reads
the current observation and synchronously copies its received mixture and
masked fields to the host. It never consumes a waveform reader. The frame
stores sample-derived time, microphone order, validity, geometry and RMS.
The frame's `array_pose` is the mounted receiver pose at the last acquisition
update in world meters and XYZW. The `lab` diagnostics retain the sensor episode,
half-open sample range, truncation counts and episode physics time
`acquisition_time_s`. That time can lead the sample endpoint by a fraction of
one sample. Neither the pose nor physics time enters the policy projection.
`Pose3D` preserves quaternions already at unit length within four binary64
units of rounding at one. This prevents last-bit changes during canonical
trace replay. Other valid rotations are normalized as before. Unavailable scores stay absent. Lab exposes ambiguity as
a Boolean, so the frame records only generic ambiguity. With electronics
enabled, clipping over the whole interval is unknown. The latest acquisition
flag alone cannot describe a multi-tick interval. Pass labels separately to
`append_frame`.

Advance the expected position only after acceptance. A stale, skipped or
overwritten interval raises. End the episode on selective reset and start a
new one for that row. Use one recorder per independently resetting stream.

### Measured intervals

Set `variable_intervals=True` in the configuration and omit
`window_sample_count` and `hop_sample_count`. The recorder writes each
nonoverlapping block once. Keep the fixed options for overlap-add,
metadata-only frames or `preserve_time_gaps` silence insertion. The
existing v4 manifest binds the configuration. Frame-record v2 already
contains independent half-open shard offsets. No schema migration is needed.

Use `AudioTimeWindow.from_cadence(i, sample_rate_hz=16000, observation_rate_hz=60)`
for zero-based regular frames. The end is `(i + 1) * 16000 // 60`. Use
`AudioTimeWindow.from_samples(start, end, sample_rate_hz=rate, frame_index=i)`
for measured or short final intervals. Lab supplies the actual detector edges.
The clock starts at zero per episode. A gap requires a discontinuity on the
next block. Missing samples occupy no space in the shard. Repeats and
overlaps are rejected. A reset marker within an episode keeps its time base.

Read `LoadedFrame.episode_sample_range` or the learning context key of
the same name for the original interval. Use `audio_start_sample` and
`audio_end_sample` for the packed shard. Verify the entire iterator or run
`validate_dataset` to check both timelines. Collation masks the padded suffix.

After interruption, `SessionRecorder.resume` exposes
`next_dataset_frame_index` at the published boundary. Supply the exact
missing input again if available. Otherwise preserve an incomplete session
and begin a separate capture. `SessionDataset.open` requires explicit
`allow_incomplete=True` to inspect a canceled session.

### Background recording

Use `AsyncSessionRecorder` from `isaac_audio_sensors.recording` with the same
constructor arguments as `SessionRecorder`. Keep one producer per instance.
The worker owns the writer, including its SQLite index. Only host values
cross the queue. Lab completes transfers before returning the frame.
The same queue accepts typed frame and signal pairs from Python or Sim.

```python
with AsyncSessionRecorder(path, config, max_pending=32, **metadata) as session:
    session.begin_episode("room", "robot", "room")
    for index, (frame, signal) in enumerate(frames):
        session.submit(frame, signal, is_reset=index == 0)
print(session.stats.committed)
```

- `submit` copies the payload and returns the reserved dataset index. At
  capacity, including the in-flight job, it waits. Use `timeout=0` or a
  positive limit to raise `queue.Full` instead. Retry the identical input
  before advancing. The default holds up to 32 jobs. Size memory for the
  largest block and metadata, plus writer state and manifest timestamps.
- `stats` snapshots the accepted, queued, writing, written and committed counts,
  peak pending work, capacity rejections, wait and service times. A successful
  append can still be staged. `flush()` waits for appends and reports failures.
  Only `committed` is protected by published shard markers. `uncommitted`
  counts all accepted frames outside that prefix. `discarded` counts jobs
  skipped or failed before append completed.
- `end_episode()` drains in order. Normal context exit or `close()` ends
  an open episode, finalizes and joins. Exceptional exit or `cancel()` skips
  waiting jobs, lets the current append finish, discards unpublished work
  and writes an incomplete manifest. A writer failure stops later writes
  and propagates through the next operation or close. Always close the writer.
- After a crash, use `resume=True` with the original arguments on an
  unfinalized session. Replay the known suffix from
  `next_dataset_frame_index`, including previously queued frames. If the
  failure occurred during final manifest publication, use
  `SessionRecorder.recover_finalization` instead. Preserve the interrupted
  tree before attempting recovery.

For continuous capture use `shard_episode_aligned=False`. The writer checks
each serialized record as it arrives and verifies file digests and header
at promotion. Aligned episode packing buffers and checks the packed shard
at rollover. Close and cancellation recheck the complete file inventory,
hashes, headers, shard order and original markers. An altered marker, even
with matching replacement hashes, prevents publication. Recovery and
standalone validation still parse the records from disk. Close time scales
with the stored bytes and shard count.

## Learning Samples

Open complete artifact roots with `LearningDataset.open([root_a, root_b])`. Input paths and artifact `dataset_id` values must be unique; transformed artifacts may share acquisition `session_id`. Iteration preserves supplied artifact order and frame order. `iter_samples(with_audio=True, with_supervision=False, split=None)` yields `LearningSample(policy_inputs, frame, truth, annotations, context)`. Supervision is opt-in and never changes policy inputs. Frame metadata, IDs, poses, provenance, and free-form diagnostics stay outside the policy projection.

Policy arrays use float32 numerical values and boolean masks. Let C be channels, T the referenced audio length, O observations, and K the maximum candidate count for the corresponding angle axis within the sample:

| Fields | Sample shape | Meaning |
| --- | --- | --- |
| `waveform`, `audio_mask` | `(C, T)`, `(T,)` | Full-scale audio and stored-sample presence; waveform is `None` when absent or disabled. |
| `channel_validity` | `(C,)` | Recorded microphone validity, independent of padding. |
| `rms`, `rms_mask` | `(C,)` | Observed RMS and value availability in manifest channel order. |
| `observation_mask` | `(O,)` | Real observations rather than batch padding. |
| `detection_score`, `bearing_deg`, `elevation_deg`, `bearing_confidence`, and each corresponding `_mask` | `(O,)` | Observed estimates; unavailable scalars use zero with a false mask. |
| `candidate_bearing_deg`, `candidate_elevation_deg`, and each corresponding `_mask` | `(O, K)` | Candidate angles with separate bearing/elevation axes; no candidate pairing is invented. |

`context` carries `dataset_id`, `session_id`, `episode_id`, `dataset_frame_index`, `audio_reference=(shard_id, start_sample, end_sample)`, `sample_rate_hz`, `channel_order`, `episode_start`, and `is_reset`. A reset may occur inside an episode; these flags are not interchangeable. The authoritative half-open audio range can be shorter than the nominal frame window at a shard boundary. Missing audio has zero audio-mask length and is distinct from recorded silence. PCM16 and left-aligned PCM24 are converted to float32 full-scale amplitude; WAV amplitude is unchanged.

`collate_learning_samples(samples)` adds a leading batch dimension and pads variable axes with zero/false, without truncation. It rejects empty batches and mismatched sample rates/channel orders. With no audio in any sample, batch waveform remains `None`; otherwise absent audio rows are masked padding. It returns `policy_inputs` separately from ordered `frames`, `truth`, `annotations`, and `context` tuples. Ground truth remains ragged and independent of observation counts. Policy arrays and mappings are read-only; no additional waveform is serialized.

`build_split(ratios=..., seed=..., isolate_by=("scene", "trajectory", "asset"), kind="train_validation_test")` returns read-only artifact-ID assignments and installs them for `iter_samples(split=...)`. `fit_holdout` uses the existing fit/holdout partition convention. Sessions are always indivisible, including multiple exports of one acquisition. Shared selected identities connect sessions transitively. Missing selected identities and impossible partitions fail; ratios are frame-weighted targets and may not be exactly attainable. A failed split request clears any earlier assignment. These corpus assignments do not modify existing per-session manifest splits or create another stored split format. These are caller-declared identities: undisclosed asset reuse cannot be detected. [[implementation_phases/05-ground-truth-and-learning-datasets|Plan 05]] records their introduction.

The maintained `examples/core/learning_samples.py` example records generated signals in temporary sessions, splits the corpus, and collates a supervised batch. Only `batch["policy_inputs"]` is intended for the policy.

## Calibration Profiles

The calibration contract stores versioned, unit-explicit array and microphone corrections with provenance and validation rather than asserting unmeasured physical truth. Calibration gain remains data-only and is not injected automatically into runtime amplitude.

Applying relative geometry, gain, delay, polarity, response, confidence, or timing information requires values supported by the profile; absolute physical calibration and sim-to-real validity require external measurements and evidence. Downstream comparison retains original samples, nominal geometry, common plugin settings, independent resets, and raw endpoint clipping. The completed S4.5 gain-specific executable path is retired; its historical assessment remains evidence and admits no current correction. Correction admission and functional mapping verification remain separate from raw integration. [[implementation_phases/06-simulated-and-real-signal-parity|Plan 06]] records the physical reference case.

## Audio Asset References

Generated identifiers support deterministic examples; file-backed sources are loaded and resampled when the selected waveform backend requires audio; external corpora remain outside the repository and are referenced through user-owned paths. The generated or file sample amplitude is part of the asset. Nominal source `gain_db = 0` is unity, and WAV loading performs no automatic peak or RMS normalization.

Exported waveforms and recordings are runtime outputs, not tracked product source or embedded schema content.

## Compatibility

Use the exact v4 frame and observation shapes for both reading and writing.
See [[decisions/product-boundary-and-compatibility#Consumer readiness migration|Upgrading a consumer]]
for import paths, configuration changes, older recordings and sensor bindings.
