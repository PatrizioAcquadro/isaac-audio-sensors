# Independent listeners on one RTX 4090

**Paper Phases 3E and 3F · December 15, 2026 · Development evidence**

With one shared 30 Hz RGB-D camera, **six free-field listeners or two
native reflective rooms** met the 60 Hz delivery and localization criteria
for one minute. Allow **five free-field listeners** when host copies
must also fit inside the 16.67 ms p95 budget. With cameras disabled,
**19 free-field listeners or five native rooms** passed.
These are separate workloads on scripted robot
poses. They measure the SDK in live Isaac Lab. They do not establish
capacity for fully articulated robots or a learned policy.

## Recommended configurations

| Need | Configuration | Evidence and limitation |
| --- | --- | --- |
| Fast observations with one shared view | Five free-field arrays or two native rooms at 60 Hz | Full-tick p95 was 16.37 and 16.65 ms. A sixth free-field row fits the scheduled budget if host copies can finish later. |
| Per-robot RGB-D at 30 Hz | Start at one listener | The first two-view tests missed p95 on both backends. Measure again on the intended scene. |
| Audio with physics and no cameras | Up to 19 free-field arrays at 60 Hz. Prefer four rooms when low jitter matters. | Five rooms passed p95 but p99 reached 55.99 ms versus 18.14 ms at four. |
| Lower observation rate with one shared view | 32 free-field rows at 30 Hz. At 10 Hz use up to 64 free-field rows or six native rooms. | Keep acquisition at 60 Hz. Recheck short-cue response at the slower observation cadence. |
| Unpaced simulation at 60 Hz in simulation time | Prefer batches of 32–64 free-field environments for a balance of throughput and per-row latency. Use independent native sessions when reflection modeling is essential. | At 128 free-field rows or 32 native sessions, throughput was highest among the tested loads. Per-row wall-clock rates fell to 13.42 and 15.33 Hz. |

## One-minute capacity

The benchmark retained and counted late observations. Scheduled latency
ends when the audio observation and any due camera frame are ready.
The p95 budget is one observation period. The full tick adds synchronous host work.
Percentages show complete direction sets over **all** windows and after
**750 ms**. Late counts exclude the first second and count batches.
Each row represents a single application run. Tail variation is visible
even for configurations meeting p95.

| Configuration | Hz per listener | Scheduled p50 / p95 / p99 ms | Full p95 ms | Late / steady | All / steady sets % |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5 free, shared | 59.98 | 14.78 / 15.73 / 18.13 | 16.37 | 63 / 3,540 | 99.65 / 99.95 |
| 6 free, shared | 59.98 | 15.44 / 16.30 / 18.13 | 16.94 | 67 / 3,540 | 99.62 / 99.93 |
| 7 free, shared, **failed** | 59.98 | 15.72 / 16.77 / 20.73 | 17.42 | 223 / 3,540 | 99.63 / 99.94 |
| 19 free, cameras off | 59.98 | 15.41 / 15.80 / 19.57 | 16.32 | 75 / 3,540 | 99.61 / 99.91 |
| 2 native, shared | 59.98 | 15.00 / 16.02 / 20.16 | 16.65 | 70 / 3,540 | 98.96 / 99.25 |
| 4 native, cameras off | 59.99 | 13.47 / 14.09 / 18.14 | 14.57 | 51 / 3,540 | 99.13 / 99.43 |
| 5 native, cameras off | 59.98 | 15.04 / 16.11 / 55.99 | 16.61 | 162 / 3,540 | 99.08 / 99.38 |
| 32 free, shared | 29.99 | 25.58 / 26.15 / 26.81 | 26.80 | 1 / 1,770 | 99.64 / 99.91 |
| 64 free, shared | 9.99 | 42.98 / 43.68 / 43.97 | 44.45 | 0 / 590 | 99.74 / 99.90 |
| 6 native, shared | 10.00 | 22.74 / 23.43 / 25.15 | 24.08 | 0 / 590 | 99.28 / 99.44 |

