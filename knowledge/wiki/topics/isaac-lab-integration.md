# Isaac Lab Integration

## Runtime Initialization

`import isaac_audio_sensors.lab` is safe before Isaac Lab and does not load Torch, USD, Omniverse, or Isaac Lab. Initialize `AppLauncher` before resolving exported Lab classes. `AudioArraySensorCfg` directly inherits current `SensorBaseCfg`; `AudioArraySensor` directly inherits `SensorBase`. There are no fallback classes or legacy runtime paths.

## Configuration

In an Isaac Lab scene, use `{ENV_REGEX_NS}/Robot/audio_array` as in
[the binding example](../../../examples/isaac_lab/isaac_lab_audio_observation.py).
For manually created environments such as `/World/perf/env_0`, use
`/World/perf/env_[0-9]+/AudioSensor`. Lab can match a regular expression
against the entire prim path. A trailing `.*` on the parent can count every
room or body below it as a separate environment. The number of matched parents
must equal the binding's environment count.

`AudioArraySensorCfg` retains inherited `prim_path`, `update_period`, and `debug_vis`, plus backend, effects, speed of sound, and analytic solver settings. It defaults to `analytic_acoustics`, `max_observations=1`, `max_doa_candidates=2`, and `doa_enabled=False`. Both capacities accept non-negative integers, including zero, and reject Booleans. Capacity does not select an estimator or imply multiple-source resolution.

`energy_threshold_dbfs` must be finite and is required by both bindings. Entity audio now supports activity and optional 16 kHz planar/3D DOA on CUDA. The active `SimulationContext` is the device authority. `debug_vis=True` fails because the sensor has no visualization implementation.

`localization_context_s` explicitly selects 0.15–0.75 s of past mixture for
16 kHz multisource localization in both reference and entity bindings; its
default remains 0.75 s. `localization_dereverberation=True` preserves WPE;
`False` fits covariance directly from the mixture for a faster free-field profile.
Core consumers inject `MaintainedEventLocalizer(context_duration_s=...,
dereverberation_enabled=...)` through an `AudioPerceptionPipeline`.
Stereo/other-rate scalar roles retain their existing 250 ms context. The choice
changes context readiness, not observation timestamps, tensor shape, activity
rules or expected source count. `processing_status.context_samples` reflects
the configured CUDA context. Context duration, effective directional lag and
wall-clock computation are separate quantities. The dynamic-quality follow-up
to readiness 7.1 evaluates a 200 ms direct-covariance profile and a 250 ms WPE
alternative without replacing the historical default. See
[[experiments/consumer-audio-dynamic-quality|dynamic quality]] for their distinct
quality/cost boundaries. Disabling WPE affects localization only, not retained
PCM, propagation, detector activity or source-count semantics.

`localization_spatial_coherence=None` preserves the historical covariance path.
An explicit threshold in `(0, 1]` retains time-frequency snapshots whose squared,
normalized projection onto any array steering vector meets that threshold.
Core's equivalent is `MaintainedEventLocalizer(spatial_coherence_threshold=...)`.
The band power and snapshot divisor remain those of the unfiltered mixture;
renormalizing rare surviving snapshots would amplify reflected/noisy bands.
The existing sparse solver discovers all supported directions before capacity
is applied. No scene metadata, strongest-event rule or source-count prior enters
this option. It changes localization only; the coherence statistic is not
published as bearing confidence. Stereo retains its ambiguity policy.
Overlapping speech can fail this single-plane-wave test, including weaker real
voices, so this option is experimental for competing sources. Defaults remain
unchanged. The
[[experiments/consumer-audio-indoor-quality|indoor-quality follow-up]] owns the
bounded single-voice profile and its explicit overlapping/weak-voice failures.
The [[experiments/sdk-paper-overlap|matched overlap study]] separates band
selection from masking and compares level-matched reflection controls.
The soft covariance variants remain validation-only. For CUDA, the grid exclusion table
uses the same pairwise dot products as Core at the 20° separation boundary.
The subsequent 30° centroid check is separate from this grid comparison.

### Peak contrast for overlapping speech

Set `localization_peak_contrast=True` on `AudioArraySensorCfg` with
`doa_enabled=True`, a coherence threshold strictly between zero and one
and enough observation slots for the expected output. Both bindings use
the same rule. The [Core example](../../../examples/core/overlapping_sources.py)
uses `MaintainedEventLocalizer(peak_contrast=True, ...)`. The tested setting
is 0.98, 200 ms, WPE off, a 16 kHz square and 100 ms updates. The option
defaults to false. Stereo retains its existing role.

The strongest sparse peak anchors the search. If no peak qualifies,
coherent waves below the array sampling limit can supply the primary.
The estimator sums their magnitudes over the latest half of the STFT
frames and normalizes by eligible magnitude over the full context.
The peak must clear the same threshold. Its neighborhood must also
span more than four FFT bins to reduce confusion with a single Hann
main lobe. If neither map qualifies, the estimator returns no directions.

