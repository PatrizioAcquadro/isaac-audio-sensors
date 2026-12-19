# Localization gaps and ten-minute recording on two hosts

**Development comparison · December 19, 2026**

Use **30 Hz audio observations, 15 Hz shared RGB-D and eight seconds of
paced camera warmup** for four moving quads on these workstations.
This was the highest tested observation rate to pass both quality and
timing over ten minutes on both hosts. The fresh varied signal yielded
**67,450/71,912 complete pairs (93.80%)** on each. The weakest room
scored 93.54%. The longest error lasted 467 ms. This is one clean
matched run per host on the final configuration. It leaves just one
observation of margin before the gap limit. Speech remains a separate,
unqualified workload.

## What passed

We started at `bfca984`, installed the same `cd22e6f` SDK wheel on both
machines and used the `0c05198` [runner](../../../tools/validation/listener_scaling.py)
for the paced preflight. Start the [camera warmup](../topics/isaac-lab-integration.md)
with `--camera-warmup-seconds 8`. This is opt-in and outside the timed
trial. With physics stopped, the 120 extra renders took about eight
seconds. Total startup before isolation was 18.20 s on eLab1 and
24.00 s on eLab3. The earlier endurance trials used the same SDK
with the original runner.

| Ten-minute run | Complete pairs | Longest errors by room in observations | Scheduled p95 | Decision |
| --- | ---: | --- | ---: | --- |
| 4090, original 60/30 | 134,791 / 143,820 | 19, 19, 15, 21 | Excluded | External graphics |
| 3090, original 20/15 | 44,960 / 47,940 | 9, 8, 7, 7 | 23.15 ms | Passed |
| 4090, fresh 30/15 | 67,450 / 71,912 | 14, 8, 8, 12 | Excluded | External graphics |
| 3090, fresh 30/15 | 67,450 / 71,912 | 14, 8, 8, 12 | 23.73 ms | Nine delays over 100 ms |
| 4090, fresh 60/30 | 135,018 / 143,820 | 26, 15, 17, 19 | Excluded | External compute and graphics |
| 3090, fresh 20/15 | 45,040 / 47,940 | 10, 8, 8, 10 | 23.09 ms | Two 500 ms gaps |
| 4090, fresh 30/15 with preflight | 67,450 / 71,912 | 14, 8, 8, 12 | 15.42 ms | Passed |
| 3090, fresh 30/15 with preflight | 67,450 / 71,912 | 14, 8, 8, 12 | 23.69 ms | Passed |

The 4090 monitor caught Codex in the first run, Codex and Xorg in the
second and those two plus RustDesk compute in the third. Their timing is
excluded. The last two rows had 1,102 and 1,066 clean monitor samples.
Both produced the first two bearings in each room at 200 ms, with
67,518/72,000 complete pairs including startup.

### How much reached the recorder on time

The following measurements use the same 17,970 scheduled batches on
each host after the first second. One late batch affects all four rooms.
Both had 67,418 correct out of 71,880 scheduled sets in this interval.
Through WAV append, 93.79% of all scheduled sets were both correct and
timely on eLab1 and 93.74% on eLab3.

| Metric | eLab1 · RTX 4090 | eLab3 · RTX 3090 |
| --- | ---: | ---: |
| Observation rate | 29.999 Hz | 29.999 Hz |
| SDK p95 | 13.38 ms | 21.30 ms |
| Ready p50 / p95 / p99 / max, ms | 13.88 / 15.42 / 17.07 / 27.53 | 22.31 / 23.69 / 25.58 / 34.42 |
| Host copy complete p95 | 16.01 ms | 24.70 ms |
| WAV append complete p95 / max | 16.28 / 31.21 ms | 25.11 / 35.71 ms |
| Late batches at ready / copied / appended | 0 / 0 / 0 | 5 / 6 / 11 |
| Correct and timely at those stages | 67,418 / 67,418 / 67,418 | 67,404 / 67,400 / 67,382 |
| Final drift / backlog | 2.66 ms / 0 ticks | 2.80 ms / 1 tick |
| WAV close | 6.48 ms | 14.42 ms |

The deadline here is 33.33 ms. Neither run exceeded 100 ms. The longest
late streak on the 3090 was two observations. A 30 Hz pass does not
guarantee a 16.67 ms append deadline for every 60 Hz physics tick.
Across 35,940 steady ticks, 559 and 22,341 appends respectively ended
after that shorter budget. The runner measures an owned host copy and
synchronous append. It has no background writer queue. Disk durability,
an application consuming each observation and robot response were
outside this measurement. Peak main-process RSS was about 8 GiB per
host with a growing trace. Bounded memory remains untested.

## Why delivery fell behind

