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
and `spherical.csv` for the final 3D score. Priorities are weak-source
recall without false partners, reflected elevation ambiguity and actual
delivery cost across longer runs. No physical captures or reserved cases
were used.
