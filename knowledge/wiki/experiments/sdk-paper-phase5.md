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
