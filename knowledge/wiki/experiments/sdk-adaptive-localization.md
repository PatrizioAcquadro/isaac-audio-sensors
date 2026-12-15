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
and [Lab bindings](../topics/isaac-lab-integration.md#adaptive-localization).
At 16 kHz add `localization_adaptive=True` to the 200 ms dynamic profile
with WPE off, peak contrast and 0.98 spatial coherence. Use the indoor
−60 dBFS threshold only as a development reference.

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
