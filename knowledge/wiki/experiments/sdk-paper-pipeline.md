# Reflective rooms with concurrent CUDA and RGB-D

**Paper Phases 3E and 3F · December 16, 2026 · Development evidence**

On one RTX 4090, **20 independent reflective rooms without cameras**,
**nine sharing one RGB-D view**, or **four with a view per room**
passed five minutes of changing sound at 60 Hz. Use one native worker
per room. For camera workloads, disable the unused headless viewport
and limit Kit to four threads on this host. Keep RGB-D at 30 Hz.
For more timing margin, choose five shared or 14 without cameras.
[Launch commands](#reproduce-the-comparison) include CPU placement.

These counts apply to one moving source per room. The two-source control
failed localization on both versions. A [later joint fit](sdk-paper-dual.md)
retested that control separately. The timings include occasional late
batches. A passing run does not guarantee every deadline.

## What ran

The [earlier study](sdk-paper-scaling.md#what-each-listener-did)
defines the live workload. This follow-up kept 60 Hz physics and observations,
64 moving bodies total, separate native sessions and one propagation
worker per room. Each listener had four microphones at 16 kHz, a moving
source, third-order reflections, receiver yaw compensation and a 200 ms
adaptive localizer with coherence 0.98 and WPE off. A single RTX 4090
on eLab1 ran Isaac Lab `67fe128`, Sim 6.2.0 and PyTorch 2.11.0 with CUDA
13.0. Every run used device `GPU-eb8ea563-b4b4-5f94-fe3a-5c97c6a1380e`.
Native propagation ran on an i9-14900KF.

The standard probe loops four seconds of seeded broadband noise. The
five-minute runs loop 24 seconds with three noise bands, amplitude
modulation, a frequency sweep and a harmonic mixture. The signal stays
active through the transitions. Every listener receives the same source
schedule through its own geometry, trajectory and seeded noise stream.
There are no held-out inputs. Camera products see one physics scene.
Tiled views use the same eyes and targets as separate products. Each
view must provide 640 × 480 RGB and depth at 30 Hz. The runner checks
frame increments, brightness, variance and valid depth per view.

These are scripted receiver poses in live Lab. Adding articulated robots,
control, training or separate visual scenes changes the budget.

### Decision rule

The [same gates](sdk-paper-scaling.md#checks-and-timing) apply to every
run. Scheduled latency includes waiting past the release time, physics,
acquisition, perception and any due camera read through the device fence.
Full latency adds public reads, CPU copies and any synchronous writing.
After one second, scheduled p95 must fit 16.67 ms, SDK p95 must fit
50 ms and no delivery may exceed 100 ms. The run needs at least
58.8 Hz overall, at most 100 ms drift and at most five ticks of final
backlog. Late ticks can occur even in a passing run. Unpaced runs
measure completed work per wall second and cannot establish real time.

Every listener must recover the complete direction set within 20°
on at least 90% of updates after 750 ms, recover each initial direction
by 400 ms and avoid any half-second gap. The initial onset check uses the
whole run. The trial also needs a clean GPU, valid camera streams, finite
data, exact sample clocks and zero missed updates. In the separate 78-tick
isolation check, the first trajectory changes during playback and the
last listener resets off the three-tick sample boundary. Each row is
compared to a seeded solo run. Clock, PCM and masks must match exactly.
The paired tolerances are 0.1° and 0.00001 for bearing and confidence.

## Five minutes of varied sound

The original SDK here is the parallel native implementation at
`f9026cd`. The optimized SDK uses concurrent CUDA with sensor-only
rendering for camera tests. "Kit 4" limits Kit to four threads
independently of the room worker count. Other settings keep the launcher
default. Each row is a fresh process. A batch contains every room.
There are 17,940 timed batches per row after warmup. Each shared camera
delivered 9,000 frames. Each of four tiled views also delivered 9,000 frames.
Late and over 100 ms count batches. Complete counts individual listener
updates after the localization warmup.

| Rooms and settings | Scheduled p50 / p95 / p99 / max ms | Full p95 ms | Late / over 100 ms | Complete | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| 5 shared, original | 14.92 / 19.00 / 32.97 / 131.79 | 19.69 | 1,735 / 57 | 88,001/89,775 | Fail |
| 5 shared | 12.33 / 13.97 / 36.80 / 123.77 | 14.65 | 372 / 21 | 88,001/89,775 | Fail |
| 5 shared, Kit 4 | 12.17 / 13.26 / 16.06 / 49.85 | 13.89 | 139 / 0 | 88,001/89,775 | Pass |
| 8 shared, original | 17.01 / 23.24 / 32.31 / 60.43 | 23.88 | 10,591 / 0 | 140,445/143,640 | Fail |
| 8 shared, Kit 4 | 13.76 / 15.00 / 19.63 / 66.84 | 15.64 | 406 / 0 | 140,445/143,640 | Pass |
| 9 shared, Kit 4 | 14.23 / 15.38 / 18.42 / 42.63 | 16.02 | 372 / 0 | 158,003/161,595 | Pass |
| 4 tiled, Kit 4 | 13.85 / 14.93 / 17.00 / 41.45 | 15.55 | 206 / 0 | 70,408/71,820 | Pass |
| 14 off, original | 15.37 / 19.98 / 52.85 / 100.02 | 20.57 | 1,508 / 1 | 246,013/251,370 | Fail |
| 14 off | 12.47 / 13.23 / 14.03 / 73.95 | 13.77 | 25 / 0 | 246,013/251,370 | Pass |
| 18 off, original | 9,483.29 / 17,785.37 / 18,515.49 / 18,692.49 | 17,785.88 | 17,940 / 17,907 | 316,310/323,190 | Fail |
| 18 off | 14.06 / 14.93 / 15.43 / 58.51 | 15.48 | 53 / 0 | 316,310/323,190 | Pass |
| 20 off | 14.80 / 15.71 / 16.08 / 18.94 | 16.26 | 33 / 0 | 351,508/359,100 | Pass |

Five and 14 previously passed shorter runs. The longer original
configurations missed both the scheduled p95 and the 100 ms limit.
With the new SDK, five shared with four Kit threads and 14 without
cameras passed even with the host copies included in p95. For five
shared, full p99 was 16.70 ms. This is a soft real-time workload.

At eight shared, the two versions both averaged 60.00 Hz to two
decimals. The optimized configuration cut late deliveries from 10,591
to 406. At 18 without cameras the original averaged 56.48 Hz. Its
17.65 ms mean work compounded into 18.69 seconds of delay. The
optimized run averaged 14.65 ms of work and finished at 60.00 Hz.
For the largest passing five-minute loads, full p99 was 16.64 ms
without cameras, 19.05 ms shared and 17.65 ms tiled.

## One minute of broadband sound

Each trial has 3,540 steady batches. Shared means one view total.
Tiled and separate both deliver one view per room. Every camera
delivered 1,800 checked frames. "Original" uses the earlier parallel SDK.
All other rows use concurrent CUDA. Rows with views also disable the
unused viewport except for the original controls.

| Rooms and settings | Scheduled p50 / p95 / p99 / max ms | Full p95 ms | Late / over 100 ms | Complete | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| 7 shared | 12.94 / 14.61 / 17.87 / 70.15 | 15.26 | 61 / 0 | 24,703/24,885 | Pass |
| 8 shared, original | 17.02 / 24.75 / 41.73 / 49.62 | 25.40 | 2,094 / 0 | 28,226/28,440 | Fail |
| 8 shared | 13.99 / 16.83 / 63.38 / 129.43 | 17.49 | 188 / 15 | 28,226/28,440 | Fail |
| 8 shared, Kit 8 | 13.86 / 15.05 / 17.70 / 39.97 | 15.70 | 59 / 0 | 28,226/28,440 | Pass |
| 8 shared, Kit 4 | 13.78 / 14.91 / 18.94 / 38.19 | 15.55 | 82 / 0 | 28,226/28,440 | Pass |
| 9 shared, original | 193.39 / 414.74 / 429.10 / 435.59 | 415.36 | 3,540 / 2,996 | 31,756/31,995 | Fail |
| 9 shared, Kit 4 | 14.35 / 15.96 / 20.54 / 45.33 | 16.62 | 125 / 0 | 31,756/31,995 | Pass |
| 10 shared, original | 813.10 / 1,432.26 / 1,485.03 / 1,493.45 | 1,432.88 | 3,540 / 3,394 | 35,277/35,550 | Fail |
| 10 shared, Kit 4 | 14.72 / 16.44 / 21.76 / 47.59 | 17.07 | 167 / 0 | 35,277/35,550 | Pass |
| 11 shared, Kit 4 | 15.16 / 20.97 / 112.09 / 127.41 | 21.60 | 299 / 68 | 38,805/39,105 | Fail |
| 3 tiled | 13.27 / 14.35 / 16.07 / 42.59 | 14.96 | 24 / 0 | 10,594/10,665 | Pass |
| 4 separate, original | 1,611.16 / 2,730.47 / 2,893.72 / 2,924.49 | 2,731.07 | 3,540 / 3,459 | 14,139/14,220 | Fail |
| 4 tiled | 14.07 / 15.19 / 17.08 / 33.78 | 15.82 | 45 / 0 | 14,139/14,220 | Pass |
| 4 tiled, Kit 4 | 14.12 / 15.29 / 27.30 / 71.22 | 15.95 | 95 / 0 | 14,139/14,220 | Pass |
| 5 separate, original | 5,121.38 / 9,371.91 / 9,739.27 / 9,818.69 | 9,372.52 | 3,540 / 3,540 | 17,665/17,775 | Fail |
| 5 tiled, Kit 4 | 15.41 / 16.50 / 19.45 / 38.71 | 17.15 | 142 / 0 | 17,665/17,775 | Pass |
| 6 tiled, Kit 4 | 16.14 / 17.26 / 19.97 / 44.25 | 17.92 | 765 / 0 | 21,183/21,330 | Fail |
| 16 off | 13.17 / 13.86 / 14.35 / 16.05 | 14.41 | 0 / 0 | 56,466/56,880 | Pass |
| 18 off, original | 1,947.83 / 3,568.13 / 3,711.91 / 3,745.77 | 3,568.64 | 3,540 / 3,534 | 63,537/63,990 | Fail |
| 18 off | 14.00 / 15.03 / 24.21 / 60.11 | 15.57 | 56 / 0 | 63,537/63,990 | Pass |
| 18 off, Kit 4 | 13.97 / 14.83 / 15.22 / 17.24 | 15.36 | 2 / 0 | 63,537/63,990 | Pass |
| 20 off, original | 3,550.36 / 6,677.63 / 6,963.39 / 7,034.95 | 6,678.20 | 3,540 / 3,540 | 70,603/71,100 | Fail |
| 20 off | 14.79 / 15.72 / 16.30 / 23.51 | 16.27 | 19 / 0 | 70,603/71,100 | Pass |
| 21 off | 15.25 / 16.22 / 16.67 / 21.25 | 16.78 | 36 / 0 | 74,127/74,655 | Pass |
| 22 off | 15.70 / 16.73 / 17.41 / 19.26 | 17.29 | 225 / 0 | 77,647/78,210 | Fail |
| 22 off, Kit 4 | 15.63 / 29.57 / 57.97 / 62.70 | 30.09 | 358 / 0 | 77,647/78,210 | Fail |

A scheduled pass can leave too little time for the public reader.
Ten shared, five tiled and 21 without cameras passed at the sensor
fence. Their full p95 values were 17.07, 17.15 and 16.78 ms. Eleven
shared failed both p95 and the stall limit. Six tiled failed p95.
The four-view camera check covers
four simultaneous viewpoints on the same physics scene.

Camera-free throughput also has a sharp boundary. At 22, only
0.004 ms separated the eight-second scheduled p95 from the limit.
The minutes with default and four-thread Kit both missed it. At 24, median
acquisition and perception alone took 5.55 and 9.62 ms.
Mean work including copies took 16.87 ms and every steady tick missed
its scheduled deadline even though a separate unpaced run reached
60.2 Hz. A faster consumer could change full timing. It would need
its own paced measurement.

## Short scaling curves

Each entry shows the original followed by the optimized SDK. Both
use the same camera layout in a given row. Camera runs disable the
unused viewport in the optimized column. Kit uses its default here.
Each job measures one unpaced run followed by one paced run with the
same input. Durations were eight to ten seconds per run. The p95
column includes accumulated delay. Throughput counts synchronized
updates per wall second for each listener.

| Camera and rooms | Unpaced Hz | Scheduled p95 ms | Timed result |
| --- | ---: | ---: | --- |
| shared 5 | 72.2 → 84.8 | 15.74 → 35.52 | Pass → Fail |
| shared 6 | 67.8 → 81.7 | 16.78 → 13.71 | Fail → Pass |
| shared 7 | 66.6 → 79.6 | 19.09 → 49.54 | Fail → Fail |
| shared 8 | 62.8 → 74.0 | 22.09 → 14.97 | Fail → Pass |
| shared 9 | 60.4 → 71.0 | 29.14 → 16.85 | Fail → Fail |
| tiled 2 | 74.9 → 91.7 | 15.70 → 14.02 | Pass → Pass |
| tiled 3 | 72.3 → 84.0 | 107.99 → 14.85 | Fail → Pass |
| tiled 4 | 67.6 → 80.3 | 48.57 → 24.16 | Fail → Fail |
| tiled 5 | 63.7 → 74.1 | 19.21 → 16.87 | Fail → Fail |
| off 14 | 64.9 → 78.0 | 15.68 → 14.25 | Pass → Pass |
| off 16 | 60.4 → 71.7 | 82.58 → 14.39 | Fail → Pass |
| off 18 | 57.5 → 69.5 | 437.20 → 21.86 | Fail → Fail |
| off 20 | 55.0 → 66.0 | 829.57 → 15.54 | Fail → Pass |
| off 22 | 51.3 → 62.4 | 1414.11 → 16.66 | Fail → Pass |
| off 24 | 49.8 → 60.2 | 1709.26 → 126.33 | Fail → Fail |

The short sweep has reversals with load. For example, the optimized
eight-room run passed and the seven-room run failed. Four tiled views
failed here but passed for a minute. At two views, the original separate
cameras missed the short gate at 66.38 ms. Batching the same views with the original SDK passed at 15.70 ms.
With the concurrent SDK and no unused viewport updates it reached
14.02 ms. The curves describe individual trials on one workstation. They cannot establish
a reliable operating point on their own.

## Localization and isolation

The 84 listener launches produced 84 paced trials and 45 unpaced
trials, including development variants and failures. They took 2.06
application hours with startup and export, excluding queue time,
component profiling and the separate motion check. All 129 measured
trials ran on the same GPU without another detected compute client.
There were 36 scheduled passes. All 125 one-source trials passed
localization. All four recorded two-source trials failed it.

- All 3,780,000 listener updates arrived with correct clocks and no lost
  samples. They contained 1,008,000,000 samples per channel summed over
  listeners. All 194,220 measured RGB-D frames passed the frame checks.
- All 847 solo comparisons in 83 isolation exercises passed. PCM, masks,
  relative reset counts, clocks and confidence matched exactly. Maximum
  bearing difference was 0.000031°. One extra timing probe used the
  corresponding eight-room control.
- All 75 matched pairs of saved audio and observation traces were
  byte-identical. Fifty compared the original and final SDKs. The rest
  include intermediate builds and configuration comparisons. Some pairs
  reuse controls. The five-minute original controls cover five and eight
  shared, and 14 and 18 without cameras. For four tiled, nine shared and
  20 without cameras, the direct original controls lasted one minute.
- In 15 further comparisons, existing rows were unchanged across batch
  sizes, including across camera layouts. Together they check 1,422,000
  shared row updates. The five-minute chain compares 4 → 5 → 8 → 9 →
  14 → 18 → 20. Each comparison checks the full trace for all common
  rows, with episode counts relative to the first tick.

| Five minutes | Complete sets | Worst room | Nearest angle p95 | No direction | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 tiled | 98.03% | 97.69% | 14.96° | 16/71,820 | 183 ms |
| 9 shared | 97.78% | 96.54% | 15.26° | 23/161,595 | 233 ms |
| 20 off | 97.89% | 96.54% | 15.18° | 48/359,100 | 233 ms |

The nearest-angle percentile uses returned directions. Missing and extra
directions still count against complete sets. Every room first matched
within 200 ms in these runs. At 20 rooms, complete sets ranged from
96.66% during high-band noise to 98.97% during broadband noise. The
low band reached 97.89%, amplitude modulation 97.14%, the sweep 98.52%
and the harmonic mixture 98.17%. These groups use scheduled source time
with no adjustment for travel or the localization window.

## Why the speed changed

The [CUDA implementation](../topics/isaac-lab-integration.md#cuda-execution)
keeps double-precision steering, all 72 directions, the original iteration
limit and the same context. It reuses the four recent raw beam maps,
applies scalar spectral weights to power after projection and precomputes
the fixed part of the secondary transfer fit. A 64-direction tile and
an eight-direction tile replace the padded 128-direction scan. A second
CUDA stream overlaps the yaw and secondary-source checks with independent
work in the same update. Branches join before the outputs change.
No work moves to a later tick.

| 14-listener component test | Median graph ms | Change from original |
| --- | ---: | ---: |
| Original with detailed timing | 8.83 | |
| Reuse and fixed steering terms | 7.74 | −12% |
| Unpadded scan added | 7.31 | −17% |
| Separate stream added | 6.34 | −28% |

CUDA events timed the same seeded input with 30 warmups and 70 measured
replays. The result excludes physics, acquisition and external consumers.
A direct time-domain lag kernel also measured 7.31 ms before concurrency.
It was dropped. Concurrent branches share GPU resources, so their individual
times cannot be summed. Peak Torch allocation in this test rose from
104 to 120 MB.

The camera read can wait for pending CUDA work. An eight-room host
probe measured median waits of 6.48 ms after audio submission on
audio-only ticks, and a 10.63 ms camera fetch followed by just 0.03 ms
at the fence on camera ticks. With the first CUDA optimizations, suspending
only the unused viewport reduced median perception plus camera time on
render ticks from 10.85 to 9.87 ms. The scheduled p95 still failed
both runs. With two views and the original SDK, packing both into a
single Lab camera reduced the same median from 12.08 to 10.57 ms.

The independent views were compared at the same physics step in the
two-view control. Every view's final RGB image was closer to its matching
view than to the other view. Mean absolute change was 0.24–0.34 on
the 0–255 scale. The valid-depth masks matched and the largest common
valid depth difference was below 0.05 mm. These checks cover the final
frames plus per-frame statistics. In the four- and five-view minute
controls, each final image also matched its own viewpoint most closely. Valid depth
masks matched and maximum depth differences were below 0.20 mm. RGB
pixels can differ between render products. This does not measure exposure synchronization
or establish camera fidelity in other scenes.

### Where time still goes

At 20 rooms without cameras over a minute, median time was 0.95 ms in
physics and pose updates, 5.07 ms for acquisition and 8.65 ms for CUDA
perception. Mean work was 15.40 ms. The original minute ran at
53.70 Hz. A slow worker or synchronization point can use the remaining time before the next release. At eight rooms
with a shared camera, the original minute spent 7.83 ms on perception
without a camera read and 11.91 ms with one. Those medians fell to 5.95
and 8.92 ms with the optimized SDK and four Kit threads.

With four separate cameras the original run took 17.42 ms of work on
average. It finished at 57.21 Hz and accumulated 2.92 seconds of delay.
The median perception and camera block on render ticks fell from 17.62
to 10.25 ms with the combined changes and four tiled views. The short
comparison with both SDKs using tiled views helps distinguish the
CUDA and viewport changes from the effect of camera layout.

Backlog matters even when the average fits. In the five-room optimized
run with the default Kit setting, the longest tick spent 69.75 ms in the
combined perception and camera block. Of 21 deliveries above 100 ms,
16 needed less than one period from waking to readiness. Those ticks were
already late when they started. The host recorded 376 ms of CPU package
throttling over five minutes, versus 21 ms in the four-thread run. An
eight-room minute still had 15 deliveries above 100 ms with no recorded
throttling. These samples cannot identify a single cause. Recheck the
full duration, CPU placement and thread limits on each deployment.

The benchmark retains public audio and observations for every tick.
During the five-room run with four Kit threads, sampled Lab RSS grew
from 7,427 to 8,276 MiB. At 14 without cameras it grew from 4,281 to
6,076 MiB. The worker totals changed by less than 1 MiB in each run.
This measures the cost of holding the trace in the runner. A long-lived
consumer should stream or bound its retained history.

## Resource use

These are five-minute runs unless indicated. The CPU column adds
average Lab and room-worker CPU time in core equivalents. SM is mean
GPU streaming multiprocessor utilization sampled for the process.
GPU MiB is peak sampled process framebuffer use. Lab and worker
columns are peak resident sizes through measurement. Worker peaks
are summed and can include shared pages or occur at different times.
Post-run trace export can increase RSS further. See `attempts.csv`
for launch high-water marks.

| Rooms and settings | CPU cores | GPU SM % | GPU MiB | Lab MiB | Workers MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5 shared, original | 1.75 | 50.1 | 4,885 | 8,476 | 695 |
| 5 shared | 1.55 | 38.7 | 5,013 | 8,526 | 695 |
| 5 shared, Kit 4 | 1.24 | 38.7 | 5,013 | 8,272 | 697 |
| 8 shared, original | 2.04 | 56.7 | 4,943 | 8,825 | 1,118 |
| 8 shared, Kit 4 | 1.58 | 42.8 | 5,053 | 8,590 | 1,111 |
| 9 shared, Kit 4 | 1.74 | 44.6 | 5,057 | 8,715 | 1,249 |
| 4 tiled, Kit 4 | 1.15 | 43.5 | 5,490 | 8,198 | 559 |
| 14 off, original | 2.82 | 58.5 | 2,932 | 6,061 | 1,953 |
| 14 off | 2.59 | 43.7 | 3,046 | 6,071 | 1,946 |
| 18 off, original | 3.32 | 62.7 | 3,008 | 6,494 | 2,512 |
| 18 off | 3.32 | 49.6 | 3,078 | 6,500 | 2,509 |
| 20 off | 3.69 | 52.1 | 3,094 | 6,717 | 2,783 |
| 10 shared, Kit 4 (60 s) | 1.89 | 45.8 | 5,057 | 7,672 | 1,363 |
| 5 tiled, Kit 4 (60 s) | 1.24 | 48.1 | 5,849 | 7,552 | 679 |
| 22 off (60 s) | 4.08 | 55.7 | 3,114 | 4,775 | 3,003 |

## Additional quality checks

In a separate four-room trial with simultaneous sources and synchronous
float WAV recording, unpaced throughput rose from 68.9 to 80.5 Hz.
Scheduled p95 fell from 45.90 to 13.75 ms. Both versions achieved only
1,185/1,740 complete sets (68.10%, worst room 62.99%). The WAV reader
recovered the public PCM exactly. This configuration fails on sound
localization. No two-source capacity is claimed.

A [motion regression](sdk-paper-runtime.md#streaming-at-60-hz) used
the existing intermittent development sequence, a single native room,
1 m/s receiver translation, 1 m/s source motion, head rotation up to
300°/s, a 30 Hz depth camera and a bounded recording spool. Over 16 s,
the original and optimized SDK each delivered 22/22 cues and 441/470
steady active complete sets (444/473 including startup). Angular p95
was 17.42° in both. Scheduled p95 / p99 changed from 15.05 / 17.01 to
14.71 / 15.68 ms. Both runs had 480 camera frames. Source and received
PCM, observations and corresponding reset arrays matched exactly.
This checks a single moving listener with gaps in the signal. It does
not test simultaneous intermittent cues across multiple rooms.

The final CUDA implementation passed 83 Lab sensor, geometry and fault
tests. `make check` passed 688 core, 456 integration and 56 release tests.
The package version on the public registry is unchanged.

## Reproduce the comparison

Use the [independent listener setup](../../../examples/isaac_lab/indoor_benchmark.md#independent-listeners)
and its two verified native libraries. Run one job at a time with a fresh
output directory under the checkout. The CPU lists describe this host's
physical topology. Check it before reusing them on a different machine.

```bash
export PYTHONPATH="$PWD/src:$PWD:${PYTHONPATH:-}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=0
runner=tools/validation/listener_scaling.py
shared=(--native --isolate --paced 1 --cpus 2 --pin-workers --worker-cpus 4 6 8 10 12 14 0 16 17 18 19 20 21 22 23 24)
audio=(--native --isolate --paced 1 --camera off --cpus 2 4 6 8 10 12 14)
isaaclab -p "$runner" "${audio[@]}" --envs 14 --workers 14 --seconds 300 --probe varied --out build/check14
isaaclab -p "$runner" "${shared[@]}" --envs 5 --workers 5 --seconds 300 --probe varied --disable-viewport --kit-threads 4 --out build/check5
isaaclab -p "$runner" "${shared[@]}" --envs 8 --workers 8 --seconds 300 --probe varied --disable-viewport --kit-threads 4 --out build/check8
isaaclab -p "$runner" "${shared[@]}" --envs 9 --workers 9 --seconds 300 --probe varied --disable-viewport --kit-threads 4 --out build/check9
isaaclab -p "$runner" "${shared[@]}" --envs 4 --workers 4 --camera tiled --seconds 300 --probe varied --kit-threads 4 --disable-viewport --out build/check4
isaaclab -p "$runner" "${audio[@]}" --envs 18 --workers 18 --seconds 300 --probe varied --out build/check18
isaaclab -p "$runner" "${audio[@]}" --envs 20 --workers 20 --seconds 300 --probe varied --out build/check20
isaaclab -p "$runner" "${audio[@]}" --envs 20 --workers 20 --seconds 8 --unpaced 1 --out build/screen20
```

For the one-minute boundary, omit `--probe varied`, use `--seconds 60`
and change both `--workers` and `--envs` together. Try 10 and 11 shared,
five and six tiled, or 21 and 22 with cameras off.

For a control, export `src` from `f9026cd` to a separate folder with
`git archive` and put that source directory first on `PYTHONPATH`.
After the initial setup above, switch the import path as follows.
Use a fresh output directory on each rerun.

```bash
baseline=$(mktemp -d)
git archive f9026cd src | tar -x -C "$baseline"
export PYTHONPATH="$baseline/src:$PYTHONPATH"
```

Keep the new benchmark driver for the same probe. Omit
`--disable-viewport` and `--kit-threads` for the original headless settings.
Use `--camera each` for separate render products. Confirm `sdk`, the GPU
and the options in `config.json`. Use
`nvidia-smi --query-gpu=name,uuid --format=csv` to confirm device identity.
For a paired comparison, keep the same number and order of unpaced
and paced repetitions. A launcher exit of zero means measurement
completed. Check `realtime`, every per-room quality row, `isolation.json`
and camera results before interpreting the rate.

Local evidence lives under `build/validation/sdk-pipeline-20261216`.
`COMMANDS.md` contains the original launch arguments. `TABLES.md`,
`trials.csv` and `diagnostics.csv` include tails and outcomes.
`capacity.pdf`, `curves.pdf` and `endurance.pdf` show sustained capacity,
short load sweeps and the original five-minute comparison. `matched.json`, `isolation.csv`,
`expansion.json`, `camera-comparison.json`, `bands.csv` and `motion.csv` cover the
independent controls. Each job retains its original logs, GPU samples,
timing traces and outputs.

The project-home archive uses batch `audio-sdk-pipeline-20261216-elab1` on eLab3. For reanalysis,
work on a copy in the same repository layout and run
`bash build/validation/sdk-pipeline-20261216/refresh.sh`.
