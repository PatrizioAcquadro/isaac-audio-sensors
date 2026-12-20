# Recovering second directions and tracing delivery stalls

**December 19, 2026 · Integrated SDK development**

**Both hosts passed ten minutes at 30 Hz localization with a shared
15 Hz RGB-D camera and synchronous recording.** Both produced 68,874
complete pairs in 71,912 room observations (95.78%). The worst room
reached 95.54%. Both sources first matched at 200 ms in every room.
The longest error streak was 433 ms. The RTX 3090 still delivered
some batches late. Speech improved slightly, with no observed increase
in false partners on the tested controls.

The [previous integrated checkout](sdk-paper-ghi.md) at `0566073`
contained the executable code of `1ff694b`. We kept the branch
`PatrizioAcquadro/audio-ghi-integration`, changed the SDK in `4a30fd3`
and `feabdfe`, and installed the same final wheel on both machines.
All results here are development measurements. The gaze application
ran separately in earlier work. This trial does not establish physical
accuracy, performance with a concurrent consumer, or readiness to freeze.

## What changed on identical inputs

We replayed the final 600 s recording through three installed builds on
the RTX 3090 using its captured PCM and receiver orientation. The final
replay reproduced every live detection mask and complete-pair decision.
Only live runs measure delivery.

| SDK | Complete pairs out of 71,912 | Single directions | Longest gap by room in 30 Hz ticks |
| --- | ---: | ---: | --- |
| Integrated baseline | 67,484 | 2,344 | 12, 13, 17, 13 |
| Recover simultaneous evidence | 67,976 | 1,839 | 12, 13, 17, 13 |
| Also refine accepted angles | **68,874** | **1,839** | **9, 7, 10, 13** |

The [first change](../topics/direction-estimation.md) recovers a second
bearing when the opposite beam masks a rise. It checks independent rises
and repeated evidence for both directions, aligned with valid yaw. A
stopped or alternating source should fail the recent overlap checks.
Of 505 added directions, 492 completed the pair. The other 13 still
missed the angle criterion. No previously complete pairs were lost in
this step. The two-source workload cannot test false partners during
pauses. We measured those separately below.

