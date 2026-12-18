# Recovering two moving sound directions in reflective rooms

**Paper Phases 3E and 3F · December 16–17, 2026 · Development evidence**

**Four rooms passed 60 Hz for five minutes** with two simultaneous
moving sources in each room. On one RTX 4090 the adaptive planar quad
recovered both directions in 66,384/71,820 observations (92.43%),
up from 29,711/71,820 (41.37%). The weakest room reached 92.25%.
Each observation needed both directions within 20° and no extras.

Use four rooms for this changing-sound workload with a shared RGB-D
camera and recording. For one minute of steady broadband sound, six
rooms also met p95 including copies and writing. Seven met scheduled
p95 and eight failed. These numbers describe continuous development
signals. A [separate replay](#check-against-different-sounds) of
intermittent synthetic voices stayed at 877/2,646 complete pairs.
The [December 17 speech follow-up](sdk-paper-speech.md) starts from that result.
[Run the comparison](#reproduce-on-the-study-host) with the opt-in
adaptive profile from `66e359c`.

## Five minutes of changing sound

The longest incomplete stretch fell from 2.77 s to 450 ms. Every first
response arrived within 200 ms on the updated build. Of 17,940 timed
batches, 231 arrived after 16.67 ms. None exceeded 100 ms. There were
no missed updates or clock errors, no final backlog and 3.71 ms of
drift. The actual rate was 59.997 Hz per listener. All 9,000 RGB-D
frames passed their checks. Scheduled p50, p95, p99 and maximum were
12.91, 13.95, 17.26 and 46.87 ms. Full p95 was 14.86 ms.

| Emitted segment | Baseline complete | Updated complete | Updated rate |
| --- | ---: | ---: | ---: |
| 300–5,000 Hz | 8,095/12,300 | 11,869/12,300 | 96.50% |
| 300–2,200 Hz | 4,462/12,480 | 10,248/12,480 | 82.12% |
| 1,200–5,000 Hz | 1,849/12,480 | 11,504/12,480 | 92.18% |
| Modulated noise | 5,585/11,520 | 10,840/11,520 | 94.10% |
| Sweep over noise | 4,787/11,520 | 10,887/11,520 | 94.51% |
| Harmonics over noise | 4,933/11,520 | 11,036/11,520 | 95.80% |

The first 200 ms after each scheduled change contributed 2,767/3,552
complete sets (77.90%). Those windows stay in the table, grouped by
emission time even while the previous sound is still arriving.
The rest reached 63,617/68,268 (93.19%). The low band remains weak.
Comparing the same room at the same endpoint, 37,129 incomplete sets
became complete and 456 complete sets became incomplete.

## What one complete observation means

In every room two independent emitters move continuously. The array
translates and turns. Both directions must have distinct estimates within
20°, with no extra estimates. The [assignment](../../../tools/validation/lab_perception.py)
maximizes valid matches and then minimizes angular error. Angular p95
includes assigned errors over 20°. A missing direction has no assigned
angle, so count misses alongside the error.

The primary score skips 45 reads per room. All-window rates retain those
reads. No quiet masks or difficult transitions are removed. Each room must
reach 90% after startup, keep every incomplete stretch under 30 updates
and answer both onsets within 24 ticks. The requested target is strictly
above 90%. The clock includes startup when measuring the first response.

Timing starts after 60 physics ticks. Scheduled latency runs from the
deadline to synchronized observations and due RGB-D. Full latency
also includes host copies and synchronous WAV writing. Report full p95
separately. The [runner](../../../tools/validation/listener_scaling.py)
requires scheduled p95 at most 16.67 ms, SDK processing p95 at most
50 ms, at least 58.8 updates/s, zero steady deliveries over 100 ms,
end backlog at most five ticks and drift at most 100 ms. It checks
sample and observation clocks, finite values, competing GPU processes
and the camera stream. A late batch can still deliver every update.

## What changed

The [earlier workload](sdk-paper-pipeline.md) repeated its original failure
on the same GPU. Of the 555 incomplete sets, 438 returned just one
direction, three were empty and 114 returned an incorrect pair. The fit
could lose a second peak when several frequency bins contained both
sounds. A count alone also missed displaced bearings.

The [adaptive planar quad](../topics/direction-estimation.md#adaptive-localization)
now fits two positive powers together and verifies the proposal on the
causal mixture. It keeps the existing sparse and transient estimates when
evidence is insufficient. The SDK receives no source count, emission times,
isolated signals or reference bearings for this decision. Only the scorer
uses those labels. The estimator has no persistent identity for a speaker.

## Matched setup

The baseline was `ef1aa43`. The workstation used an i9-14900KF, Isaac
Lab `67fe128`, Sim 6.2.0, PyTorch 2.11.0 with CUDA 13.0 and RTX 4090
`GPU-eb8ea563-b4b4-5f94-fe3a-5c97c6a1380e`. Each independent third-order
native room used a pinned CPU propagation worker. CUDA ran perception and
the Lab workload. One shared 640 × 480 RGB-D camera ran at 30 Hz with
64 moving bodies total. All rooms recorded four channels at 16 kHz,
using a 66 mm square, seeded self-noise, yaw compensation, 200 ms
adaptive context, spatial coherence 0.98, peak contrast and WPE off.
The first eight-second comparison kept the original Kit defaults.
Longer trials used four Kit threads on both builds.

The standard pair loops two independent four-second noise records
filtered to 300–5,000 Hz. The 100° orbit offset gives about 76–136°
of array-relative separation during the one-minute trial. The varied
pair loops six four-second scenes with different noise bands and
modulations. Both sounds remain active and share the same spectral
schedule. The transfer check changes both noise seeds, translation,
yaw, angular motion and source phase. Orbit offsets are 78°, 95°, 120°
and 142° across its four rooms. These are scripted listener poses.
The loads exclude articulation, a control policy and independent visual
scenes. All are development inputs.

## What the robot gains

In the original four-room test the new build recovered both directions
in 502 previously incomplete observations and lost nine previously
complete ones. The 438 single detections fell to 49. The revised run
had no empty sets and 13 incorrect pairs. Angular p95 fell from
19.66° to 11.41°. On the one-minute broadband repeat the weakest room
scored 96.17%.

Seven rooms reached 59.98 Hz each with 158 late batches out of 3,540
after timing warm-up. This is a scheduled pass. With host copies and
synchronous recording included in the deadline, the full p95 was
17.50 ms. Six rooms stayed inside at 16.32 ms. Eight rooms failed
on scheduled delivery at 19.13 ms despite 96.71% recovery. A mean
rate near 60 Hz alone would have missed that boundary.

The separate eight-second unpaced test ran the same scene and writing
path. Throughput changed from 81.52 to 80.43 batches/s, or about
326 to 322 listener updates/s over four rooms. The complete-set counts
were the same as the paced counts on each build. This is peak measured
throughput for that short workload only.

The four-room minute added 0.06 ms to perception plus camera p95
(8.37 → 8.43 ms) in this comparison. From four to eight rooms
on the new build that stage grew to 9.35 ms, acquisition from
3.90 to 5.55 ms and synchronous writing from 0.26 to 0.40 ms.
Simulation stayed near 2 ms and copies near 0.68 ms. These percentiles
do not add. Waiting for the slowest propagation worker, the synchronized
camera and accumulated lateness leave less room for a long batch.
The profile combines perception and rendering. It cannot attribute
their entire cost to localization. Average GPU activity at eight rooms
was 44%, with no sign of exhausting device memory.

## Live results

All comparisons use the same recorder, poses, input samples and launch
settings within a pair. Counts are complete observations after startup.
The updated rate, worst room, all-window rate, maximum gap and verdict
refer to the final build. The single-source controls use the varied
probe. All other rows have two sources.

| Rooms × duration | Baseline | Updated | Updated rate | Worst room | All updates | Max gap (ms) | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 × 8 s | 1,185/1,740 | 1,678/1,740 | 96.44% | 94.71% | 94.48% | 167 | pass |
| 4 × 60 s | 9,107/14,220 | 13,743/14,220 | 96.65% | 96.17% | 96.38% | 250 | pass |
| 4 × 60 s varied | 5,763/14,220 | 13,071/14,220 | 91.92% | 91.84% | 91.72% | 383 | pass |
| 4 × 300 s varied | 29,711/71,820 | 66,384/71,820 | 92.43% | 92.25% | 92.39% | 450 | pass |
| 4 × 30 s transfer | 4,208/7,020 | 6,897/7,020 | 98.25% | 94.07% | 97.68% | 200 | pass |
| 6 × 60 s | 13,602/21,330 | 20,618/21,330 | 96.66% | 96.17% | 96.40% | 250 | pass |
| 7 × 60 s | 15,859/24,885 | 24,063/24,885 | 96.70% | 96.17% | 96.43% | 250 | pass |
| 8 × 60 s | 18,107/28,440 | 27,505/28,440 | 96.71% | 96.17% | 96.45% | 250 | fail |
| 4 × 60 s single | 13,924/14,220 | 13,924/14,220 | 97.92% | 97.30% | 97.64% | 167 | pass |
| 6 × 60 s single | 20,844/21,330 | 20,841/21,330 | 97.71% | 96.79% | 97.43% | 167 | pass |
| 7 × 60 s single | 24,330/24,885 | 24,327/24,885 | 97.76% | 96.79% | 97.48% | 167 | pass |

With new source seeds, changed motion and a different separation in
each room, complete sets rose from 59.94% to 98.25%. The full set
was present in 97.68% of all transfer windows including startup.
The shortest new orbit offset had the lowest complete rate.
This extra check also informed development.

### Paired errors and timing

Arrows compare the baseline with the final build. Errors count missing
and extra directions individually. Delivery uses scheduled time.
Max is the updated scheduled maximum. Latencies are in milliseconds.

| Rooms × duration | Misses | Extras | Assigned error p95 (°) | Delivery p95 (ms) | Delivery p99 (ms) | Full p95 (ms) | Late | Max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 × 8 s | 586 → 63 | 142 → 14 | 19.66 → 11.41 | 15.39 → 14.29 | 17.96 → 17.78 | 16.32 → 15.12 | 11 → 10 | 19.38 |
| 4 × 60 s | 5,340 → 479 | 1,396 → 144 | 20.68 → 11.81 | 13.98 → 14.16 | 16.36 → 17.91 | 14.89 → 15.07 | 30 → 52 | 43.50 |
| 4 × 60 s varied | 9,886 → 1,233 | 1,664 → 433 | 24.56 → 14.01 | 14.14 → 13.98 | 16.77 → 17.41 | 15.05 → 14.87 | 41 → 45 | 45.87 |
| 4 × 300 s varied | 49,099 → 5,841 | 8,583 → 2,398 | 24.62 → 14.20 | 15.17 → 13.95 | 20.56 → 17.26 | 16.15 → 14.86 | 375 → 231 | 46.87 |
| 4 × 30 s transfer | 3,087 → 144 | 799 → 44 | 22.33 → 10.36 | 14.03 → 13.94 | 17.96 → 17.79 | 14.91 → 14.80 | 27 → 22 | 37.51 |
| 6 × 60 s | 8,164 → 716 | 2,298 → 218 | 21.43 → 11.82 | 15.84 → 15.29 | 32.48 → 21.83 | 16.94 → 16.32 | 132 → 118 | 45.26 |
| 7 × 60 s | 9,533 → 828 | 2,680 → 241 | 21.39 → 11.79 | 17.41 → 16.42 | 35.68 → 21.69 | 18.62 → 17.50 | 208 → 158 | 38.88 |
| 8 × 60 s | 10,906 → 941 | 3,037 → 268 | 21.35 → 11.76 | 18.50 → 19.13 | 23.73 → 25.64 | 19.60 → 20.35 | 341 → 402 | 41.74 |
| 4 × 60 s single | 148 → 148 | 295 → 295 | 15.06 → 15.06 | 13.16 → 13.23 | 16.06 → 16.28 | 14.10 → 14.16 | 26 → 32 | 39.65 |
| 6 × 60 s single | 248 → 250 | 485 → 490 | 15.17 → 15.17 | 14.06 → 14.01 | 18.73 → 18.31 | 15.06 → 15.06 | 65 → 58 | 33.25 |
| 7 × 60 s single | 287 → 288 | 555 → 560 | 15.13 → 15.13 | 14.98 → 15.10 | 19.92 → 18.88 | 15.95 → 16.10 | 74 → 74 | 36.51 |

### Resource use on the final build

Stage timings are p95 in milliseconds. Work ends after writing and
starts at wake-up. CPU cores sum the parent and worker averages.
GPU activity is the mean sampled SM utilization. Memory is peak
process framebuffer and parent plus summed worker high-water RSS.
The latter counts shared pages and peaks taken at different times.

| Rooms × duration | SDK p95 | Work p95 | Acquisition p95 | Perception + RGB-D p95 | CPU cores | SM busy | GPU MiB | Parent + workers MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 × 8 s | 12.05 | 14.88 | 3.87 | 8.37 | 1.63 | 37.4% | 4999 | 7,698 + 546 |
| 4 × 60 s | 12.10 | 14.87 | 3.90 | 8.43 | 1.35 | 38.6% | 4997 | 7,561 + 545 |
| 4 × 60 s varied | 11.95 | 14.69 | 3.77 | 8.40 | 1.35 | 38.5% | 4998 | 7,559 + 566 |
| 4 × 300 s varied | 11.92 | 14.67 | 3.79 | 8.36 | 1.35 | 38.6% | 4997 | 8,184 + 567 |
| 4 × 30 s transfer | 11.92 | 14.66 | 3.79 | 8.35 | 1.35 | 38.2% | 4998 | 7,479 + 546 |
| 6 × 60 s | 12.71 | 15.57 | 4.30 | 8.86 | 1.64 | 41.0% | 5041 | 7,608 + 816 |
| 7 × 60 s | 13.45 | 16.40 | 5.40 | 9.13 | 1.79 | 42.6% | 5325 | 7,632 + 959 |
| 8 × 60 s | 14.61 | 17.52 | 5.55 | 9.35 | 2.02 | 43.8% | 5071 | 7,651 + 1,090 |
| 4 × 60 s single | 11.20 | 13.95 | 3.06 | 8.38 | 1.17 | 38.6% | 4997 | 7,579 + 558 |
| 6 × 60 s single | 11.83 | 14.62 | 3.48 | 8.85 | 1.36 | 41.2% | 5041 | 7,609 + 837 |
| 7 × 60 s single | 13.18 | 15.89 | 4.29 | 9.14 | 1.46 | 42.6% | 5069 | 7,646 + 975 |

## Audio, isolation and delivery

Every live run wrote one float WAV per listener. The public reader
verified it against unpadded microphone samples. The paired audit
compared all PCM, WAV sample payloads, source files, truth, validity,
activity, episode IDs and clocks. PCM equality checks the effect of
the SDK change. It says nothing about absolute acoustic realism.
The first eight-second control also reproduced both saved traces
of the earlier study byte for byte.

Before each launch's timed repetitions, a separate 78-tick test
changed the first row's source angles by 80° and reset the last
listener after tick 37, partway through the three-tick audio clock.
Each solo run used the matching native noise identity and the same
perturbation or reset as its batch row. Every row had to agree with
its solo control on microphone samples, validity, relative episode,
clocks and observation masks. Bearing tolerance was 0.1° and support
tolerance 0.00001. These controls cover resets in a short prefix.
The timed five-minute trial used the full batch only.

Scalar Core and live CUDA were also compared at 32 evenly spaced
endpoints per room from the first ready read of the final broadband
minute. All 128 counts matched. After pairing by angle, the largest
bearing difference was under 0.00004° and the largest confidence
difference under 0.00000002. The first index-based audit on the
intermediate build showed a 98.34° difference. Two estimates had
opposite ordering, also present on baseline. Their paired difference
was under 0.00005°. Slots can change order between observations.

Across 36 live launches, 35 completed and one failed to initialize.
The 39 measured repetitions produced 744,720 listener updates and
75,540 RGB-D frames. No samples or updates were lost. All 179
batch-to-solo comparisons passed over 13,962 listener ticks.
The maximum bearing difference was 0.000031°. Confidence and all
other fields agreed exactly.

The 12 clean baseline-to-final comparisons, including the eight-second
unpaced trial, covered 248,640 updates and 265,216,000 individual
microphone samples per build. All paired PCM and recorded sample
payloads were bit-identical. These are comparisons of simulated
waveforms on this host. They provide no physical calibration.

The four-room single-source trace was identical. The six-room control
lost three correct sets out of 21,330 because room six added a false
partner at updates 1,724, 1,726 and 2,111. The seven-room control
included those same changes. Two additional estimates changed in
room seven on already incomplete sets. Both larger controls remained
above 97% complete.

## Check against different sounds

A separate CUDA replay used 291 earlier square-array development clips
from the [adaptive study](sdk-adaptive-localization.md), including its masked and
confirmation cases. The estimator saw received PCM and geometry at ten
reads/s. The scorer used the original
[received-energy proxy](../../../tools/validation/lab_perception.py).
It requires both received and direct power above the noise floor.
At this cadence the first seven endpoints precede 750 ms. Keep
unresolved observations separate from quiet observations.

| Direct components after startup | Windows | Baseline complete | Updated complete | Baseline misses → updated | Baseline extras → updated |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 8,040 | 7,998 | 7,998 | 0 → 0 | 42 → 42 |
| 1 | 7,444 | 6,685 | 6,684 | 610 → 609 | 621 → 623 |
| 2 | 4,081 | 1,411 | 1,464 | 2,893 → 2,833 | 324 → 331 |

Of 23,280 total windows, 2,037 were startup and 1,678 more contained
unresolved received energy. The two-direction gain was 64 newly complete
sets against 11 lost. Moving the scoring floor by −3 dB gives 1,541 →
1,595 of 4,840. At +3 dB it gives 1,225 → 1,277 of 3,246.

| Target and competitor | Baseline | Updated |
| --- | ---: | ---: |
| Noise against noise | 110/291 | 166/291 |
| Synthetic speech against speech | 877/2,646 | 877/2,646 |
| Synthetic speech against noise | 218/466 | 215/466 |
| Sweeps against noise | 126/291 | 126/291 |
| Tones against noise | 37/291 | 37/291 |
| Bursts against noise | 43/96 | 43/96 |

Decisions on one-direct-component windows tagged speech were unchanged
(3,352/3,728 complete).
One single-source noise case became incomplete. In 1,673 of the
1,769 remaining two-speaker failures only one direction was returned.
Even at equal source gain only 445/925 speech pairs were complete.
At −21 dB it was 11/127. These results limit the claim to the tested
continuous probes. Extending it to speech needs independent evidence
for a weak intermittent arrival without tracking a reflected copy.

## Development history and retained failures

- The first attempt to upload the pair table used a transposed axis.
  It failed during initialization before producing measurements.
  The fixed first candidate got 1,677/1,740 sets in eight seconds.
  Its 24-second varied run reached 5,233/5,580 but had three scheduled
  delays over 100 ms and failed. On the broader replay it lost 598
  previously complete one-direction windows. We rejected this version.
- Adding sustained excitation, covariance and delayed-copy checks
  brought the loss down to one on this replay. Build `4ab01cf`
  passed the one-minute steady broadband test. With changing spectra
  it still failed at 13,039/14,220 in one minute and 66,192/71,820
  in five. The longest gaps were 31 and 38 ticks respectively.
  Its eight-room broadband run also failed timing with 299 deliveries
  over 100 ms. Keep that failure even though its 60 s wall rate
  was 59.98 Hz.
- At 57.9 s in the varied run, the weak direction often matched before
  the balance check. The final fit accounts for energy lost when a beam
  suppresses its neighbor. At 295 s a different failure appeared.
  Low frequencies gave nearly parallel steering vectors on the small
  array. Weighting the spatial evidence by steering separation gives
  those bins less influence. A tighter stability check limits errors
  on rapidly changing speech. These are empirical estimator choices
  using development data. The acceptance criteria stayed fixed.
- The first final-build four-room single-source trial detected RustDesk
  on the GPU in three samples. Its 13.35 ms scheduled p95 is invalid
  for timing comparisons. We kept the run and repeated the same workload.

## Reproduce on the study host

Follow the [independent listener setup](../../../examples/isaac_lab/indoor_benchmark.md#independent-listeners)
and export the verified native library paths first. With the final checkout
and launcher dependencies in place, run one build at a time on an idle
GPU. Use fresh output names. Check CPU topology before copying affinity
on a different workstation.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=0
runner=tools/validation/listener_scaling.py
base=$(mktemp -d)
git archive ef1aa43 src | tar -x -C "$base"
common=(--native --isolate --record --paced 1 --disable-viewport --cpus 2
        --pin-workers --worker-cpus 4 6 8 10 12 14 0 16 17 18 19 20 21 22 23 24)
deps="${PYTHONPATH:-}"
for version in before updated
do
    sdk="$PWD/src"
    if [ "$version" = before ]; then sdk="$base/src"; fi
    export PYTHONPATH="$sdk:$PWD:$deps"
    out="build/dual-$version"
    isaaclab -p "$runner" "${common[@]}" --envs 4 --workers 4 --sources 2 --seconds 8 --unpaced 1 --out "$out-short"
    isaaclab -p "$runner" "${common[@]}" --envs 4 --workers 4 --sources 2 --seconds 60 --kit-threads 4 --out "$out-minute"
    isaaclab -p "$runner" "${common[@]}" --envs 4 --workers 4 --sources 2 --seconds 60 --probe varied --kit-threads 4 --out "$out-varied"
    isaaclab -p "$runner" "${common[@]}" --envs 4 --workers 4 --sources 2 --seconds 300 --probe varied --kit-threads 4 --out "$out-long"
    isaaclab -p "$runner" "${common[@]}" --envs 4 --workers 4 --sources 1 --seconds 60 --probe varied --kit-threads 4 --out "$out-single"
done
```

For the scaling controls change both `--envs` and `--workers` together.
The extra transfer trajectory uses the archived `transfer.py` in place of
the runner. The five-minute trial contains its own 60-second signal
prefix. Treat these as paired development checks with repeated scenes.
The counts do not support independent-window confidence intervals.

## Evidence and checks

Local evidence is under `build/validation/sdk-dual-20261216/`.
The eLab3 archive batch is `audio-sdk-dual-20261216-elab1`. Start with
`COMMANDS.md`, `PLAN.md` and the PDF figure `final-directions.pdf`.
The launch log records the GPU and import path. Logs can show a working
checkout different from the SDK directory used by Lab. Frozen sources
were compared with the corresponding local commits.

- `attempts.csv` and `trials.csv` retain launches, startup, all repetitions,
  timing percentiles, resources, wall rates, continuity and original verdicts.
  The prefixes `before`, `after` and `final` refer to `ef1aa43`, `4ab01cf`
  and `66e359c`. The clean four-room single-source repeat is `retrySingle`.
- `matched.csv`, `angular.csv`, `changes.csv` and `isolation.csv` contain
  paired waveform checks, angular denominators, per-room changes and solo
  deltas. Inspect each launch's `paced0/result.json`, `trace.npz` and
  `ticks.csv` for individual room and deadline evidence.
- `corpus-base.csv`, `corpus-v7.csv` and `corpus-sensitivity.csv` retain
  the replay decisions and alternate received-power masks.

Both committed implementations passed 688 core, 457 integration, 56 release
and 83 Lab CUDA tests. These are checkout results on one workstation.
[Phase 4H](sdk-paper-reproduction.md) repeated selected final-build workloads
on a second host. Physical and held-out evaluations remain open.