With the shared view at 60 Hz, six free-field listeners averaged 1.29
CPU cores and 58.3% GPU SM use, with 4,829 MiB peak framebuffer use.
Two native rooms averaged 1.35 cores and 45.5% SM use, peaking at
4,775 MiB. Each trial delivered 1,800 checked RGB-D frames.

Three rooms with shared RGB-D missed the short 60 Hz check at 20.65 ms.
With cameras off, 20 free-field listeners and six rooms failed at 21.16
and 277.32 ms respectively. A four-listener shared-view screen missed
p95 at 18.44 ms but the minute passed at 15.38 ms. Seven listeners
passed briefly at 16.64 ms before missing the minute. These counts are
empirical limits and individual deadlines can still be missed.

At 10 Hz, 128 free-field listeners and eight rooms fell to 8.49 and
9.05 Hz in paced screens. The 128-row processing p95 alone was 77.38 ms,
above the 50 ms ceiling. Unpaced throughput reached 108.34 aggregate
simulated seconds per second for 128 rows and 7.28 for eight rooms at
this reduced observation cadence. Compare rates at the same cadence.

Across 84 launches, one pilot failed before summary export. Of 149
completed timed trials, 148 had clean measurement conditions. There
were **zero missed windows or PCM clock errors in 1,060,080 listener
updates**, including overloads. The simulator slowed down when overloaded.
All 1,047 comparisons in 57 solo exercises passed. These include reused
rows and repetitions.

## Matched scaling curves

The baseline was source `391d905` and the final implementation was
`3de40fc`. Each cell shows **before → after**. With one shared RGB-D camera,
the first two measures are unpaced. The last measure comes from a
separate absolute-deadline trial and includes accumulated lateness.
These are six-second screens. The largest free-field load and the two
largest reflective loads used four unpaced simulated seconds only.

| Backend | Listeners | Hz per listener | Aggregate sim s/wall s | Scheduled p95, ms |
| --- | ---: | ---: | ---: | ---: |
| Free field | 1 | 82.90 → 84.22 | 1.38 → 1.40 | 14.30 → 13.78 |
| | 4 | 73.15 → 75.03 | 4.88 → 5.00 | 16.45 → 18.44 |
| | 8 | 25.06 → 66.29 | 3.34 → 8.84 | 8,033 → 17.22 |
| | 16 | 24.48 → 54.39 | 6.53 → 14.50 | 8,406 → 686 |
| | 32 | 22.99 → 40.74 | 12.26 → 21.73 | 9,288 → 2,780 |
| | 64 | 17.33 → 24.17 | 18.48 → 25.79 | 14,197 → 8,629 |
| | 128 | 10.80 → 13.42 | 23.04 → 28.62 | — |
| Native | 1 | 80.83 → 83.07 | 1.35 → 1.38 | 14.51 → 14.01 |
| | 2 | 68.83 → 70.63 | 2.29 → 2.35 | 16.47 → 16.10 |
| | 3 | 59.00 → 62.95 | 2.95 → 3.15 | 149.45 → 20.65 |
| | 4 | 52.66 → 57.50 | 3.51 → 3.83 | 820.81 → 306.72 |
| | 8 | 19.48 → 41.21 | 2.60 → 5.50 | 11,915 → 2,620 |
| | 16 | 15.74 → 26.14 | 4.20 → 6.97 | — |
| | 32 | 10.77 → 15.33 | 5.74 → 8.18 | — |

**For throughput**, 128 free-field listeners delivered 28.62 aggregate
simulated seconds per wall second. Doubling from 64 increased aggregate
progress by 11% while per-listener rate fell 44%. Median perception
plus camera time was 72.50 ms of a 78.37 ms tick. GPU SM use averaged
90.8%. Sampled framebuffer use fell from 9,931 to 5,499 MiB. The
optimized run used 1.23 CPU cores on average and peaked at 7,762 MiB RSS.

