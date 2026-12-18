# Phase 5 development benchmark

These pilots exercise the [matched comparison plan](../decisions/publication-roadmap.md#phase-5-run-matched-comparisons-on-dec-2528).
All inputs are development inputs. No physical acquisition or formal evaluation
is part of this workflow. Keep each attempt in a new directory.
See the [selected runner repeat](#repeat-on-the-selected-runner) and
[commands](../../../tools/validation/phase5/repeat.md) for the current
60/30 comparison and the eLab3 20/15 sensitivity study. The earlier
[paced comparison](#paced-deadline-study) and [original commands](../../../tools/validation/phase5/README.md)
cover the control and endpoint checks. The [approval proposal](../decisions/phase5-protocol.md)
keeps evaluation separate.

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
python -m tools.validation.phase5.physical build/pilot/fixture --session build/fixture/fixture.json
python -m tools.validation.phase5.external build/pilot/matched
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
to 1/r before scoring. Set temperature for 343 m/s. DynamicSound retains
a 33-tap air filter and int32 output. The analytic path uses floating point without this filter.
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
cluster means 10,000 times with seed 501 for larger independent groups
within a room. Give ranges only for three or fewer clusters, timing
repetitions and deterministic controls. The revised pilot tables suppress
all intervals. The original files retain their exploratory intervals. Three
examples cannot establish generalization. An empty cell is unavailable.
Inspect each campaign's PDF or PNG alongside the CSVs and attempt statuses.

## December 18 development results

The eLab1 RTX 4090 pilots used the public 3.0.0 wheel, checkout `6fe6f48`
and an isolated 3.0.0 candidate built at `838bbc1`. Keep the first live
and scaling batches (`live`, `scale`) separate from the installed candidate
checks (`a838`, `d838`). The first two used checkout tools. The last two
used candidate tools with the same audio-only switch from `b9f0149`.
The two wheel SHA-256 values are
`134f4287bd1338534067c847fb21c2225848c28d9721915a291b830d58115be7`
(release) and
`526c2166c4b5e583d8027cae94de9838d11cdcf2d950a356a41c12bc7bee4ded`
(candidate). The lab environment used NumPy 2.4.6, SciPy 1.17.0,
Matplotlib 3.10.8, FFmpeg 6.1.1 and the [indoor dependencies](../../../examples/isaac_lab/indoor_benchmark.md#acquire-a-new-run).

### Installed candidate reproduction

Use the archived candidate wheel in `$WHEEL`. Prepare the dependencies,
native libraries, public wheel and environment above. These commands assume
the three local revisions are available and new output directories. Use
`--plan` on each live command to inspect it without launching Isaac Lab.

```bash
mkdir -p build/838bbc1 build/efb0969
git archive 838bbc1 tools/validation | tar -xC build/838bbc1
git archive efb0969 tools/validation | tar -xC build/efb0969
git diff 6fe6f48 b9f0149 -- tools/validation/listener_scaling.py | git apply --directory=build/838bbc1
"$LAB_PY" -m zipfile -e "$WHEEL" build/838bbc1/installed
export IAS_HARNESS=build/838bbc1
"$LAB_PY" -m tools.validation.phase5.live A build/pilot/a838 --candidate build/838bbc1/installed --seconds 6
"$LAB_PY" -m tools.validation.phase5.live D build/pilot/d838 --candidate build/838bbc1/installed --seconds 6 --envs 2
unset IAS_HARNESS
# For an independent review of saved results, place the installed SDK first.
export PYTHONPATH="$PWD/build/838bbc1/installed:$PWD/build/efb0969:$PWD/build/deps:$PWD:$PWD/build/external"
"$LAB_PY" tools/validation/phase5/recheck.py build/pilot --sensitivity build/review.csv
```

The pilot also ran all B estimators with `838bbc1` tools. For that pass
replace `build/efb0969` in the last export with `build/838bbc1` and use
`--rerun-motion` in place of `--sensitivity build/review.csv`. Keep CPU
analysis off the live worker cores. The six-second timing samples are
sensitive to startup, launch order and other host work. An offline replay
overlapped a separate host timing experiment. Sampled GPU checks passed
but cannot rule out CPU contention. No version or yaw speedup follows.

### Observations and limits

| Installed comparison | RGB-D Hz | Complete active sets | Also ready within 100 ms | Scheduled p95 ms | Processing p95 ms | Steady late | All checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Release | 15 | 34/34 | 34 | 22.9 | 12.1 | 0 | Pass |
| Filtered | 15 | 34/34 | 34 | 22.0 | 10.8 | 0 | Pass |
| Filtered | 30 | 34/34 | 34 | 24.0 | 11.6 | 0 | Pass |
| Release | 30 | 34/34 | 32 | 97.6 | 22.7 | 2 | Fail |
| Unfiltered | 15 | 8/34 | 8 | 35.6 | 21.6 | 0 | Fail |
| Adaptive audio | 15 | 34/34 | 34 | 19.6 | 8.4 | 0 | Pass |
| Adaptive with yaw | 15 | 34/34 | 34 | 19.0 | 8.4 | 0 | Pass |

**A.** All 14 measured runs produced the expected 90 or 180 frames. Both
unfiltered trials retained all directional hits but added 58 estimates on
resolvable windows. In the earlier batch the release failed at 15 Hz with
seven late updates and passed at 30 Hz. In the installed comparison the
release failed at 30 Hz despite processing p95 below 50 ms. Lateness was
visible only by accounting for schedule. No live truncations or scalar
discrepancies were observed. Scalar checks always used audio alone. Within
each live batch, all saved observation fields matched exactly between the
two adaptive arms despite the different yaw settings.

**B.** In the reflective room, mean simultaneous-pair accuracy over twelve
episodes with a −9 dB second voice was 27.1% for each adaptive arm. Second
voice recall was 55.2% for each. At equal levels the means were 42.3%
and 44.9%, respectively. In the joint-motion weak cell, adaptive audio
minus filtered was +25 percentage points. The three example differences
were +37.5, +25 and +12.5 points. Examples 0 and 2 reuse the same voices
in reverse order. Both disjoint voice groups average +25 points. The
earlier +12.5 to +37.5 bootstrap limits treated all three as independent
and are superseded. No interval is supported by these two groups. For one voice,
SRP-PHAT averaged 48.2%, filtered 81.0%, WPE 63.2% and each adaptive arm
88.3%. Both adaptive arms located all nine cues in each room but answered
two after offset. This is a matched source at a simulation endpoint.
Complete sets and actual delivery are separate. WPE missed one cue in free field and two in the room.
In the speech trials, the saved direction lists differed across the two
adaptive arms at 15/720 rotation and 8/720 joint endpoints, including startup.
No lists differed when the receiver was stationary. These counts describe
changes in output, independent of whether either answer was correct.

**C.** Two prior [Phase 1A recordings](sdk-paper-acoustics.md) at 0° and
90° used 0.60 m range and a −0.135 m height offset. Room size (6 × 5 × 3 m),
absolute center and ±0.05 m radial uncertainty were illustrative. At −6 dB,
correct bearings covered 15/39 and 7/39 recorded blocks and none in simulation.
The pilot provides no hardware calibration. The two direct controls each
returned 36/40 correct blocks per simulator. Mean absolute error against
geometric delay was 0.119 and 0.117 samples for static analytic and DynamicSound,
respectively, and about 0.068 for both moving cases. In each arm all
four unavailable bearings were the first four blocks. The revised level
MAE uses channels 1–3 relative to channel 0. Earlier means included the
reference against itself and were three quarters of the corrected values.
Static analytic and DynamicSound errors are 1.126 and 1.112 dB, moving
errors 0.411 and 0.404 dB. All six delay pairs remain. No room equivalence follows.

**D.** All twelve unpaced launches passed isolation, clock and camera checks
with 180 shared frames and no missing updates. The installed cases also logged
180 renders each. Earlier runs did not log render totals separately. Sixteen
free-field listeners on the checkout sustained 58.4 updates/s per listener
with audio and 55.5 with yaw. At two native rooms the installed candidate
delivered 54.0 and 57.8, respectively. These are single short samples.

### Evidence and open checks

Find the original data in `build/pilot` and earlier tables in `build/figures`.
Use `build/phase5-d-review/analysis` for the corrected comparison tables.
The eLab3 research-storage batch `audio-phase5-dev-20261218-elab1` retains
the pilot tree, figures, audit logs, candidate wheel and generated fixture.
On eLab1 the restore source is `~/outputs/ias-phase5-dev-20261218/pilot`.
Restoring its 1,472 files and rerunning the readers reproduced all 12 CSVs
and eight PNGs byte for byte. PDFs were also regenerated. The private
development WAVs remain with the original experiment. To rerun those two
placements, restore the original inputs at the paths in `legacy.json` and
use the sheet as the session. The generated fixture is self-contained. In the prior checkout only,
`build/fixture` holds the excluded quiet setup and `build/active` the
active fixture. Regenerate into fresh directories. Both controls reproduced
their own ten JSON results and six simulated PCM arrays byte for byte.

The ledger includes 494 records across launches, inputs and analysis units.
Keep four failed live checks, one prelaunch interruption with a separate
retry and 16 excluded records from the quiet fixture and unmatched external
gain checks. A first exact floating-point WPE comparison failed on one
episode. A later pass was interrupted. The full installed replay of all 394
B outputs passed the existing angular tolerance with no changed active
decisions. The review scorer at `efb0969` verified 420 A/B/D outputs and
816 sensitivity rows. It corrected 62 quiet SRP abstentions, leaving active
numerators unchanged. The synthetic physical results and four external
estimator outputs also matched the installed SDK.

Full-duration repetitions, endurance, independent speech and measured
placements in one or two rooms remain open. The pilots do not qualify any
formal comparison, new supported load or physical transfer claim.

## Paced deadline study

**Yes, under a one-period deadline.** On the eLab1 RTX 4090, increasing
the load from four to eight reflective rooms reduced the fraction of all
scheduled pairs that were both correct and ready within 16.67 ms from
**92.82% to zero** with WAV recording enabled. With recording disabled
the fraction fell from 92.26% to zero. On the eLab3 RTX 3090, the workload already missed
every steady deadline at four rooms. That floor prevents a second
measurement of the decline at this budget.

The December 18 development pilot used the installed SDK and shared runner
at `d71ee53`, the launch code at `1311d2d` and the analysis at `c405eda`.
Both hosts used CUDA 13.0, Torch 2.11.0+cu130 and driver 580.196.07.
Each launch ran eight simulated seconds, with 60 Hz observations, two moving
broadband sources per room, a moving quad with yaw input, one shared 30 Hz
RGB-D camera and synchronous host trace capture in both modes.
Only the recording mode appended WAV files. The same three new waveform
pairs and motion phases, seeds 518000–518002, were matched across loads,
recording modes and hosts.
Order varied within host and reversed between hosts. Three blocks cover
only part of the proposed balanced sequence.

### Identical signals and different delivery times

Across all 48 usable runs, all 32 saved fields agreed exactly within each
input block on the shared listeners. Only the starting episode number was
subtracted, to account for the isolation reset of the last slot. Raw PCM,
sample clocks, observation masks, direction estimates and geometric
references agreed. The first four listeners had 1,606, 1,610 and 1,623
complete pairs per block, **4,839/5,040 (96.01%)** in every cell. The
two bearings were separated by 76.3°–133.0° on those listeners. This
workload tests well-separated continuous sounds.

Each row below combines three equally weighted runs. After the first second
each contributes 420 shared batch deadlines and 1,680 listener sets.
Ready, copied and finished count complete sets meeting the deadline at
that stage, out of all 5,040 scheduled sets. Ready follows device
synchronization. Copied includes the host trace. Finished includes
synchronous WAV append when enabled. It excludes file close and says
nothing about disk durability. The p95 column averages three run-level
scheduled readiness percentiles, including accumulated backlog.

| Host | WAV | Rooms | Timely batches / 1,260 | Ready | Copied | Finished | Mean p95, ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| eLab1 | On | 4 | 1,216 | 4,678 | 4,600 | 4,429 | 16.1 |
| eLab1 | On | 6 | 1,106 | 4,257 | 3,773 | 3,256 | 24.4 |
| eLab1 | On | 7 | 685 | 2,611 | 1,962 | 1,421 | 48.0 |
| eLab1 | On | 8 | 0 | 0 | 0 | 0 | 635.7 |
| eLab1 | Off | 4 | 1,211 | 4,650 | 4,350 | 4,342 | 16.4 |
| eLab1 | Off | 6 | 1,095 | 4,194 | 3,639 | 3,639 | 17.9 |
| eLab1 | Off | 7 | 970 | 3,726 | 2,810 | 2,810 | 26.3 |
| eLab1 | Off | 8 | 0 | 0 | 0 | 0 | 305.7 |
| eLab3 | On | 4 | 0 | 0 | 0 | 0 | 2,785.7 |
| eLab3 | On | 6 | 0 | 0 | 0 | 0 | 3,564.0 |
| eLab3 | On | 7 | 0 | 0 | 0 | 0 | 4,032.8 |
| eLab3 | On | 8 | 0 | 0 | 0 | 0 | 5,081.2 |
| eLab3 | Off | 4 | 0 | 0 | 0 | 0 | 2,529.5 |
| eLab3 | Off | 6 | 0 | 0 | 0 | 0 | 3,307.4 |
| eLab3 | Off | 7 | 0 | 0 | 0 | 0 | 3,812.9 |
| eLab3 | Off | 8 | 0 | 0 | 0 | 0 | 4,796.7 |

At eight versus four rooms on eLab1 with WAV, the three paired changes
were −92.80, −93.69 and −91.96 percentage points in input order. The
mean was **−92.82 points**. With WAV disabled the mean was −92.26 points.
At seven rooms with WAV, 1,295, 1,316 and zero sets were correct and
timely. The last run missed 420 consecutive steady deadlines. Averaging
those runs conceals a large change in behavior.

The effect depends on budget. With WAV on eLab1, six rooms delivered
4,257, 4,711 and 4,839 correct sets within one, two and three periods.
At seven rooms the counts were 2,611, 3,510 and 3,976. At eight they
remained zero. At six rooms, 2,033 of 2,520 sets met the first deadline
on camera ticks versus 2,224 of 2,520 between them. This is a timing
association in a shared loop. It cannot isolate camera cost.

### Recording and read policy

The writer comparison matches the same input at the same load. Positive
differences favor recording on. The eLab1 changes in correct and ready
sets, in percentage points, varied in sign. All eLab3 changes were zero
at this deadline. A zero contrast under saturation cannot establish that
the writer is free.

| Rooms | Block 0 | Block 1 | Block 2 | Mean |
| ---: | ---: | ---: | ---: | ---: |
| 4 | +1.13 | +1.19 | −0.65 | +0.56 |
| 6 | +0.36 | −1.31 | +4.70 | +1.25 |
| 7 | −6.85 | +1.90 | −61.43 | −22.12 |
| 8 | 0 | 0 | 0 | 0 |

Recording stages matter even when writer effects are uncertain. At six
rooms with recording enabled, host copying moved 484 correct sets past
the deadline. Another 517 crossed it before append returned. These are
within-run transitions. Only the on/off comparison tests how enabling
writing affects the whole loop, including later ticks.

For a separate reader model, evaluate the previous batch or the newest
available batch against the **same current pose** at scheduled queries
62–480. These 5,028 row-queries per cell have a different denominator and
target from the original endpoint score. This model retains entire batches,
including erroneous estimates. It never looks ahead or rotates old answers
using later yaw.

| eLab1 with WAV | Strict ready | Latest ready | Strict copied | Latest copied |
| --- | ---: | ---: | ---: | ---: |
| 4 rooms | 4,657 | 4,817 | 4,581 | 4,817 |
| 6 rooms | 4,240 | 4,816 | 3,756 | 4,810 |
| 7 rooms | 2,599 | 4,776 | 1,955 | 4,768 |
| 8 rooms | 0 | 1,966 | 0 | 1,961 |

At seven rooms, retaining past results preserved **94.99%** correct reads.
At eight rooms it preserved **39.10%**. Median sample age at eight rooms
was 23 periods in every recorded block, about 383 ms. With recording off
at eight rooms the latest ready count was 3,184/5,028 and median ages were
11, 11 and 14 periods. On eLab3 with WAV, strict reads were zero and
latest ready fell from 658 to 416 correct reads between four and eight
rooms. Old estimates can match periodic motion by chance. This offline
model assumes retained snapshots and a reader running independently of
simulation. The live buffer is mutable. No controller or robot task was tested.

### Failures and independent units

There were 49 starts for 48 planned measurements. GPU monitoring flagged
external graphics activity during eLab1 attempt 015, block 1 at eight rooms
with recording. The original queue returned a failure. Its separate
repeat with the same input ran at queue end, outside its planned order. Both had
1,610 complete and zero timely complete sets. Keep the original excluded
and the repeat in the paired table. All 48 included trials passed isolation,
clocks, RGB-D validation (240 frames each) and quality. Only the six eLab1
four-room trials passed all timing gates. The 42 timing failures remain in
the results. Every recorded channel matched its saved trace. Sampled GPU
monitoring cannot exclude all host contention.

The independent input count is **three**, reused on both machines. Four
listeners share the same batch deadline. Time windows overlap and each room
uses the same source pair with a phase offset. The two systems also differ
in scheduling and CPU topology. No hardware ranking, confidence interval,
endurance limit or population claim follows from this pilot.

### Check against the newer SDK

The integrated candidate `e0779f3` changed estimation, transfer and timing
code during the study. Its four separate checks used only block 0 with WAV.
The initial four listeners again produced 1,606/1,680 complete pairs.
All 32 fields matched exactly within the candidate across loads and hosts
on the shared rows after episode normalization. Against the control only
the bearing values changed, by at most 0.000016°, with no changed complete
sets. Exact cross-build equality would be incorrect. Receiver quaternion
components and render generations reproduced the planned motion and camera
ticks. Host-copy and append summaries agreed with raw clocks.

| Candidate | Rooms | Ready / 1,680 | Copied | Appended | Scheduled p95, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| eLab1 | 4 | 1,558 | 1,547 | 1,537 | 15.69 |
| eLab1 | 8 | 0 | 0 | 0 | 373.91 |
| eLab3 | 4 | 0 | 0 | 0 | 2,380.74 |
| eLab3 | 8 | 0 | 0 | 0 | 4,910.67 |

One candidate launch passed all checks. Three failed timing. These are
compatibility checks, separate from the three-block recording comparison.

The later runner `b6a51ed` changes the host memory allocator for trace
storage while keeping the `e0779f3` wheel. The same 62 targeted checks
passed and both endpoint tables reproduced from the archived traces.
The new host buffer also preserved all 31 captured fields over 480 ticks
at four and eight rooms in an offline copy check. Geometric truth is
stored separately. The repeat below measures live transfer timing
with that allocator.

### How the earlier studies carry forward

Both isolated builds passed 62 targeted checks with the final Phase 5
overlay. The combined scorer reproduced 420 saved A, B and D evaluations
and 816 sensitivity rows on each build, with the same 62 quiet SRP
abstention corrections. The historical ledger retains 494 records across
attempts, inputs and analysis units, including four failed live checks,
one interruption and 16 excluded setup records.

- **5A · Single source.** The earlier installed filtered candidate at
  `838bbc1` returned 34/34 active sets on time at both 15 and 30 Hz RGB-D.
  The 30 Hz release trial returned 32/34 on time. Results varied across
  batches. New-build rescoring cannot establish new live timing.
- **5B · Speech.** Rerunning all 394 estimator cases on `e0779f3` changed
  one case. At 1.6 s in the first weak joint-motion room example, the
  yaw-assisted arm added a direction during an unresolved tail. No
  resolvable active set was gained or lost. Examples 0 and 2 reuse the
  same two Flite speakers in reverse. For the reflective −9 dB mixture,
  both adaptive arms completed 27.1% of pairs when averaging the 12
  episode rates. Weighting the two speaker groups equally gives 30.5%
  (20.3% and 40.6%). Weak-source recall changes from 55.2% to 60.2%
  under that weighting. Report both groups, with no population interval.
  The speech figure shows episode means and ranges. Pairwise statistics
  use the speaker groups. Cue matches, complete sets and live deadlines
  are separate outcomes.
- **5C · Physical and external controls.** The active synthetic fixture
  reproduced six simulated PCM arrays and ten result files exactly on
  both builds. The static and moving direct controls reproduced four
  signals and all 160 estimator blocks. The revised level error averages
  only the three nonreference channels relative to channel 0. Counting
  the zero self-comparison understated error by 25%. The static analytic
  and DynamicSound errors are 1.126 and 1.112 dB. All six delay pairs
  remain. The older real placements are illustrative. No new physical
  calibration or acquisition took place.
- **5D · Throughput.** The twelve older unpaced launches exercised
  single-source isolation and throughput. The earlier installed build
  reached 54.0 and 57.8 updates/s per listener at two native rooms,
  without and with yaw respectively. Rechecking saved quality cannot
  establish current throughput or paced capacity.
- **5E · Delivery.** The two-host matched signal results apply to fixed
  inputs, CPU placement, propagation, camera and capture settings.
  The older timing studies, the two SDK builds and other changing-spectrum
  or lower-rate screens are separate experiments.

### Evidence and next decision

The eLab3 research-storage batch `audio-phase5e-dev-20261218-elab1`
contains the eLab1 raw pilots, technical repeat, candidate checks,
replay decisions, wheels and merged analyses. The eLab3 originals are
under `~/projects/research-storage/audio/` in
`phase5e-dev-20261218/pilot` and `phase5e-candidate-20261218/endpoint`.
Restoring all 592 files in the eLab1 pilot and joining the eLab3 traces
reproduced all six E CSVs and all three PNG/PDF figure pairs byte for byte.
The corrected A–D rebuild reproduced 12 CSVs and eight PNGs. Use
`phase5-d-review/analysis` with its sibling `sensitivity.csv` in the
new batch. Earlier exploratory tables are preserved separately.

The proposed evaluation uses eight new 60-second blocks with full order
balance. Confirm the read policy, decide whether to add a separately
labeled lower-rate comparison and obtain explicit protocol approval. No reserved
input was opened and no formal result, freeze or release is implied.

## Repeat on the selected runner

**The deadline effect reproduced.** With recording on, increasing
eLab1 from four to eight rooms reduced the fraction of scheduled pairs
that were correct and ready within 16.67 ms from **92.30% to zero**.
With recording off the fraction fell from **91.96% to 11.35%**. The
earlier pilot had zero at eight rooms in both recording modes. On
eLab3, reducing observation and camera rates to 20/15 Hz made a
50 ms target feasible in short runs at four and six rooms.

The repeat used the installed SDK wheel from `e0779f3` and shared runner
`b6a51ed`, including its revised host allocation. The benchmark launcher
was `ca3aad9` on eLab1 and `01f23f9` on eLab3. The latter interleaved
the two rates, preserving the original order within each rate. All 48
eLab3 starts were serialized in the planned order. Analysis used `cb3e2a7`.
The final handoff `95ed4f6` changed documentation only.

The same three development inputs (518000–518002) ran for eight simulated
seconds each at four, six, seven and eight reflective rooms. Each room
had a moving four-microphone array and two moving broadband sources.
Both recording modes retained the host trace. WAV writing was the only
recording toggle. The first second was excluded from the joint counts.
All four common listeners share one deadline per batch. The effective
input count remains **three**. Reusing these inputs across builds, rates
and machines does not add independent observations. Three blocks cannot
fully balance load order. Treat these comparisons as descriptive.

A correct pair has exactly two unambiguous estimates matched one-to-one
to the two true bearings within 20° each. Truncated outputs fail. The
ready deadline is one observation period after the scheduled endpoint,
including accumulated delay. Run counts use separate checks. Each
listener must reach 90% complete pairs after 0.75 s, avoid error runs
of 0.5 s or more and detect both sources within 400 ms of onset. Timing
requires at least 98% of real time, scheduled p95 within one period,
SDK p95 at most 50 ms, no steady delay over 100 ms, drift at most
100 ms and final backlog at most five physics ticks.

### Both hosts at 60 Hz audio and 30 Hz RGB-D

Every condition gave **4,839 correct pairs out of 5,040 (96.01%)** on
the first four listeners. All 32 trace fields were identical on common
listeners for each input, after removing the initial episode number.
Compared with the earlier `d71ee53` build, only bearing values changed,
by at most 0.000016°. No set decision changed, including startup and
additional listeners.

| Rooms | eLab1 ready with WAV | eLab1 also appended | eLab1 ready without WAV | eLab1 runs passing, on / off | eLab3 ready, either mode |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 4,652 (92.30%) | 4,626 | 4,635 (91.96%) | 3/3 · 2/3 | 0 |
| 6 | 4,421 (87.72%) | 4,259 | 4,488 (89.05%) | 0/3 · 1/3 | 0 |
| 7 | 2,675 (53.08%) | 1,933 | 3,552 (70.48%) | 0/3 · 0/3 | 0 |
| 8 | 0 | 0 | 572 (11.35%) | 0/3 · 0/3 | 0 |

Counts above require a correct set by the indicated stage and use all
5,040 scheduled sets per condition as the denominator. Ready follows
synchronized GPU work. Appended includes copying and synchronous WAV
writes. Of 48 runs, six passed all gates and 42 failed timing. All
passed quality. One four-room run without WAV had scheduled readiness
p95 of 17.16 ms, above the one-period limit.

**Recording and variability.** The paired eight-minus-four differences
on eLab1 were −91.31, −92.74 and −92.86 percentage points with recording
and −73.10, −82.80 and −85.95 without it. At seven rooms the recorded
timely counts were 159, 1,031 and 1,485 of 1,680. At eight rooms the
three runs without recording delivered 332, 116 and 124. Recording
reduced the timely fraction in all three blocks at seven and eight rooms.
The sign varied at four and six. Independent endurance jobs held the
GPU lock between some early launches, sometimes for over ten minutes.
These waits are outside the measured clocks. The recording comparison
includes normal system variation and carryover from previous writes.
The data do not isolate a disk cost or establish a build speedup.

**Retained estimates.** In an offline model, eLab1 at eight rooms with
recording gave zero correct strict reads but 4,033/5,028 (80.21%) using
the latest ready batch. Without recording the corresponding counts
were 572 and 4,786 (95.19% latest). Both readers used the same current
pose at each next scheduled query. Median age with recording was 9, 9
and 5 observation periods across blocks. An older answer may still fit
these smooth trajectories. No robot controller or live retained reader
was tested.

### eLab3 at 20 Hz audio and 15 Hz RGB-D

**Six rooms was the highest tested load that passed every short trial
with and without recording.** All 12 four- and six-room runs passed.
At seven rooms three of six passed. At eight rooms all six failed timing.
All 24 passed the runner's quality criteria. Every row below uses 1,680
scheduled direction pairs, with 1,613 correct regardless of delay.

| Rooms | Correct and ready with WAV | Also appended | Correct and ready without WAV | Runs passing both gates, on / off |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 1,588 (94.52%) | 1,584 | 1,593 (94.82%) | 3/3 · 3/3 |
| 6 | 1,581 (94.11%) | 1,581 | 1,597 (95.06%) | 3/3 · 3/3 |
| 7 | 1,411 (83.99%) | 1,395 | 1,533 (91.25%) | 1/3 · 2/3 |
| 8 | 0 | 0 | 116 (6.90%) | 0/3 · 0/3 |

**Equal deadlines and poses.** At each shared observation endpoint,
the two eLab3 settings agreed on all nine acquisition and geometry
fields and all 22 comparable observation fields. Observation start
samples differ as expected because a 20 Hz window spans three acquisition
chunks. Both windows ended on the same sample. The first four listeners
gave 534, 540 and 539 complete pairs out of 560 in the three blocks on
both settings. No scored pair changed at these shared poses.

Giving 60/30 the same **50 ms** budget still produced zero timely correct
pairs at every load. At 20/15, four and six rooms delivered over 94% with
that budget. Tightening the 20/15 cutoff to 16.67 ms left only 16 and 19
timely correct pairs at four rooms with and without recording, respectively,
and zero at the higher loads. Both the lower workload and the longer
deadline mattered. Audio inference and camera frequency changed together,
so this comparison cannot identify their individual contributions.

At seven rooms, all six runs averaged about 19.93 observations/s, yet
scheduled readiness p95 ranged from 28.4 to 92.6 ms. The sole recorded
timing pass was just inside the limit at 49.97 ms. The recorded runs
produced 420, 480 and 511 timely correct pairs versus 523, 491 and 519
without recording. The magnitude varied substantially across inputs.

The 50 ms result applies to observations. PCM capture and enabled WAV
writes continued on **all 60 physics ticks per second**. At six rooms
with recording, only 473 of 1,260 steady loop iterations finished within
one physics tick, even though all three runs passed the observation gates.
File close and disk durability are outside the measured append deadline.

### What passed and what remains open

The 72 launches had no exclusions, technical repeats or missing cells.
All passed the isolation exercise, GPU monitor, sample and observation
clocks, pose and camera checks, waveform verification where enabled and
quality criteria. The 51 timing failures are included. All 67
targeted tests passed with the combined SDK, runner and benchmark tools.
The eLab3 raw copies passed checksum comparison. The eLab1 batch
`audio-phase5e-b6a51ed-dev-20261218-elab1` was verified at the eLab3
project home and its 610 pilot files were restored for a second analysis.
The restored runs reproduced
all 16 CSVs and the four PDF and PNG figure pairs byte for byte.

**Keep six rooms at 20/15 as a short development operating point on
eLab3.** Keep seven as a variability check and eight as overload.
D's two separate ten-minute eLab3 trials in the candidate report at
`95ed4f6` used a changing broadband input at four rooms. Both passed
timing but failed sustained quality, with gaps of 11–14 observations
(550–700 ms). The five eLab1 endurance timing measurements were excluded
for desktop GPU interference. The short runs here cannot establish
sustained operation. D found just one direction at 46 of the 50 missed
endpoints in the excessive gaps. Match bandwidth and motion separately
on development inputs to investigate these misses. Repeat the sustained
timing check with the GPU isolated from the desktop.

The 20/15 comparison is a sensitivity study. It leaves the proposed
60/30 primary contrast unchanged. No reserved data was read, no physical
recording was made, and the protocol remains open for approval.

See the [reproduction commands](../../../tools/validation/phase5/repeat.md)
for the exact stages, archived inputs, per-listener checks and common
time grid. The [approval proposal](../decisions/phase5-protocol.md)
remains separate from the development results.