Other waves get votes for the part of their normalized projection
that exceeds the primary's at each time and frequency. A soft
coherence weight and compressed magnitude limit the influence of loud
components. Rising magnitude over 16 ms emphasizes new arrivals. Each
peak on this vote map needs a coherent rise nearby. When the recent map
has a peak, grid directions with their own recent coherent evidence
can also use the sustained part of low-frequency energy. The extra
weight is strongest perpendicular to the primary and zero within 30°
of that axis in either direction. Rising votes remain available there.
Above the approximate half-wavelength limit, votes still require hard
coherence and support from the original sparse fit. The limit uses the
longest edge of a minimum spanning tree
of the microphones. It estimates the spacing needed to connect the
array and cannot rule out all spatial aliases.

The existing grid and peak thresholds apply to the vote map. The whole
current window refines those bearings. When the recent map has a peak,
the estimator also tests whether the ratios between microphone signals
change over time within the same frequency bands. It fits a fixed complex
gain from the primary beam to each microphone in each active band below
the sampling limit. This accounts for much of a stationary reflection.
The residual must clear the energy floor and span more than four
effective bins, measured by squared total energy divided by the sum of
squared bin energies.

The best grid direction after projection away from the primary must
explain more than half of **all** energy outside that beam through
those changes. To reject delayed copies, the estimator compares the two
fitted waves at every nonnegative frame delay retaining half the context
or more. It rejects the candidate if squared normalized correlation
reaches 0.5, summing correlation magnitudes across bands. A surviving
direction must be more than 30° from every refined bearing. This check
can append one grid direction and leaves all previous peaks intact.

For quieter speech in a reflective room the estimator also builds a
second contrast map below the array sampling limit. It weights each
time-frequency cell by the fraction of power outside the primary beam
and normalizes the votes again. The geometric mean of this map and the
original contrast map favors bearings supported by both. The same
angular weighting suppresses directions along the primary axis.

Only the strongest positive candidate is considered. Its neighborhood
needs coherent evidence below the sampling limit and a recent rise
in either the wave votes or the isolated candidate signal.
For a growing arrival, the combined map must pass the peak threshold.
More coherent cells must support it in the later half of the STFT
frames than in the earlier half, occupying more than four recent bins.

Fading speech can also qualify through consistent directional support.
The earlier half must have more than four occupied bins. A low-band
rise must occur in a frame starting in the second half of the analyzed
audio. This excludes the four overlapping hops around the midpoint.
The later half of the STFT frames must occupy more than four bins or
the fresh low-band rises must span more than four bins.

In each interval, compute the fraction of coherent cells near the
candidate above the fraction expected from uniform grid votes. The
second interval uses only frames starting in the newer audio. Take
the geometric mean of the positive excesses and multiply by the
squared angular weight to limit duplicates near the primary. This
score must pass the same 0.025 peak threshold. No prior observation
is required or held after an offset.

A quieter arrival after a deeper fade can lack any newly coherent
bin. With at least four microphones and nine frames, the estimator
also checks the strongest positive candidate for energy above a
predicted reflection tail. At least two earlier coherent low bins
must support its bearing. The shared Core and CUDA calculation
projects out the primary plane wave and its opposite, then measures
the candidate and the remaining background separately. It uses the
full band below the spatial sampling limit, including quiet bins.

Use three frame powers four hops apart, ending at the latest frame.
If the first two powers are A and B, predict B × min(1, B/A) with
a numerical floor on the denominator. This extrapolates a short
exponential decay. It does not estimate the room's reverberation
time. Mean candidate power in the earlier half must exceed twice B
and twice the earlier background. Candidate power must rise while
primary power falls. The new power must exceed the prediction by
more than twice the background across more than four effective bins.
Require normalized cross amplitude with the primary below 0.5,
summing per-band magnitudes. The fraction of new power remaining
after subtracting prediction and background must pass the peak
threshold. These are empirical checks. The low-band projection can
be unreliable when the actual room violates the plane-wave model.

All three paths check for delayed copies across active bands. A passing
direction must be more than 30° from every retained bearing and is
appended after the earlier checks. The scores are internal diagnostics
with different normalizations.

There is no extra history, waiting period, scene input or source-count
cap. Strong reflections, incorrect anchors, correlated sources and
fast turns remain failure modes. This setting is experimental.

### Dynamic localization

Add `localization_dynamic=True` to the 200 ms peak contrast configuration
above, with WPE off. In Core use `MaintainedEventLocalizer(dynamic=True,
peak_contrast=True, context_duration_s=0.2, dereverberation_enabled=False,
spatial_coherence_threshold=0.98)`. Both options default to off. The
[Core example](../../../examples/core/dynamic_localization.py) uses a
four-microphone planar array at 16 kHz. Other layouts keep their existing
behavior. This experimental setting adds no state across windows.

