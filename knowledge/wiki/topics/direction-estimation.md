# Direction estimation

A bearing answers **where received energy appears to come from in the array
frame**. It cannot identify a speaker. Reflections can add peaks and one
peak can cover several sources. The default inputs are the valid microphone
channels, their local XYZ positions and the sample rate. Lab entity bindings
can also [compensate for measured array rotation](isaac-lab-integration.md#compensating-for-array-rotation).

Use [Getting started](getting-started.md) for installation, [Lab integration](isaac-lab-integration.md)
for sensor binding and [public contracts](public-contracts-and-recording.md#audiosensorframe)
for field definitions. The [implementation history](../implementation_phases/04-observed-direction-estimation.md)
distinguishes the early single-direction results from later experiments.

## Choose an estimator

Direction estimation is opt-in. Set `doa_enabled=True` in Lab or pass
`--enable-doa` to the CLI for the standard path. Install the `room` extra for
planar SRP and multisource processing. Activity remains a separate decision.

| Microphones and rate | Standard behavior | Interpretation |
| --- | --- | --- |
| Fewer than two valid channels | Direction unavailable | A detector can still measure activity on a valid channel. |
| Two microphones in Core | Least-squares time delay, 250 ms | One ambiguous observation can contain two mirror bearings. Equal energetic channels imply zero delay. Silence supplies no direction. |
| Horizontal noncollinear array at 16 kHz | Group-sparse covariance fit | Zero or more azimuths. No elevation sign. |
| Rank-3 array at 16 kHz | Spherical version of the same fit | Azimuth and elevation. Vertical resolution depends on geometry. |
| Other rates in Core | Horizontal arrays use PyRoomAcoustics SRP over 250 ms. Rank-3 localization is unavailable. | Single-event behavior. CUDA entity binding requires 16 kHz. |

The standard CUDA localizer requires noncollinear geometry. The experimental
[adaptive profile](#adaptive-localization) also supports horizontal stereo.
See [validation results](../experiments/04-4-multisource-localization.md) for
the stable-source reference and its limits.

### Read a direction and its confidence

Bearings wrap at 360°. The eight 45° sectors center the forward sector on
0°. A two-microphone baseline usually yields two candidates. At the physical
delay endpoint they coincide. Preserve ambiguity and unavailable scores
when passing [observations](public-contracts-and-recording.md#audiosensorframe)
to a consumer.

The least-squares adapter weights the geometric fit by median GCC peak
strength. PyRoom SRP uses coherent excess and grid contrast. The standard
sparse estimator leaves confidence unavailable. Adaptive localization
reports [recent spatial support](public-contracts-and-recording.md#adaptive-event-support).
Compare scores only within the same estimator and configuration.

## Configure a profile

In Core, inject `MaintainedEventLocalizer` from `core.plugins.multisource` as
the `event_localizer` of an `AudioPerceptionPipeline`. The corresponding
`AudioArraySensorCfg` settings apply to both Lab bindings. A capacity limit
truncates the ordered output after localization. It never sets the number of
sources to find.

| Core argument | Lab setting | Default and constraint |
| --- | --- | --- |
| `context_duration_s` | `localization_context_s` | 0.75 s. The 16 kHz sparse fit accepts 0.15–0.75 s. |
| `dereverberation_enabled` | `localization_dereverberation` | True. Disable weighted prediction error (WPE) to fit the mixture directly. |
| `spatial_coherence_threshold` | `localization_spatial_coherence` | None. A value in (0, 1] selects coherent time-frequency cells. |
| `peak_contrast` | `localization_peak_contrast` | False. Requires coherence strictly between zero and one. |
| `dynamic` | `localization_dynamic` | False. Requires peak contrast, 200 ms context and WPE off. |
| `adaptive` | `localization_adaptive` | False. Requires dynamic mode. Uses 16 kHz. |

The last three options are experiments in the checkout after v3.0.0.
Start with the simplest profile that fits the measurement. For the
[single-voice indoor trial](../experiments/consumer-audio-runtime-performance.md),
select 200 ms, WPE off and coherence 0.98. Leave all three experiments off.
Compare new settings on identical audio, preserving silent windows, misses,
extra directions and delivery times.

## How the sparse fit works

Core and CUDA share steering grids, covariance dictionaries and solver
settings. The fit groups evidence for each direction across frequencies.
Grid peak exclusion at 20° and the subsequent centroid check at 30° have
different roles. A coherence threshold filters snapshots by their largest
squared normalized steering projection. The original band power and snapshot
divisor stay fixed so rare surviving bins do not gain weight. This can reject
genuine [overlapping speech](../experiments/consumer-audio-indoor-quality.md).

History is causal. A short context can reduce lag and cost while losing
spectral evidence. Context length, the time until the first valid estimate
and wall-clock delivery are distinct. See the [motion and lag comparison](../experiments/consumer-audio-dynamic-quality.md).
The [sparse implementation](../../../src/isaac_audio_sensors/core/plugins/_multisource_sparse.py)
defines the numerical criteria. The alternatives in the
[weighting study](../experiments/sdk-paper-overlap.md) are validation controls.

## Peak contrast for overlapping speech

Run [overlapping_sources.py](../../../examples/core/overlapping_sources.py)
to compare independent arrivals and a delayed copy. Peak contrast starts
from the strongest sparse peak. Recent coherent energy across multiple
frequency bins can supply a missing primary. Other directions earn votes
where they explain the received mixture better than that primary.

- Emphasize rising energy and recent low-frequency support. The longest edge
  in a minimum spanning tree of the microphones estimates the spatial
  sampling limit. Above it, require support from the original sparse fit.
- Fit channel ratios to the primary and test residual energy across bands.
  A stationary reflection can behave like a fixed per-band gain. Check
  candidate correlation over delayed copies before adding a direction.
- For quieter speech, combine the contrast map with evidence outside the
  primary beam. A fading arrival needs fresh low-frequency evidence or
  energy above a predicted reflection tail. With at least four microphones
  and nine frames, successive powers A and B four hops apart predict
  `B × min(1, B/A)` with a denominator floor. This estimates short-term
  decay. It gives no room reverberation time.

Additional peaks must be more than 30° from retained bearings. There is no
tracking or extra waiting period. Correlated voices, incorrect primary
selection and strong echoes still cause [misses and false partners](../experiments/sdk-paper-overlap.md#predicting-reflection-decay).

## Dynamic localization

Run [dynamic_localization.py](../../../examples/core/dynamic_localization.py)
to exercise a turn, a stop and a brief arrival. On four horizontal microphones,
the [motion fit](../../../src/isaac_audio_sensors/core/plugins/_dynamic_localization.py)
compares a single bearing with straight azimuth paths over six 25 ms slices.
It checks both phase-only and power-weighted support to accommodate speech
with limited bandwidth. A qualifying path supplies its last direction without
extrapolation. A rapid speaker handoff can resemble a turn.

The same window can clear stale bearings after a drop to diffuse noise.
With standard Auditok timing and 100 ms reads, a coherent late arrival can
also activate a warmed-up pipeline before the token would qualify. Calling
`localize()` directly bypasses that [activity check](public-contracts-and-recording.md#plugins-and-capabilities).
An active read may have no direction. A correct estimate can arrive after the
sound ends. See the [motion and transient study](../experiments/sdk-paper-motion.md).

## Adaptive localization

The [adaptive implementation](../../../src/isaac_audio_sensors/core/plugins/_adaptive_localization.py)
uses recent steered power over 100 ms alongside the fit. It can retain up to
1.6 s of earlier samples per channel for supporting evidence. A standalone
Core call must supply that history. Warm-up remains 200 ms for the sparse fit
and 250 ms for stereo.

| Geometry | Additional behavior | Failure mode to check |
| --- | --- | --- |
| Four horizontal channels | Compare mixture and residual peaks. Fit channel transfer over up to 800 ms and require recent support before adding a second ray to a singleton. A sharp rise in the last 6 ms can correct one stale direction. | Alternating voices and delayed copies can resemble another source. Compare isolated controls. |
| Raised, rank-3 array | Refine a single ray in XYZ. A sharp tonal onset can anchor elevation before early reflections. A changing pressure gradient can update yaw. | Tilt, translation and changing reflections can invalidate the onset. Weak or spatially flat tones can yield no estimate. |
| Horizontal stereo | Use a nonzero baseline, 250 ms of delay evidence and recent support. Both candidates remain unselected. | Diffuse-field corrections assume isotropic reflections. Check both candidates and their truncation count near endfire. |

Before fitting directions, the adaptive quad checks for a dominant echo
64–240 ms behind its source. It takes the inverse Fourier transform of
log power for the microphone mean and each channel's difference from
that mean. A delayed wave from another direction can reinforce the
mean while partly canceling in the differences. Require positive peaks
in both the mean and its contrast with the differences above six times
their respective lag-band RMS. The average of the difference cepstra
must also fall below negative twice its RMS. This screens out many
periodic signals. The thresholds are empirical.

For the strongest qualifying lag, fit a four-channel linear prediction
from the delayed mixture over the same 800 ms. Regularize by 1% of mean
channel energy. Subtract only for localization, without wrapping past
the start of the buffer. This leaves recorded audio and the activity
gate intact. Same-direction echoes, multiple paths, changing delays
and strong periodicities can defeat the check. A real second voice
can also share some predictable energy.

For a rising second lobe with limited earlier support, the four-channel
fit also checks coherent energy in at least four frequency bins and three
recent slices against the preceding 64 ms of primary energy. This tests
for an independent arrival. It cannot identify a speaker.

For intermittent sound the quad also tests both directions for independent
rises. It reuses 40 overlapping 32 ms spectra at 16 ms hops (656 ms)
from the same history. In the 312.5–2,781.25 Hz band, each slice blends
geometric and arithmetic mean power to keep a few loud harmonics from
dominating the votes. A candidate must form a distinct peak more than 55°
from the first grid direction. Its initial bearing favors the last 112 ms
to follow small movements.

Each beam must contribute coherent bins that favor it over the other
beam. For independent rises the bin energy must also exceed four times
the opposite beam's maximum over the preceding 64 ms. A new split requires recent support and accumulated
rises on both sides. With recent spectral flatness below 0.25, accept
either overlapping, sufficiently balanced rises in three-slice groups
or strong independent rises on both sides within the last 112 ms.

A voice can be masked over the longer history yet clear right now.
Allow overlapping rises even without the flatness and balance conditions
when each lobe has more than one full vote in the last 112 ms and over
64 times the background power after discounting the opposite beam's
recent energy. Ordinary presence requires 16 times background. These
are empirical criteria. A second way to confirm a masked voice requires
a strongly supported opposite lobe, more than eight accumulated rise votes,
a new independent rise within 112 ms and excess energy above 64 times
background. Both lobes must pass the ordinary presence test for
these checks.

With valid yaw history a separate check can recover a missed second
direction. It requires the same distinct, separated peak and more than
2.5 accumulated independent rise votes on each side. A steady pair
may have few new onsets. Require both directions to earn more than
half a vote in the same slice at least eight times in 656 ms, including
twice in the last 112 ms.

For sparse signals, another way to corroborate the pair requires
more than half a vote per direction over the last 64 ms and excess
power above 64 times background in the last 112 ms. Both sides must
also meet one of two criteria. Either each has more than a quarter
vote from bins with fit above 0.94 in three of the last six slices,
or each has more than 2.5 independent rise votes in 208 ms including
over a quarter vote in the last 112 ms. These are empirical checks.
A stopped talker or strong reflection can still pass.

For an existing wide pair, a severe imbalance of independent rises in
a sparse spectrum can still remove one direction. Also check for a
pause after earlier activity. The quieter direction must have little
recent excess energy over the opposite beam and few new independent
rises. Protect that direction if it accumulated strong sparse evidence
before the drop. A masked voice and a stopped voice can still look alike.

With valid yaw history, refine an accepted sparse pair using the last
400 ms of aligned, coherence-weighted votes. Average unit vectors
within 35° of each detected grid direction only when the centers are
more than 70° apart and each region has over 2.5 votes. Keep the new
bearings if they remain more than 50° apart. This can correct a biased
direction when a faint voice overlaps a strong one. It cannot recover
an absent second detection. Without yaw history, a turn can smear
the older votes, so skip this refinement.

For a level array, pass optional `array_yaw_rad` to
`MaintainedEventLocalizer.localize` as a one-dimensional array with
one counterclockwise yaw per PCM sample. For example, repeat each
acquisition pose for its valid sample count. Use NaN for gaps or tilt.
Over the last 720 ms, rotate each slice's votes into the latest array
frame on the 5° grid. Steer both beams back to each slice's local frame
before comparing power. Realignment can move diffuse peaks between
bins, so it increases the current support required for uncertain splits.
If any sample in this span lacks valid yaw, use the unaligned check.
The [Lab setting](isaac-lab-integration.md#compensating-for-array-rotation)
also handles sustained tones. Neither mode infers source motion or
translation. No speaker identity, future audio or extra warm-up is needed.

For sustained overlapping broadband signals the planar quad can also
[fit two directions jointly](../../../src/isaac_audio_sensors/core/plugins/_broadband_pair.py).
Two independent sounds can share frequency bins and leave only one
visible peak. The fit uses the last 100 ms of whitened beam power and
the overlap between steering vectors to estimate two positive powers
on the 5° grid. It removes the direction-independent diagonal from the
covariance model. The search considers pairs at least 50° apart. A winner
closer than 60° cannot replace the original result.

Once the winning pair passes all the checks below, refine its angles
using nearby positive-power fits. Low frequencies can produce broad,
nearly tied maxima. Align each unordered pair with the winner by minimum
total angular distance. Average the signed offsets within 45° on both
sides, weighted by the score above 90% of the best score. Round each
result to the grid and retain the original angles if separation would
fall below 60°. This step cannot introduce a second detection. Averaging
can hurt individual estimates when a reflection competes with a direct
wave. The neighborhood and score margin are development choices.

The check uses eleven overlapping 32 ms frames from the existing 200 ms
of audio. It requires sustained bandwidth and level. The covariance
test gives less weight to frequencies where the two steering vectors
are nearly parallel. After each beam suppresses the other, both must
normally retain comparable energy in common bands. If neither beam explains half
of the whitened mixture power on either time scale, the check reduces
the minimum energy ratios by up to 10% to account for cancellation of
reflected sound.

For unequal levels, pool three adjacent frequency bins (about 94 Hz) before
checking shared energy. This limits sensitivity to fluctuations within a
Hann main lobe. Require spatial rank above 0.09 of the resolution-weighted
support, versus 0.075 for the balanced case. If one recent beam explains
at least half the power, at least two bins must switch between the two
directions over time. In each winning frame the beam must explain over
95% of the bin power and exceed the other by over 25 percentage points.
The original separation, absolute and relative fitted powers, sustained
bandwidth and echo checks apply to both paths. These development settings
can admit extra partners on a single moving source.

A correlation check over ±5 frame hops plus
within-frame lags screens for delayed copies. These empirical
checks can reject a genuine pair, especially if one sound is weak or
intermittent. A strong reflection can still add a false direction.
The earlier estimator handles rejected proposals and sets larger
than two. Neither the number of sources nor their poses enter this fit.
Compare unordered sets. Event indices do not track source identity.

Read the [support score and activity rules](public-contracts-and-recording.md#adaptive-event-support)
before setting a cutoff. Scores differ across array geometries and a correct
bearing can have zero support. Use the [Lab sample clock](isaac-lab-integration.md#observation-cadence)
to reproduce 10–60 Hz reads. The [adaptive study](../experiments/sdk-adaptive-localization.md)
reports complete sets, false directions and delivery by offset separately.

## Suppressing an interfering direction in recorded PCM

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