At 32 native rooms, acquisition took 41.63 ms of a 66.44 ms median tick.
Average use was 1.23 CPU cores and 32.7% GPU SM, with 5,307 MiB of
framebuffer and 7,719 MiB peak RSS. This is a serial room-processing
limit. The highest loads retained 99.92% and 99.89% complete sets
respectively after startup, with nearest available bearing p95 of 3.29°
and 12.42°. Neither backend exhausted memory. These are the highest
measured loads, with no claim of a hard maximum.

All 14 matched points preserved the saved PCM, clocks, masks and
discrete observations, including the separate selective-reset probes.
The largest change in a bearing was 0.000031°. Comparisons normalize
episode counters to account for the extra resets in the profiling runs.

## Camera, recording and sound choices

The following pairs are **unpaced Hz per listener / paced scheduled
p95 in ms** from short tests. A lower average cost cannot guarantee a
shorter latency tail. Small changes in these single screens are inconclusive.

| Workload | Four free-field listeners | Two native rooms |
| --- | ---: | ---: |
| Shared camera, four microphones, one source | 75.03 / 18.44 | 70.63 / 16.10 |
| No camera | 105.30 / 10.87 | 95.94 / 11.17 |
| Separate cameras | 57.60 / 269.09 | 65.74 / 21.44 |
| Synchronous WAV recording | 73.32 / 15.89 | 70.68 / 17.93 |
| Two microphones | 81.68 / 16.93 | 75.09 / 18.06 |
| Two simultaneous sources | 73.66 / 16.10 | 61.75 / 23.60 |

