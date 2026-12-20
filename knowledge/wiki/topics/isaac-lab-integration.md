# Isaac Lab Integration

## Runtime Initialization

You can import `isaac_audio_sensors.lab` before starting Isaac. Start the
simulation before resolving the sensor classes. The [moving robot
example](../../../examples/isaac_lab/robot_audio.md) uses Lab 3
`launch_simulation` and captures three environments with a shared camera.
`AudioArraySensorCfg` and
`AudioArraySensor` inherit from `SensorBaseCfg` and `SensorBase`.

Choose `bind_entities` for live poses and CUDA perception. Choose
`bind_reference` for scalar processing of snapshots. Both return the
same [observation fields](#observation-contract). Entity bindings also expose opt-in
[received audio](#received-audio-on-cuda).

## Configuration

In an Isaac Lab scene, use `{ENV_REGEX_NS}/Robot/audio_array` as in
[the binding example](../../../examples/isaac_lab/isaac_lab_audio_observation.py).
For manually created environments such as `/World/perf/env_0`, use
`/World/perf/env_[0-9]+/AudioSensor`. Lab can match a regular expression
against the entire prim path. A trailing `.*` on the parent can count every
room or body below it as a separate environment. The number of matched parents
must equal the binding's environment count.

`AudioArraySensorCfg` inherits `prim_path`, `update_period` and `debug_vis`.
It also accepts backend, effects, speed of sound and analytic solver settings.
Both bindings require a finite `energy_threshold_dbfs`. The defaults are
`analytic_acoustics`, `doa_enabled=False`, `max_observations=1` and
`max_doa_candidates=2`. Capacities accept nonnegative integers, including
zero. Booleans are invalid. The simulation context selects the device.
Keep `debug_vis=False` because the sensor has no visualization implementation.

For direction estimates, choose the array geometry and [localization profile](direction-estimation.md#configure-a-profile)
before setting capacity. A two-microphone entity requires adaptive mode and
a horizontal baseline. Allow two candidate slots to keep both mirror bearings.
The default sparse path needs noncollinear microphones. Keep observation slots
for every event you want to retain, and inspect truncation counts.

## Received audio on CUDA

For either entity backend, set `audio_history_samples` to 1–16,000 in
`AudioArraySensorCfg`. Zero (default) disables reads and allocates no reader
state. [Stage the launcher dependencies](getting-started.md#isaac-runtime-and-development) first. The [runnable example](../../../examples/isaac_lab/live_waveform.py)
uses a scripted robot root, four microphones and the generated probe.

```python
# After binding and simulation initialization, before the first update
reader = sensor.audio_reader()
for tick in range(1, 61):
    sim.step(render=False)
    sensor.update(1 / 60)
    if tick % 3 == 0:
        block = reader.read(800)  # requires at least 800 history samples
        rms = (block.samples.square().sum(-1) / block.valid_samples[:, None].clamp_min(1)).sqrt()
    if tick % 6 == 0:
        data = sensor.data
        bearings = data.bearing_deg[data.bearing_deg_mask]
```

Each reader starts at the current acquisition endpoint. Read the oldest
unread prefix up to the requested width. A smaller read leaves a backlog.
Read again to drain it. `sensor.read_audio(width)` instead returns the latest
history without moving any cursor. Omit the width for the configured capacity.
The SDK gathers from perception's existing contiguous history. It neither
renders again nor synchronizes to size a result. Use ordered calls on the
simulation stream. Keep a returned batch as a snapshot. Its tensors can be
modified without affecting the sensor, the reader or future updates. Readers
survive selective reset and expire on simulator invalidation.

| AudioBatch field | Meaning |
| --- | --- |
| `samples` | CUDA float32 [N, C, width] in `microphone_ids` order, after propagation and enabled effects. `microphone_positions_m` gives matching array-local positions. No source axis. |
| `valid_samples`, `channel_validity` | Per-row valid prefix length and [N, C] Boolean mask. Ignore the zero-padded suffix. A present silent channel remains valid. |
| `episode_id`, `start_sample`, `end_sample` | Per-row integer reset generation and half-open episode range. `start_time_s` and `end_time_s` divide by `sample_rate_hz` (16,000). |
| `elapsed_s`, `acquired_samples` | Episode physics time and its sample endpoint. These can lead the block. Neither is wall readiness. |
| `fresh`, `discontinuity` | A reader has fresh data only for nonempty rows. A boundary indicates reset, producer break or loss since the previous read. A snapshot has no freshness comparison (`None`) and flags a boundary at its left edge. |
| `stream_start_sample`, `lost_samples`, `overflow_samples` | On a reader, lost positions are [stream_start_sample − lost_samples, stream_start_sample) across episodes, including skipped intervals and unread samples discarded at reset. Overflow counts the subset evicted from the current contiguous segment by capacity. History queries report zero reader loss. |

An old episode or a pre-gap suffix never shares a block with new data.
Inspect loss even on empty reads. Memory for a result scales with the selected
width. Holding every result indefinitely retains those caller-owned copies.
The scalar reference renders lazily on observation reads and rejects the live
option. For scalar PCM use the signal block returned by Core `simulate_frame`.

For synchronized storage, use [recording_frame](public-contracts-and-recording.md#recording-from-isaac-lab)
after each due observation. Choose [measured intervals](public-contracts-and-recording.md#measured-intervals) for fractional cadences. It copies a single row to the host.
Keep `sensor.data` read-only and copy any observation tensors you want to
retain. They share the sensor's live buffers, unlike returned audio batches.

### Choosing a reader

Use a separate `audio_reader()` per consumer that needs a sequence. Size
history for the longest wait between successful drains. At 16 kHz and
60 Hz physics, use at least `ceil(ticks * 16000 / 60)` samples. Include
any unread backlog. For a sliding context use `read_audio()`. To turn
overlapping snapshots into a stream, keep the previous stream endpoint
per row and trim its overlap before appending. The [two-mount comparison](../experiments/sdk-paper-readers.md)
shows what each approach retained.

1. On reset or discontinuity clear the affected row's cached command,
   estimator state and pending audio before interpreting freshness.
   Count `lost_samples` once, including the overflow subset.
2. Give a replacement only the valid prefix and mask. An empty prefix
   has no new evidence. On a fresh segment wait for enough complete
   input for that estimator. Preserve ambiguity and truncation masks.
3. Join policy data to the same row and episode using
   `processing_status["observation_valid"]` and
   `processing_status["observation_end_sample"]`. A bounded read can
   end before that observation. Copy needed fields before advancing.
   Record poses on the acquisition grid if the estimator uses motion.

### Acquisition faults and recovery

Read `processing_status["acquisition_fault"]` alongside the row's cursor,
context and discontinuity counter. The device integers correspond to
`isaac_audio_sensors.lab.AcquisitionFault`.

| Value | Behavior |
| --- | --- |
| `OK` (0) | Received samples can be silent. Zero amplitude, zero degrees and a zero score are all possible measurements. Inspect the respective masks. |
| `POSE_GAP` (1) | An update exceeded 100 ms. The missing interval advances the clock without allocating or returning gap-sized silence. |
| `INVALID_POSE` (2) | An unusable runtime pose breaks only its row. Free field needs two valid endpoints for interpolation. Native Geometry restarts its session on return. |
| `INVALID_BLOCK` (3) | A missing, stale, incompatible or entirely unavailable native block is discarded. The simulation clock domain, window, rate, array ID, microphone order and array-local offsets must match the binding. |
| `PARTIAL_CHANNELS` (4) | The native block retains some channels. Invalid channels are zero-filled and masked. A change in the valid set starts new context. The fixed-array localizer waits for all microphones and fresh context. |

Use the snapshot's `channel_validity` for its own samples. The status mask
describes current contiguous history. Native `channel_clipping` is a tuple
per row giving the producer's latest **update** flags in microphone order.
`None` means unknown or no block. Check it every acquisition if individual
clipping events matter. Free field has no electronic limiting. Sample
magnitudes alone cannot establish clipping.

A continuous outage counts once. A reader reports all missed sample positions
even when a gap spans several polls. Cached policy rows clear immediately on
a break. Check observation validity and allow the detector and localizer to
warm up again. Invalid configuration, a closed session or a provider exception
can still raise. This interface cannot detect a plausible but stale external
pose without an independent timestamp.

The adaptive detector checks a brief arrival on all **valid** channels.
A missing microphone cannot veto that check. A valid but silent microphone
can. Activity alone does not imply that the fixed array can return a direction.

## Array axes in Lab

For the tested level array, Lab uses right-handed axes, with forward
along local +X and up along +Z. Both the binding and the direction
estimate use the unreflected coordinates. The local angle is
`atan2(dy, dx) - yaw` in degrees modulo 360. A source on the left gives
90° and one on the right gives 270°, also after turning the receiver
from +X to +Y. Convert with `(-bearing_deg) % 360` for a clockwise,
right-positive controller. Convert every valid candidate and preserve
the masks. Other mounts need their own frame transform. See the
[coordinate label caveat](public-contracts-and-recording.md).

## Observation cadence

Call `update(dt)` at every physics step, including steps between policy reads.
At 60 Hz physics, use the following settings for the experimental
[adaptive profile](direction-estimation.md#adaptive-localization). For offline
replay, the endpoint of observation `i` is `(i * 16000) // rate_hz` samples,
starting with `i = 1`. Rounding each block independently introduces drift.

| Reads per second | `update_period` | Read every | Samples per read at 16 kHz |
| ---: | --- | --- | --- |
| 10 | `0.1` | 6 steps | 1,600 |
| 20 | `0.05` | 3 steps | 800 |
| 30 | `1/30` | 2 steps | 533, 533, 534 repeating |
| 60 | `1/60` | 1 step | 266, 267, 267 repeating |

For entities, `processing_status` reports `acquired_samples` and the latest
detector interval [`observation_start_sample`, `observation_end_sample`).
`observation_valid` means that interval contains audio. It can be silent,
still warming up or cached. Compare the episode and endpoint with your last
read to identify a new observation. Inspect `context_samples` separately for
localization. A deferred poll uses the latest interval only. The endpoints
follow the fractional clock even after skipping shorter and longer ticks.

A faster read still requires a complete causal context. Measure acquisition,
camera, simulation and consumer work together. A 60 Hz loop has 16.7 ms
per step. Track actual delivery, late reads and backlog separately from the
sample endpoint. See the [loaded comparisons](../experiments/sdk-adaptive-localization.md#sustained-delivery).

## Observation Contract

`AudioArraySensorData.from_observations(observations, *, max_observations=1, max_doa_candidates=2, device=...)` accepts one ordered sequence of `AudioObservation` values per environment. It accepts no frames, snapshots, truth, source state, or free-form diagnostic maps. The scalar reference packs observations on the host and transfers each tensor to the requested device; this is not the scalable CUDA perception path.

With `N` environments, `E` observation capacity and `K` candidate capacity:

| Fields | Shape | Dtype / meaning |
|---|---|---|
| `observation_mask` | `[N,E]` | Boolean indicating an occupied slot |
| `doa_mask` | `[N,E]` | Boolean indicating a direction result, including unresolved results |
| `detection_score`, `bearing_deg`, `elevation_deg`, `bearing_confidence` | `[N,E]` | Finite float32, each with its own `<name>_mask` |
| `candidate_bearing_deg`, `candidate_elevation_deg` | `[N,E,K]` | Finite float32, each with its own `<name>_mask` |
| `ambiguity_mask` | `[N,E]` | Boolean indicating a declared `ambiguity_class` |
| `observations_truncated` | `[N]` | int64 count of observations omitted beyond capacity |
| `candidate_bearings_truncated`, `candidate_elevations_truncated` | `[N,E]` | int64 count of candidates omitted for each retained observation |

Valid azimuths use the half-open range [0°, 360°). A near-zero negative
angle can round to 360° during float32 conversion. Projection maps that
endpoint to zero before consumers or recordings see it.

Use the masks in order.

1. `observation_mask` identifies occupied slots. Unused fields are zero-filled.
2. `doa_mask` distinguishes an observation with no direction result from one
   where estimation ran. A selected bearing requires `bearing_deg_mask`.
3. An ambiguous observation can have several candidate bearings. Treat them
   as alternatives for that observation. Bearing and elevation candidates have
   independent axes. Do not infer pairings or choose a mirror automatically.
4. Check `bearing_confidence_mask` separately. Measured zero is valid. Missing
   confidence is padded with zero and has a false mask. The [frame contract](public-contracts-and-recording.md#audiosensorframe)
   defines reliability and detection scores.

CUDA sorts events by bearing in `[0, 360)` and then by elevation. Projection
preserves the supplied order up to capacity. Truncation counts measure only
what projection omitted. Candidate counts apply only to retained observations.
Zero-capacity and empty batches are supported. Values must remain finite after
float32 conversion. See the [migration guide](../decisions/product-boundary-and-compatibility.md)
for changes to earlier tensor fields.

## Entity Binding

Create the robot and speaker assets **before** constructing the sensor.
Call `bind_entities(scene, cfg)` before the first simulation reset. For
uninitialized assets the binding resolves at physics initialization, after
Lab creates the pose buffers. With an interactive scene, build the sensor
path from `scene.env_regex_ns` and the robot path.

Set `state_quat_order="xyzw"` for Lab 3. The binding reads the Torch views
of `root_link_pose_w` or `body_link_pose_w` for named bodies. The source and
receiver must share the convention. Older `root_state_w` and `body_state_w`
tensors still work and default to WXYZ. Relative rotations always use XYZW.
Choose `array_mount_body_name` from `scene[name].body_names` for an articulated
link. Omitting it mounts the array on the root.

`EntityBindingCfg` retains explicit `AcousticEnvironmentSpec`, array mount, microphone layout or `MicrophoneSpec` tuple, origins and quaternion order. It adds `sample_rate_hz=16000`; other entity rates fail explicitly. `SourceEntityCfg` adds `audio_asset_path` and `loop_count` (zero, a positive repeat count, or `-1` for indefinite repetition). Analytic entity acquisition requires an explicit audio file per source, using Core's checkout-relative asset loader, mono conversion and resampling. Analytic assets load once and remain on the device. Geometry reuses the Core file/generated-content scheduler and a bounded host decode cache. The existing source start/duration/gain/directivity and microphone gains/directivity apply in propagation.

Inputs must be rank-correct float32 tensors on the simulation CUDA device. World positions receive no origin offset; environment-frame positions receive one explicit offset. WXYZ states convert to package XYZW before relative-pose composition. Analytic entity mode accepts `free_field`, order zero, disabled air absorption/ray tracing, and identity effects. Invalid topology, options, device, shape, dtype, directivity, gain, or orientation fail explicitly.

Optional Geometry entity mode uses `backend="geometry_acoustics"`, explicit
`geometry_config`, and `bind_entities(..., acoustic_scenes=sessions)`. Each
environment must own an independent prepared session; overlapping geometry in
the same stage is rejected. Geometry produces per-environment CPU PCM and
transfers the received mixture into the same CUDA perception. Counts govern
padding; per-environment reset and producer discontinuities reset the matching
perceptual context. Geometry entity mode accepts the existing CPU producer's
validated effects configuration; Analytic entity mode still requires identity
effects. A two-environment native/CUDA control verifies seeded -65 dBFS self-noise
against Core PCM exactly and preserves the neighbor on partial reset.
`processing_status.path` identifies this route as
`native_geometry_cuda_perception`, rather than `cuda_free_field`. This is the
[[experiments/geometry-acoustics-admission#Operational intermediate|08.2 intermediate domain]],
not completion of general geometric acoustic coverage.

For multiple independent rooms, set `AudioArraySensorCfg.geometry_workers`
to a positive integer. Zero (default) and a single room use the serial path.
The Lab process owns USD, checks geometry, samples poses and runs CUDA.
Up to one spawned CPU process per room handles native propagation, with
permanent round-robin assignment when there are fewer workers. Each room
retains its own provider, filters, clocks and seeded effects. Prepared
geometry is resent after scene refresh. Only poses and time windows change
on ordinary ticks. A batch waits for all its results before ingestion.

Start the application under `if __name__ == "__main__":` in an importable
script. Keep Kit startup and scene construction inside that guard.
Allow host RAM for separate Python runtimes and native providers. Limit
OpenMP and OpenBLAS to one thread per process when comparing worker counts.
Before reporting readiness, each private process collects startup garbage
and freezes the remaining startup objects for its lifetime. Cyclic collection
remains active for streams and later updates. This avoids scanning imported
modules on the audio deadline. The Lab process keeps its own GC settings.
A selective reset clears only the requested streams. A failed worker or
interrupted exchange closes the pool and raises. Reinitialize the sensor
before continuing. Sensor shutdown joins its workers. The application
continues to own and close the input sessions.

Every `update(dt)` acquires elapsed microphone PCM, including when observation reads are deferred. Static fractional delays, signed polar gains, distance attenuation, emission schedules and file loops agree with Core. For moving geometry, receiver-time distances and gains interpolate between observed physics poses; this is a quasi-static approximation, not Core's retarded-source trajectory solver. A physics interval longer than 100 ms lacks the required pose history: it clears acoustic context, advances the acquisition cursor without fabricating the missing audio, and exposes a discontinuity. Subsequent contiguous updates warm up again. Physics intervals at or below 100 ms and observation cadence are separate settings.

By default CUDA perception uses only mixtures and microphone geometry. Its bounded PCM history retains the configured localizer context (750 ms by default) plus sufficient detector history for the configured observation period. By default the detector replays the maintained 50 ms analysis / 100 ms minimum activity / 100 ms tolerated silence rule, including partial analysis frames. Deferred reads return the latest observation window; earlier observations are not queued for policy replay. Both input context and detector state remain independent per environment.

The default CUDA path applies WPE in float64 to avoid extra events in
correlated raised-array mixtures. The sparse fit runs in float32. Geometry
tables are shared. Power floors and convergence remain independent per
environment. Processing at most 128 environments per chunk bounds memory
without limiting the number of sources.

### Compensating for array rotation

Set `localization_yaw_compensation=True` in `AudioArraySensorCfg` for the
adaptive four-microphone horizontal profile with `bind_entities`. This
optional input uses the array quaternion at each acquisition. It works with
free field and native Geometry. The default uses audio alone. Source
poses, labels and scoring references never enter the bearing correction.

For replay, save the received signal, array geometry, settings, sample
clock, validity, reset and gap boundaries, read schedule and acquisition
orientations. A pose only at the end of each observation can miss motion.
For the level, identity-mounted quad,
[listener_scaling](../../../tools/validation/listener_scaling.py) saves
`receiver_wz.npy` as float32 `[physics ticks, listeners, 2]` when yaw
is enabled. Entry zero drives the first acquired block. The two values
are the scripted root quaternion's w and z components before normalization.
The other components are zero. Keep this input separate from policy tensors.
`renders.csv` records actual render generations and one-based physics ticks.
Neither file supplies source directions to the estimator.

For [intermittent speech](direction-estimation.md#adaptive-localization),
Lab stores yaw alongside 800 ms of valid audio, including a partial final
block. The last 720 ms align the vote history and both beams. This can
change the number of reported directions. A gap, tilt, invalid pose or
reset prevents alignment until the whole interval is valid again. Scalar
Core accepts equivalent yaw samples directly for this check. The
following continuous-tone correction remains specific to Lab.

For a sustained tone the sensor steers the current spectral line over
consecutive 25 ms slices, up to 500 ms. Each local ray rotates into
the current array frame. A correction requires a singleton, at least
100 ms of continuous support and at least 5° of rotation. A tilt, invalid
pose, gap or reset breaks the track, even between slice centers.

When the leading 6 ms support a clear wavefront and its timing agrees
with the start of that line to within one slice, the estimator prefers
the rotated arrival direction. Otherwise it requires a concentrated
circular mean. Contributions scale with the angle traversed between
slices, with a one-degree floor so slow movement still contributes.
Near a reversal this reduces repeated votes from the same reflected
field. Source motion and receiver translation can still bias either
estimate, especially during rapid changes on the same frequency.

The setting appears in `processing_status` and in each recorded frame's
Lab diagnostics when enabled. Replay reads stored observations. For a new
inference pass preserve acquisition quaternions separately with the PCM.
Use `--yaw-compensation --trace-poses` in the loaded benchmark.

### CUDA execution

- WPE solves the original delayed-signal matrix by reduced QR and a small
  pseudoinverse. Its cutoff follows float64 precision and the original dimensions.
  Forming normal equations degraded results on highly correlated channels.
  Use float64 for peak sums and centroids, with stable index order for ties.
  Public tensors stay float32. See the [numerical comparison](../experiments/lab-perception-runtime.md).
- Single-array fitting captures the ADMM iterations on CUDA. Converged
  rows freeze within the 100-iteration limit. Fixed buffers belong to one
  localizer and require ordered calls.
- Adaptive four-channel planar CUDA sensors capture localization at setup.
  Each invocation packs ready environments into groups of up to 32. A
  larger batch reuses one workspace in stream order. Only occupied rows
  reach the outputs. A sparse read still pays for the padded group.
  With Triton and compute capability 8.0 or newer, each iteration
  projects 74 coefficients to a 32-component residual and applies
  its correction in one kernel per batch. Each frequency runs
  independently until group shrinkage and convergence. The planar
  projection computes all 72 double-precision beam powers per frequency
  and time slice and stores just the maximum and first winning index.
  Tiles of 64 and eight directions avoid padding the scan to 128.
  The secondary transfer fit caches the outer products and pairwise
  overlap of the steering vectors. Covariances still come from each
  listener's current residual.
  The same calculation supports the short and medium secondary-direction
  checks. Each residual has its own steering grid. The short check also
  computes the primary ray directly for comparison with the winning ray.
  A separate kernel selects planar peaks in score order after computing candidate centroids
  in parallel. It retains the grid exclusion, angular separation and tie
  rules of the eager solver. PyTorch provides the CUDA path without Triton. Reduction
  order can differ. Compare masks and directions as well as fit tolerances.
- In four-channel planar adaptive CUDA mode, motion and refinement
  use the same four raw 25 ms beam maps within a read. Whitening and
  spectral weighting scale all microphones equally in each frequency
  bin. Apply the squared weight to the beam and input powers before
  summing over frequency. This avoids steering the same signals twice.
  The scalar reference still projects the weighted signals independently.
- The [joint broadband fit](direction-estimation.md#adaptive-localization)
  reuses those beam maps in planar four-channel adaptive mode. Keep
  at least two observation slots and check the truncation count.
  Only geometry and fixed lag weights are shared across rows. CUDA
  schedules the pair search alongside the sparse fit when a second
  stream is available. Both branches finish within the current read.
  PCM, activity decisions and the 200 ms warm-up stay unchanged.
- The captured Triton path uses a second CUDA stream. The yaw check
  overlaps the spatial fit. Once the primary is known, the independent
  transfer test can run alongside secondary peak selection. The short
  and long partner checks can also run together. Each branch waits for
  its inputs and rejoins before any result is consumed or overwritten.
  This trades additional temporary GPU memory for lower latency.
- The [intermittent sound check](direction-estimation.md#adaptive-localization)
  uses the same per-row spectra as the transfer test. The captured graph
  reuses the longer beam projection for the recent slices. It checks the
  resulting singleton or pair before the joint broadband replacement.
  The echo check precedes all three fits. It accumulates covariance
  over 256-sample blocks for a single regularized solve per listener
  without a host decision. Reset clears the selected yaw rows with PCM.
- History, activity, reset and public observation buffers remain outside the
  adaptive graph. Stateless initialization warms FFTs and solvers without
  advancing clocks. Budget memory and report setup time separately.

The [loaded benchmark](../../../examples/isaac_lab/indoor_benchmark.md#synchronized-sessions-and-collection-pauses)
can also record synchronized row-zero sessions. Use `--session-shard-frames`
to select the frame limit. The optional full-collection schedule belongs
to the dedicated launcher. The SDK leaves process garbage collection
unchanged.

### Overlap independent camera readout

On a simultaneous audio and RGB-D tick, prepare both from the current
physics state. Use a persistent CUDA stream for perception while the camera
fetches its frame. Keep the observations read-only until both streams finish.
For example, create `audio_stream = torch.cuda.Stream(device=sensor.device)`
once after binding and initialization. On each joint update use

```python
sensor.update(dt)
audio_stream.wait_stream(torch.cuda.current_stream())
with torch.cuda.stream(audio_stream):
    observation = sensor.data
camera.update(camera_dt)
images = camera.data.output
torch.cuda.synchronize(sensor.device)
# Both results are ready. Consume or snapshot them before the next update.
```

This assumes independent sensors and a single caller. Keep scene writes,
resets and the next acquisition outside this interval. For recording, the
[streaming example](../../../examples/isaac_lab/streaming_session.py) shows
the producer cursor and selective reset without a camera dependency.
Its 60 Hz reader passes just the valid prefix to a
[portable lag estimator](../../../examples/isaac_lab/lag_reader.py)
while another reader measures levels at 20 Hz. Replay the saved row with
`python examples/isaac_lab/lag_reader.py build/session`. This short example
assumes one level source, a fixed layout and 60 Hz recorded intervals.
It averages directions over four ticks and keeps stereo alternatives
unselected. The optional `--yaw` uses the level receiver orientation on
each interval. A slower recording cannot supply the missing orientations.

For several views with the same resolution, cadence and output types,
bind one Lab `Camera` to `/World/Batch/env_[0-9]+/Camera`. Pass one
eye and target per view. Read RGB, depth and frame indices along
the environment dimension. The
[scaling runner](../../../tools/validation/listener_scaling.py) uses
`--camera tiled` for that layout, `each` for separate camera products
and `shared` for one image. All views see the same physics scene.
The acoustic sessions remain independent in every mode. Frame checks
apply to every view and the last RGB-D images are saved after timing.
Use `--probe varied` to cycle continuously through three noise bands,
amplitude modulation, a chirp and a harmonic mixture. The same
localization criteria apply throughout the cycle.

For a paced camera preflight, pass `--camera-warmup-seconds 8` with
a camera enabled. The default is zero. After the initial render setup
the runner reads RGB-D at the requested rate without advancing physics.
It checks the physics and render counts and writes due, render and ready
times relative to preflight start to `camera_warmup.csv`. This time is
included in startup. Isolation and all scheduled audio ticks follow the
preflight. Report the warmup separately from the steady-state deadlines.

In a headless Kit process, `--disable-viewport` suspends updates to the
implicit viewport while the requested camera products continue rendering.
Use this only when nothing consumes the viewport. Keep Kit's synchronous
render settings and the final device fence. The runner restores the
viewport setting when the trial ends.
Set `--kit-threads` to compare Kit's `limit_cpu_threads` settings
without changing the native room worker count. Kit also sets numerical
library thread limits during startup. Leave the option unset to reproduce
the launcher default.

## Reference Binding

`bind_reference(snapshots, array_ids)` accepts equal non-empty sequences of pure snapshots and string selectors. Each selected array must exist and selected arrays must share a microphone count. Each environment owns an independent persistent standard pipeline. `simulate_frame()` supplies actual observed activity and optional geometry-routed DOA; only `frame.observations` enters the tensor conversion.

The scalar pipeline leaves truncation to the tensor converter. Only elapsed
audio enters perception. Time zero returns no observations. Deferred reads
consume the intervening audio in bounded windows, using the configured period
or 100 ms when zero. Numerical processing runs on the host and projection
places the results on `sensor.device`. Scheduled state and USD metadata never
supply observed activity or direction.

## Consumer and Lifecycle

The [runtime study](../experiments/consumer-audio-runtime-performance.md)
separates audio and physics clocks, acquisition, delivery deadlines and reset.

`examples/isaac_lab/isaac_lab_audio_observation.py` requires an explicit threshold for either binding and an audio asset for entity binding. The entity example uses 100 ms observation updates and optional capacity independent of source count. Its `policy_inputs()` helper exposes every tensor, scales available bearing angles by 180 and elevation angles by 90, and explicitly zeros unavailable angles. Scaled fields and their masks replace `_deg` with `_scaled` in policy keys. Scores, Boolean masks, and integer counts pass through unchanged. No batch statistics, running normalization, clipping, or imputation are applied, including for empty batches.

Downstream learners must keep statistical normalization and observation modifiers disabled for these audio terms. This example does not instantiate or configure an RL trainer. Truth for rewards, curricula, or evaluation must use separate task-owned privileged channels.

`update(dt, force_recompute=False)` uses compensated float64 episode time and integer acquisition cursors; Warp float32 timestamps are lifecycle bookkeeping only. Data access refreshes only outdated rows. Repeated reads consume no additional samples. `reset(env_ids)` clears tensor values, masks, counts, clocks, producer endpoints and perception state only for selected environments. Other rows retain their observations and context.

`processing_status` exposes copies of elapsed and last-processed times and the execution path separately from policy tensors. CUDA additionally reports acquired context samples, detected activity, and whether the latest acquisition/reset declared a discontinuity, plus an episode-local discontinuity count that survives deferred reads; scalar mode exposes the common perception diagnostics. Check `localization_dynamic` and `localization_adaptive` on CUDA or `processing_status["perception"]` on active reference frames. Keep these diagnostics outside policy inputs.

A pose gap advances the episode cursor but discards the missing interval.
An explicit reset clears the episode count. Geometry marks the first block
after explicit reset as a new discontinuity. After a gap the first returning
native block also carries a boundary flag, while the count retains the single
break already reported at the gap. Use the cumulative count across deferred
reads. The current context length measures only the contiguous segment.

For seeded Geometry effects, the stage ID includes the physical environment
slot. Match that key in solo references. Reordering inputs alone can change
the received noise. See the [[experiments/sdk-paper-runtime|isolation and clock study]]
and [benchmark guide](../../../examples/isaac_lab/indoor_benchmark.md).

## Validation

Use the [live and paired checks](validation-and-release.md#lab-perception-checks)
to test device placement, observation masks, deferred reads, geometry and
selective reset. The [moving-array benchmark](../../../examples/isaac_lab/indoor_benchmark.md)
measures delivery and direction quality under load. See [Phase 7](../implementation_phases/07-isaac-lab-observation-integration.md)
for the original validation scope.

## Version Notes

- December 19, 2026. The adaptive quad now centers near-tied broadband
  fits after accepting a pair. The [two-host test](../experiments/sdk-paper-recovery.md)
  records the resulting accuracy and deadlines.
- December 19, 2026. With valid yaw, the adaptive planar quad now checks
  for simultaneous support before dismissing a weak second direction.
- December 19, 2026. Valid yaw now permits [refining two existing
  bearings](direction-estimation.md#adaptive-localization) on the adaptive
  planar quad. The split decision is unchanged.
- December 19, 2026. The [live crop example](../../../examples/isaac_lab/look_at_sound.md)
  copies masked observations before the next acquisition and compares
  retention policies on an independent camera clock. The SDK API is unchanged.
- December 19, 2026. Excluded invalid channels from the brief-arrival test.

- December 18, 2026. Combined the planar residual and correction on CUDA.

- December 16, 2026. Reused beam powers and fixed steering terms for
  four-channel planar CUDA localization.
- December 15, 2026. Added opt-in parallel native room processing.
- December 15, 2026. Added optional owned PCM history and independent readers.

- December 2026. One pose gap counts once across recovery. CUDA grid exclusion
  agrees with Core at 20°. Peak contrast, dynamic and adaptive processing are
  opt-in. The observation fields and default profile remain unchanged.
- October 2026. Added selectable context and WPE, native Geometry effects,
  execution diagnostics and captured single-array fitting.