After peak selection, Core and CUDA use the same
[calculation](../../../src/isaac_audio_sensors/core/plugins/_dynamic_localization.py)
on the received mixture. Compare straight paths around the azimuth grid
with the strongest fixed direction using phase-normalized steered power
in the latest six 25 ms slices. Slopes range from −15° to 15° in 5° steps
per slice. Only update a single bearing. The path must move, start within
30° of that bearing and end at least 10° away. Use its last fitted
direction without extrapolation if either test passes.

- **Strong motion.** Phase-only support reaches 0.4 in every slice and
  the path beats the best static mean by at least 0.02.
- **Partial frequency support.** The phase-only mean reaches 0.4.
  Recheck the same path after weighting unit phase by
  `P / (P + 4 median(P))`, using channel-averaged bin power P and the
  median across frequencies within each slice. Require all six weighted
  responses to reach 0.4 and the two gains over their respective static
  fits to sum to at least 0.02. The weighted gain must reach 80% of the
  gain available by switching between any two fixed angles at any slice
  boundary. A rapid handoff can still resemble motion.

At 10 Hz the option can also activate an otherwise inactive read. This
requires 200 ms of valid history, a full 100 ms block and the standard
50/100/100 ms Auditok analysis, minimum activity and silence settings.
On **every** microphone, both final 10 ms powers must reach four times
the configured threshold power and four times the strongest 10 ms channel
power in the first half. The last 25 ms must reach 0.4 phase-only support
in some direction. This opens the usual localization step. It guarantees
neither a bearing nor a new edge at restart. Auditok keeps its own history.

For offsets, take the largest per-channel mean square in each 25 ms
slice. Clear the set if the latest four have a maximum at most 1.5 times
their minimum and at most a quarter of the previous four's maximum, and
every recent unwhitened beam has normalized power below 0.375. Power is
normalized by the microphone count times total channel energy. These
empirical limits can miss a weak arrival on a diffuse background or
retain a coherent reflection. Check `bearing_deg_mask` on each read.
Detector activity can outlast a bearing and span a restart. Multiple
peaks can persist during fast turns. A cue may end before delivery.
See [[experiments/sdk-paper-motion|motion and transient measurements]].

### Adaptive localization

For the experimental 16 kHz path, set `localization_adaptive=True` in
addition to the dynamic settings above. Both reference and CUDA entity
bindings accept this configuration. Read at 10, 20, 30 or 60 Hz, continuing
to acquire PCM on each physics step. For 30 Hz with 60 Hz physics,
set `update_period=1/30` and consume every second step. Use absolute
sample boundaries `(tick * 16000) // 30` with a one-based observation
tick. The read lengths repeat 533, 533, 534. For 60 Hz, set
`update_period=1/60` and consume every step. The boundaries are
`(tick * 16000) // 60` with lengths 266, 267, 267. Measure camera,
simulation and consumer work together against each 16.7 ms budget.
A faster read still requires a
complete causal context. The short activity check uses current energy
with the existing threshold. See [[topics/public-contracts-and-recording|event support and activity semantics]].

A single CUDA environment with a four-channel planar array captures
the fixed-size localization work in a CUDA graph during setup. Budget
for startup and device memory. On NVIDIA devices with compute capability
8.0 or newer and Triton installed, the graph combines the group shrinkage
and convergence operations in two kernels per iteration. The matrix
products still run through PyTorch. Other supported CUDA installations
use the original PyTorch operations on device. Activity, history, reset and public
observation buffers stay outside the graph. Batches and other geometries
retain their existing dispatch. This optimization cannot bound camera,
physics or scheduling delays.

- With three or more noncollinear microphones, the sparse solver retains
  its 200 ms context. A 100 ms steered-power check can fill a missing
  primary and suppress a flat diffuse floor. Two highly coherent recent
  slices can update the direction of an isolated wave.