The first clean 600 s pair of runs, using this change alone, **failed
quality on both hosts**. The two hosts matched on all 35 fields.
They recovered 67,902/71,912 pairs (94.42%), up from 67,402 on baseline
replay. Gaps lasted 32, 16, 8 and 30 ticks. At 462.10 s in room 0,
a 32-tick gap began during the 300–2,200 Hz segment. Four observations
had one direction, 27 had two that failed the joint angle
criterion, and one had three.
At 462.63 s the true pair was near 315° and 32°. The SDK returned
295° and 20°, placing one just outside tolerance. Other estimates
jumped between lobes. The [earlier matched bandwidth and motion test](sdk-paper-endurance.md#matched-bandwidth-and-motion)
also found that the effect of bandwidth varied with motion and geometry.

Giving the two waves equal fitted power left a 31-tick gap. Instead,
`feabdfe` averages nearby, nearly tied fits after a pair passes the
existing independent-wave checks. It aligns unordered angles across zero
and preserves the separation limit. We chose the neighborhood on this
failed input. Replay fixed 1,033 sets and lost 68, leaving 68,867 correct
and a 12-tick maximum gap. We retained the failed runs and used new
signals and motion for the final live test.

On the final input this angle step corrected 954 sets and lost 56.
Counts stayed fixed. Across both changes, the low band improved from
10,233 to 11,010 of 12,000. The longest remaining gap began at 274.0 s
in room 3, in the 1,200–5,000 Hz segment. Eleven of its 13 observations
still lacked a second direction.

## Speech, stops and solo controls

On the familiar 60 s human speech mixture, 197 of the baseline's 524
resolved −9 dB windows lacked a complete pair. The internal candidate
angles could match both speakers in 143 of the 185 misses that reached
the diagnostic check. Relaxing the test to accept clear sparse peaks
with sufficient accumulated rises would also admit 1,518 false partners
on resolved single-voice windows. We rejected that rule.

The installed 4090 runs used 60 Hz observations and 30 Hz RGB-D.
PCM, poses, truth, activity and sample counts matched the earlier run.
Wet, direct and noise components defined the scoring reference only.
All eight new detections completed true overlaps. At tick 428 in room 3,
the old 31.9° singleton became 34.6° and 181.1° for sources at 35.9°
and 187.5°. No count decreased. This speech workload includes pauses
and does not qualify for the continuous two-source claim.

| Human speech measure | Integrated baseline | Final SDK |
| --- | ---: | ---: |
| Complete overlaps | 1,852 / 2,587 | 1,860 / 2,587 |
| Complete overlaps at −9 dB | 327 / 524 | 331 / 524 |
| Weaker direct signal matched at −9 dB | 365 / 524 | 365 / 524 |
| False partners with one active voice | 238 / 5,457 | 238 / 5,457 |
| False partners shortly after a stop | 61 / 441 | 61 / 441 |
| Output during silence | 54 / 4,317 | 54 / 4,317 |
| Missed active intervals | 19 / 528 | 19 / 528 |

The weaker direct match count across all overlaps rose from 1,976 to
1,980. The extra complete sets at −9 dB did not improve that subset's
weaker match count. Moving the reference floor by −3 or +3 dB left the
respective false-partner counts unchanged at 111 and 413. At +3 dB
two new detections fell outside resolved scoring.

We also used 168 fresh eight-second synthetic speech clips at 10 Hz.
Four new Flite utterances spanned 24 layouts in two rooms, three motion
conditions, distances of 1.45–2.15 m and separations of 60–150°. Each
layout had two solo controls and five relative levels with pauses.
The native acoustic renderer produced the input and the GPU ran the SDK.

| Fresh speech measure | Integrated baseline | Final SDK |
| --- | ---: | ---: |
| Complete overlaps | 1,260 / 3,001 | 1,267 / 3,001 |
| Complete overlaps from −6 to −15 dB | 744 / 2,012 | 749 / 2,012 |
| Weaker direct signal matched in those windows | 938 / 2,012 | 942 / 2,012 |
| False partners in one-voice portions of mixtures | 117 / 2,773 | 117 / 2,773 |
| False partners in solo clips | 1 / 2,478 | 1 / 2,478 |
| Output during silence | 69 / 2,191 | 69 / 2,191 |

The attenuated gains came at −6 dB (four) and −12 dB (one). The
−9 dB and −15 dB totals stayed at 240/697 and 30/81. In 1,247/2,012
attenuated windows the SDK still returned fewer than two directions.
The extra angle refinement did not change these scores.

The 672 additional stop, long-return and echo controls retained the
same counts across all 53,760 observations. Earlier speech sets changed
from 740 to 746 of 2,077 (GHI), 364 to 368 of 858 (I), 358 to 358 of
774 (D) and 757 to 759 of 1,403 (challenge), without more resolved
single-voice partners. Two added detections across these sets fell in
unresolved or startup windows. Counts describe correlated development
observations. They do not guarantee the same false-partner rate on new
voices or rooms.

## Delivery from scheduled tick through recording

The [existing criteria](sdk-paper-endurance.md#conditions-and-reproduction)
apply. A complete set has exactly two unambiguous bearings, each within
20° of a different source. Each room must reach 90% after the first
22 observations, detect both sources by 400 ms from startup and keep
all gaps below 500 ms. Timing starts after the first second. A clean
pass requires valid clocks, at least 98% of nominal rate, p95 readiness
within 33.33 ms, SDK p95 at most 50 ms, no readiness delay over 100 ms,
final drift at most 100 ms and at most five physics ticks of backlog.

| Final live run | eLab1 · RTX 4090 | eLab3 · RTX 3090 |
| --- | ---: | ---: |
| Quality and timing | Pass | Pass |
| GPU samples with no external flags | 1,104 | 1,061 |
| Observations per second | 29.999 | 29.999 |
| SDK p95 | 13.79 ms | 21.86 ms |
| Ready p95 / maximum | 15.75 / 29.25 ms | 24.33 / 49.96 ms |
| Copied p95 | 16.37 ms | 25.41 ms |
| WAV append p95 / maximum from schedule | 16.64 / 30.61 ms | 25.84 / 51.35 ms |
| Late batches at ready / copy / append | 0 / 0 / 0 | 29 / 41 / 48 |
| Longest late readiness streak | 0 | 9 |
| Correct sets ready by deadline | 68,842 | 68,728 |
| Correct sets appended by deadline | 68,842 (95.77%) | 68,652 (95.51%) |
| Final drift / backlog | 2.70 ms / 0 ticks | 0.93 ms / 1 tick |
| WAV close outside timed loop | 314.04 ms | 19.34 ms |

There were 17,970 timed batches, each containing four rooms, or
71,880 eligible sets per host. The earlier quality window explains
the larger denominator of 71,912. Append measures the synchronous
writer call. Durability on disk was not timed. The stricter 16.67 ms
physics budget through append was exceeded on 882 and 26,872 of
35,940 ticks respectively.

### Where the 3090 stalled

We added wall, thread and process clocks to the staged runner around
motion, acquisition, perception submission, the shared camera, final
GPU wait, copy and append. We also split out the Kit RTX update and
annotator read. The extra clock calls remained inside the measurement.

* The [previous run](sdk-paper-ghi.md) had a 25-observation burst at
  494.73 s. Another clean run on its original inputs had 39 late batches
  including 25 in a row starting at 158.40 s. The camera took 69.90 ms
  with 6.28 ms of main-thread CPU. Acquisition took 5.78 ms, perception
  submission 2.69 ms and final synchronization 0.06 ms. No Python garbage
  collection overlapped this spike.
* On the first fresh input at 512.27 s, a 69.29 ms camera call included
  **67.04 ms in the Kit RTX update** against a 10.91 ms median. Its main
  thread used 3.44 ms of CPU. Reading the annotator took 0.93 ms. This
  started 23 consecutive late batches out of 42 total. Ready p95 was
  24.18 ms and the maximum was 85.09 ms. The call can wait for shared
  GPU work. Its elapsed time does not identify the driver or a specific
  GPU kernel as the cause.
* A separate 48 s cold control had a 47.89 ms RTX update with 43.85 ms
  of main-thread CPU. Even after preflight the first final render took
  52.36 ms in Kit, inside the excluded first second. Cold startup and
  the later waits have different CPU signatures.
* On the final input the longest steady Kit update was 16.90 ms.
  The nine-batch burst at 419.47 s followed slower submission and copy.
  The first late batch started 8.85 ms behind schedule, spent 13.56 ms
  in acquisition and 12.90 ms in the camera. An 8.51 ms append two
  physics ticks later prolonged the delay. Mean work through append was
  15.60 ms per 16.67 ms tick, leaving little room to catch up.

The earlier 4090 clean timing **failed** for a separate reason. At
192.97 and 408.52 s synchronous append on DATA took 113.86 and
118.33 ms. Four readiness delays exceeded 100 ms, peaking at 123.48 ms.
The final 4090 used the same volume. No scheduling or writer change
was made, so the clean pass does not establish that stalls are fixed.

## Reproduction and retained evidence

Both machines used four moving planar four-microphone arrays, third-order
native reflections, two sources per room, 60 Hz acquisition, four pinned
workers, eight seconds of camera preflight and 9,000 shared RGB-D frames.
Each source used its own stream of 25 nonlooping 24 s blocks. Independent
random phases shifted each room's receiver and source trajectories
together. The 24 s installation check used motion and signal seeds
840711 and 840712. The failed ten-minute pair used 840811 and 840812.
The final pair used **941011 and 941012**. Each host passed isolation,
sample clocks and WAV readback for 9.6 million samples per channel.
All 32 trace arrays, receiver orientation and both probe WAVs matched
across hosts after normalizing the initial episode ID. The final signals,
PCM, orientation and ground truth differed from both earlier inputs.

Use the archived `COMMANDS.md` and a writable copy of `centered`. Run
`bash measure.sh NEW 600 941011 941012` with a new label on each lab host.
The launcher acquires the host reservations and project lock. The final
source passed 46 sparse localization and 70 CUDA checks.
The installed builds ran the recorded and live workloads.

The clean final runs are `centered/results/quietc` on eLab1 and
`centered/results/verify` on eLab3. Keep the five eLab1 exclusions.
The monitor flagged Xorg in `verify` (3 readings), RustDesk, Codex and
Xorg in `verifyb` (9), Codex in `verifyc` (3) and `quiet` (12), and
Codex and Xorg in `quietb` (3). All matched the 35 comparison fields.
External compute or at least 5% external graphics utilization invalidated
the entire window. We repeated only externally flagged windows.

The eLab3 project store holds the native `sdk-recovery-20261219` runs and
the eLab1 collection `audio-sdk-recovery-20261219-elab1`. Use the
`validated` summaries for the final SDK. The earlier `final` summaries
belong to the failed pair in `selected/results/endurance`. Replay logs
`replay-long` and `replay-next` cover the first and final inputs.
We verified 2,936 files by SHA-256. One staged input WAV from
`quietb` differed from its source. We retained that copy separately,
retransferred it and verified the archive. Restoring the full clean
4090 trial reproduced 32 fields, 72,000 updates and 153.6 million
sample values with no differences. The worker copies remain in place.

**Next tests.** Target the weak single-bearing windows with new voices
and stopped-speaker controls. On the 3090, use a synchronized GPU
timeline around the camera update and native acquisition to separate
waiting from execution. Verify any scheduling change against unchanged
camera freshness, audio and recording requirements. Keep the freeze
pending.