Matched 24 s trials used fresh seeds with the same motion. At 60/30 with
recording, complete pairs rose from 5,234 to 5,266 of 5,580 on each
host. At 30 Hz, both camera rates improved from 2,613 to 2,633 of
2,792. The short signals gained correct pairs without losing any. Timing below uses the selected SDK.
The denominator for the last column is every steady row, with resolved
overlaps only for speech. With WAV off the last stage is host copy.

| Host and workload | Achieved Hz | Ready p95 | Final backlog in ticks | Correct through last stage on time |
| --- | ---: | ---: | ---: | ---: |
| 4090 60/30 | 59.96 | 15.53 ms | 0 | 4,947 / 5,520 |
| 4090 60/30, WAV off | 59.96 | 15.02 ms | 0 | 5,071 / 5,520 |
| 4090 30/30 | 29.98 | 15.56 ms | 0 | 2,601 / 2,760 |
| 4090 30/15 | 29.98 | 15.36 ms | 0 | 2,598 / 2,760 |
| 3090 60/30 | 45.93 | 6,980 ms | 440 | 0 / 5,520 |
| 3090 60/30, WAV off | 46.28 | 6,765 ms | 427 | 0 / 5,520 |
| 3090 30/30 | 29.86 | 143.13 ms | 6 | 12 / 2,760 |
| 3090 30/15 | 29.97 | 25.90 ms | 1 | 2,536 / 2,760 |
| 4090 60/30, 60 s speech | 59.99 | 14.91 ms | 0 | 1,761 / 2,564 |
| 3090 60/30, 60 s speech | 51.53 | 9,505 ms | 591 | 0 / 2,564 |

The mean work per 60 Hz physics tick explains the sustained backlog.
Times in milliseconds include intervening ticks without observations.

| Selected workload | Step and pose | Acquisition | Audio and camera | Host copy | Append | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4090 60/30 recorded, 24 s | 1.78 | 3.55 | 7.68 | 0.56 | 0.27 | 13.85 |
| 3090 60/30 recorded, 24 s | 2.03 | 5.93 | 12.48 | 0.98 | 0.38 | 21.79 |
| 4090 30/15 preflight, 600 s | 1.76 | 3.53 | 3.83 | 0.44 | 0.26 | 9.83 |
| 3090 30/15 preflight, 600 s | 2.06 | 5.84 | 6.16 | 0.77 | 0.37 | 15.19 |

On the 3090 at 60/30 the average exceeded 16.67 ms even with WAV off.
The baseline also failed at 45.61 Hz with WAV on. A separate baseline
CPU profile spent 420 ms of 120 ticks receiving native worker results.
The four-row CUDA graph averaged 7.13 ms in isolation. Localization took
3.83 ms and partner refinement 2.53 ms in separate captures. These
component timings overlap with other work and cannot be added to live
latency. An alternative complex-product implementation saved little on
either GPU and was dropped.

At 30/15 the 3090 had enough average capacity. The unprimed ten-minute
failure began with 54.82 ms and 72.26 ms in the joint camera and audio
stage at physics ticks 368 and 376. The scheduled peak reached 114.49 ms.
Eager CUDA loading and grouping workers in one CPU cache still left
a spike at tick 368. A separate instrumented run measured 52.94 ms
inside the camera output read at that tick against a median of 12.93 ms,
2.04 ms for audio submission and no concurrent Python collection.
The read can wait on shared GPU work. The underlying driver or render
operation was not identified.

A burst of 120 extra camera reads moved the stall to tick 304. Pacing
those reads at 15 Hz with physics stopped removed that early spike in
the short prototype. The full revised 3090 trial had a maximum joint
stage cost of 21.82 ms. Its mean work remained close to the earlier
15.16 ms per tick. The preflight adds startup time and is a measured
operating choice. One pass cannot establish immunity to future stalls.

## Why the long gaps formed