- A four-channel planar array additionally checks for well-separated
  secondary directions under a stable broadband interferer. It first
  checks agreement between the mixture and the residual after fitting
  channel ratios. If that fails, it removes the dominant plane wave
  and looks for a rise above the local spectral background (±250 Hz).
  Only directions supported in the original mixture receive votes.
  On the 5° azimuth grid the first check requires more than 60°
  separation and less than 30° disagreement. The second requires
  more than 45° separation. Both implementations compare grid steps
  to keep the exact boundaries consistent.
  For a changing mixture with energy concentrated in a few bands,
  a third check can supplement a single supported direction. It
  requires a separate peak more than 65° away across multiple slices.
  Bins fitting the primary almost as well cannot support a second
  arrival. This reduces false directions near a half-wave spacing.
  For a dominant arrival masking a changing, spectrally sparse
  signal, the adaptive path also estimates a per-frequency channel
  transfer over up to 800 ms. The last six overlapping 32 ms frames
  can support a separate direction with multi-band energy unexplained
  by that transfer. For intermittent arrivals, an additional check
  combines 20 frames (336 ms). The last six must independently select
  the same lobe within 10°. Both sources must still have support.
  The second needs a distinct temporal pattern, evidence in the
  final frame and sustained residual power. At least four frequency
  bins must contribute, and one frame cannot supply three quarters
  of recent support. When the stricter short-window vote also has a
  distinct peak within 10° of the longer fit, a majority of unshared
  votes can suffice. This requires a strong primary fit, primary dominance
  over the recent six frames and continuing secondary support in each
  of the final three. A delayed copy can outlast the original signal.
  For most recent votes the bin power must exceed half the largest
  primary power in that bin over the preceding 48 ms.
  These checks can only extend a singleton. They leave the original direction intact.
  These empirical checks do not determine the number of sources.
  Reflections can still create false partners. A weak second voice can
  remain undetected, especially when both voices change rapidly.
  For a sharp arrival at the very end of a read, the edge of the
  Hann window can suppress the evidence. If the final 6 ms rise
  strongly above both the preceding 8 ms and the earlier part of
  the last 100 ms, the estimator checks a window centered on that
  arrival. A clear plane-wave fit can correct a singleton more than
  30° away. This correction cannot create a new observation or
  replace a pair.
- Noncoplanar arrays use spherical steering for the recent check and
  can replace a single stale peak when another direction has stronger
  recent support. The local power distribution refines a singleton
  in XYZ. A dominant, uneven tone that fits simultaneous arrival better
  than any tested traveling wave can leave the direction empty. This
  check cannot distinguish every echo. A weak, flat spatial response
  to a concentrated tone can also leave the observation empty.
  Horizontal arrays never supply an elevation sign.
- Horizontal stereo uses a 250 ms delay fit. Current spatial support is
  still required in the latest 100 ms. Weak broadband delays can use
  all ten slices with more weight on recent ones. When one line
  dominates a weak whitened response,
  the recent unwhitened power chooses the delay. For weak broadband
  responses away from broadside and the physical delay limit, a
  diffuse-field correction can move the peak by at most 5% of the
  one-sided delay range. The correction assumes isotropic reflections.
  A coherent raw peak and recent spectral rises can veto a move
  away from broadside. If the last 100 ms of fractional spectral
  rises and the stronger leading edges across the full window both
  indicate a larger delay, a further 5% step toward endfire is
  possible. If raw power and the stronger leading edges both place a
  broadband peak in the outer tenth of the delay range, one more
  step of at most 5% toward the nearer of those two delays is possible.
  Directional echoes can bias these checks. A moving source
  can outrun the longer estimate. Read both candidate slots and the
  ambiguity mask. A truncated pair is incomplete. A tilted or zero-length
  baseline is unsupported. Legacy entity localization still requires
  noncollinear geometry.

For stereo and raised arrays, the adaptive path can steer the first
6 ms of a sharp rise in a concentrated tone. The onset has to fit a
traveling wave well. This helps when a later reflection dominates.
A separate 1.6 s causal history can recover the first arrival of
a sustained line after it leaves the fit window. This requires a
sharp rise above observed background. Raised arrays fit the first
4 ms for sustained tones to reduce contamination by early reflections.
If at least two cycles fit in those 4 ms and the line holds over 40%
of the analyzed power in the settled 25 ms slice, a single full slice
can confirm it. Otherwise three settled slices are required, as on
stereo. The line and its energy must persist. Stereo also requires
stable channel ratios. A noncoplanar array can follow gradual yaw by
fitting the horizontal rotation between the settled and current
complex pressure gradients around the array centroid. This rotates
the onset ray, preserving elevation, only when successive slices
agree and both quadratures support the rotation. It assumes a locally
smooth field. Changing reflections, tilt, translation or a gap can
invalidate the onset. Slowly rising tones may offer none. The extra history
does not extend warm-up or supply a previous result during silence.
A standalone Core call must supply that history in the PCM argument.
The reported support still describes the last 100 ms.

On CUDA, `processing_status` exposes effective `localization_dynamic`
and `localization_adaptive`. A legacy dynamic request alone still uses
the old four-channel planar refinement only. On the reference binding,
inspect each active frame under `processing_status["perception"]`.
For selected bearings, inspect `bearing_confidence_mask` before using
the score. Do not compare score values across estimators or infer
silence from a missing direction.

### Suppressing an interfering direction in recorded PCM