With one camera **per listener**, even two free-field listeners missed
scheduled p95 at 17.21 ms. The highest verified count with a dedicated
view at 60 Hz was one listener on both backends. Four free-field
writers took 0.27 ms at p95 and two native writers took 0.18 ms.
Every recorded float WAV reopened with its exact valid samples.
The two-room recording trial missed scheduled p95. These short
tests cover one WAV per array. Session sharding and rollover have
[different costs](sdk-paper-runtime.md#streaming-at-60-hz).

Stereo used the first 66 mm pair without yaw compensation. Its ambiguous
pair contained a correct candidate on 100% of steady free-field reads
and 67.30% of native reads. Keep four microphones for a single bearing.

With two simultaneous noise sources, complete sets reached 96.03%
in free field and only **72.54%** in the reflective case. The two native
rows missed 180 individual references and returned 43 extra directions
over 630 post-startup windows. In both two-source cases, the original
and optimized SDKs produced identical PCM and observations.
Do not use the one-source capacity to predict multi-voice accuracy.

## Repeatability and cost

The development pilot used one shared 30 Hz RGB-D camera with 60 Hz
observations. Three unpaced 30-second trials per point repeated the
same poses and signal. These are individual rates per listener.

| Load | Valid Hz in execution order | Valid runs per GPU-hour |
| --- | --- | ---: |
| Free field, 1 | 83.38, 83.49, 83.78 | 146.3 |
| Free field, 4 | 74.34, 75.12, 75.15 | 132.5 |
| Free field, 16 | 53.99, 54.21, 54.25 | 71.3 |
| Native, 1 | 82.59, 82.80, 83.25 | 143.4 |
| Native, 2 | 71.25, 71.46, 71.50 | 125.6 |

A further 16-listener trial at 54.07 Hz had an external compute client
and was excluded from the rate comparison. Including that attempt and
the replacement launch, 15 valid trials took 468.21 application seconds,
or 115.3 valid trials per GPU-hour. This includes startup, export and
shutdown and excludes queue time. Repeated trajectories do not support
population intervals. Reserved Phase 5 inputs remain outside this study.

## What each listener did

On eLab1, one RTX 4090 and an i9-14900KF ran headless Isaac Lab
`67fe128`, Isaac Sim 6.2.0 and CUDA PyTorch 2.11.0+cu130. A live CUDA
simulation stepped at 60 Hz with 64 moving rigid bodies total.
Scripted robot and emitter poses drove independent sensor rows.
Each row had its own motion phase, local audio clock,
history, observation buffers and reset. All rows replayed the same four
seconds of seeded 300–5,000 Hz noise on a loop. A second source used
a different seed and a 100° orbit offset. The receiver translated up to
1 m/s and turned up to 90°/s while the emitter moved at up to 1 m/s
on a 2.25 m orbit. The count measures **independent listening arrays**.
An articulated robot, controller and training loop per row would add work.

The 66 mm square used the 16 kHz [adaptive planar profile](../topics/isaac-lab-integration.md#cuda-execution)
with a 200 ms context, coherence 0.98, peak contrast, motion refinement,
receiver yaw and no WPE. Each tick delivered 266 or 267 samples per channel
to the public reader. Only the observation rate changed in lower-rate tests.
Analytic propagation used CUDA. Each native row owned a separate stage and
third-order [acoustic session](../topics/geometry-acoustics.md) from the
same [room](../../../examples/isaac_lab/indoor_single_voice_room.usda),
with −65 dBFS self-noise. Native path and impulse calculations and
convolution ran on CPU. Both profiles used CUDA perception.

A shared view means one 640 × 480 RGB-D camera at 30 Hz for the batch.
Separate cameras rendered offset views of the same physics scene.
Frame counters, RGB brightness and variance, and finite positive depth
coverage were checked on every measured frame. Exposure synchronization
with physical microphones was outside the experiment.

## Checks and timing

- A separate 78-tick exercise moved the sources in row zero by an extra 80°
  and reset the last listener during sound after tick 37, or 36 at lower
  observation rates. Each row was compared to a one-listener replay with
  the same trajectory and reset. Native controls retained the physical
  slot ID for seeded noise. Camera and writer variants reused the same
  audio controls. Reset cost is outside the throughput loop.
- PCM, channel validity, masks, relative episode counters, clocks and
  discrete outputs had to agree exactly. Bearing tolerance was 0.1°
  circular and confidence tolerance was 0.00001. The native reader marks
  the initial boundary once per episode. Subsequent discontinuities,
  missing windows or lost samples fail the continuity check.
- [Quality criteria](../decisions/publication-roadmap.md#a-quality-and-speed-in-one-live-run)
  applied to **each** quad after 750 ms. Each needed at least 90% complete
  sets within 20°, no active error lasting 0.5 s, and a response within
  400 ms of onset. The continuous probe has one onset per source and no
  silent bins. References came from the pose schedule, with one-to-one
  matching and extra directions counted against the set. These conditions
  cannot establish performance on intermittent or weak speech.
- Pacing used absolute 60 Hz deadlines. Scheduled delay ends at the joint
  CUDA observation and camera fence. Full tick adds the public PCM reader,
  host copies and optional WAV writes. After the first second,
  scheduled p95 had to fit one observation period, processing from the
  final pose update had to stay within 50 ms at p95, no delivery could
  exceed 100 ms, final backlog could be at most five physics ticks and
  drift at most 100 ms. Actual rate had to reach 98% of target. A clean GPU
  measurement was required. Full-tick p95 and p99 are separate diagnostics.
- Unpaced rate includes physics, due rendering, acquisition, perception and
  reads. Aggregate throughput is listener count times simulated seconds
  divided by elapsed wall seconds. Setup, checks and export are outside
  these loops. Per-process SM use and framebuffer memory were sampled
  approximately twice per second. CPU use is process CPU seconds per wall
  second. RSS is a process high-water mark.

## What changed and what still costs time

The [CUDA path](../topics/isaac-lab-integration.md#cuda-execution)
previously stopped capturing the adaptive pipeline above four listeners.
In the eight-row baseline, eager sparse fitting spent 1.80 seconds in
109 solves over 120 profiled ticks. Replaying groups of up to 32 with
a shared workspace raised the 16-row rate from 24.48 to 50.55 Hz.
Fusing the 72-direction projection and first maximum raised it to
54.39 Hz. History, channel masks, readiness and resets stay per listener.

A separate 32-row CUDA event probe on synthetic spectra reduced median
projection time from 4.94 to 1.92 ms and total replay from 19.45 to
16.48 ms. Peak PyTorch allocation fell from 620 to 253 MB. Adaptive
refinement still took 5.89 ms, event extraction 3.44 ms and the sparse
solve 2.48 ms. Larger active batches replay successive groups.
These component measurements exclude Lab and used an 80 mm square.

The [native implementation](../topics/geometry-acoustics.md) reuses
a response spectrum within its stream and resolves the same source file
once per acquisition. Source clocks, convolution histories and crossfades
stay independent. For two rooms over 120 profiled ticks, cumulative
convolution time fell from 75 to 38 ms and file resolution from 51 to
24 ms. Rebuilding moving responses still took about 205 ms. Processing
each independent room in sequence limits throughput. No impulse update,
localization iteration or camera frame was intentionally skipped.

## Regression evidence

The separate [combined-motion control](sdk-paper-runtime.md#before-phase-3e)
ran the original and optimized SDKs, then reversed the order. All four
16-second trials reproduced identical stored PCM and observations,
including the reset segment. Each delivered 22/22 cues by offset with
441/470 complete active sets after startup and 444/473 overall. Both
original trials passed. The first optimized run had five delays above
100 ms. Its 121.32 ms peak included a 69.40 ms camera call on top of
accumulated delay, with 4.38 ms from PCM to GPU observation. The repeat
peaked at 54.40 ms and passed. Timing variability remains material.

All 1,200 repository checks and 97 focused Isaac tests passed. A first
FFT prototype differed at float32 rounding scale. Preserving the input
rank restored exact samples on 3,600 varied convolution blocks. An initial
pilot failed during summary serialization. Both failures and the partial
trace remain in the development evidence.

## Reproduce and inspect

Use the [listener runner](../../../tools/validation/listener_scaling.py)
and [setup instructions](../../../examples/isaac_lab/indoor_benchmark.md#independent-listeners)
on the same idle GPU. Run from a checkout of `3de40fc` and use new
directories for each variant. On eLab1 the calling thread used CPUs
2, 4, 6, 8, 10, 12 and 14. Keep OpenBLAS and OpenMP at one thread.
For a matched baseline, export `src` from `391d905` and prepend that
directory to the same launcher's Python path while retaining the runner.

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=0
runner=tools/validation/listener_scaling.py
isaaclab -p "$runner" --out build/solo6 --envs 6 --isolate --seconds 8 --unpaced 1 --paced 1 --cpus 2 4 6 8 10 12 14
isaaclab -p "$runner" --out build/steady6 --envs 6 --seconds 60 --paced 1 --cpus 2 4 6 8 10 12 14
isaaclab -p "$runner" --out build/rooms2 --native --envs 2 --isolate --seconds 6 --unpaced 1 --paced 1 --cpus 2 4 6 8 10 12 14
isaaclab -p "$runner" --out build/steady2 --native --envs 2 --seconds 60 --paced 1 --cpus 2 4 6 8 10 12 14
```

The development record is `build/validation/sdk-scale-20261215/`
with eLab3 batch ID `audio-sdk-scale-20261215-elab1`.
Use `COMMANDS.md` for the exact workload matrix, `REPORT.md` and
`curves.pdf` for the results, `trials.csv` and `diagnostics.csv` for
per-trial resource, quality and timing measurements, `attempts.csv`
for failures and cost, and `isolation.csv` and `parity.json` for controls.
The archive retains individual ticks, traces, profiles and the motion
regressions. All 3,518 files passed SHA-256 verification on eLab3.
A restored two-room trace matched byte for byte. Reopening it reproduced
960,000 samples per channel per room and 7,057/7,110 complete sets.

These results apply to the source checkout on one workstation. Repeat
near the selected boundary with diverse inputs and long recordings
before making a deployment claim. For further speed work, measure
parallel independent room updates and the cost of adaptive refinement
on large CUDA batches with the same solo and timing checks.
