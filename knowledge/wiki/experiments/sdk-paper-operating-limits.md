# Choosing an audio configuration under motion and recording load

**3H development measurements and 4I review · December 18, 2026**

**December 19 update.** For sustained four-room recording on the two
tested hosts, use the [30/15 profile with paced camera warmup](sdk-paper-endurance.md).
The [integrated repeat](sdk-paper-ghi.md) confirmed quality on both
hosts. Only the 3090 had a clean timing pass on that build. The
[later recovery test](sdk-paper-recovery.md) passed both checks on
both hosts with fresh inputs and retained a 433 ms maximum gap.
The 3090 still had late batches. The short-run recommendations below
describe the earlier build.

For one moving listener, start at **10 Hz with 15 Hz RGB-D**. For four
independent rooms and two continuously active, changing broadband sources
in each, start at **20 Hz with one shared 15 Hz RGB-D view**. These are
short, measured configurations on two workstations. Recheck both quality
and scheduled delivery on the target computer. No formal evaluation,
release or freeze was performed.

## Choose by use

| Use | Settings tested | Boundary |
| --- | --- | --- |
| Record a moving array and replay the exact stream | One native room, four mics, filtered 200 ms context, coherence 0.98, 10 Hz observations, 15 or 30 Hz RGB-D. Public PCM reader, WAV and background session shards of 30 frames. | Both camera loads passed the burst probe. The slower host had less margin at 30 Hz. One line of sight, synthetic bursts and silence. |
| Track two changing broadband sounds in each of four rooms | Third-order native reflections, one worker per room. Use the same context and coherence with peak contrast, dynamic and adaptive localization and receiver yaw from the simulation. Record all four WAVs. | 20 Hz observations with shared 15 Hz RGB-D passed on both hosts. 30/30 passed only on eLab1. Keep 60/30 experimental. |
| Generate free-field signals faster than wall time | Four analytic listeners, one broadband source each, same adaptive profile, WAV and 30 Hz RGB-D. Run unpaced. | Only eLab1 exceeded real time in this 60 Hz control. Use the measured aggregate rate for planning. |
| Check mounting, replay and learning inputs | Direct native path, moving quad rover or stereo head, 30 Hz observations, 10 Hz shared RGB. | Functional examples only. Preserve both stereo alternatives. The learner exercise checks data flow. |
| Follow intermittent voices | Retain separate audio-only and receiver-yaw conditions in future comparisons. This test supplied yaw. | Fails the pair and onset criteria. Keep as a development stress test. |

All rooms used 16 kHz audio, 60 Hz physics and CUDA perception. Native
geometry runs on the host. WPE was off. The RGB-D loads use 64 moving
bodies and a shared 640 × 480 view, with the viewport disabled in the
four-listener runs. These are rendering and acquisition loads. They
do not establish per-robot visibility, camera exposure alignment,
or performance with a policy running concurrently.

## Candidate and controls