For a horizontal four-microphone array at 16 kHz you can listen to the
mixture with a known interfering direction attenuated. Use a measured
local azimuth in degrees, positive from +X toward +Y. Skip the filter
if you cannot identify which direction to suppress. A high bearing
support score alone does not identify the louder speaker.

```python
from isaac_audio_sensors.core.beamforming import suppress_planar_direction

# history contains received channels in the same order as the XYZ rows.
block = suppress_planar_direction(history, positions_m, azimuth_deg=interferer_deg)
```

Supply at least 12,800 samples per channel as a NumPy array or PyTorch
tensor shaped `(4, samples)` or `(batch, 4, samples)`. A batch shares
geometry and takes one angle per item. At each 100 ms endpoint the
function uses the most recent 800 ms. It returns 1,600 mono float64
samples per item, referenced to channel zero, on the input device.
It uses no audio after the endpoint. Weights depend on the whole block,
so allow for block latency and possible seams between calls.

The filter combines frequency bins favoring a different spatial region
and applies a loaded minimum-variance beamformer. The interference
covariance emphasizes bins coherent with the specified direction.
Set `postfilter=True` to additionally reduce time-frequency bins
dominated by the interfering plane wave. This can increase the ratio
between voices at the cost of lower target level and more distortion.
The default beamformer applies no additional mask.
With no distinct support it returns the last 100 ms from channel zero.
The remaining audio can contain reflections, ambient noise or the wrong
voice. Closely spaced arrivals and motion can also suppress wanted audio.
Keep the raw PCM. This optional function neither changes the sensor's
event masks nor supplies evidence of another source. Its processing
cost is separate from the sensor timing results.

## Observation Contract

`AudioArraySensorData.from_observations(observations, *, max_observations=1, max_doa_candidates=2, device=...)` accepts one ordered sequence of `AudioObservation` values per environment. It accepts no frames, snapshots, truth, source state, or free-form diagnostic maps. The scalar reference packs observations on the host and transfers each tensor to the requested device; this is not the scalable CUDA perception path.

With `N` environments, `E` observation capacity and `K` candidate capacity:

| Fields | Shape | Dtype / meaning |
|---|---|---|
| `observation_mask` | `[N,E]` | Boolean; an observation occupies the slot |
| `doa_mask` | `[N,E]` | Boolean; a DOA result exists, including unresolved results |
| `detection_score`, `bearing_deg`, `elevation_deg`, `bearing_confidence` | `[N,E]` | Finite float32, each with its own `<name>_mask` |
| `candidate_bearing_deg`, `candidate_elevation_deg` | `[N,E,K]` | Finite float32, each with its own `<name>_mask` |
| `ambiguity_mask` | `[N,E]` | Boolean; DOA declares `ambiguity_class`, including unresolved conditions |
| `observations_truncated` | `[N]` | int64; observations omitted beyond capacity |
| `candidate_bearings_truncated`, `candidate_elevations_truncated` | `[N,E]` | int64; candidates omitted for each retained observation |

All unused values, masks, and counts are zero. Masks, not numeric zero, determine availability. A missing detection score is distinct from score zero; `bearing_confidence_mask` is true only when the DOA carries a numeric confidence, including zero; it is false for `None` independently of direction availability. Confidence remains estimator-local reliability, not probability. Scores retain their producer semantics without clipping or normalization.

The pre-07.2 frame-v4 correction resolves the unavailable-as-zero defect. CPU and actual RTX 4090 projection tests distinguish absent confidence, measured zero and nonzero scores. [[topics/public-contracts-and-recording|Public Contracts and Recording]] owns serialization and compatibility.

An absent observation, an observation with no DOA, an unresolved DOA, and a selected direction have distinct masks. An unresolved result never selects a candidate bearing. Ambiguity candidates describe alternatives for one observation, not additional sources. Bearing and elevation candidate axes are independent and carry no inferred pairing. The projection preserves selected values and declared ambiguity rather than applying a second direction policy.

Core bearings use the 0–360-degree convention. CUDA event discovery sorts by normalized bearing, then elevation, before capacity truncation; projection uses the same angle convention. The 2026-09-10 closeout corrects an earlier signed-angle CUDA conversion that could select a different capacity-limited prefix.

Projection preserves observation and candidate order and retains only the capacity-limited prefixes. Truncation counts refer to the supplied observations, not upstream omissions or the number of physical sources. Candidate counts apply only to retained observations. Values written to float32 tensors must be representable and finite; invalid values fail explicitly. Zero capacities and zero-environment batches are supported.

The old `event_presence`, `confidence`, `sector_onehot`, and per-event `per_mic_rms` fields are removed without aliases. Allocation no longer takes a microphone count. Observations contain no per-event RMS, and aggregate mixture RMS is not copied into observation slots. Core frame and recording schemas are unchanged.

## Entity Binding

