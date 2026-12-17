# Turning arrays, delayed echoes and speech pauses

**December 17, 2026 · Development before Phase 5 · eLab1 RTX 4090**

A moving four-microphone array recovered **1,764 of 2,587 live simulated
speech pairs (68.2%)**, up from 1,673. Just after one voice dropped out,
false partners fell from 79 to 59. The quieter received direction matched
60 more times overall. **Speech still fails the original reliability
criteria.** Keep this adaptive profile experimental. No reserved
evaluation material, second workstation or physical room was used.

## What changed

Compare the [previous speech build](sdk-paper-speech.md) at `d2fc7d1`
with `7bb0206`. Both see mixture PCM and microphone geometry. The primary
comparison also supplies receiver orientation to both. Only the scorer
knows the components, gains, trajectories of the emitters and number of
active sources. The optional [yaw input](../topics/isaac-lab-integration.md#compensating-for-array-rotation)
already adjusted sustained single tones in Lab. The new
[Core and CUDA checks](../topics/direction-estimation.md#adaptive-localization)
also align intermittent evidence, predict a long reflection and check
the quieter direction for recent support.

- **Turns.** A still speaker can cross the 15° voting neighborhood
  during a 656 ms history. Aligning votes and steering the lookback
  beams into their original frames alone gained 40 pairs and lost none
  on the original replay. On earlier live PCM this gained 93 and lost
  16, but false partners during pauses rose from 259 to 268.
- **Pauses.** Uniformly tightening current support reduced those errors
  to 226 in a later variant but lost 29 previously correct replay pairs,
  including two at −9 dB. Require extra support only when steering
  actually changes grid bins. Use the fading direction's own history
  to protect short masks. A regression test caught a new arrival after
  silence being treated as a pause. Requiring preceding activity fixed it.
- **Long copies.** The previous 64 ms lookback misses older reflections.
  Pressure alone can be periodic even in background noise. Require
  opposing evidence in spatial differences and predict one delayed
  multichannel copy over 64–240 ms. A veto on suspect splits reduced
  false partners but cost 19 complete sets on the two-voice copy test.
  Separate scalar predictions reached 1,297/2,806. The full four-channel
  prediction with the selected pause rule reached 1,368.

## Paired replay

The original [291 development clips](sdk-paper-speech.md#replaying-the-original-mixtures)
have 23,280 endpoints at 10 Hz. All previously reported fields reproduced
exactly with yaw disabled. For the pose comparison, expand receiver yaw
at each acquisition by the valid PCM count. Existing simultaneous
speech references all occur after the first seven endpoints. Preserve
the maximum microphone power test over the last 100 ms for both direct
and total sound above measured noise. Keep wet-only references unresolved.
A complete set requires one-to-one assignment within 20° and no extras.
Gains and losses compare identical endpoints. Repeated excerpts and
overlapping histories make these observations correlated.

| Emitted gain | Pairs | Complete before → after | Gained / lost | Attenuated voice matched |
| --- | ---: | ---: | ---: | ---: |
| Equal | 925 | 588 → 616 | 29 / 1 | — |
| −9 dB | 156 | 77 → 85 | 8 / 0 | 91 → 94 |
| −12 dB | 606 | 227 → 241 | 14 / 0 | 266 → 278 |
| −15 dB | 471 | 142 → 147 | 5 / 0 | 163 → 167 |
| −18 dB | 361 | 81 → 82 | 2 / 1 | 96 → 96 |
| −21 dB | 127 | 12 → 13 | 1 / 0 | 13 → 14 |
| **Overall** | **2,646** | **1,127 → 1,184** | **59 / 2** | |

The [earlier broadband build](sdk-paper-dual.md#check-against-different-sounds)
had 877 complete pairs. The new result is 44.75%. With receiver yaw,
misses fell from 1,632 to 1,574 and extras from 221 to 207. Hits on the weaker received voice rose from
1,346 to 1,379. At a −3 dB scoring floor, complete sets rose from
1,266 to 1,330 of 3,323. At +3 dB they rose from 927 to 975 of 1,914.
In the original one-audible-voice mixtures, multi-direction responses
rose from 81 to 82 of 1,824 (seven added, six removed). Exact sets fell
from 1,572 to 1,571. Isolated-source sets improved from 3,790 to 3,793
of 4,229. Quiet detections stayed at 42 of 8,040. Multi-direction
responses on 1,678 unresolved windows fell from 285 to 275.

With orientation disabled on both sides, the original set improved
from 1,127 to 1,146 (21 gains and two losses). At −9 dB the change
was 77 → 80. The weaker received voice matched 1,353 times. On the
updated build alone, enabling receiver yaw gained 40 pairs and lost
two. Matched angular p95 on the main comparison was 13.90° → 13.89°,
or 22.47° → 20.64° including assignments beyond 20°.

## Other rooms and motion

Both [earlier reader sets](sdk-paper-speech.md#new-voices-rooms-and-motion)
now count as development material. With the three recorded readers,
complete pairs rose from 666 to 700 of 1,055 (36 gains, two losses).
In the reader/Flite rooms they rose from 674 to 727 of 1,403 (55 gains,
two losses). At −9 dB the respective gains were 17 and 19 without a
loss. False partners during one-voice intervals fell from 71 to 68 of
1,905 and from 88 to 74 of 1,682. With joint source and receiver motion
in the second set, the update gained 28 pairs and lost one, reaching
185 of 434. Angular alignment does not compensate for translation or
predict independent motion of the speakers.

### Additional challenge after selection

With the estimator fixed, generate three new phrases with FFmpeg
Flite voices kal16, slt and rms. Use an eight-second scene, two
staggered six-second excerpts, 413 ms inserted pauses and independent
−65 dBFS measurement noise. Render direct and third-order native paths
in rooms of 7.6 × 7.2 × 3.35 m and 6.4 × 4.8 × 2.85 m with absorption
0.22 and 0.53. Distances are 1.20 and 2.05 m. Use static scenes,
±71° yaw or ±113° yaw with ±25° source motion. These are 12 repeated
development layouts, each with two solo and five mixture renders.

- Complete pairs rose from 350 to 379 of 963 (30 gains, one loss).
  Equal gain improved from 199 to 216 of 464. At −9 dB it was 110 to
  120 of 351 with no losses. At −15 dB it was 31 to 33 of 118 and at
  −18 dB it stayed at 10/30. No −21 dB pair cleared the reference floor.
- Joint motion reached only 84/318, up from 71. Weaker received hits
  rose from 484 to 505 overall. One-audible-voice false partners fell
  from 117 to 110 of 2,052, but misses rose from 157 to 161.
  Exact solo results stayed at 1,130/1,220.

## Delayed reflections

The first stress test mixes the opposite microphone into each channel
at a fixed delay. It copies the microphone noise as well. Keep every
steady window including quiet periods, with 1,752 per row. The 90 ms
case uses the earlier reader/Flite solos. The other long delays use
the three-reader solos. Each multi-direction response is a false pair.

| Delay and level | False pairs before → after | Added / removed |
| --- | ---: | ---: |
| 73 ms, −9 dB | 186 → 0 | 0 / 186 |
| 90 ms, −12 dB | 321 → 11 | 6 / 316 |
| 112 ms, −12 dB | 400 → 1 | 0 / 399 |
| 145 ms, −9 dB | 537 → 6 | 4 / 535 |
| 183 ms, −12 dB | 409 → 1 | 0 / 408 |
| 222 ms, −12 dB | 394 → 5 | 1 / 390 |

The shorter 7, 25 and 55 ms cases changed from 21, 9 and 65 to
16, 10 and 57. In the separate synthetic solo collection, no extra
copy, 16 ms and 32 ms gave 53, 57 and 53 false pairs, down from 65,
65 and 56 over 10,512 windows each. Copying an entire two-speaker
mixture at 91 ms (−12 dB) or 161 ms (−9 dB) left the original direct
and wet scoring masks fixed. Complete pairs rose from 819 to 1,368 of
2,806 (591 gains and 42 losses). The −9 dB voice condition improved
from 247 to 423 of 822. False partners fell from 1,145 to 173 of 3,364.

A harder simulation added a separately steered, filtered copy of just
one reader **before** independent −65 dBFS microphone noise. Twelve scenes
use static or rotating receivers. The four coupled angle/delay settings
were 68°/83.38 ms, 103°/121.54 ms, 137°/164.91 ms and 169°/208.27 ms,
alternating −9 and −12 dB. They cannot isolate angle from delay or
level. This is one image path with fractional delays, without a full
room response. These cases informed pause selection.

- With a single reader, false pairs fell from 418 to 184 of 876.
  Exact sets rose from 400 to 628 (232 gains, four losses).
- With another reader 114° away, complete pairs improved from 292 to
  320 of 500 at equal gain, 208 to 272 of 450 at −9 dB and 131 to
  198 of 421 at −15 dB. At −9 dB there were 65 gains and one loss.
- With the reflection removed, the respective changes were 403 → 406,
  346 → 348 and 282 → 289. The solo control kept one false pair.

The simple copy test overstates rejection. We have no guarantee for
multiple reflections, same-direction returns or delays beyond 240 ms.

## Live simulation

Repeat the [four-room protocol](sdk-paper-speech.md) with the same
microphones, native third-order propagation, one shared 30 Hz RGB-D
camera, 60 Hz reads and float recording for 60 s. Match the new live
trials to the archived clean earlier runs on the same RTX 4090. All
four-channel waveforms, acquisition clocks, activity decisions, true
directions and probe files matched exactly. The sum of isolated renders
and noise reproduced the two-voice input within 3.73 × 10⁻⁹ peak absolute
difference. Only the scorer reads those renders.

| After 45 startup ticks | Windows | Complete before → after | Gained / lost | Misses | Extras |
| --- | ---: | ---: | ---: | ---: | ---: |
| Equal-gain overlap | 2,063 | 1,397 → 1,469 | 89 / 17 | 708 → 637 | 96 → 80 |
| −9 dB overlap | 524 | 276 → 295 | 21 / 2 | 273 → 255 | 29 → 27 |
| All overlap | 2,587 | 1,673 → 1,764 | 110 / 19 | 981 → 892 | 125 → 107 |
| One voice audible in mixture | 5,457 | 4,547 → 4,570 | 44 / 21 | 654 → 655 | 372 → 349 |
| Combined active | 8,044 | 6,220 → 6,334 | 154 / 40 | 1,635 → 1,547 | 497 → 456 |
| Isolated speech | 4,444 | 3,758 → 3,758 | 2 / 2 | 672 → 672 | 82 → 82 |

The attenuated −9 dB voice matched 349 times, up from 343. No −18 dB
pair cleared the nominal floor. Across all overlaps the weaker received
voice matched 1,921 times, up from 1,861 (77 gains and 17 losses).
Overlap angular p95 was 14.60° → 14.22° on matched directions or
16.83° → 16.00° including assignments outside 20°. With a −3 dB
scoring floor the pair result was 1,899 → 2,014 of 3,270. With +3 dB
it was 1,324 → 1,394 of 1,816.

### What happened in pauses

Define a false partner as two or more reported directions with just
one direct reference and no unresolved source. These fell from 259 to
235 of 5,457 (21 appeared and 45 disappeared). This recovers part of
the [earlier increase](sdk-paper-speech.md), which started at 208.

- In 441 windows where the missing voice was directly audible on at
  least one of the previous six ticks, false partners fell from 79 to
  59 (three added, 23 removed). Elsewhere they fell from 180 to 176.
- In a separate subset where both direct and wet power of the other
  voice were effectively zero, false partners rose from 15 to 16 of
  2,001 (five added and four removed). On isolated speech they stayed
  at 15 of 4,444 (two added and two removed).
- The 4,317 quiet windows still had 54 detections. Among 1,859
  unresolved windows, multi-direction outputs rose from 427 to 434.
  A missing direct reference alone cannot prove an echo.

With startup, active complete sets rose from 6,236 to 6,350 of 8,060.
Isolated speech stayed at 3,774/4,460. After startup the weakest rooms
reached 77.4% and 83.4%. Maximum active gaps were 17 and 13 ticks.
The updated mixture missed 20 of 528 onsets and isolated speech missed
six of 238, unchanged. Every detected onset was within 400 ms. Unanswered intervals
remain failures. The original continuous scorer requires directions even
in pauses. It rose from 2,266 to 2,366 of 14,220 on the mixture and
from 4,117 to 4,118 on isolated speech. Neither run meets the 90% per
room, gap below 500 ms and every-onset requirements together.

### Continuous controls and delivery

| Control | Complete of 14,220 | Gained / lost | Worst room | Longest gap |
| --- | ---: | ---: | ---: | ---: |
| Changing pair | 13,132 → 13,208 | 94 / 18 | 92.3% | 23 ticks |
| Broadband pair | 13,743 → 13,742 | 0 / 1 | 96.1% | 15 ticks |
| One changing sound | 13,959 → 13,963 | 5 / 1 | 97.9% | 10 ticks |

All three passed the original controls. Including startup they reached
13,344, 13,878 and 14,099 of 14,400. The lost broadband pair was at
tick 3,427 in zero-based room 3. Replaying the same input without echo
prediction restored 235° and 330° in place of a singleton at 325°.
Disabling just the tone correction or motion alignment kept the loss.

Apply the [original delivery checks](sdk-paper-speech.md#continuous-controls-and-delivery)
after the first 60 ticks. Keep scheduled p95 within 16.67 ms, SDK p95
within 50 ms, at least 58.8 Hz, no scheduled delay above 100 ms,
final backlog at most five ticks and drift at most 100 ms. Full p95
includes copies and writing.

| Clean run | Scheduled p95, ms before → after | Full p95, ms before → after | Updated SDK p95, ms | Joint result |
| --- | ---: | ---: | ---: | --- |
| Speech mixture | 15.26 → 15.15 | 16.23 → 16.06 | 13.06 | Quality failed |
| Isolated speech | 14.52 → 13.94 | 15.48 → 14.79 | 12.08 | Quality failed |
| Changing pair | 14.83 → 15.15 | 15.72 → 16.15 | 13.13 | Passed |
| Broadband pair | 15.09 → 15.22 | 15.97 → 16.12 | 13.17 | Passed |
| One changing sound | 14.01 → 14.43 | 14.88 → 15.35 | 12.37 | Passed |

All five clean final trials ran at 59.98–59.99 Hz with zero ending
backlog. Each delivered 1,800 valid camera frames. None lost audio,
missed an acquisition or truncated observations. Each matched all four
solo isolation checks, with maximum bearing difference below 0.00004°.
These one-minute trials do not establish sustained capacity.

Keep the failures in the evidence. The first full-history matrix fit took
5.91 ms alone in the four-row CUDA benchmark. Its live trial had external
GPU activity and 3,180 scheduled delays above 100 ms. Accumulating the
same fit over 256-sample blocks reduced that benchmark to 0.70 ms in
double precision and 0.20 ms in single precision. An intermediate build
had external activity on speech, one clean broadband delay of 100.26 ms
and a clean single-source p95 of 90.56 ms. Its isolated speech and
changing pair passed timing. The first final isolated speech run had
external activity. The clean repeat reproduced its scores exactly.

## Verification and reuse

The [scalar regression tests](../../../tests/integration/test_sparse_localization.py)
cover turning through the wrap, a gap between pose samples, a stopped
voice, a delayed wave and periodic microphone noise. The project check
passed 688 unit, 460 integration and 56 release tests. The targeted
[Isaac Lab tests](../../../tests/isaac/test_batched_audio.py), geometry
effects and fault suites passed 83 tests on the 4090.

Compare scalar Core against Lab CUDA on every changed count across
the original, reader, reader/Flite and image-path replays. All 1,044
counts agreed. After unordered matching, 1,043 windows agreed within
0.001°. The remaining singleton differed by 14.18°. Removing the
separate Lab-only continuous-tone adjustment reproduced Core's 188.67°
instead of 174.49° on that window. Replaying both live speech recordings
in packed CUDA batches reproduced every count, hit, miss and extra on
both builds. Some floating-point angles differed.

The local evidence is `build/validation/sdk-follow-20261217`. The eLab1
storage receipt `audio-sdk-follow-20261217-elab1` covers 3,199 files
at the project home on eLab3. A restored speech trace reproduced the
recorded PCM and all 14,400 scores against the earlier references. See
`REPORT.md` for the file map and `COMMANDS.md` for inputs, isolated
rerenders and the scoring-only workflow. From the project root at
`7bb0206`, use a new sibling for replication on eLab1.

```bash
D=build/validation/sdk-follow-20261217
OPENBLAS_NUM_THREADS=1 make check
bash "$D/reproduce.sh" sdk-follow-recheck
```

The next development test should separate a genuinely stopped voice
from a weak return in the presence of several moving image paths.
Measure onset failures and false partners together before considering
formal evaluation.
