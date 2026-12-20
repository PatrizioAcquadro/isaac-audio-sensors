# G, H and I on fresh motion and overlapping speech

**December 19, 2026 · Development results**

The [subsequent recovery experiment](sdk-paper-recovery.md) obtained
clean ten-minute windows on both machines after two SDK changes.
The results below refer to the earlier build.

At **30 Hz observations and 15 Hz shared RGB-D**, both workstations
recovered **67,525/71,912 complete pairs (93.90%)** with the integrated
SDK. Only eLab3 (RTX 3090) had a clean ten-minute timing result.
External GPU activity invalidated all four RTX 4090 timings. The
[earlier two-host result](sdk-paper-endurance.md) used a different
build, repeated short signals and different motion. It cannot qualify
the integrated 4090 run.

We applied the [live consumer](sdk-paper-gaze.md) through `09c80a0`
and [independent readers](sdk-paper-readers.md) through `5896f73` to
`4e7fdb9` in an isolated checkout. This yielded `bf707bd`. Both hosts
installed the same wheel of `1ff694b`, which also refines weak speech
directions. The recording benchmark, reader comparison and live crop
example ran separately. No reserved partition or physical setup was used.

## Ten minutes of nonlooping probes

Each of two sources used 25 independent 24 s blocks with six spectral
and amplitude conditions per block. Seed 737802 and the source index
defined separate random streams. Motion seed 737801 shifted the phase
of the original receiver and source trajectories together by 0.178 rad.
The shapes and relative phases were retained. We checked the entire
orientation and direction schedule against regenerated poses.