`bind_entities(scene, cfg)` resolves official `root_state_w` or `body_state_w` tensors through `scene[name]`. The binding supplies a CUDA free-field PCM producer; a separate mixture-only percipient supplies the unchanged observation tensors. Source state never becomes policy observations directly.

`EntityBindingCfg` retains explicit `AcousticEnvironmentSpec`, array mount, microphone layout or `MicrophoneSpec` tuple, origins and quaternion order. It adds `sample_rate_hz=16000`; other entity rates fail explicitly. `SourceEntityCfg` adds `audio_asset_path` and `loop_count` (zero, a positive repeat count, or `-1` for indefinite repetition). Analytic entity acquisition requires an explicit audio file per source, using Core's checkout-relative asset loader, mono conversion and resampling. Analytic assets load once and remain on the device. Geometry reuses the Core file/generated-content scheduler and a bounded host decode cache. The existing source start/duration/gain/directivity and microphone gains/directivity apply in propagation.

Inputs must be rank-correct float32 tensors on the simulation CUDA device. World positions receive no origin offset; environment-frame positions receive one explicit offset. WXYZ states convert to package XYZW before relative-pose composition. Analytic entity mode accepts `free_field`, order zero, disabled air absorption/ray tracing, and identity effects. Invalid topology, options, device, shape, dtype, directivity, gain, or orientation fail explicitly.

