# Adaptive localization in reflected sound and motion

December 15, 2026 · Development follow-up to the [2E–2G assessment](sdk-paper-transfer.md).
Start at `10c60ee`. The four local changes through `73a490c` include the
diagnostic correction, Core and Lab implementation and benchmark support.
`a39760a` changes only the noncoplanar confidence calculation and guidance.

**Decision.** Offer adaptive localization as an experiment for a moving
array or interrupted sound. Keep the historical modes and defaults.
Compare WPE on stationary inputs. Recheck the error and coverage tradeoff
for the actual array. An available bearing alone cannot establish that
a second source is absent or that the observation arrived in time.

See the [example settings](../../../examples/isaac_lab/indoor_benchmark.md#adaptive-listening-at-16-khz),
[Core contract](../topics/public-contracts-and-recording.md#adaptive-event-support)
and [Lab bindings](../topics/direction-estimation.md#adaptive-localization).
At 16 kHz add `localization_adaptive=True` to the 200 ms dynamic profile
with WPE off, peak contrast and 0.98 spatial coherence. Use the indoor
−60 dBFS threshold only as a development reference.

The [60 Hz streaming study](sdk-paper-runtime.md#streaming-at-60-hz)
uses this detector and localizer with a different camera schedule and
synchronized recording. Its repeated cues measure delivery on development
inputs. They add no independent speakers or rooms.

## What changed

A loud 30° tone still reached the microphones at 1.4 s, but only two
bands supported the sparse fit and its peak fell below the selection
threshold. Recent steered power can supply a missing direction. Two
consistent, strong slices can update a moving singleton. The adaptive
detector checks energy within the current read. Coherent support is a
separate test. For four planar channels, a second direction also has a
recovery path when independent frequency votes agree before and after
canceling a stable broadband primary. A looser version proposed 42 false
partners on single-source reads. It was discarded.

The legacy dynamic refinement only operated on four planar microphones.
All 5,440 original raised reads bypassed it. Adaptive processing uses the
noncoplanar steering grid and reports its effective mode. Horizontal
stereo can run on the CUDA entity binding and keeps the two alternatives
as one ambiguous observation. Planar signals never establish elevation
sign. The single-estimator frame diagnostic now reflects the final
selection after temporal checks.

## Matched observations

Compare the same 369 eight-second mixtures, 173 square, 68 raised and
128 stereo, with ordered local geometry, standard third-order and
direct controls, 100 ms reads, 750 ms startup exclusion and same-time
one-to-one matching within 20°. A complete set requires no missing or
extra directions. The main comparison is the earlier dynamic request
and the earlier supported Core stereo path. The 36 stationary inputs
are a separate replay. Conditions reuse placements and signals. Counts
describe these development inputs only.

| Measure | Earlier | Adaptive |
| --- | --- | --- |
| Square complete azimuth sets | 4,240/5,181 | 4,716 (+484/−8) |
| Isolated speech and alarms at nominal gain | 161/163 and 57/135 | 161 and 121 |
| Matched alarms with and without reflections | 27 and 85/89 | 80 and 88/89 |
| Nominal overlap sets | 173/443 | 209 |
| −18 dB speech and competitor matches | 0 and 40/40 | 3 and 40 |
| −58 dBFS ambient-only directions | 17/219 | 0, all 219 still active |
| Short sounds matched, then by binned offset | 46 and 20/48 | 47 and 27, only 28 eligible |
| Raised room-turn azimuth and 3D | 243 and 221/361 | 313 and 280 |
| Raised 3D across conditions | 1,884/2,459 | 2,132 (+263/−15) |
| Both stereo mirrors covered, separated | 3,307/4,326 | 3,646 (+614/−275) |
| Both mirrors near endfire | 33/150 | 105 (+77/−5) |
| Stationary archive complete sets | 323/760 | 404, versus 670 with 750 ms WPE |

There were no unjustified stereo selections. The first quiet read
retained activity in 3/102 nominal gaps, down from all 102. Square
quiet directions fell from 185 to 74 in 6,612 reads. Conversely, 836
unresolved reads carried 735 rays, up from 554. In the shifted mount
active extras rose from two to 31. These are scripted mounts without
body scattering. The earlier [motion](sdk-paper-motion.md) controls
held 784/791 sets and 63/63 bursts. Later turning bursts held 48/48,
with 36 by offset instead of 34. Full quality passes rose from one
to three of four speech turns and one to two of four cue turns.
[Weak pairs](sdk-paper-overlap.md) improved from 146 to 149/190,
reflected solos from 175 to 180/184 and matched cuts from 350 to 352/369.

After freezing the direction path, 118 additional examples changed
sounds, interference, timing, aperture, motion and absorption. Square
sets rose from 1,992 to 2,512/3,054, with active extras rising from 68
to 118. Raised 3D rose from 350 to 579/844. The 95th percentile of
absolute elevation error among returned rays rose from 41.8° to 83.7°.
Tones accounted for 80 of 93 elevation errors of at least 60°. These
examples informed a score-only change. On 20 further raised mixtures
with two more seeds, 3D rose from 525 to 700/844.

## Confidence and delivery

The old square supplied no scores for 5,690 bearings. Adaptive supplied
6,324/6,324, including nine numeric zeros. On the additional square
single-source cases a 0.25 example cutoff reduced wrong rays from 103
to 25 but also reduced complete sets from 2,141 to 1,777/2,247. Complete
overlaps fell from 371 to 71/807. A wrong turning burst scored 0.700.
A correct direction can score zero. Never rely on a shared cutoff
across modes or treat a score as a probability.

Subtracting competing lobes on the sphere improved the strongest half
of returned rays in all three groups. On the last group, 412/423 were
within 20°, up from 405 with power alone. At 90% retained coverage the
same change lost 17 correct rays. Masks and directions were unchanged.

One eight-second sequence ran in Isaac Lab on an RTX 4090 with 60 Hz
physics, 15 Hz RGB-D, 64 bodies and a three-second reset. Native static,
native turn and analytic turn reached 46/46, 45/46 and 47/47 complete
sets, previously 33, 37 and 40. All passed the original timing and
quality checks. Scheduled-to-ready p95 was 25.9, 27.9 and 26.5 ms.
Each still delivered only 5/11 by offset, including 1/7 short sounds.
At 20 Hz the separate prototype doubled calls, reached 81, 79 and
84/84 sets and delivered 8, 8 and 10/11. All 720 outputs matched CUDA
replay. Core agreed on masks and counts. A separate 640-read check
changed neighbors and batch slots on all four layouts. Counts, masks
and scores held, with angle differences below 0.000008°. Only the square ran loaded
in Kit. No hardware or sustained operating guarantee follows.

## Reproduction

The ignored `build/validation/sdk-transfer-improve-20261215/` directory
contains `PLAN.md`, `REPORT.md`, `COMMANDS.md`, paired read tables, the
four trial folders and failed alternatives. Use `final/live.csv` and
`final/delivery.csv` for the final runs. Use `spherical-coverage.csv`
and `spherical.csv` for that round’s 3D score. The follow-up below
addresses weak-source recall, reflected elevation and sustained delivery.
No physical captures or reserved cases were used.

## Weak arrivals and geometry follow-up

On December 15, 2026, `87a88ff`, `58be3cd` and `3d6fafc` revised the
opt-in path. Compare with `6c26184` on identical received samples.
Keep the same 20° one-to-one rule, reference floors and startup.
Alongside the original 369 and earlier 118 + 20 mixtures, three new
groups contributed 195 simulated variants with different speech,
interferers, pulses, apertures, motion, elevations and absorption.
After a cross-device boundary correction, one more group contributed
35 new planar variants. These are correlated development inputs.
No physical measurements or reserved evaluation cases were used.

| Check | Previous → revised | Interpretation |
| --- | --- | --- |
| Original planar square | 4,716 → 4,726/5,181 complete, extras 167 → 169 | The −18 dB speech target improved 3 → 6/40. Competitor stayed 40/40. |
| Square in the 195 variants | 3,976 → 4,046/5,633 (+70/−0), extras 590 → 603 | Single-source sets held at 3,351/3,872. At the +3 dB scoring floor seven correct sets were lost. |
| Speech at −18 dB in that group | 16 → 33/147 target, 144/147 competitor both, extras 5 → 13 | Gains came against broadband noise. Speech against speech stayed 9/44. |
| Additional 35 square variants | 1,251 → 1,273/1,830, extras 182 → 186 | At −18 dB, 1 → 7/31 speech targets, 30/31 competitors both. |
| Original raised | 2,132 → 2,164/2,459 in 3D, 2,285 → 2,256 in azimuth | Room turns improved 280 → 294/361 in 3D. |
| Earlier group with large elevation errors | Elevation p95 83.7° → 38.9°, full sets 579 → 596/844 | Empty reads rose 2 → 110. The comparison includes abstention. |
| Raised in the 195 variants | 927 → 946/1,300 in 3D, 1,041 → 1,036 in azimuth | Elevation p95 61.4° → 59.7°. Tones caused 51 of 63 remaining errors of at least 60°. |
| Separated stereo mirrors | Original 3,646 → 3,821/4,326. New 1,603 → 1,594/2,150 | Recovered 179 of the previous 275 losses. New turning cases on the front–back baseline regressed. |
| Stereo near endfire | Original 105 → 106/150. New 213 → 256/450 | No unjustified selection on any of 8,088 separated reads across all groups. |

Local spectral excess can reveal a weak second wave when a stable
broadband signal dominates. The resulting support scores overlap
substantially between right and wrong secondary directions. In the
195 variants a 0.25 planar cutoff would remove every new secondary
direction on reads that went from one to two estimates. On the raised
array a 0.10 margin kept 326 correct out of 334 retained rays, covering
only 326 of 1,300 references. Neither value is a recommended threshold.

The first parity audit exposed a real difference on a 215° primary and
155° candidate. Rounding the dot product around 0.5 changed the Core
selection by one grid cell. Strict comparisons on integer grid steps
resolved it. The subsequent check covered 2,320 planar reads each for
Core versus CUDA and for reversing geometry and PCM together. No
difference exceeded 0.1° or 0.00001 in support. The 64 older controls
retained the 784/791 motion sets, 63/63 original bursts and 48/48
later bursts with 36 by offset. The stationary archive still favors
750 ms WPE with 670/760 sets versus 404/760 for adaptive.

## Sustained delivery

The same 11 events and turns repeated eight times without resetting
history. Each 64-second Isaac Lab run used 60 Hz physics, 64 bodies,
15 Hz RGB-D and a three-second reset. All 88 events matched eventually.
The two initial native 20 Hz turns delivered 61/88 before binned offset,
versus 39/88 at 10 Hz. Native static and analytic turning at 20 Hz
delivered 63 and 79 respectively. Each passed the quality screen.
The first native 20 Hz turn missed 57 steady deadlines despite a
34.8 ms processing p95. Its maximum scheduled delay was 276 ms.
The repeat passed. Offline generation on one CPU core overlapped
part of each initial native turn. These runs do not identify a cause.

After the grid correction the final matched native turns, without
concurrent test work, passed quality and timing. Complete sets were
367/375 at 10 Hz and 639/679 at 20 Hz. Deliveries by offset increased
from 40 to 63 of 88, including 8 to 31 of 56 short events. Scheduled
delay p95 was 29.1 and 28.2 ms. The earlier same-cadence samples and
observation fields reproduced exactly. Across all seven runs, 7,680
live reads matched CUDA replay. This tests one repeated square-array
sequence and leaves little margin for the shortest events.

See the follow-up `build/validation/sdk-weak-geometry-20261215/REPORT.md`,
`COMMANDS.md`, `fixed/overview.csv`, `fixed/retained.csv` and
`all-live.csv`. Keep the 20 Hz setting experimental and measure the
whole workload on the target machine. Test low-frequency reflections,
changing speech against speech and moving stereo separately.

## Follow-up on changing sources, reflections and dispatch

December 15, 2026. Compared the opt-in SDK at `80942a3` with
`7d57afc`. See the [Lab profile](../topics/direction-estimation.md#adaptive-localization)
and the [support contract](../topics/public-contracts-and-recording.md#adaptive-event-support).
The local study and commands are under `build/validation/sdk-open-20261215/`.

### Scheduled delivery

The loaded sequence ran for 64 seconds per trial with the same 64 bodies,
60 Hz physics and 15 Hz RGB-D. Every row met the 90% quality, gap,
onset and numerical timing gates. Delivery counts below include elapsed
wall time to SDK readiness. Intervals and update endpoints were unchanged.

| Run | Complete sets | Processing / scheduled p95 (ms) | Delivered by offset | Short delivered |
| --- | --- | --- | --- | --- |
| Before, 20 Hz native turn | 639/679 | 18.3 / 27.8 | 64/88 | 32/56 |
| Revised, 20 Hz native turn | 639/679 | 13.9 / 23.6 | 64/88 | 32/56 |
| Revised, clean repeat | 639/679 | 13.9 / 23.7 | 63/88 | 31/56 |
| Revised, 10 Hz native turn | 367/375 | 14.3 / 24.9 | 40/88 | 8/56 |
| Revised, 20 Hz native static | 655/679 | 12.4 / 22.8 | 64/88 | 32/56 |
| Revised, 20 Hz analytic turn | 679/686 | 13.1 / 23.4 | 80/88 | 48/56 |

A separate contaminated repeat had external GPU activity, 639/679
complete sets and 63/88 delivered. Across all seven runs, all 8,320
public reads matched CUDA replay and agreed with scalar Core within
0.1° and 0.00001 support. No steady delivery exceeded 100 ms. The
earlier 57 misses did not reproduce on the matched baseline either.
The 20 Hz native turn needed more than 50 ms of total work on seven
baseline cycles and one and two cycles on the revised clean runs.

The shorter processing time left more margin. It did not change
the first correct endpoint. At 20 Hz on the native path, eight of 88
first matches still followed the offset and 16 fell exactly on it,
leaving no time for delivery. A faster read alone cannot guarantee
a response to a brief event. These are repetitions of one sequence
on one machine, without action latency.

### Paired transfer results

Replayed the original 369 variants and four subsequent development
groups of 118, 20, 195 and 35. The new 207 simulated variants use three
groups of phrases, rooms, apertures and motions. These are repeated
windows from related inputs. The 20° set scoring, masks, clocks,
reference floors and warm-up are unchanged. The earlier baseline
reproduced the counts and matches of all 35,356 active scoring rows,
including separate azimuth and 3D rows.

| Evidence | Before → revised | Interpretation |
| --- | --- | --- |
| Two voices, 195-variant group | 94 → 97 of 240 complete | Three extra sets. An earlier candidate also introduced opposing false rays, losing 27 stop sets. The spatial alias check restored those controls. |
| Two voices, new | 153 → 163 of 412 | Six gains at nominal level and four at −9 dB. At −18 dB both found the target on 11/76 and the competitor on 74/76. |
| Raised room turns, original | 294 → 294 of 361 in 3D | Azimuth 318 → 319. The original moving 3D gap remains. |
| Raised, 195-variant group | 946 → 970 of 1,300 in 3D | 25 gains and one loss. Elevation errors ≥60° fell from 63 to 10. Of the former severe errors, 49 now have no direction and three became correct. |
| Raised, new in-room check | 801 → 800 of 1,222 in 3D | Severe errors 49 → 40. Empty reads 16 → 46. Azimuth 947 → 943. This is a coverage tradeoff. |
| Separated stereo, original | 3,821 → 3,877 of 4,326 | 101 gains and 45 losses. No single selections. |
| Separated stereo, 195-variant group | 1,594 → 1,688 of 2,150 | Moving 764 → 806 of 1,059, including 462 → 487 of 650 with fore-aft spacing. |
| Separated stereo, new | 1,814 → 1,878 of 2,337 | Moving 876 → 899 of 1,118. Near endfire, 32 → 34 of 102. |

The initial −36° group put the source 0.123 m below the simulated floor.
All ten affected variants had zero received source energy. The original
207 remain in the evidence, with 587 → 586 complete sets in the 812
resolvable raised reads. The separately reported in-room comparison
uses the same two in-room groups plus ten additional versions with
array and source both 0.30 m higher. The additional group contributed
214/410 complete sets in both versions. No SDK changes followed the freeze.

The score only describes local spatial support. In the new in-room
raised comparison, retaining margin ≥0.1 left 429 matched and two
unmatched rays among 431 retained for 1,222 expected. Without that
filter, 810 matched and 381 did not. This example illustrates the
coverage cost. A planar cutoff of 0.5 would discard every newly
recovered planar partner. Validate rejection decisions separately
for each geometry and acoustic setting. No cutoff was added.

See `REPORT.md`, `NOTES.md` and `COMMANDS.md` under the local study
directory. The `final/` tables keep active, quiet and unresolved
reads, paired gains and losses, the in-room check, per-event elapsed
time, presence and support counts, replay comparisons and failed trials.

On 64 earlier controls, 784/791 motion sets, 63/63 original bursts,
48/48 later bursts and 352/369 stop sets held. The 36 stationary
recordings retained 404/760 sets compared with 670/760 on the earlier
WPE profile. For a stationary array compare that profile first.
The largest unresolved 3D weakness was pure tones, 58/308 complete on
the in-room comparison. The severe tonal elevation error count stayed at 21.
The nine fewer severe errors came from sweeps.

## Sustained tones, masked speech and 30 Hz

December 15, 2026. Compare `6a39764` with `069915e` on the same
received signals. `d1aa41b` changes onset support and stereo delay,
`34892ac` changes planar secondary evidence and `069915e` supports
the 30 Hz sample clock. Use the [Lab settings](../topics/direction-estimation.md#adaptive-localization)
and [Core support contract](../topics/public-contracts-and-recording.md#adaptive-event-support).
Earlier defaults and nonadaptive profiles remain available.

The primary comparison includes all 944 prior development variants,
ten supplemental in-room placements and 207 new variants with
changed geometry, room absorption, onset offsets and signals. The
earlier below-floor placements remain recorded as quiet. Additional
checks use 84 speech and 36 stereo variants. These are simulated
repeated reads, with no new physical or reserved evaluation evidence.
Local report, commands, paired tables and trial history are under
`build/validation/sdk-continuity-20261215/` (ignored). See `REPORT.md`
and `COMMANDS.md` there.

### Sustained reflected tones

Once the onset leaves the short fit, a strong reflection can point
away from the emitter. Within 1.6 seconds of causal history the
optional path checks for an onset and the persistence of the same
spectral line and channel pattern. A 6 ms arrival fit can supply
the direction. An early design lost 17 stereo matches during motion.
Checking all settled slices eliminated that failure on those reads.

The earlier in-room 3D tone comparison improved 58 → 195/308 with
21 → 7 elevation errors of at least 60°. On new variants, fixed
tones improved 74 → 109/158 and turning tones 68 → 79/158. All four
severe fresh errors persisted. The original raised room turn across
sounds barely changed, 294 → 295/361. There were no lost complete
3D sets on the primary 1,161 variants. Absolute accuracy remains
limited during turns and for tones without a usable onset.

The 3D point score describes recent spatial support above a rival
lobe. In the new tones, 66 of 71 numeric-zero directions were correct.
The onset and the steady field can disagree. Across all new raised
sounds, requiring support ≥0.1 retained 430 correct and seven wrong
directions, down from 976 correct and 190 wrong for 1,256 reference
directions. This diagnostic is not a recommended cutoff.

### Weak simultaneous speech

A secondary peak in a sparse mixture may have several moderately
coherent bins but few nearly perfect ones. In addition to the prior
checks, a causal transfer estimate can support a second direction
whose strongest bins do not follow the primary over time. Earlier
proposals created false partners on stops and fades. The retained
check requires multiple slices, spectral spread and more than six
equivalent votes in the recent frames. Existing rays keep precedence.

At −18 dB, the previous voice pair group improved 11 → 14/76
complete with the same 74 competitor matches. New phrases stayed
at 4/56 complete with 52 competitor matches. The original noise
interferer still allowed only 6/40 targets with 40/40 competitors.
On another 12 synthetic phrase pairs, complete sets improved
35 → 36/147 at −18 dB, 74 → 77/235 at −15 dB and 89 → 94/301 at
−12 dB. No matched competitor was lost. Three extra estimates
occurred in unresolved intervals. On the 47 fresh −18 dB misses
with just the correct competitor, only 22 unfiltered hypotheses
were near the target and only one exceeded the vote requirement.
Source recovery under severe masking remains unproven.

### Stereo near endfire

The two horizontal candidates remain one observation. A bounded
diffuse-field correction can reduce bias toward broadside for a
weak delay. The fresh comparison gained 130 separated matches
and lost six (1,867 → 1,991/2,354). Close to endfire it improved
66 → 69/158. Those near-axis cases only exercised fore-aft turns.
A crossed check covered each axis at 56, 72 and 90 mm during turns.
Near endfire it gained 29 without a loss (534 → 563/924), while
separated pairs fell 234 → 227/276. Direct near-axis results
were much stronger than reflected ones. Neither comparison selected
a single ray. A room-specific bias remains possible.

### Timely delivery

At 60 Hz physics the new optional 30 Hz path accepts successive
533, 533 and 534 sample blocks at 16 kHz. All five 64-second runs
with 64 bodies and 15 Hz RGB-D passed the original quality and
timing screens. The native static and analytic turning controls
gave 375/375 and 383/383 complete sets at 10 Hz. On native turns
with the same input, every cue eventually matched.

| Reads | Complete | Matched by binned offset | Delivered by offset | SDK / scheduled delivery p95 |
| --- | ---: | ---: | ---: | ---: |
| 10 Hz | 367/375 | 48/88 | 40/88 | 14.6 / 24.9 ms |
| 20 Hz | 639/679 | 80/88 | 64/88 | 14.2 / 23.8 ms |
| 30 Hz | 918/974 | 88/88 | 72/88 | 14.5 / 24.9 ms |

Three times the 10 Hz inference rate left little margin. At 30 Hz,
25 steady simulation, SDK and consumer windows exceeded 33.3 ms.
Two knocks per cycle still arrived late. Fresh replay with different
offsets matched 49, 68 and 72 of 72 by offset respectively, without
a wall-clock measurement. These are bounded development results.

Earlier controls retained 784/791 motion sets, 63/63 original and
48/48 subsequent bursts, 691/773 fades and 352/369 stops. Across
36 stationary inputs both adaptive versions scored 404/760 complete
compared with 670/760 using the earlier WPE profile.

## Intermittent speech and turning tones

December 15, 2026. Compared `b5260cd` with `254fbbc` on the
[adaptive profile](../topics/direction-estimation.md#adaptive-localization).
Local evidence is under `build/validation/sdk-separation-20261215/`.
Start with `REPORT.md` and `COMMANDS.md`. Use `refined/reads.csv.gz`
for the final paired comparison. `final/reads.csv.gz` preserves an
earlier planar trial. The 1,662 simulated variants include the original
369 mixtures and reuse sounds, rooms and placements. Each 10 Hz
comparison excludes the same seven startup endpoints and retains
the same instantaneous 20° matching and audibility criteria.
The evidence is for development, with no new physical capture.

### Intermittent voices

The previous transfer check could miss an intermittent secondary source
when too few bins supported it in the last 112 ms. The revised fit
checks agreement with a 336 ms lobe and requires renewed evidence.
A separate projected-residual trial added too many false partners.

Each line below uses 12 different synthetic phrase pairs with a −18 dB
target gain, six of them turning. The groups reuse three Flite voices.
The additional group became development data after a first replay.
The last group was generated separately for the revised check.

| Group | Complete sets | Weaker voice | Competitor | Extras |
| --- | ---: | ---: | ---: | ---: |
| Previous | 36 → 41/147 | 43 → 48 | 134 → 134 | 9 → 9 |
| Additional | 25 → 26/151 | 31 → 32 | 140 → 140 | 9 → 9 |
| Follow-up | 22 → 25/140 | 27 → 30 | 130 → 130 | 8 → 9 |

The 438 resolvable overlap reads had 92 complete sets and 302
competitor-only matches after the change. Received levels varied
within a phrase. Where the target was actually ≥18 dB below the
competitor at the array, only 12/72 sets were complete. The earlier
speech versus noise control stayed at 6/40 targets and 40/40
competitors. Localization does not separate the waveforms.

All square two-source reads gained 64 complete sets without losing
one. Four partly overlapping reads lost completeness across the
follow-up levels. Each added ray was within 6.2° of a quieter source
below the reference floor. These remain extras. Raising the reference
floor 3 dB gave 43 gains and 16 losses across the square. Lowering it
3 dB gave 75 gains and two losses. At −58 dBFS incoherent ambient
activity remained 219/219 with no reported direction.

### Reflected motion and ambiguity

The raised array can rotate an early direct ray using the change in
horizontal pressure gradients while a spectral line persists.
Reflected turning tones improved 414 → 758/830 complete 3D sets,
including 79 → 146/158 on the preceding group and 51 → 127/154
on new variants. Static tones rose 650 → 767/830. Across sounds,
the original reflected turn improved 295 → 318/361. All raised
3D sets gained 542 with zero losses. Azimuth alone gained 415
and lost one. On that loss the full 3D error fell 31.1° → 17.5°.
The approach assumes a locally consistent field and yaw-like motion.

The score still describes recent spatial contrast, which can disagree
with onset evidence. Of 265 correct new raised tone estimates, 222
had numeric zero support. A threshold of 0.1 would retain 2,877
correct and 43 wrong directions across 9,175 raised references,
discarding the gains. Missing estimates remain distinct from a
numeric zero. No probability calibration was attempted.

With leading-edge checks on stereo delay, coverage of both candidates
rose from 13,005 to 13,017/15,144 separated and 1,328 to 1,333/2,275
near-axis reads. There were no lost matches or unjustified single rays.
On the crossed 56, 72 and 90 mm spacings, two of the previous seven
separated losses recovered. The new near-axis group stayed at 236/415.

### Delivery on each physics step

When only the last few milliseconds contain a sharp arrival, the
boundary of a tapered window can obscure its direction. On a 40 ms
knock the first eligible singleton was 65° off. Checking the direct
arrival in a centered short window recovered the direction at the
same endpoint. Empty and multiple-source results are left alone.

Each loaded run used the same 64-second scene with 64 bodies,
15 Hz RGB-D and 60 Hz physics. The 11 cues repeat eight times.
All passed both the original quality and timing gates. Wall delivery
means the observation was ready by the binned offset. Earlier sample
timestamps did not earn credit for late estimates.

| Native turn | Complete sets | Matched by endpoint | Delivered by offset |
| --- | ---: | ---: | ---: |
| 10 Hz | 367/375 | 48/88 | 40/88 |
| 20 Hz | 647/679 | 88/88 | 72/88 |
| 30 Hz | 918/974 | 88/88 | 72/88 |
| 60 Hz before the edge correction | 1,789/1,885 | 88/88 | 80/88 |
| 60 Hz corrected, each of two runs | 1,797/1,885 | 88/88 | 88/88 |

At 60 Hz the two revised runs took about 12 ms for p95 SDK work
and 22 ms for p95 scheduled delivery. The full workload exceeded
16.7 ms on 542 and 555 of 3,780 steady steps. Neither missed an
update. This is a bounded result on one repeated sequence. Two other
sets of 72 bursts each matched by endpoint at 60 Hz in replay.
No wall-time measurement was made on those sets.

The loaded 10 Hz native static and analytic turn controls retained
375/375 and 383/383 complete sets. The original motion, burst, fade,
stop and 36 stationary controls held their prior totals. The weak
pair control rose 149 → 151/190. Stationary completeness remained
404/760 compared with 670/760 on the earlier WPE profile.

## Waveform separation and conservative secondary bearings

December 15, 2026. Compare `64c3ae1` with `86b281b` at the same
10 Hz endpoints on 2,151 development mixtures and variants. Keep the
20° one-to-one score, direct floor, 0.75 s startup and separate unresolved
intervals. Local evidence is in `build/validation/sdk-demix-20261215/`.
Use `REPORT.md`, `COMMANDS.md`, `accepted/` and `live/` for this comparison.
Earlier trials in `final/` and `revised/` include rejected detector rules.

### Speech at −18 dB source gain

The six groups of 12 phrase pairs reuse three synthetic voices.
The final group was set aside for the last detector and stronger
filter. Repeated windows and gains are dependent. No physical transfer
or listening study has been established.

| Overlapping reads | Both correct, no extras | Weaker voice | Competitor | Extras |
| --- | ---: | ---: | ---: | ---: |
| Previous 36 pairs | 92 → 94/438 | 110 → 112 | 404 → 404 | 27 → 27 |
| Three further groups of 12 | 59 → 59/375 | 83 → 83 | 329 → 329 | 31 → 31 |

The two additional bearings were correct during turns. The stricter
+3 dB reference floor makes one of those reads unresolved. The
primary comparison lost no complete sets. A broader detector added
a false partner after a speaker stopped and four more on copies of
single voices delayed by 32 ms. A new frequency check compares
current votes to preceding primary power. The accepted version added
no directions on 288 delayed-copy variants. Both versions still gave
multiple directions on 176 of 21,024 steady reads. A second arrival
does not establish a second person.

The [optional waveform filter](../topics/direction-estimation.md#suppressing-an-interfering-direction-in-recorded-pcm)
uses a measured interference direction. It does not feed back into
localization. For this experiment, the bearing with the greatest
public support was suppressed. A missing direction left the audio
unchanged. All 813 overlaps count. We applied the resulting fixed
weights separately to the original received components for scoring.
These components were unavailable to the filter.

| Compared with the first microphone | Standard | With postfilter |
| --- | ---: | ---: |
| Median target-to-competitor improvement | 7.94 dB | 11.26 dB |
| Median improvement including ambient noise | 7.42 dB | 10.03 dB |
| Median SI-SDR improvement | 5.29 dB | 6.40 dB |
| Better target-to-competitor ratio | 718/813 | 739/813 |
| Better waveform fidelity | 605/813 | 604/813 |
| Target louder than competitor, originally 17 | 143/813 | 263/813 |

With the postfilter, 117/130 overlaps improved in ratio on the newest
12 pairs, with median gain 11.24 dB. Across all pairs the target itself
was attenuated by a median 7.25 dB. Where received power was at least
18 dB down, only 20/131 sets were complete, even though 128 improved
in ratio. The highest support score selected the target for suppression
70 times, causing a median 11.86 dB SI-SDR loss in that subset. Users
need a reason to identify the interfering direction. The two modes
took 1.49 and 1.53 ms p95 per warm 100 ms block on the RTX 4090 in
isolation. The live sensor measurements exclude this separate call.

### Geometry and trust

On the prior raised array cases, complete reflected tone sets improved
758 → 790/830 during turns and 767 → 792/830 when stationary. The
two additional groups stayed at 303/307 and 302/307 respectively.
The earlier mixed-sound reflected turn stayed at 318/361. There were
63 additional complete 3D sets and nine additional complete azimuth
sets across all raised examples with no paired losses. A concentrated
settled line helps distinguish sustained tones from ringing impulses.

Of 1,097 correct 3D bearings on reflected turning tones, 642 had zero
recent support. Requiring 0.10 would keep only ten correct answers
across 1,137 references. On planar arrays a score of at least 0.75
retained 327 correct and one incorrect bearing across 70,877 reference
directions. Neither threshold is a recommended operating point.

Near-axis stereo coverage of both compatible candidates rose from
1,333 to 1,339/2,275 on prior cases. The additional cases stayed at
388/759. Separated mirrors retained 14,419/16,843 matches overall
with zero unjustified single selections.

### Fused planar fitting under load

The final six live runs repeated the 64-second 64-body workload with
15 Hz RGB-D. The optional waveform call was outside these clocks.
The same PCM produced unchanged quality decisions and delivery counts.
All six passed both roadmap gates. Lab replay agreed exactly on 8,960
outputs and Core agreed within 0.00005°.

| Loaded mode | Complete | Delivered by offset | SDK p95 | Scheduled p95 |
| --- | ---: | ---: | ---: | ---: |
| Native static 10 Hz | 375/375 | 40/88 | 8.51 ms | 19.21 ms |
| Native turn 10 Hz | 367/375 | 40/88 | 10.02 ms | 20.09 ms |
| Analytic turn 10 Hz | 383/383 | 40/88 | 9.22 ms | 20.10 ms |
| Native turn 20 Hz | 647/679 | 72/88 | 9.74 ms | 18.94 ms |
| Native turn 30 Hz | 918/974 | 72/88 | 9.79 ms | 19.16 ms |
| Native turn 60 Hz | 1,797/1,885 | 88/88 | 9.50 ms | 18.73 ms |

At 60 Hz, SDK p95 declined from about 12 ms. The full workload still
exceeded one step on 548/3,780 steady updates, all in the same phase
of the four-step camera cycle. Scheduled deliveries taking over 16.7 ms
fell from 882 and 895 to 589. No update was dropped. The same 11 cues
repeat eight times, so simultaneous camera and audio timing remains a
deployment-specific constraint.

The 64 earlier controls retained their summaries. The 36 stationary
cases remained at 404/760 complete sets versus 670/760 with the
historical WPE profile. One auxiliary comparison omitted the readiness
mask on three empty first reads. The maintained scorer confirmed
unchanged availability and output on all 360 planar stationary reads.
The extra 72 bursts matched by endpoint on 52 at 10 Hz and all 72 at
20, 30 and 60 Hz in replay. No wall-time result follows from replay.
The product test pass covered 218 scalar, integration and contract tests
and 61 selected CUDA tests. On 42 mixed examples, 3,360 Core comparisons
and 3,360 matching channel and geometry permutations had no disagreement
outside the declared tolerances.

## Simultaneous rotation, translation and source motion

December 15, 2026. See [the installed timing comparison](sdk-paper-runtime.md#before-phase-3e)
and `build/validation/sdk-pre3e-20261215/`. The motion experiment varies a
single development source in the selected reflective room. The receiver
rotates and translates while the emitter follows its own trajectory.
Shortening the fit to the latest 25 ms lost 53 previously correct readings
and recovered 41. A fit to recent phase gradients alone also fell short.
Reflections distorted the apparent direction of sustained tones. Averaging
over a rotating microphone frame compounded the problem.

[Optional receiver yaw](../topics/isaac-lab-integration.md#compensating-for-array-rotation)
lets Lab register consecutive tonal bearings in the current array frame.
This changes the information available to the estimator. Preserve the
receiver quaternion for rerunning perception. Source position and the
scoring trajectory remain outside inference. Compare at 20° after the
original 750 ms startup, retaining all ambiguous, missed and extra outputs
in the evidence. These are repeated development signals.

| Native trajectory | Original | First correction | Final correction | Final cue delivery |
| --- | ---: | ---: | ---: | ---: |
| Combined, 30 Hz RGB-D | 383/470 | 435/470 | 441/470 | 22/22 |
| Changed rates of translation, rotation and orbit, 15 Hz RGB-D | 407/470 | 446/470 | 450/470 | 22/22 |
| Turn with fixed emitter, 30 Hz RGB-D | 897/941 | 921/941 | 921/941 | 44/44 |

Two installed trials per version reproduced the first row. The first
corrected trial reduced active extras from 79 to 27 and the longest joint
error from 250 to 183 ms. The input PCM and output masks were unchanged.
The estimate can still lag a changing emitter. The method is limited to
level, four-microphone planar arrays and a supported singleton. It cannot
separate simultaneous emitters at the same frequency or correct general
source and translation effects.

### When the first correction failed

Extending combined motion to 600 seconds revealed five errors of at
least half a second during a sustained alarm. The initial mean gave a
biased direction when reflections dominated or the receiver reversed.
Timing for that attempt was contaminated by desktop activity. The saved
signal and pose trace became development inputs.

The final correction gives priority to a clear early wavefront that
coincides with the start of the current tonal line. The fallback weights
the circular mean by angular coverage. In both 16-second repetitions it
reduced active extras to 21 and angular p95 to 17.42° from 44.25° in the
control. The matched turn preserved accuracy. On a separate 30 Hz
combined trial the final correction lost three complete sets relative
to the initial correction, from 116/120 to 113/120.

A further 32-second test used 270°/s peak yaw speed, 0.8 m/s lateral
speed and 1.1 m/s orbit speed. It reached 856/942 active sets and all
44 cues by offset, but **failed** the continuous-error criterion. For
30 ticks starting at tick 580 one bearing remained available yet wrong.
The signed error changed from about −37° to +32° during the alarm.
The improved matched result does not qualify arbitrary motion.

### Rising speech under a stronger talker

The broader onset detector recovered 35 weak overlaps in screening but
proposed extra bearings on 84 solo and 338 delayed-copy reads. Reject it.
Requiring recent, persistent energy above the preceding primary in several
bins gave a smaller improvement. Replaying 792 development variants on
CUDA added two complete sets at −18 dB and five at the other gains. The
single-voice and delayed-copy controls gained no additional directions.
Multiple bearings persisted on 176/21,024 delayed-copy reads. Activity,
event counts and bearings were unchanged on the original 29,520 reads
across 369 development signals.

At −18 dB only 155/813 overlaps (19.1%) were complete. Both new successes
came from the first two groups. The remaining four groups showed no gain
at this setting. This is insufficient evidence for robust weak-voice
localization. Additional speech and rooms require separate evaluation.
