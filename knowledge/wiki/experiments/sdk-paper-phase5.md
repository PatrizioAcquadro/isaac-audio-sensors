# Phase 5 development benchmark

These pilots exercise the [matched comparison plan](../decisions/publication-roadmap.md#phase-5-run-matched-comparisons-on-dec-2528).
All inputs are development inputs. No physical acquisition or formal evaluation
is part of this workflow. Keep each attempt in a new directory.

## Offline physical checks

Use Python 3.12 with the SDK room extra, USD Python bindings and the qualified
native libraries from the [indoor benchmark](../../../examples/isaac_lab/indoor_benchmark.md).
Export `IAS_STEAM_LIBRARY` and `IAS_PRA_LIBRARY` as absolute paths to
`libphonon.so` and `libias_specular.so`. Run from the checkout root, place
outputs under the checkout and use a fresh destination for each run.

```bash
export PYTHONPATH="$PWD/src:$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p build/pilot
python -m tools.validation.phase5.physical build/placements.json --rooms first second
python -m tools.validation.phase5.physical build/fixture --fixture
python -m tools.validation.phase5.physical build/pilot/synthetic --session build/fixture/fixture.json
python -m tools.validation.phase5.external build/pilot/direct
```

The [placement generator](../../../tools/validation/phase5/physical.py) writes 24 takes
per room. Use one or two room names. Each session brackets two independent placements
per signed angle and distance with simultaneous ambient recordings. Keep the same
placement identifier for any repeats without repositioning. Record measured
dimensions, center and height relative to the floor at the room's horizontal center,
array yaw and speaker facing in world degrees, horizontal distance, source height
relative to the array, array-local azimuth (+X toward +Y), and angular and radial
uncertainty. WAV paths resolve relative to the sheet. A missing take stays in the sheet.
Use the same session command with a populated development sheet.

Use six-channel 16 kHz PCM16 with raw channels 2–5 (zero based), ordered
(−,−), (−,+), (+,+), (+,−) at ±33 mm. Supply a 48 kHz mono reference with
the [Phase 1 sequence](sdk-paper-acoustics.md), including a marker at 1–2 s
and two-second bursts at 3, 6, 9 and 12 s at 0, −3, −6 and −12 dB. The
[checker](../../../tools/validation/capture_check.py) screens for clipping,
gaps, repeated blocks, alignment and polarity. Retain review flags. Infer
one received origin per multichannel stream from the median marker offset.
This does not establish absolute propagation latency.

Compare recordings, analytic free field, Geometry direct and Geometry order
three. Scale the six active room faces to the supplied dimensions. Assume
omnidirectional elements, uniform absorption 0.4 and zero scattering.
Apply one declared source gain in dB to all simulation arms and repeat the
before ambient block synchronously at recorded gain. Score both ambient
controls independently. Keep one [50 ms detector](../../../tools/validation/paired_audio.py)
at −40.5 dBFS with its state intact across levels. Count active blocks and
correct bearings within 20° over all valid blocks fully contained in each
burst, including misses. Score each subsequent second as scheduled silence,
including tails. Repeat bearing scoring at the angular uncertainty endpoints.
Compare each segment's channel levels relative to its own nominal burst,
averaged in dB. Estimate the six signed interchannel delays by interpolated
correlation peaks. Independently compute spherical distances, delays at
343 m/s and 1/r pressure ratios. Perturb angle and radius separately. These
are sensitivity checks, with no adjustment to the matching threshold.

The fixture uses geometric delays and generated noise. It checks the reader
without hardware. The [external control](../../../tools/validation/phase5/external.py)
requires the optional [DynamicSound](https://github.com/vlsi-nanocomputing/dynamic-sound)
1.1.0 package. Run its simulator and the analytic SDK on identical two-second
16 kHz PCM16 noise with the same array and unity gain at one meter. Hold the
source at (1.5, 0.75, 0) m relative to the array or move it at −1 m/s along Y.
Multiply the analytic pressure by 4π to convert its 1/(4πr) convention
to 1/r before scoring. Set temperature for 343 m/s. DynamicSound retains a 33-tap air filter and
int32 output. The analytic path uses floating point without this filter.
Use midpoint geometry for 50 ms delay and channel-level comparisons and
endpoint azimuth for the same detector on both. No speed comparison applies.

## Live quality and scale

Prepare the [indoor benchmark](../../../examples/isaac_lab/indoor_benchmark.md#acquire-a-new-run)
with Isaac Lab, USD and the two native libraries. Use `build/deps` as the
Lab-compatible import target and unpack the public 3.0.0 wheel into `build/v3`.
Use a separate target for a candidate wheel, or `src` for the current checkout.
Both packages can report 3.0.0. Check the actual import in each report.
Use the same launcher, GPU, native binaries and recording mode for every arm.

```bash
export XDG_CACHE_HOME="$PWD/build/cache" CUDA_VISIBLE_DEVICES=0
export PYTHONPATH="$PWD/src:$PWD/build/deps:$PWD"
# LAB_PY is the Lab Python interpreter. The launcher must be on PATH.
"$LAB_PY" -m tools.validation.phase5.live A build/pilot/live --seconds 6
"$LAB_PY" -m tools.validation.phase5.live D build/pilot/scale --seconds 6
"$LAB_PY" -m tools.validation.phase5.live A build/long --seconds 60 --repeats 3 --endurance --plan
"$LAB_PY" -m tools.validation.phase5.live D build/grid --seconds 30 --repeats 3 --plan
```

The [scheduler](../../../tools/validation/phase5/live.py) prints the long designs
without running them. A has twelve filtered comparisons with alternating order,
three 15 Hz ablations, six additional adaptive comparisons and optionally one
600 s filtered candidate at 15 Hz. D has fifteen unpaced trials per adaptive
profile, with 32 and 64 free-field environments and four native rooms available
separately via `--explore` and `--envs`. Restrict arms with repeated `--arm`.
Only use `--resume` on an idle, interrupted plan with unchanged arguments.
It keeps all attempts, skips completed cases and writes a new directory for
unfinished ones. Use a new campaign directory for another repetition of a
completed or failed plan.

On eLab1 the scheduler checks the four GPU reservation locks and existing
compute clients. The timing runner owns the exclusive project GPU lock for
A. The scheduler takes it for D. Startup and shutdown count toward launch
cost. Reservation waits and offline scoring do not. Review the process monitor
and host load before interpreting any timing. A clean GPU sample cannot
exclude host contention or short interference between samples.

**A.** Use the public seeded four-second noise probe, 16 kHz planar quad,
moving source and turning receiver, third-order Geometry, 60 Hz physics,
one shared 640 × 480 RGB-D view, and 10 Hz observations. Filtered means
200 ms without WPE and coherence 0.98. The unfiltered arm removes coherence.
Both adaptive arms add peak contrast and dynamic and adaptive localization.
Only the assisted arm sees receiver yaw. All arms use the same private PCM
capture for validation, simultaneous CUDA perception and in-memory recording.
File export, three-second reset, order-zero reference rendering and scoring
follow measurement. The [scorer](../../../tools/validation/indoor_runtime_quality.py)
checks clocks, masks, source poses and reset prefixes. Its scalar pipeline
receives audio alone, even for the yaw-assisted live arm. Use saved live
directions for accuracy. The scalar diagnostic cannot establish assisted parity.

Scheduled delay starts at the final tick's scheduled time and ends at
synchronized CUDA readiness. Processing starts before final-chunk acquisition.
Timing percentiles exclude the first second. Evaluate all endpoints and the
common cut starting at 0.8 s. Count a joint hit if an active set is complete
and ready within 100 ms of schedule. This count supplements the unchanged
[interactive checks](../decisions/publication-roadmap.md#a-quality-and-speed-in-one-live-run).
Onset delay uses the first direct-active 100 ms bin start through the first
matched endpoint within that segment. A separate 10 ms energy screen uses
received mixture power and scheduled wall time. Treat first-to-last sampled
GPU memory change as a diagnostic. It cannot establish a leak.

**D.** Use [independent listeners](../../../tools/validation/listener_scaling.py)
at 60 Hz with one 30 Hz shared RGB-D view, one continuous broadband source per
environment and no WAV writer. Compare 1, 4 and 16 free-field listeners and
one and two native sessions. Test both yaw settings. Every launch checks
each row against a solo trace with a neighbor perturbation and selective
reset. Stop the affected backend on isolation, invalid measurements or
resource failure. Report quality separately from validity. Unpaced rates
measure throughput without a delivery deadline. They do not estimate policy
training speed.

## Motion, speech and brief cues

```bash
# Install the room extra. Use FFmpeg with the Flite source filter.
"$LAB_PY" -m tools.validation.phase5.motion build/pilot/speech --examples 3
# Optional alternative for other development inputs
"$LAB_PY" -m tools.validation.phase5.motion build/pilot/clips --clips build/pairs.json
```

The [motion driver](../../../tools/validation/phase5/motion.py) generates
three distinct utterance pairs. The optional JSON file instead contains
a list of objects like `{"cluster":"pair1","clips":["voice1.wav","voice2.wav"]}`.
Use distinct mono 16 kHz WAVs of at least two seconds. Paths resolve from
the checkout. Reused material must have the same cluster. Keep all conditions
for each pair together. The synthetic voices can recur across pairs, so the
pilot does not estimate speaker generalization.

Each example crosses analytic free field and a fixed six-wall Geometry room
with four motions and three speech conditions. The first source starts at
0.6 s, the second at 0.9 s. Each emits one second, pauses, resumes at 2 s
and stops at 3 s. RMS before attenuation is 0.045 over the source excerpt.
Use one voice, both at equal level or both with the second at −9 dB. At
1.7 m horizontal range, vary source azimuth by up to 28° and receiver yaw
by up to 85°, individually and together. Update poses at 60 Hz. The two
additional eight-second joint-motion probes use the public nine-burst
schedule. Keep activation at restart, missed bursts, correct responses
after offset and quiet-gap detections separate.

For each source independently render the mixture contribution and the direct
component. Mix linearly and add the same seeded −65 dBFS channel noise for all
conditions of a scene. The 100 ms reference bin uses maximum per-channel
mean square. A source is present above noise and resolvable if its direct
component is also above noise. Tails with any present but unresolved source
are excluded from set accuracy. Quiet bins count false activations and
extra estimates. The scheduled track count in the archive includes pauses
and is never a reference for audibility. Score bearings at the current
endpoint, without reassigning a late answer to an earlier direction.

Each estimator receives only the identical four-channel mixture and local
geometry. The assisted estimator additionally receives per-sample receiver
yaw held over each tick. Gate all arms with the same causal −60 dBFS Auditok
detector in 100 ms hops. Use Core estimators directly so adaptive onset
overrides cannot change that gate. Compare unfiltered and 0.98 coherence
200 ms fits, 750 ms WPE, and the two adaptive 200 ms fits with up to 1.6 s
of past evidence. Use the SDK's [Pyroomacoustics SRP-PHAT adapter](../../../src/isaac_audio_sensors/core/plugins/pyroomacoustics.py)
with 200 ms and its fixed one-direction model only on the 24 single-voice
episodes. No estimator sees the true count. The first eligible endpoints
are 0.2 s or 0.8 s with WPE.

Use the [shared assignment](../../../tools/validation/lab_perception.py).
Maximize one-to-one hits within 20° and then minimize angular cost. All
references must match without extras for a complete set. A wrong angle
counts as a miss and an extra. Warm-up and uncertain counts cannot pass.
Report matched-only angular p95, longest continuous incomplete active span,
and onsets not answered during the same source segment. Weak recall is the
fraction of two-resolvable-voice endpoints with a hit on the second source.

## Rebuild the comparisons

Use a parent directory with one subdirectory per campaign. For example, all
the short commands above write to `build/pilot`. Choose a new destination
for tables. The [reader](../../../tools/validation/phase5/analysis.py) needs
NumPy. The [plots](../../../tools/validation/phase5/figures.py) need Matplotlib
and only their CSV inputs. The [recheck](../../../tools/validation/phase5/recheck.py)
also needs the SDK, scoring tools and audio dependencies.

```bash
"$LAB_PY" -m tools.validation.phase5.analysis build/pilot build/figures
"$LAB_PY" -m tools.validation.phase5.recheck build/pilot --sensitivity build/figures/sensitivity.csv
"$LAB_PY" -m tools.validation.phase5.figures build/figures
```

Recheck A, B and D before using a comparison. It compares captured clocks,
masks and estimates in A, rescored decisions in A and B, and quality in D.
It also checks exact paired PCM and reference arrays in A and D. Use
`--rerun-motion` to recompute B from microphone mixtures including the
appropriate yaw input. Compare activity, availability, matches, misses and
extras exactly. Compare unordered bearings with the existing 0.1° replay
tolerance. Changing the reference floor by ±3 dB never resolves incomplete
predictions. Join `sensitivity.csv` to A or B on `case`.

Read `attempts.csv` first. A failed computation retains its traceback and
returns a nonzero command status after independent cases finish. Interrupted
directories, skips and explicit exclusions remain visible. A missed performance
or accuracy target is still a measurement. The `live`, `motion`, `cues`,
`scaling`, `physical`, `ambient` and `external` CSVs contain individual
results. Columns prefixed with `all_` include startup. The accepted D launch
count divided by summed launch hours in `cost.csv` includes failed work in
the denominator. Unknown interrupted launch duration suppresses that rate.
Only checked, uncontaminated measurements contribute to paired comparisons.

In `differences.csv` subtract the reference arm from each paired value.
The one exception is `recorded_delay_mae`, the absolute simulation-to-recording
difference over available channel pairs in samples. Match by repetition, example
or take within campaign and condition. In `paired.csv`, average within reused
example or placement, then weight those clusters equally. Resample paired
cluster means 10,000 times with seed 501 and report percentile 95% intervals
for B and C separately for each room. Show ranges for timing repetitions
and no interval for singletons or deterministic external controls. Three
examples cannot establish generalization. An empty cell is unavailable.
Inspect each campaign's PDF or PNG alongside the CSVs and attempt statuses.
