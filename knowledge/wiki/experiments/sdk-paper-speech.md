# Two intermittent voices in moving, reflective rooms

**December 17, 2026 · Development before Phase 5 · eLab1 RTX 4090**

The adaptive four-microphone estimator recovered **1,127 of 2,646
speech pairs (42.59%)** on the [original replay](sdk-paper-dual.md#check-against-different-sounds),
up from 877 (33.14%). On a live simulation with recorded voices it
recovered **1,673 of 2,587 pairs (64.67%)**, up from 1,576 (60.92%).
When just one voice was directly audible in the same live mixture, 50
fewer sets were correct. **Neither speech run met the reliability criteria.**
Keep this profile experimental for intermittent overlap.

The [subsequent motion and echo study](sdk-paper-motion-echo.md)
uses this result as its baseline. It separates recent stops from
complete silence and tests delayed images before microphone noise.

## Why a direction disappears

At baseline, 1,673 of 1,769 incomplete pairs returned a single direction.
In 1,567 of those cases it matched one of the voices. Another 94 returned
two directions with at least one error. One returned no direction and one
returned three. The dominant failure was lack of a second supported peak.
The [joint broadband fit](../topics/direction-estimation.md#adaptive-localization)
needs energy in shared bands over time. Pauses and unequal harmonics often
leave only scattered evidence for the quieter speaker. Of 1,133 pairs
with the weaker direct signal less than 5 dB above noise, only 249 were
complete. The update recovered 307, with 60 gains and two losses.

A diagnostic scan asked whether a separated peak pointed at the missing
voice on the 1,673 singleton windows. Pooling 112 ms gave 724 plausible
directions within 20°. Extending that to 336 ms gave 1,006. The same
permissive votes also explained many echoes. For a common screen we
required more than two weighted votes, twice the competing peak, more
than one recent vote and recent spectral flatness below 0.25.

| Candidate evidence | Correct missing direction | Proposals on 4,835 solo singletons | Proposals on 9,692 delayed singletons |
| --- | ---: | ---: | ---: |
| Strict coherence above 0.98, 112 ms | 59 | 29 | 67 |
| Coherence above 0.8, 336 ms | 458 | 563 | 1,535 |
| Only 312.5 Hz to below 1 kHz | 359 | 673 | 1,663 |
| Only 1 kHz through 2.78 kHz | 177 | 109 | 401 |
| Discount energy following the primary | 377 | 285 | 601 |
| Weight by unexplained channel energy | 190 | 60 | 504 |

These are proposals before final selection. The low band often contained
useful evidence but gave poor protection against reflections. The
[shared estimator](../topics/direction-estimation.md#adaptive-localization)
combines both bands, looks for independent rises on both sides over
656 ms and emphasizes the last 112 ms for position. A wider pair can
also collapse to one direction if only one side has independent support.
It adds no future samples, speaker labels, source count or source poses.

## Replaying the original mixtures

The baseline at `2b642e1` reproduced the earlier 23,280 rows byte for
byte. Compare `defec3a` on the same 291 square-array clips at 10 reads/s.
Each active reference must have direct and total received power above
the measured noise floor in the last 100 ms. Retain a separate unresolved
class when only total power clears the floor. Use [one-to-one assignment](../../../tools/validation/lab_perception.py)
within 20° with no missed or extra directions. The first seven endpoints
per clip precede 750 ms. All simultaneous speech references occurred
after startup. Gains and losses compare the same endpoints. These
overlapping windows and repeated clips are correlated.

| Emitted gain | Pairs | Complete before → after | Gained / lost | Attenuated source matched before → after |
| --- | ---: | ---: | ---: | ---: |
| Equal | 925 | 445 → 588 | 144 / 1 | No attenuation |
| −9 dB | 156 | 62 → 77 | 15 / 0 | 80 → 91 |
| −12 dB | 606 | 179 → 227 | 50 / 2 | 226 → 266 |
| −15 dB | 471 | 113 → 142 | 30 / 1 | 134 → 163 |
| −18 dB | 361 | 67 → 81 | 16 / 2 | 82 → 96 |
| −21 dB | 127 | 11 → 12 | 1 / 0 | 12 → 13 |
| **All** | **2,646** | **877 → 1,127** | **256 / 6** | |

The weaker **received** direction matched 1,346 times, up from 1,155.
Pair misses fell from 1,889 to 1,633 and extras rose from 215 to 222.
Matched angular p95 improved from 14.00° to 13.91°. Including assigned
directions outside the gate gives 23.35° to 22.50°. Moving the reference
floor by −3 dB gives 991 → 1,266 of 3,323 pairs. At +3 dB it gives
716 → 927 of 1,914. These are scorer checks only.

The first long-window version reached 1,210 pairs but lost 37 previously
correct one-reference windows and added 22 extras during overlap on the
first new rooms. Recent steering and a power check reached 1,163 but
still added false partners on isolated turns. The selected version
requires better balanced rises as spectral flatness increases.

| Original steady replay | Windows | Complete before → after | Gained / lost |
| --- | ---: | ---: | ---: |
| All resolved active sets | 11,525 | 8,148 → 8,510 | 383 / 21 |
| One direct reference | 7,444 | 6,684 → 6,685 | 15 / 14 |
| One emitter, one direct reference | 4,229 | 3,763 → 3,777 | 14 / 0 |
| Two voices, one direct reference | 1,824 | 1,578 → 1,566 | 1 / 13 |
| Noise against noise | 291 | 166 → 166 | 0 / 0 |
| Quiet | 8,040 | 7,998 → 7,998 | 0 / 0 |

Rows overlap. Including startup, all resolved active sets improved from
8,401 to 8,768 of 11,840. Of 1,678 unresolved steady windows, 285
returned multiple directions, up from 245. Do not credit these as pairs.

## New voices, rooms and motion

Three [LibriSpeech examples](https://raw.githubusercontent.com/librosa/librosa/main/librosa/util/example_data/index.json)
read by Heather Barnett, Anders Lankford and Garth Comira supplied
recorded speech. The [source collection](https://www.openslr.org/12/)
uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
We resampled, trimmed, faded, scaled and mixed the clips. Credits and
file IDs accompany the study. All acoustics here are simulated.

The first 84 eight-second clips used two absorption settings (0.23 and
0.61) in a 7.2 × 5.5 × 3.15 m room. They informed selection. Pair recovery
rose from 613 to 666 of 1,055 with 53 gains and no losses. One-reference
mixed windows lost 15 and isolated active windows lost one.

After fixing the algorithm, another 84 clips paired each reader with a
new Flite `awb` phrase in a 9 × 6.4 × 3.7 m room (absorption 0.47)
and a 5.2 × 4.4 × 2.7 m room (0.18). Distances were 0.95 and 1.65 m.
The four nominal separations ranged from 62° to 149°. Equal-gain pairs
rose from 275 to 302 of 475, and −9 dB pairs from 185 to 207 of 411.
At −18 dB the net gain was one of 171, and at −21 dB zero of 75.

| Separate challenge | Pairs | Complete before → after | Gained / lost |
| --- | ---: | ---: | ---: |
| Static | 507 | 258 → 295 | 37 / 0 |
| Receiver rotation | 462 | 202 → 221 | 19 / 0 |
| Joint motion | 434 | 156 → 158 | 3 / 1 |
| **All** | **1,403** | **616 → 674** | **59 / 1** |

One-reference mixtures fell from 1,502 to 1,497 of 1,682. Actual isolated
voices rose from 1,173 to 1,174 of 1,233. The independent phrase and
changed geometry test transfer within development. Readers recur and
no reserved evaluation data entered this comparison.

### False partners from one emitter

Count every multi-direction output after startup, including silence.
Add an opposing delayed copy of the whole received mixture by exchanging
opposite channels. It remains a single emitter. These stress cases do
not reproduce all physical echo paths.

| Control | Windows | Multiple directions before → after | Added / removed |
| --- | ---: | ---: | ---: |
| Earlier solos | 10,512 | 83 → 65 | 1 / 19 |
| 16 ms, −18 dB | 10,512 | 76 → 65 | 1 / 12 |
| 32 ms, −9 dB | 10,512 | 106 → 56 | 0 / 50 |
| New challenge solos | 1,752 | 10 → 8 | 0 / 2 |
| 7 ms, −6 dB | 1,752 | 25 → 21 | 0 / 4 |
| 25 ms, −9 dB | 1,752 | 17 → 9 | 0 / 8 |
| 55 ms, −9 dB | 1,752 | 224 → 65 | 0 / 159 |
| 90 ms, −12 dB | 1,752 | 395 → 321 | 2 / 76 |

The 90 ms copy exceeds the 64 ms comparison horizon and still creates
a false partner on 18.3% of windows.

## Live moving listeners

Each build ran for 60 s with four independent native rooms, third-order
reflections, one shared 30 Hz RGB-D camera, 60 Hz observations and float
recording. For speech we used 12 five-second blocks of the three readers
with staggered starts, pauses and repeated excerpts. The receiver moved
by up to 0.61 m and rotated through ±81°. Both sources moved on 2.25 m
arcs. The SDK saw the same four microphones and existing receiver motion
inputs. Only the scorer saw individual rerenders. Recombining the sources
and noise reproduced live PCM within 3.73 × 10⁻⁹ peak absolute difference.

| Resolved active windows after startup | Windows | Complete before → after | Gained / lost | Misses before → after | Extras before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Equal-gain overlap | 2,063 | 1,312 → 1,397 | 89 / 4 | 796 → 708 | 79 → 96 |
| −9 dB overlap | 524 | 264 → 276 | 12 / 0 | 286 → 273 | 23 → 29 |
| All overlap | 2,587 | 1,576 → 1,673 | 101 / 4 | 1,082 → 981 | 102 → 125 |
| One voice audible in mixture | 5,457 | 4,597 → 4,547 | 2 / 52 | 655 → 654 | 322 → 372 |
| Combined active | 8,044 | 6,173 → 6,220 | 103 / 56 | 1,737 → 1,635 | 424 → 497 |
| Isolated speech trial | 4,444 | 3,758 → 3,758 | 1 / 1 | 672 → 672 | 82 → 82 |

The −9 dB source matched 343 times, up from 337. No −18 dB window had
both direct references above the nominal floor. Overlap matched angular
p95 was 14.26° → 14.60°, or 16.02° → 16.83° including assignments outside
20°. At −3 dB scoring floor the pair result was 1,788 → 1,899 of 3,270.
At +3 dB it was 1,251 → 1,324 of 1,816.

When just one voice was audible, 53 multi-direction outputs appeared
and two disappeared. Only seven of the 53 followed a second direct
voice within 100 ms. Just 20 aligned with the inaudible speaker's
current bearing. The remaining observations do not identify whether
the cause was a reflection, motion or weak residual sound. Quiet windows
with at least one detection stayed at 54 of 4,317. Of 1,859 unresolved
windows, 427 returned multiple directions, up from 397.

Including startup, resolved active sets rose from 6,189 to 6,236 of
8,060, with isolated speech unchanged at 3,774 of 4,460. After startup
the weakest room reached 76.2% in the mixture and 83.4% in isolation.
The longest active gaps were 17 and 13 ticks respectively. Counting
every direct interval from its start, including startup, unanswered
onsets fell from 26 to 20 of 528 in the mixture. Six of 238 were missed
in isolation on both builds. Every answered onset was within 400 ms.
The original continuous scorer still requires both directions through
pauses. It failed on both builds (2,129 → 2,266 of 14,220). Neither
scorer clears the [roadmap criteria](../decisions/publication-roadmap.md).

### Continuous controls and delivery

Using the [standard runner](../../../tools/validation/listener_scaling.py),
the changing two-source control gained 68 and lost seven complete sets,
reaching 13,132/14,220. Continuous broadband stayed at 13,743/14,220
with no gains or losses. A single changing sound gained 35 with no
losses, reaching 13,959/14,220. Including startup, the three results
were 13,268, 13,879 and 14,095 of 14,400. All three cleared the accuracy,
gap and onset requirements.

The original timing check skips 60 ticks and requires scheduled p95
at most 16.67 ms, SDK p95 at most 50 ms, at least 58.8 Hz, no scheduled
delay over 100 ms, final backlog at most five ticks and drift at most
100 ms. Full time includes copying and writing. Preserve the original
continuous verdict and exclude external GPU activity from timing claims.

| Four listeners, 60 s per trial | Scheduled p95 before → after (ms) | Full p95 before → after (ms) | Updated outcome |
| --- | ---: | ---: | --- |
| Intermittent speech | 14.41 → 15.26 | 15.31 → 16.23 | Timing passed, quality failed |
| Isolated speech | 15.44 → 14.52 | 16.64 → 15.48 | Timing passed, quality failed |
| Changing pair | 15.36 → 54.15 | 16.40 → 55.19 | Timing failed |
| Changing pair repeat | 14.36 → 14.83 | 15.23 → 15.72 | Passed |
| Broadband | 15.47 → 16.52 | 16.50 → 17.46 | External GPU activity |
| Broadband repeat | 15.47 → 15.09 | 16.50 → 15.97 | Passed |
| Single changing sound | 14.91 → 14.01 | 15.84 → 14.96 | External GPU activity |
| Single changing sound repeat | 14.91 → 14.01 | 15.84 → 14.88 | Passed |

The broadband and single-source repeats reused their original clean
baselines. The changing pair repeated both sides. Each repeat reproduced
the original direction decisions. The two speech trials and three clean
updated repeats delivered 59.98–59.99 Hz per listener. Even in these
five trials, 35–65 of 3,540 timed batches per trial were later than
16.67 ms. None exceeded 100 ms. A p95 pass still allows occasional stalls.

Across 14 trials, all 56 listener isolation comparisons passed, including
a selective reset and perturbation. Each trial saved 1,800 valid camera
frames. Matched input files, microphone samples, WAV payloads, truth,
activity, clocks and channel validity were identical. There were no
missed updates, lost samples, unexpected discontinuities, acquisition
faults or truncated observations.

One clean changing-sound run failed timing. Its 79 delays over 100 ms
were consecutive at ticks 262–340. Average propagation and acquisition
time rose from 3.54 ms on ticks 61–200 to 5.85 ms on ticks 261–340.
Mean wake delay in the latter interval was 118.68 ms. The accumulated
delay cleared, but its cause is uncertain. A separate matched repeat
passed with the same direction scores. Do not infer a sustained 60 Hz
guarantee or carry forward the earlier five-minute result to this build.

The first updated broadband and single changing-sound runs encountered
external desktop GPU activity. Keep them as invalid timing attempts.
The first speech baseline wrote its measured result and isolation before
an optional post-trial reference capture failed during sensor setup.
The replacement capture initialized each sensor before simulation reset
and ran separately. The original measured data remain in the comparison.
An early prototype also failed on incompatible tensor shapes before
scoring. Neither failure was used to relax a threshold.

## Reproduction and limits

The local development archive is `build/validation/sdk-speech-20261217`.
Use the eLab1 research storage receipt `audio-sdk-speech-20261217-elab1`
for the copy on eLab3. See `COMMANDS.md` there for input locations, tool
versions and launcher details. Run the following from the project root at
`defec3a`. The last command requires the existing Isaac Lab and native
runtime and writes to a fresh sibling directory.

```bash
D=build/validation/sdk-speech-20261217
.venv/bin/python "$D/compare.py" v3
.venv/bin/python "$D/parts_final.py" v3
.venv/bin/python "$D/challenge_summary.py" v3
.venv/bin/python "$D/metrics.py" humanA,humanB soloA,soloB
bash "$D/reproduce.sh" sdk-speech-repeat
```

Core and CUDA agreed on count at all 554 changed-count endpoints in
the original and first new replay. Maximum paired bearing disagreement
was below 0.00007°. The [regression test](../../../tests/integration/test_sparse_localization.py)
also checks a quieter harmonic source, a stopped source and a delayed
copy. The standard suite passed 688 unit, 458 integration and 56 release
tests. The three Isaac GPU suites passed 83 tests.

Next, test motion compensation for the longer evidence window and
screen delayed copies beyond 64 ms. Preserve the one-voice intervals
as a separate precision check. Require fresh development speakers and
longer timing repeats before claiming reliable operation. This study
does not establish physical acoustics, speaker identity or formal Phase 5
performance.