eLab1 started at `6fe6f48`. The [4H changes](sdk-paper-reproduction.md)
through eLab3 `a99dbc6` were applied at `8377edb` without replacing the
[motion and speech work](sdk-paper-motion-echo.md). Both machines used the
same wheel built from **`838bbc1ba1d3add303471ee436d65989b318cda3`**.
Its version label is also 3.0.0. Distinguish it from the published package
by its build and actual import path. Wheel SHA-256
`526c2166c4b5e583d8027cae94de9838d11cdcf2d950a356a41c12bc7bee4ded`.
All 200 installed package files matched. The three native libraries matched
between hosts. We reused qualified builds and prepared dependencies. The
[clean rebuild](sdk-paper-reproduction.md#installation-and-first-use)
belongs to the earlier revision.

| Host | CPU | GPU |
| --- | --- | --- |
| eLab1 | Core i9-14900KF | RTX 4090 |
| eLab3 | Ryzen 9 5950X | RTX 3090 |

Both used Isaac Lab `67fe128`, Isaac Sim 6.2.0, Torch 2.11.0+cu130
and driver 580.196.07. Launches took exclusive GPU locks. Timed
captures passed the GPU monitor. Other host work was possible.
All 56 release tests, 689 default tests and 466 integration tests
passed on the final review tree. The installed wheel passed all 317
Isaac tests on each machine.

- Two fault injections on eLab3 showed the native Lab reader accepted
  a different clock domain and wrong local microphone offsets. Both now
  produce a row-local `INVALID_BLOCK`. All 14 fault checks passed.
- A rotation from 80° to 100° exposed roundoff at the inclusive 20°
  boundary. The matcher uses a 10⁻¹² degree numerical guard in assignment
  and scoring. Truncated sets and unselected events cannot earn a complete
  set in quad scoring. Reference-level sensitivity preserves those flags.
- Scaling reports timing independently of quality. The indoor launcher
  at `7f7769f` records unavailable Git fields as null in an extracted
  tree. Review tools at `efb0969` add the offline comparisons. Neither
  change altered the installed sensor code.

## Signal and accuracy

Compare the same trial and repetition across machines. All 32 arrays
were identical for each of six comparisons (free field unpaced and
paced, three pair rates, speech). This covers 46,080 listener updates
and 63,488,000 valid channel samples on each host. Each float WAV
reopened at 16 kHz and matched the valid samples exactly. No lost
samples, skipped observations, unexpected discontinuities, acquisition
faults or clock discrepancies were detected. The 20 Hz camera change and
the two repeat launches also left all trace fields unchanged.

Separate 78-tick probes moved row zero's source and reset the last
row. We checked each row against its own solo run with the same noise
slot. We allowed 0.1° circular error for valid directions and 10⁻⁵
absolute error for valid confidence values. The largest bearing
difference was 0.000031°.
Cross-host agreement excludes pixel values, wall clocks and container
metadata. Check view counts, consecutive frames and image content
separately. The [comparison tool](../../../tools/validation/listener_parity.py)
also checks shapes, masks, sample clocks and recording contents before
comparing the two runs.

A complete set matches every expected direction within 20° one to one,
without extras. Drop ⌊0.75 × observation Hz⌋ updates for steady accuracy.
Require at least 90% complete, every source answered within 400 ms
and no continuous active error reaching 500 ms, in each room. These
repeated trajectories and overlapping contexts give correlated updates.

### One listener with a live recorder

Each 24 s trial used the [burst fixture](../../../examples/isaac_lab/indoor_probe.py),
2.25 m nominal distance, joint motion with 1 m/s translation and source
settings, 90°/s head speed, −65 dBFS noise and the third-order example
room. Camera overlap and deferred full garbage collection were enabled.
The reader wrote WAV plus an indexed recording. A separate 3 s reset
test followed each capture. All four captures passed the
[interactive checks](../decisions/publication-roadmap.md).

- Each recovered **141/142** active resolvable windows from 0.8 s
  onward and **143/144** including startup. There was one miss, a
  100 ms maximum active error and nine extra estimates across 227
  steady resolvable windows. Six other steady windows were unresolved.
  All 12 onsets matched by the first 100 ms endpoint. These are
  simulation bins, with additional wall-clock delivery time below.
- The 240 measured and 30 reset updates per capture were all accepted,
  written and committed. No queue waits during measurement. Each
  microphone contributed 384,000 and 48,000 samples, respectively.
  One expected restart marker followed each reset. The microphone and source
  arrays, observations, masks and component references matched between
  hosts. Replaying the received waveform gave zero scalar discrepancies.
- Each trial delivered 360 or 720 measured RGB-D frames, then 45 or 90
  after reset. No adjacent identical RGB frames in the measurement.

### Four listeners with a waveform per room

Continuous probes used a −60 dBFS activity threshold and a 200 ms
adaptive context. Both sources were present throughout the varied pair
runs. The worst first match was 200 ms for every continuous configuration.
All four rows passed the accuracy checks at every rate.

| Probe and duration | Complete after startup | Worst room | Longest gap | Misses / extras | Complete including startup |
| --- | ---: | ---: | ---: | ---: | ---: |
| Analytic single, 16 s, 60 Hz | 3,655/3,660 | 99.67% | 17 ms | 0 / 5 | 3,791/3,840 |
| Native pair, 60 s, 60 Hz | 13,208/14,220 | 92.32% | 383 ms | 1,087 / 432 | 13,344/14,400 |
| Native pair, 48 s, 30 Hz | 5,323/5,672 | 92.03% | 333 ms | 379 / 173 | 5,391/5,760 |
| Native pair, 48 s, 20 Hz | 3,540/3,780 | 92.17% | 300 ms | 253 / 126 | 3,588/3,840 |

### Speech stress test

The 60 s moving `humanE` capture reproduced the
[December 17 live fixture](sdk-paper-motion-echo.md) exactly across all
32 fields. The archived speech harness prints a continuous-probe score,
which assumes two sources even during silence. Discard that diagnostic.
The offline review reconstructs the input from separate room renders
and noise (peak absolute residual 3.73 × 10⁻⁹). It scores only directions
whose direct and received energies both exceed simultaneous noise over
100 ms. Only the offline scorer reads those isolated renders.

After 45 ticks, **1,764/2,587 overlapping pairs (68.2%)** and
**6,334/8,044 active sets (78.7%)** were complete. Including startup the
active count was 6,350/8,060. There were 1,859 unresolved steady windows,
1,547 missed directions and 512 extras across resolvable windows including
quiet ones. Twenty of 528 source onsets had no correct response during
their segment. The longest steady active error was 17 ticks (283 ms).
At −3 and +3 dB reference offsets the overlap results were 2,014/3,270
and 1,394/1,816. Neither rescoring changes the decision. The separate
10 Hz replay result of 44.75% uses different recordings and endpoints.

## Timing by host

Hz is observed updates per wall second **per listener**. Aggregate is
simulated seconds summed across listeners per wall second, including
the timed loop from its first tick through its last append.
Initialization, final close and offline analysis are separate. Timing percentiles exclude
the first second. SDK duration starts just before the last acquisition
for the observation and ends at synchronized readiness, including
concurrent camera work. Scheduled delay starts at the target time of
the corresponding physics tick and includes any backlog. Append extends
that delay through host copy and the WAV append. No durability guarantee
follows from append completion.

For the single listener, require clean GPU measurements, at least 9.8 Hz,
SDK p95 ≤50 ms, no steady delivery over 100 ms, at most five ticks of
final backlog and drift ≤100 ms. All durations below are milliseconds.

| Host | RGB-D Hz | Hz | Aggregate | SDK p95 | Scheduled p95 / p99 | Maximum | Session close |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| eLab1 | 15 | 9.993 | 0.999 | 19.04 | 21.16 / 22.21 | 54.25 | 16.37 |
| eLab3 | 15 | 9.985 | 0.998 | 30.86 | 34.09 / 42.31 | 81.53 | 24.08 |
| eLab1 | 30 | 9.993 | 0.999 | 20.07 | 22.32 / 22.75 | 22.80 | 17.02 |
| eLab3 | 30 | 9.985 | 0.998 | 38.10 | 64.80 / 89.36 | 93.20 | 27.36 |

Four-listener runs require at least 98% of target rate and scheduled
p95 within one observation period, with the same SDK, 100 ms, backlog
and drift limits. Loads show observation Hz / shared RGB-D Hz. The
`>100 ms` column counts batch deliveries. **Verdicts cover timing alone**.
Both speech runs fail accuracy. The unpaced analytic control measured
77.45 Hz and 5.164 aggregate on eLab1 versus 49.13 Hz and 3.275 on
eLab3. Unpaced runs have no deadline verdict.

| Load | Host | Hz | Aggregate | SDK p95 | Scheduled p95 / p99 | Append p95 | >100 ms | Timing |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Free 60/30 | eLab1 | 59.94 | 3.996 | 12.12 | 14.13 / 14.63 | 15.00 | 0 | Pass |
| Free 60/30 | eLab3 | 48.98 | 3.265 | 20.18 | 3433.87 / 3564.04 | 3435.13 | 900 | Fail |
| Pair 60/30 | eLab1 | 59.98 | 3.999 | 15.68 | 76.82 / 139.86 | 77.78 | 112 | Fail |
| Pair 60/30 | eLab3 | 44.08 | 2.939 | 22.32 | 20518.41 / 21424.55 | 20519.80 | 3540 | Fail |
| Pair 60/30 repeat | eLab1 | 59.98 | 3.999 | 13.75 | 15.93 / 20.06 | 16.86 | 0 | Pass |
| Pair 30/30 | eLab1 | 29.99 | 3.999 | 14.03 | 16.60 / 22.12 | 17.50 | 0 | Pass |
| Pair 30/30 | eLab3 | 29.47 | 3.929 | 22.08 | 805.11 / 857.62 | 806.41 | 1315 | Fail |
| Pair 20/15 | eLab1 | 19.99 | 3.999 | 13.54 | 15.76 / 16.20 | 16.72 | 0 | Pass |
| Pair 20/15 | eLab3 | 19.99 | 3.998 | 21.59 | 23.96 / 25.72 | 25.38 | 0 | Pass |
| Pair 20/15 repeat | eLab3 | 19.99 | 3.998 | 21.57 | 24.03 / 27.32 | 25.42 | 0 | Pass |
| Pair 20/30 | eLab3 | 19.99 | 3.998 | 21.60 | 50.29 / 62.67 | 51.65 | 0 | Fail |
| Speech 60/30 | eLab1 | 59.99 | 3.999 | 13.65 | 15.96 / 21.38 | 16.89 | 0 | Pass |
| Speech 60/30 | eLab3 | 49.80 | 3.320 | 22.14 | 11814.26 / 12308.11 | 11815.66 | 3540 | Fail |

On eLab1 a separate CPU-intensive analysis overlapped the first
60 Hz pair trial. It could use the same cores as the native workers.
During the repeat the process samples showed concurrent work on a
separate core. The measurements cannot isolate the cause of the miss.
The repeat passed the scheduled criterion but its append p95 still
exceeded 16.67 ms. Retain both attempts. On eLab3, raising just the
camera rate from 15 to 30 Hz at 20 Hz observation rate took scheduled
p95 from 23.96 to 50.29 ms, outside the 50 ms budget. The 15 Hz camera
repeat passed. The maximum capacity remains unknown.

### How many complete sets arrived within one period?

Join each room to its own batch timestamp. Drop exactly 60 physics
ticks for this joint analysis, so its denominator differs from the
750 ms quality check. Count only resolvable active windows for speech.
Ready and appended each require a complete set **and** the corresponding
deadline. A zero means none arrived in time in that interval.

| Load | Host | Windows | Complete | Also ready | Also appended |
| --- | --- | ---: | ---: | ---: | ---: |
| Free 60/30 | eLab1 | 3,600 | 3,595 | 3,583 | 3,575 |
| Free 60/30 | eLab3 | 3,600 | 3,595 | 0 | 0 |
| Pair 60/30 | eLab1 | 14,160 | 13,148 | 7,343 | 4,913 |
| Pair 60/30 | eLab3 | 14,160 | 13,148 | 0 | 0 |
| Pair 60/30 repeat | eLab1 | 14,160 | 13,148 | 12,887 | 12,030 |
| Pair 30/30 | eLab1 | 5,640 | 5,291 | 5,267 | 5,267 |
| Pair 30/30 | eLab3 | 5,640 | 5,291 | 0 | 0 |
| Pair 20/15 | eLab1 | 3,760 | 3,520 | 3,520 | 3,520 |
| Pair 20/15 | eLab3 | 3,760 | 3,520 | 3,516 | 3,514 |
| Pair 20/15 repeat | eLab3 | 3,760 | 3,520 | 3,514 | 3,514 |
| Pair 20/30 | eLab3 | 3,760 | 3,520 | 3,345 | 3,325 |
| Speech 60/30 | eLab1 | 7,985 | 6,281 | 5,998 | 5,444 |
| Speech 60/30 | eLab3 | 7,985 | 6,281 | 0 | 0 |

## Recording and replay checks

Both [robot examples](../../../examples/isaac_lab/robot_audio.py)
ran for four simulated seconds per host. Each wrote 120 intervals
per row in three rows, 64,000 samples per channel per row and 40 RGB
frames. Row 1 restarted after 30 intervals while row 2's source moved.
The rover channel order was front, right, rear, left. The head order was
left, right. Synchronization and separate reference files matched exactly
across hosts. The images met the content checks and changed over time.

- The [standalone replay](../../../examples/isaac_lab/replay_robot_audio.py)
  checked every recording against its synchronization entries. The live
  replacement scan matched all 720 intervals on each host. Scalar and
  Lab directions differed by less than 0.00002°. The rover returned
  multiple events on nine intervals. All 216 active stereo intervals
  kept both alternatives with no selected bearing.
- From program start to the first printed observation, the rover took 16.45 s
  on eLab1 and 20.93 s on eLab3. The head took 16.03 and 19.83 s.
  The batched examples made 38 and 37 updates with finite losses.
  These examples have no paced timing verdict or task success claim.
- Across both mounts and both indoor camera loads, deep recording
  validation passed. Sample ranges, channel order, geometry, poses,
  waveform, events and default learning inputs matched between hosts.
  Substituting opaque truth and annotation values on record reads
  left signal samples and diagnostics unchanged.
- A separate perturbation after decoding each of 1,260 records per host
  changed the labels returned with supervision enabled. With supervision
  hidden or visible, all `policy_inputs` stayed identical. Only pass that
  mapping to the policy. The full sample also has a frame and context.
  This check cannot rule out downstream misuse of a reference file.

## 4I readiness decision

**Proceed with a scoped protocol review. Hold the freeze.** The evidence
supports the two short configurations at the top of this page as
development controls. Keep host-specific failures in the analysis.

| Mode | Evidence for review | Remaining decision |
| --- | --- | --- |
| One recorded indoor listener | Clock, intentional reset, exact recorder and scalar replay, separated labels, both camera loads | Repeat the chosen load over the planned endurance interval. Audit memory, queue growth and tail delays on each host claimed. One listener gives no multirow isolation result. |
| Four-room continuous pairs | Perturbation and selective reset versus solo, independent clocks, WAV parity, estimates before scoring | Use 20/15 for a common short control. Verify held-out design, receiver-yaw availability and CPU scheduling before any broader claim. Do not generalize to separate cameras or sharded recording in every room. |
| Robot examples | Exact replay joins, selective reset, default learner inputs, hidden-field perturbation | Retain as interface demonstrations. No paced guarantees, stereo disambiguation or policy result. |
| Other conditions | Speech misses, prior [reflective screen failure](sdk-paper-reproduction.md), high-rate deadline failures | Exclude reliable speech, arbitrary geometry and universal real-time claims. Keep negative results. |

Before authorizing formal work, agree on a specific build, workloads,
hardware, sample sizes, exclusions, scoring version and analysis with
the [Phase 5 protocol](../decisions/publication-roadmap.md). Audit each
chosen adapter with fixed PCM and changed hidden labels, including any
new reporting or learning path. Keep the split by stimulus, placement
and trajectory sealed. A new Kit target, independent human installation,
physical calibration and [fresh physical data](sdk-paper-acoustics.md)
remain open. The earlier ten-minute and clean-build results apply to
their respective builds. No development repetition adds evaluation units.

## Reproduce the checks

Start with the [benchmark setup](../../../examples/isaac_lab/indoor_benchmark.md#independent-listeners)
and a fresh relative output directory. Use the candidate wheel first
on the import path, followed by the matching tools and optional packages.
Set both native library paths. Acquire the host reservation and GPU
lock once for each launch. The single-listener timing runner includes
its own SDK lock. These CPU indices belong to the measured hosts.

```bash
# Inside an exclusive GPU allocation, from the matching source root
isaaclab -p tools/validation/listener_scaling.py --out build/pair20-new \
  --envs 4 --record --isolate --disable-viewport --kit-threads 4 --cpus 2 \
  --native --workers 4 --pin-workers --worker-cpus 4 6 8 10 \
  --sources 2 --probe varied --seconds 48 --paced 1 --hz 20 --camera-hz 15

# Offline, from the review tree with both runs available
python -m tools.validation.listener_parity "$LEFT/paced0" "$RIGHT/paced0"
```

For the 10 Hz setting, use the [indoor configuration](../../../examples/isaac_lab/indoor_benchmark.md#acquire-a-new-run)
with `--seconds 24 --reset-seconds 3 --motion joint --trace-poses`,
`--audio-mode record --pcm-access public --session-shard-frames 30`,
`--defer-full-gc --overlap-camera --measurement-cpu 2 4 6 8 10 12 14`.
Use the development native builds and the burst input. Keep each
capture and reference pass together. Reopen with the same wheel.
The archived scripts give the exact commands for both hosts.

The evidence is under `~/projects/research-storage/audio/` on eLab3.

- `audio-sdk-3h-20261218-elab1/COMMANDS.md` covers the launches,
  input bundles and offline analysis. The directory contains
  `candidate/`, `review/audit.py` and the eLab1 logs. All 1,564 files
  were SHA-256 verified. A separate 27-file restore of the free-field
  run matched both traces and the reopened WAVs. Worker files remain.
- `sdk-3h-20261218/candidate/` contains the independent eLab3 launches.
  Its parent holds `audit.log`, `check_labels.py`, `labels.log` and the
  original and repaired fault checks. Run the label check with both
  candidate roots in the same offline environment as the audit.
  Verify exit status and expected artifacts. Two SSH monitoring
  sessions ended early. The remote jobs continued and the complete
  outputs passed the offline checks.
- Within each candidate, see `indoor/results/load15`, `load30` under
  the same parent, and `results/{free,pair60,pair30,pair20,speech,rover-native,turret-native}`.
  Additional runs are `pair60-repeat` on eLab1 and `camera30` and
  `pair20-repeat` on eLab3. Speech uses
  `audio-sdk-speech-20261217-elab1/refs` for scoring. Preserve access
  restrictions on recordings. No evaluation material was opened.