[The December 18 runs](sdk-paper-candidate.md#why-the-continuous-quality-gate-failed)
had four excessive gaps on the original varied signal. Replaying the first
missing endpoints on CUDA recovered the original detection counts. The
joint fit already had both bearings within 11° at each onset. The table
uses local azimuths in degrees modulo 360. Time is the end of the first
bad observation, in seconds.

| Room | Start | Expected | Returned | Joint fit | First rejection | Old gap | Longest remaining inside it |
| --- | ---: | --- | ---: | --- | --- | ---: | ---: |
| 0 | 317.05 | 290.7, 32.8 | 20.0 | 280, 30 | Shared energy 0.337 | 700 ms | 450 ms |
| 1 | 221.65 | 238.4, 341.0 | 340.0 | 235, 345 | Shared energy 0.348 | 550 ms | 250 ms |
| 2 | 594.30 | 48.0, 159.6 | 152.3 | 45, 155 | Shared energy 0.339 and balance 0.634 | 600 ms | 300 ms |
| 3 | 584.60 | 234.2, 338.8 | 346.8 | 235, 340 | Fitted power ratio 0.388 | 650 ms | 300 ms |

Shared energy and balance here include the original dominance
normalization. They had to exceed 0.35 and 2/3 respectively. The fitted
power ratio had to exceed 0.40. Per-bin minima lose support when
two spectra fluctuate across neighboring bins. The [SDK estimator](../topics/direction-estimation.md)
now also checks groups of three bins with a stronger spatial rank test.
If a single beam explains at least half the short-window power, at least
two bins must switch which beam has a convincing lead across frames.
The existing fitted-power and delayed-copy checks remain. Only room 0
recovered the very first lost pair. Later supported observations broke
up the other gaps. Over ten minutes there were 312 gains and 14 losses
at 20 Hz, from 44,662 to 44,960 of 47,940. At 60 Hz the original signal
gained 889 and lost 64.

A permissive coherence prototype reported multiple bearings on 2,348
of 14,220 single broadband endpoints. We rejected it. With the selected
rule that control still worsened from 109 to 128. Speech-only single
source errors stayed at 15 of 4,444. The five delayed single-source
controls (73–222 ms) retained their respective correct and false-partner
counts. A second bearing can still be a reflection.

### Matched bandwidth and motion

We repeated a fresh four-second noise realization per source, filtered
and RMS-normalized each band, and paired the trajectory around each old
failure with the same geometry held at the center pose. Each band used
the same source draws. We kept continuous propagation and noise, removed
the first second of each cell and scored 240 endpoints per cell on the
3090 at 20/15. Each entry shows baseline → selected.

| Passband | Moving | Fixed |
| --- | ---: | ---: |
| 300–5,000 Hz | 214 → 220 | 174 → 192 |
| 300–2,200 Hz | 184 → 192 | 197 → 204 |
| 1,200–5,000 Hz | 198 → 206 | 141 → 152 |

The low band hurt the moving case and beat the wide band at the fixed
poses. Motion changed geometry as well as orientation. This one ordered
sequence cannot establish a universal bandwidth penalty or isolate yaw
from translation. Both builds failed the overall quality test here.

At 20 Hz the fresh ten-minute signal had two 500 ms gaps. At 533.15 s
room 0 returned 130° for a pair at 26.5° and 128.9° in the low band. At
38.30 s room 3 returned 346.3° for 237.6° and 350.5° during modulation.
The corresponding 60 Hz traces contain one and three intervening correct
pairs respectively. A slower observer missed these recoveries. Subsampling
the 60 Hz trace reproduced the 20 Hz totals and four longest gaps and
all the 30 Hz correctness flags. Only the live measurements establish
delivery.

## Overlapping voices

In the original human recording at tick 375, room 0 returned 2.7° against
−88.4° and −1.9°. The candidate lobe pointed to −66.9°, still outside
20°, and lacked current support. Across 210 missed −9 dB pairs, 198
had active input and full context. Of these, 189 reached the intermittent
test with one event. The two coarse lobes were within tolerance in 147,
yet only 36 of those had both sides currently present. A plausible
historical direction alone is poor evidence that a speaker is still active.

The SDK can now corroborate a masked lobe with a fresh rise above a
strong energy floor and substantial earlier support while the other
lobe stays strong. Both must still be present. The live 60 s human
recording used the [received and direct reference](sdk-paper-motion-echo.md)
on both hosts. Reconstruction error was at most 3.73 × 10⁻⁹. Ignore
the runner's always-on probe score for speech.

| Steady reference | Baseline | Selected |
| --- | ---: | ---: |
| Equal-gain complete | 1,483 / 2,063 | 1,495 / 2,063 |
| −9 dB complete | 314 / 524 | 320 / 524 |
| All complete overlaps | 1,797 / 2,587 | 1,815 / 2,587 |
| Weaker received direction matched | 1,944 / 2,587 | 1,952 / 2,587 |
| Single audible, extra partner | 236 / 5,457 | 238 / 5,457 |
| Extra partner after recent stop | 59 / 441 | 61 / 441 |
| Missed onsets | 19 / 528 | 18 / 528 |
| All active complete | 6,366 / 8,044 | 6,382 / 8,044 |

There were no nominal −18 dB overlaps, 1,859 unresolved rows and 54
outputs on 4,317 quiet rows in each build. At −3 dB reference offset
the overlap score rose from 2,047 to 2,069 of 3,270. At +3 dB it rose
from 1,409 to 1,419 of 1,816, with 408 → 413 extra partners of 5,346.

**The gain did not transfer to fresh speech.** Offline CUDA replay at
10 Hz used 12 new synthetic layouts in two rooms, three new phrases with
the same Flite voices, fixed and moving receivers, distances of 1.60
and 2.05 m and nominal separations of 50–155°. The 84 eight-second
episodes include two singles and five relative levels per layout.
Complete overlaps stayed at 331/858, including 101/336 at −9 dB. The
weaker direct match count rose from 148 to 149 of 336. False partners
on partial overlaps rose from 65 to 66 of 2,078. True solo false partners stayed
at 1 of 1,235 and 658 unresolved windows were separate. The earlier
synthetic layouts went from 328 to 329 of 774 complete pairs. Another
earlier speech set improved from 733 to 739 of 1,403. These correlated
development windows do not establish transfer to new people.

## Conditions and reproduction

Use the [installed-candidate procedure](sdk-paper-candidate.md#how-to-read-the-measurements)
and the [development gates](../decisions/phase5-protocol.md). Each room
had two moving sources, one moving 16 kHz four-microphone array and its
own third-order native reflection worker. The adaptive 200 ms localizer
used receiver yaw, dynamic localization, peak contrast, coherence 0.98
and no WPE. Source labels stayed in scoring. Four Kit threads, main
CPU 2, worker CPUs 4, 6, 8 and 10, 60 Hz physics, one shared 640 × 480
RGB-D view and a disabled viewport were common to the main comparison.
The camera was a rendering load. No spatial registration to the sources
or controller was evaluated.

A complete set needs exactly two selected, unambiguous bearings, each
matched to a different source within 20°. The runner skips the first
`int(0.75 * hz)` observations for quality. Each room must reach 90%,
respond to both sources by 400 ms and have no error streak of 500 ms
or longer. Time from the scheduled tick after one second of startup.
Require clean monitoring, valid clocks, at least 98% of nominal rate,
scheduled readiness p95 within one period, SDK p95 at most 50 ms, no
delay over 100 ms, drift at most 100 ms and final backlog at most five
physics ticks. The lower rates are development choices. They do not
constitute the proposed 60 Hz formal experiment.

The original sources used seeds 11710 and 11711 and the fresh ones
621201 and 621202. Both loop six four-second sections with continuous
motion. The fresh ten-minute trials extend the same short signals.
They are not independent draws. Every completed recording reopened
and matched the trace. Each ten-minute recording spans 36,000 physics
ticks, 9.6 million samples per channel across 16 channels and 9,000
or 18,000 renders. No sample or observation clock errors were found.
The 78-tick isolation comparison changed one input, reset a different
room and checked unaffected rows against solo runs. The 32 trace arrays
and recorded receiver orientation matched across hosts at the matched
settings and before and after preflight. Initial episode identifiers
were normalized. Cross-rate checks compare common inputs separately.

On a prepared installation, use the archived `paced` folder with a
new label. The wrapper below takes the required host and project locks
once per launch. This command uses the tested fresh seeds. Replacing
`experiment.py` with `tools/validation/listener_scaling.py` selects
the original signals instead.

```sh
bash host.sh run30 experiment.py --out results/run30 \
  --envs 4 --seconds 600 --hz 30 --camera-hz 15 --camera-warmup-seconds 8 \
  --native --workers 4 --pin-workers --worker-cpus 4 6 8 10 --cpus 2 \
  --kit-threads 4 --disable-viewport --sources 2 --probe varied \
  --isolate --record --paced 1
```

The eLab1 collection is `build/validation/sdk-i-20261219` in the endurance
checkout. Its storage path is `~/outputs/ias-endurance-20261219` and
its archive ID is `audio-sdk-i-20261219-elab1`. Storage verified all
2,429 files by SHA-256. A fresh 22-file restore of the 24 s preflight
trial matched all 32 fields, 2,880 updates and 6,144,000 sample values
with the installed reader. The recorded orientation and warmup clocks
also matched. The eLab3 worker record is `~/projects/research-storage/audio/sdk-i-20261219`.
Use `COMMANDS.md`, `paced/RUNNER`, `selected/wheel.sha256`, the host
summary CSVs and `comparisons.log` in the eLab1 collection. The eLab3
record includes `base/results/focus2.csv`, `speechanalysis.log` in that
same folder, the paired speech CSVs and `selected/results/split2`.
Incomplete diagnostics, rejected prototypes, failed gates and excluded
measurements remain in place. Tests included 53 focused integration
checks, 69 installed CUDA batching checks and 15 scoring checks.

Keep the [freeze pending](../decisions/publication-roadmap.md). The live
consumer and reader work used separate builds. Repeat on new signals
and motion phases after integration. Check weak speech against recent
stops and single-source reflections, then repeat clean endurance with
the intended reader and camera workload. No reserved inputs, physical
recordings or formal evaluation were used.