Optional Geometry entity mode uses `backend="geometry_acoustics"`, explicit
`geometry_config`, and `bind_entities(..., acoustic_scenes=sessions)`. Each
environment must own an independent prepared session; overlapping geometry in
the same stage is rejected. Geometry produces per-environment CPU PCM and
transfers only the received mixture into the same CUDA perception. Counts govern
padding; per-environment reset and producer discontinuities reset the matching
perceptual context. Geometry entity mode accepts the existing CPU producer's
validated effects configuration; Analytic entity mode still requires identity
effects. A two-environment native/CUDA control verifies seeded -65 dBFS self-noise
against Core PCM exactly and preserves the neighbor on partial reset.
`processing_status.path` identifies this route as
`native_geometry_cuda_perception`, rather than `cuda_free_field`. This is the
[[experiments/geometry-acoustics-admission#Operational intermediate|08.2 intermediate domain]],
not completion of general geometric acoustic coverage.

Every `update(dt)` acquires elapsed microphone PCM, including when observation reads are deferred. Static fractional delays, signed polar gains, distance attenuation, emission schedules and file loops agree with Core. For moving geometry, receiver-time distances and gains interpolate between observed physics poses; this is a quasi-static approximation, not Core's retarded-source trajectory solver. A physics interval longer than 100 ms lacks the required pose history: it clears acoustic context, advances the acquisition cursor without fabricating the missing audio, and exposes a discontinuity. Subsequent contiguous updates warm up again. Physics intervals at or below 100 ms and observation cadence are separate settings.

CUDA perception accepts only mixtures and microphone geometry. Its bounded PCM history retains the configured localizer context (750 ms by default) plus sufficient detector history for the configured observation period. The detector replays the maintained 50 ms analysis / 100 ms minimum activity / 100 ms tolerated silence rule, including partial analysis frames. Deferred reads return the latest observation window; earlier observations are not queued for policy replay. Both input context and detector state remain independent per environment.

The default localizer adapts NARA-WPE primitives and the maintained group-sparse equations with Torch; the explicit direct-covariance option skips WPE. WPE retains float64 after float32 produced extra events in correlated raised-array mixtures; spatial transforms retain reference precision, fitting remains float32, and geometry-only grids/dictionaries are shared. Power floors and convergence are environment-local. Reference neighborhood boundaries and event order are preserved. Processing chunks of up to 128 environments bound working memory without a source-count cap. No private stems, poses, schedules, identifiers, or expected count enter perception. Score/confidence remain unavailable when the reference provides none. Stereo and other scalar sample rates retain their existing reference roles; CUDA localization requires non-collinear XY-planar or rank-3 geometry, with qualification limited to the maintained four geometries.

Single-array CUDA fitting now replays a captured ADMM dispatch sequence. The
same float32 equations run for at most 100 effective iterations: converged rows
freeze under the original criterion and remaining graph iterations leave their
output unchanged. Larger batches retain eager dispatch. The graph owns fixed
input/output buffers for one localizer and ordered calls; this is not a training
or arbitrary concurrent-stream API. The original PyTorch capture reproduced
eager histograms bit for bit on signal, silence and level changes.
Adaptive fusion uses a different reduction order. Compare fits with
floating-point tolerances and verify masks and directions separately. FFT/solver initialization uses a stateless zero
context before live acquisition; it does not fill history or advance clocks.
Geometry's required DSP imports likewise belong to producer initialization.
Startup cost is reported separately, not removed from total application cost.

The 2026-09-16 measurement correction solves WPE's weighted least squares on the
original delayed-signal matrix: reduced QR followed by a small pseudoinverse,
with a cutoff derived from float64 precision and the original matrix dimensions.
This avoids the squared conditioning of normal equations for nearly identical
channels. Scalar and CUDA use the same formulation and retain the existing taps,
delay, iterations, power floor, context and detection thresholds. Peak sums and
centroids use float64; subtracting the common mean after summation preserves equal
neighborhood scores, with stable index order for ties. Public CUDA directions and
observation tensors remain float32. These corrections can change earlier measured
events; historical confidence intervals are not results for the corrected runtime.
[[experiments/lab-perception-runtime#Measurement reliability correction (2026-09-16)|Current validation]]
distinguishes numerical parity from physical accuracy and historical throughput.

An internal `ingest` / `observations` / `reset` boundary separates producer, context, localizer and projection. Replacing the localizer does not require a policy tensor redesign. The scalar reference remains the correctness path. The shared perception component owns neither room simulation nor geometry-derived realism distributions.

## Reference Binding

`bind_reference(snapshots, array_ids)` accepts equal non-empty sequences of pure snapshots and string selectors. Each selected array must exist and selected arrays must share a microphone count. Each environment owns an independent persistent standard pipeline. `simulate_frame()` supplies actual observed activity and optional geometry-routed DOA; only `frame.observations` enters the tensor conversion.

The scalar pipeline has no internal observation cap. The tensor converter owns truncation. Standard 16 kHz perception emits independently localized events without an internal two-source ceiling; stereo retains one ambiguous event. It needs Auditok's minimum context before activity and the selected past context (750 ms by default) for the bounded indoor multisource path (250 ms for retained single-event roles). The [[experiments/04-4-multisource-localization|04.4 experiment]] distinguishes memory, warm-up, response, compute and remaining speech errors.

The 07.2 causal-clock correction uses a compensated float64 episode clock and integer consumed-sample cursors. Only elapsed audio is processed: time zero returns no observations, repeated reads do not advance perception, and deferred reference reads consume intervening audio in bounded windows (the configured period, or 100 ms when zero). Reset clears only selected clocks, cursors and pipeline state. Warp float32 timestamps remain lifecycle bookkeeping, not the acoustic clock.

This scalar path does not inspect USD or turn scheduled source state into observed activity or direction. Numerical waveform perception remains host-side by design; the resulting Lab tensors reside on `sensor.device`.

## Consumer and Lifecycle

Default mount composition avoids identity transfers/products while preserving
quaternion normalization; CUDA free-field acquisition caches constant local
microphone axes. Dynamic poses and custom mounts keep their full transforms.
[[experiments/consumer-audio-runtime-performance|Runtime performance]] distinguishes
audio/physics clocks, synchronous acquisition, real delivery deadlines and resets.

`examples/isaac_lab/isaac_lab_audio_observation.py` requires an explicit threshold for either binding and an audio asset for entity binding. The entity example uses 100 ms observation updates and optional capacity independent of source count. Its `policy_inputs()` helper exposes every tensor, scales available bearing angles by 180 and elevation angles by 90, and explicitly zeros unavailable angles. Scaled fields and their masks replace `_deg` with `_scaled` in policy keys. Scores, Boolean masks, and integer counts pass through unchanged. No batch statistics, running normalization, clipping, or imputation are applied, including for empty batches.

Downstream learners must keep statistical normalization and observation modifiers disabled for these audio terms. This example does not instantiate or configure an RL trainer. Truth for rewards, curricula, or evaluation must use separate task-owned privileged channels.

`update(dt, force_recompute=False)` uses compensated float64 episode time and integer acquisition cursors; Warp float32 timestamps are lifecycle bookkeeping only. Data access refreshes only outdated rows. Repeated reads consume no additional samples. `reset(env_ids)` clears tensor values, masks, counts, clocks, producer endpoints and perception state only for selected environments. Other rows retain their observations and context.

`processing_status` exposes copies of elapsed and last-processed times and the execution path separately from policy tensors. CUDA additionally reports acquired context samples, detected activity, and whether the latest acquisition/reset declared a discontinuity, plus an episode-local discontinuity count that survives deferred reads; scalar mode exposes the common perception diagnostics. These diagnostics do not become policy features automatically. Context length and frame freshness are not a claim of immediate perceptual response.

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

`make test-isaac` covers projection semantics, capacities, truncation, finite values, metadata isolation, scalar projection parity, sample-clock continuity, consumer masking, independent reference pipelines, selective reset, and existing binding failures.

`make smoke-isaac-lab` checks actual `SensorBase` lifecycle, CUDA placement, independent scalar parity, planar/3D reference warm-up, nonempty entity observations, deferred reads and partial reset. Its performance workload now contains active CUDA PCM and perception, two explicitly configured sources, and varying receiver-relative source geometry. `--perf-envs`, `--perf-steps`, `--perf-sources`, `--perf-layout` and optional `--profile` select the measured workload. `--perf-substeps 6` acquires six 1/60-second intervals per 100 ms observation update; the default remains one interval for comparison with earlier runs. These calls exercise sensor acquisition, not robot physics or policy learning. `--perf-budget-ms` is opt-in; the old empty-tensor 20 ms budget does not apply automatically. Mean/p95, peak allocated memory and simulated-time/wall-time ratio describe the whole update. Profiling is a separate instrumented update and must not be substituted for the uninstrumented timings. Reports also expose aggregate environment updates/seconds per wall second and a separately timed single-environment reset. For baseline usability, `--perf-reference-check` compares the final received PCM with the unchanged scalar localizer outside the timed region. It requires at least 97% count agreement and retained-direction difference p95 at most five degrees, matching the existing paired-evaluation criteria; the nominal set-quality score is still reported independently. Without this option the existing 95% nominal complete-set gate remains. A small batch can contain a reference false event without implying an integration regression.

`tools/validation/lab_perception.py` compares scalar and CUDA processing on supplied received-PCM archives, keeping private scoring truth outside perception. The maintained stationary comparison covers 36 recordings and 1,440 updates across triangle, square, raised and tetrahedral arrays, 0/1/2 events, speech/broadband/disjoint content, 20 dB SNR, nominal RT60 0.3 s and 6 dB imbalance. Activity and count agree on every update; direction-difference p95 is below 0.00018 degrees on the final float64 path. Misses/extras agree as well. This preserves the reference's known failures and is an integration comparison, not a fresh physical or general acoustic qualification. Exact measurements and scale limits belong to [[implementation_phases/07-isaac-lab-observation-integration|Subphase 07.2]].

The received-PCM tool additionally accepts `--layouts`, `--input-glob` with a
`{layout}` placeholder, `--threshold-dbfs` and optional `--include-rows`. Defaults
retain the four-layout stationary comparison. It validates aligned finite 16 kHz
PCM/scoring references and reports active-only complete sets, warm-up-inclusive
results, ambiguity/unavailability, truncation, +/-3 dB reference sensitivity and
source-specific received-onset responses. Onset-bin start to observation-bin end
has 100 ms resolution; it is separate from replay computation and SDK wall-clock
latency. [[experiments/consumer-audio-operating-envelope|The 7.1 moving-receiver screen]]
preserves numerical integration while exposing poor directional quality. No Lab
API or policy observation field was added.

The historical 07.1 closeout passed 116 runtime tests and measured 0.212 ms/step over 4096 **empty** entity environments. That result is not an active-perception baseline or a throughput claim for 07.2.

## Consumer and Validation Closeout

Subphase 07.3 keeps the scalar reference and CUDA paths behind the existing sensor lifecycle, with unchanged finite tensors, masks, ordering and truncation. The example scales bearings by 180 to `[0, 2)` and elevations by 90 to `[-1, 1]`; it does not normalize across environments or change mask/count values. `processing_status` remains separate from policy data.

The live smoke defaults to 16 active environments on a supported CUDA GPU; larger `--perf-envs` values remain explicit exploratory measurements. Paired received-PCM validation is consolidated in `tools/validation/lab_perception.py`, with 36 maintained stationary inputs under `local/lab/received_stationary/`. The retired temporal campaign loaders and streaming-candidate interface are not compatibility paths.

## Version Notes

2026-12-15. A second dynamic update checks speech with partial frequency
support and lets coherent late arrivals advance activity at 10 Hz.

2026-12-15. Core and CUDA can refine a single moving bearing and clear
unsupported directions within the same 200 ms peak contrast window.

2026-12-14. The optional quiet-speech check can now confirm fading
arrivals using recent microphone evidence within the same context.

2026-12-14. Peak contrast can recover a quieter arrival using
agreement between two direction estimates, recent frequency support
and a check for delayed copies. The option remains off by default.

2026-12-14: Aligned CUDA grid exclusion with Core at exact 20° boundaries.
A secondary peak can change when two candidates lie at that separation.

2026-12-14: Count a native pose gap once across recovery. The first
returning block retains its boundary flag. No policy field changed.

2026-10-14: Native Geometry effects and execution diagnostics, stateless startup,
single-array captured solver dispatch and reference centroid boundaries. Public
tensors, clocks and default localization configuration remain unchanged; the
[[experiments/consumer-audio-runtime-performance|combined runtime report]] owns
qualification and cost.

2026-10-08: Added explicit context and optional localization WPE in both bindings;
750 ms WPE defaults and serialized observations are preserved. The bounded
[[experiments/consumer-audio-dynamic-quality|dynamic-profile evidence]] owns
accuracy, temporal response and preliminary cost limits.
