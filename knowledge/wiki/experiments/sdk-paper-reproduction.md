# Rebuilding Isaac Audio Sensors on a second workstation

**Phase 4H · December 17, 2026 · Development data only**

The RTX 3090 workstation built the SDK and all three native libraries
from source. Both robot examples reproduced the RTX 4090 recordings.
The same directions can arrive too late. The four-room trial with two
changing sources recovered **13,071/14,220** complete sets on both hosts.
The first 3090 run delivered 47.03 updates/s per room and fell 16.3 s
behind schedule in one simulated minute.

## Scope and comparison rules

The second host started with a clean, shallow checkout of `2b642e1`.
It already had Ubuntu 24.04, Python 3.12.3, a Ryzen 9 5950X, an RTX 3090,
driver 580.196.07 and the fleet launcher for Lab 3 revision `67fe128`,
Sim 6.2 and Torch 2.11.0+cu130. The separate Lab tree in the home
directory was not the launcher. Lab used NumPy 2.4.6 and SciPy 1.17.0.
The independent room environment resolved NumPy 2.5.5 and SciPy 1.18.1.
The eLab1 numbers come from archived development runs on an i9-14900KF
with an RTX 4090. No eLab1 measurement was rerun.

Before comparing, the study required exact ordered decoded samples,
channel geometry, masks, counts, clocks, discontinuities and reset and
sync IDs. The [existing solo limits](sdk-paper-pipeline.md#decision-rule)
were 0.1° circular bearing error and 0.00001 absolute confidence error.
Other continuous summaries allowed 0.00001 absolute error. WAV container
timestamps and rendered pixels were outside the equality check. Images
still had to pass cadence and content checks. Timing was scored per host
using the original gates. Repetitions reuse the same development stimuli.

## Installation and first use

| First attempt | Repair and verification |
| --- | --- |
| The system lacked ensurepip, CMake and Eigen. | The [Python fallback](../topics/getting-started.md#python-312-on-a-minimal-ubuntu-host) and [local Ubuntu packages](../topics/geometry-acoustics.md#build-the-qualified-providers) kept installation inside the run. |
| Noninteractive SSH missed the account's existing Kit license setting. Kit exited zero without recording. | Imported the account setting in the job shell. [Replay](../../../examples/isaac_lab/replay_robot_audio.py) checks for the expected rows and synchronization file and rejects extra row IDs. |
| The scaling command failed to import tools with only the staged packages. | The [guide](../../../examples/isaac_lab/indoor_benchmark.md#independent-listeners) includes the matching checkout root and separates current native setup from the historical release comparison. |
| The isolated wheel audit still called ensurepip. One of 56 release tests failed. | The [auditor](../../../tools/release/audit_release_artifacts.py) uses host pip targeting an empty virtual environment when ensurepip is absent. Both wheels passed offline installation, CLI and metadata checks. |

Two separate downloads and builds reproduced the qualified Steam Audio,
pathing and specular hashes, including with Ubuntu binutils 2.42-4ubuntu2.12.
The original Steam build took 304 s. A fresh package extraction took
292 s for the native setup and both builders. The two SDK wheels differed
in ZIP timestamps. Every member had identical contents. All 200 modules
and schemas matched the extracted source and both installed locations.

The first rover output took 204.92 s with shader compilation and a
concurrent native build. The extracted examples reached their first
detections in 18.39–20.69 s with warm simulator caches. All cases first
reported at physics tick 32. The repeat used a fresh SDK installation,
fresh native builds and the existing licensed simulator. A fresh OS,
independent human usability study and target Kit 110.1 installation are
outside this result. The robot probes were local. The scaling benchmark
also used Lab's default ground USD and two textures through its asset cache.
The launcher reported server checks. Offline live operation is unverified.

## Signal, recording and replay

- The [synthetic pair](sdk-paper-acoustics.md#reusable-paired-replay)
  matched all 256,000 sample values and 80 block decisions including
  channel validity, activity, bearing and ambiguity. Eleven interpolated
  lags differed by at most 8.9 × 10⁻¹⁶ samples. The louder burst still
  yielded 20 crossings, 19 active blocks and two quiet extras. The other
  burst had no crossings or detections.
- For the [rover and stereo head](sdk-paper-portability.md), each host
  comparison covered 1,440 intervals, 2,304,000 sample values and 160
  shared RGB images across analytic and direct native runs. Each row
  recorded 64,000 samples per channel. The rover order was front, right,
  rear, left and the head order was left, right. Row 1 restarted after
  30 intervals. The other rows continued. Sample bounds, PCM, frames,
  masks, poses, sync entries and scoring references matched exactly.
  The older 4E/4G SDK differs from this build. Its capture scripts match
  the baseline. The comparison establishes behavior on these probes.
- Replaying the same mixture outside Isaac gave zero live scan differences.
  The largest Lab versus Core ray difference was under 0.00002°. All 432
  active stereo intervals kept both alternatives and no selected direction.
  The analytic and native rover still gave 12 and 27 multiple-event windows.
  The [original shared-window scores](sdk-paper-portability.md#keep-acquisition-fixed-when-changing-models)
  reproduced. Changing hidden fields left signal reads unchanged. Default
  learning inputs matched recorded PCM and excluded supervision. The
  batched predictors made 38 rover or 37 head updates with finite losses.
- The separate reflective screen again reported two estimates for one
  source per row. **0/2 complete sets**, nearest direction p95 20.17°.
  Exact PCM and agreement on all four scalar/CUDA counts preserve the
  software result and the accuracy failure together.

## Live CUDA scaling

The matched trials used 60 Hz physics, four 16 kHz channels and a shared
30 Hz RGB-D view. The short analytic cases used one continuous source.
The eight-second native cases used two broadband sources. Each one-minute
native case recorded the received sound while the probe spectra changed.
The native runs used one worker per room. The current 200 SDK files and
runner matched the final [two-source study](sdk-paper-dual.md) archive
at `66e359c`. The earlier analytic and robot comparisons test behavior
across versions. The one-source control uses the original valid retry.
The original contaminated attempt remains excluded.

A complete set requires a distinct estimate within 20° for each source
and no extras. Each room must reach 90% complete sets after the first
45 observations, with no gap of half a second or more and a first match
for each source by 400 ms. The delivery check skips the first second.
It requires valid data, an uncontended GPU, passing quality, scheduled
p95 within one observation period, SDK p95 at most 50 ms, no delay over
100 ms, drift at most 100 ms, backlog at most five physics ticks and at
least 98% of the requested rate. See the [runner](../../../tools/validation/listener_scaling.py).

Each cell gives **observations/s per room**, **scheduled p95 delay in ms**
and the **real-time verdict**. Counts are pooled for display. Decisions
were checked per room. Dashes indicate unmeasured cases. The last four
rows are separate 3090 controls.

| Workload | Complete sets | RTX 4090 archive | RTX 3090 initial | RTX 3090 repeat |
| --- | ---: | --- | --- | --- |
| Analytic, 1 listener, 6 s | 315/315 | 59.86 / 13.78 / pass | 54.66 / 568.05 / fail | 53.94 / 653.27 / fail |
| Analytic, 4 listeners, 6 s | 1,260/1,260 | 59.85 / 18.44 / fail | 47.96 / 1,444.69 / fail | 49.86 / 1,169.38 / fail |
| Analytic, 16 listeners, 6 s | 5,040/5,040 | 53.59 / 686.44 / fail | 36.64 / 3,659.76 / fail | 36.25 / 3,754.88 / fail |
| Native, 2 rooms × 2 sources, 8 s | 847/870 | — | 52.37 / 1,113.41 / fail | 52.12 / 1,157.76 / fail |
| Native, 4 rooms × 2 sources, 8 s | 1,678/1,740 | 59.89 / 14.29 / pass | 46.81 / 2,152.77 / fail | 46.61 / 2,196.21 / fail |
| Native, 4 rooms × 1 source, 60 s | 13,924/14,220 | 59.99 / 13.23 / pass | 50.66 / 10,504.54 / fail | 50.31 / 11,010.42 / fail |
| Native, 4 rooms × 2 sources, 60 s | 13,071/14,220 | 59.99 / 13.98 / pass | 47.03 / 15,705.15 / fail | 46.61 / 16,444.16 / fail |
| Analytic, 1 listener, reduced rendering overhead | 315/315 | — | — | 59.06 / 98.49 / fail |
| Native, 4 × 2, cameras off | 13,071/14,220 | — | — | 59.98 / 17.51 / fail |
| Native, 4 × 2, 30 Hz observations, first run | 6,543/7,112 | — | — | 29.99 / 29.57 / pass |
| Native, 4 × 2, 30 Hz observations, confirmation | 6,543/7,112 | — | — | 29.99 / 62.72 / fail |

The 10 common paced and unpaced trials per host covered 47,760 listener
updates, 50,944,000 valid sample values and 5,160 shared RGB-D frames.
Both eLab3 passes matched all archived trace arrays exactly, including
directions, raw samples, masks, clock ranges and episodes. Independent
scoring from the traces and timestamp tables recovered the original
verdicts. Every recorded native WAV matched its valid trace samples on
eLab3. No missed updates, lost samples or clock errors were observed.
These are simulation clocks. Delivery can still fall behind wall time.

All 33 matched slots agreed with their solo versions in a separate
78-tick test that changed the source paths in the first slot and restarted
the last. The largest circular difference was 0.000031°.
The two-room test added two more slots and matched between eLab3 runs.
The [earlier isolation study](sdk-paper-pipeline.md) and these short
checks cover specific perturbations. They cannot rule out coupling for
every scene or device.

The two-source minute had 91.92% complete sets, 91.84% in the weakest
room, a longest gap of 23 observations and all first hits by tick 12.
On eLab3 p95 work per physics tick was 24.46 and 24.75 ms. With a
16.67 ms budget, delay accumulated against the absolute schedule. Both
runs exceeded 100 ms at all 3,540 steady endpoints. Drift reached
16.30 and 16.96 seconds. The 4090 workstation passed this case but
already failed the four- and sixteen-listener analytic runs. Host CPUs,
software environments and caches also differ. These are whole-machine
measurements.

### Follow-up controls

Disabling the viewport and setting four Kit threads on one listener
improved rate but left eight delays over 100 ms. Removing RGB-D in
the four-room test left 232 late observations. All 32 trace fields
matched the corresponding 60 Hz controls in both changes.

With 30 Hz observations, acquisition still ran at 16 kHz with 60 Hz
physics, 30 Hz shared RGB-D and full recording. All nine common
acquisition and reference fields matched the 60 Hz trial. The
isolation reset moved from after tick 37 to after tick 36. At 30 Hz
the runner skips 22 observations for quality and allows 33.33 ms for
delivery. The weakest room reached 91.51% complete sets. The longest
gap was 12 observations. The first 30 Hz run passed despite 50 of 1,770
steady endpoints exceeding one period. None exceeded 100 ms.

The confirmation using the final kit and the second native build
reproduced every trace field, the score and 29.99 Hz average. It
**failed** at 62.72 ms scheduled p95 with 644 late observations and
none over 100 ms. The GPU monitor found no competing compute jobs.
This leaves **one pass in two runs**. The cause of the timing variation
is unresolved. Exclude a reliable 30 Hz operating point on this host.

## Reproduction package and 4I decision

**Proceed to a scoped 4I freeze review.** The second workstation reproduced
the build, direct-path examples, offline replay, isolation and development
scores. Preserve the timing failures and the reflective accuracy failure.
Restrict 60 Hz claims to the combinations that passed on the named host.
Test 30 Hz over longer sessions and independent inputs before claiming
sustained operation on eLab3. Do not infer performance on other hardware,
acoustic calibration, general speech accuracy, learned behavior or
independent human usability from this study.

Before opening evaluation data, [Phase 4I](../decisions/publication-roadmap.md)
must define the supported modes, verify leakage, loss, clock and isolation
coverage for each, and freeze code, builds, hardware, workload settings,
sample counts, thresholds, exclusions, scoring and analysis. This study
used development inputs only. It did not freeze a candidate.

On eLab3, open `build/validation/4h/Phase-4H.zip` under the designated
checkout. Begin with `README.md` and `COMMANDS.md`. Keep the two archives
for running and comparing separate. The package includes the following
evidence and instructions.

- `PLAN.md` and `CONTROL.md` define comparisons. The first runs used
  `2b642e1` with local setup corrections. The clean repeat extracted the
  first kit at `39340db`, rebuilt the wheel and native providers and reran
  acquisition, replay and all seven primary workloads.
- `reproduce-4h.zip` includes the development wheel, sources, two sessions,
  native instructions and launch scripts. A third extraction at `8ebece4`
  repeated installation, both isolated wheel audits, the pair, standalone
  replay and the 30 Hz control. The subsequent asset note changed documentation only.
  The repaired host suite passed 689 core, 457 integration and 56 release
  tests. The baseline wheel passed 315 Isaac tests on the RTX 3090.
- `eLab1-controls.zip` holds the development references. The JSON lines
  record comparisons. `all-trials.md` and the CSVs include individual
  rates, work, delay tails and verdicts. `audit.py --run` checks new
  traces and native recordings. The full workstation evidence remains
  alongside the package under `baseline/`, `clean/` and `current-test/`.