The [same per-room quality and timing criteria](sdk-paper-endurance.md#conditions-and-reproduction)
apply. A complete pair requires exactly two unambiguous detections,
each within 20° of a different source. After the first 22 observations
each room must reach 90% with no error streak of 500 ms or more.
Both sources must first match by 400 ms from startup. Clean timing
requires valid clocks, at least 98% of nominal rate, p95 readiness
within one period, SDK p95 at most 50 ms, no readiness delay above
100 ms, drift at most 100 ms and at most five ticks of final backlog.

Four moving four-microphone arrays used third-order native
reflections, 60 Hz acquisition and synchronous WAV append. Each run
included eight seconds of camera preflight with stopped physics,
36,000 timed physics steps, 9,000 renders and 9.6 million samples per
channel on 16 channels. All passed the reset and isolation check.
The WAVs reopened without a sample or clock discrepancy. Both source
files, all 32 trace arrays and receiver orientation matched across
hosts and repeats after normalizing initial episode IDs.

| Room index | Complete after startup, out of 17,978 | Longest error in observations | First such start |
| --- | ---: | ---: | ---: |
| 0 | 16,808 | 12 | 222.17 s |
| 1 | 16,910 | 11 | 179.90 s |
| 2 | 16,889 | 14 | 584.83 s |
| 3 | 16,918 | 14 | 377.17 s |

Both bearings first matched at 200 ms in each room. The lowest room
score was 93.49%. Including startup gives 67,593/72,000. The two
longest errors lasted 467 ms, one observation short of failure. Every
one of their 28 windows had a single bearing. One occurred during the
high band and one during a chirp. The low band had the lowest overall
recovery at 10,231/12,000.

To isolate the effect of the speech change, CUDA replay on eLab3
used the captured PCM and orientation. The revised build reproduced
every live mask and complete-set decision. Replaying the integrated
baseline gave 67,489 complete pairs with the same longest gaps. The
revision gained 51 and lost 15. The net gain of 36 came from the low
band. A one-pair improvement in the high band offset one loss on
chirps. This comparison isolates the estimator from changes in input.

## Delivery with recording

The clean 3090 run reached 29.999 Hz with 1,064 monitor samples.
After the first second, 67,493 of 71,880 scheduled sets were correct.
The following deadlines use one 33.33 ms observation period. Each
late batch affects four rooms.

| Stage | p95 from schedule | Late batches out of 17,970 | Complete and on time |
| --- | ---: | ---: | ---: |
| Ready | 24.10 ms | 111 | 67,115 |
| Host copy | 25.13 ms | 123 | 67,070 |
| WAV append | 25.57 ms | 131 | 67,038 |

**93.26%** were correct through append on time. SDK p95 was 21.57 ms.
Readiness peaked at 88.44 ms and append at 91.82 ms. There were no
delays over 100 ms. Drift was 5.05 ms with one physics tick of final
backlog. Close took 2.57 ms. The stricter 16.67 ms physics budget
was exceeded at append on 24,043/35,940 steady ticks.

The longest late streak spanned 25 observations. At 494.73 s a
combined perception and RGB-D step took 71.70 ms. The next ticks
started up to 75.15 ms behind schedule. An 8.47 ms append at 494.80 s
added delay. The trace cannot separate perception from camera time
inside that step. Mean observation-tick costs in milliseconds were
2.08 for pose and step, 5.70 for acquisition, 12.64 for perception
and rendering, 0.97 for copy and 0.38 for append. A timing pass still
allows bursts of stale results. No background queue or disk durability
was measured.

| Excluded eLab1 attempt | WAV destination | External activity | Flagged process readings |
| --- | --- | --- | ---: |
| endurance | NVMe | Codex and RustDesk | 4 |
| repeat | NVMe | Codex | 1 |
| disk | DATA | Codex | 1 |
| disk2 | DATA | Codex | 5 |

To preserve the storage reserve, the second attempt saved only the
post-close trace on DATA. The last two used that drive for all files.
All exclusions apply to the entire timing window.

## How much did speech improve?

The earlier SDK often returned only one direction during a weak overlap.
In the 524 resolved −9 dB windows of the familiar speech test it missed
204 complete pairs. Only 17 misses already had two bearings. Directly
lowering a second-source threshold risks accepting echoes. We kept the
acceptance test and improved the angles of separated pairs using
[400 ms of yaw-aligned evidence](../topics/direction-estimation.md).
This corrected seven of those 17 misses. Averaging without alignment
was harmful. On two earlier speech sets, complete pairs fell from 292
to 260 of 774 and from 699 to 691 of 1,403 when yaw was unavailable.
The installed refinement skips missing or invalid yaw. With yaw off,
the original and revised score files matched byte for byte.

We compared the integrated baseline `bf707bd` with `1ff694b`. The
60 s live runs on the 4090 used 60/30 Hz and the same mixture of
recorded human speech. As in the [earlier experiment](sdk-paper-endurance.md),
we scored received activity using wet, direct and noise components.
Only the scorer used them. The original always-on benchmark score is
inappropriate during speech pauses. The GPU monitor detected Codex
graphics during the revised live speech run. Exclude its timing.
An independent CUDA replay on eLab3 reproduced the overlap totals.

| Live speech | Baseline | Revised |
| --- | ---: | ---: |
| Complete overlap sets | 1,815 / 2,587 | 1,852 / 2,587 |
| Complete −9 dB sets | 320 / 524 | 327 / 524 |
| Weaker direction matched at −9 dB | 360 / 524 | 365 / 524 |
| False partners with one voice | 238 / 5,457 | 238 / 5,457 |
| False partners shortly after a stop | 61 / 441 | 61 / 441 |
| Output during silence | 54 / 4,317 | 54 / 4,317 |
| Missed active intervals | 18 / 528 | 19 / 528 |

There were 38 new complete overlaps and one loss. In room index 3 at
tick 2,842 a voice 1.7 dB above the reference floor lost its sole
match in a ten-tick interval. Its error rose from 16.9° to 21.2°.
The gate stayed at 20°. Another 1,859 windows were unresolved.
Shifting the activity floor by −3 and +3 dB gave 2,069 → 2,113 of
3,270 and 1,419 → 1,446 of 1,816 complete pairs. The corresponding
false partner counts held at 111 and 413.

### New speech layouts

The new CUDA replay used 126 eight-second synthetic clips at 10 Hz
across 18 layouts with four Flite voices, new phrases, two rooms,
three distances from 1.55 to 2.20 m and separations of 55–160°.
Each layout had two solo controls and five levels of overlap. The
receivers were fixed or turning, with moving sources in the largest
turns. These clips were held out of development screening. The older
three sets helped choose the averaging window. The rows below give
complete pairs on resolved overlaps after startup.

| Speech set | All levels, before → after | −9 dB, before → after |
| --- | ---: | ---: |
| New layouts | 683 → 740 / 2,077 | 115 → 121 / 464 |
| Earlier I layouts | 331 → 364 / 858 | 101 → 112 / 336 |
| Earlier D layouts | 329 → 358 / 774 | 105 → 115 / 298 |
| Earlier challenge | 739 → 757 / 1,403 | 228 → 234 / 411 |

On the new clips, 59 sets improved and two regressed. For −6, −9,
−12 and −15 dB combined, complete pairs rose from 375 to 401 of 1,381
and matches to the quieter direct signal rose from 564 to 577. At
−15 dB both builds recovered only 12 of 58 complete pairs. In 953 of
1,381 attenuated windows fewer than two directions were returned, so
angle refinement could not fix them.

False partners stayed at 85/2,243 during single-voice portions of the
two-voice clips and 3/1,807 in the solo controls. In a separate set of
single-source echoes delayed by 73–222 ms they held at 11/5,600.
All 39,840 CUDA clip windows returned the same number of directions
across builds, including startup and unresolved windows. Masks also
matched at every endpoint in the three 60 Hz replays and in the live
speech comparison. Substantial misses and false detections remain.
The windows are correlated. The new clips used synthetic speakers.

## Integrated consumer and readers

On eLab3, replay matched all 1,134 live rover polls on each build,
including empty rows and both estimators. In the separate two-head
crop example (seed 735019), all four runs per build were clean. On
the revised wheel, taking the latest estimate selected exactly the
active centers on 42/413 active views under normal load and 32/413
with stalls. Baseline scores were 43 and 35. Waiting for a synchronous
estimate gave 248/413 in both conditions on both builds. The revised
eight-second normal runs took 9.37 s for latest and 9.56 s for
synchronous delivery. This single block shows a consumer delay
problem on the 3090. The 30/15 benchmark does not establish real-time
crop delivery.

## Reproduction and limits

The eLab1 staging folder is `build/validation/sdk-ghi-20261219`
in the integration checkout. See `COMMANDS.md` there for the
per-host lock wrapper, launch lines and comparisons. The live trial
from the staged `selected` directory on a prepared host is

```sh
bash go.sh endurance 600 737801 737802
```

Use a new output name for a repeat. `selected/experiment.py` parses
seeds only in the parent process. The first eLab1 short launch
failed when a worker tried to parse them again. The failed log,
original wrapper, unsuccessful phrase generation and diagnostic
attempts remain with the evidence. The corrected short runs used
motion and signal seeds 737701 and 737702. Both builds passed quality
and timing on both hosts. The revised build lost two net complete
pairs on this short control (2,617 → 2,615 of 2,792).

The native eLab3 record is `~/projects/research-storage/audio/sdk-ghi-20261219`.
Use `checks.log`, `full.log`, `burst.log`, each build's
`results/replay-long.log`, `rover-audit.log` and `gaze-score.log`.
The eLab1 archives on eLab3 are `audio-sdk-ghi-20261219-elab1`,
`audio-sdk-ghi-trace-20261219-elab1` and `audio-sdk-ghi-disk-20261219-elab1`.
The trace batch supplies `selected/results/repeat/paced0/trace.npz`.
The 2,335 files passed SHA-256 verification. A separate restore of
23 files from the short run matched all 32 fields, 2,880 updates
and 6,144,000 sample values. Worker copies are retained.

The integrated tree passed 84 focused checks. The final bearing
change passed 44 localization checks and 70 CUDA batching checks.
Keep the [freeze pending](../decisions/publication-roadmap.md).
Repeat the 4090 timing in a quiet desktop window, separate renderer
and perception timing at stalls, and target the missed second
detection on new speech while retaining partial-voice and echo
controls. No evidence here supports deployment on physical microphones.
