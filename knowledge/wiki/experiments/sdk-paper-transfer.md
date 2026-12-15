# SDK paper | Sound, array and confidence assessment

December 15, 2026. This development assessment covers 2E–2G of the
[[decisions/publication-roadmap|publication roadmap]]. The SDK stayed at
`edb1660` in checkout `441b578`. No algorithm, threshold, calibration,
backend or default changed. No reserved data or new physical captures.

For the later SDK changes and matched reruns see the
[adaptive localization study](sdk-adaptive-localization.md).

## What the counts measure

The [motion controls](sdk-paper-motion.md#speech-turns-and-late-arrivals)
reproduced 784/791 complete sets, 63/63 original bursts and 48/48 later
turning bursts, 34 by the binned offset. The weak-pair replay preserved
the assignments at all three reference levels. All 36 archived stationary
cases agreed on activity and count between Core and CUDA over 1,440 reads.
These recordings have different placements across layouts.

For the new 369 mixtures, use 16 kHz, −60 dBFS detection, nominal −65 dBFS
self-noise and 100 ms reads. The square anchor uses 200 ms of history,
no WPE, 0.98 coherence, peak contrast and dynamic localization. Compare
the same PCM within each layout. The matched direct and third-order room
inputs use the qualified native Geometry libraries, 60 Hz poses and
separate renders for each physical configuration. Reference powers,
source positions, schedules and counts stay outside inference.

[One-to-one scoring](../../../tools/validation/lab_perception.py) uses
the current local direction within 20°. A complete set requires every
direct match and no extra. Measure activity against received power above
the noise floor. Keep reads with audible but sub-floor direct components
separate from both quiet and fully resolvable reads. Compare after 750 ms.
Keep all reads for onsets, stops, mask checks and live replay. Rescore at
±3 dB without changing predictions. The three source blocks reuse signals,
noise and geometry. Counts describe these cases only.

## 2E | Sound variety

The anchor used four recorded speech clips in two schedules and one
new synthetic sentence. Three examples each of alarms, knocks, impacts
and environmental noise used synthesized proxies on the same three
paths. The noise target was a localized source. Independent microphone
noise was a separate negative. No classifier was evaluated.

| Nominal isolated sound | Active / received | Complete / resolvable | No bearing | Active extras |
| --- | ---: | ---: | ---: | ---: |
| Speech | 168/168 | 161/163 | 2 | 0 |
| Alarm | 131/138 | 57/135 | 68 | 10 |
| Knock | 52/57 | 41/47 | 6 | 0 |
| Impact | 59/62 | 50/54 | 3 | 1 |
| Directional noise | 136/137 | 130/132 | 2 | 0 |

Fixed gains preserved waveform differences. At 0 and −9 dB, complete sets
were 439/531 and 316/457. At −18 dB, activity covered 190/347 received
reads, but 304 were unresolved. Only speech had resolvable reads, with
25/43 complete. At −27 dB none of 13 received reads triggered activity
and no direct direction qualified. With interference, speech matched
63/133 nominal overlaps and 0/40 at −18 dB. The competitor matched all
40. Independent −58 dBFS noise produced 17 bearings on 219 quiet reads.
The −62 dBFS, self-noise and silence controls produced none.

At nominal level 46/48 short events matched on at least one overlapping
read. Just 28 offered an eligible endpoint by offset and 20 matched in
time. Six began with activity already held. Compare the actual delivery
time before relying on brief sounds.

Three live runs used the same 11-event synthetic sequence, one RTX 4090,
64 moving bodies, 15 Hz RGB-D and 10 Hz observations. All met timing
with 24.1–24.7 ms scheduled p95 and no missed updates. None passed quality.
Native static reached 33/46 complete sets, native turning 37/46 and
analytic turning 40/47. The analytic path also lacked added self-noise.
Each run delivered one of seven short and all four longer sounds by the
last 10 ms direct bin. All 240 observations replayed exactly on CUDA.
All three 30-read reset prefixes agreed. An initial wrapper lock conflict
stopped before Kit startup. The retry left the project lock to the benchmark.

## 2F | Layout, mount and room

For ten repeated inputs, compare the shared peak contrast profile with
dynamic off. The five-microphone raised layout adds a center microphone
40 mm above a 60 mm square. The planar control is a 66 mm square.

| Geometry and axis | Direct static | Direct turn | Room static | Room turn |
| --- | ---: | ---: | ---: | ---: |
| Square azimuth | 336/361 | 296/361 | 277/361 | 245/361 |
| Raised azimuth | 335/361 | 296/361 | 281/361 | 243/361 |
| Raised 3D | 335/361 | 295/361 | 251/361 | 221/361 |

Requesting dynamic on raised left all 5,440 reads unchanged. The effective
option was off. The square exposed no elevation. Its direct PCM was
identical across ±20° source elevations on both test sounds. Raised 3D
reached 134/146 direct and 123/146 reflective on those elevations.

With dynamic on square, direct static reached 346/361 and room static
290/361. Two alarms accounted for 58 of the 61 direct-only gains.
Changing only absorption from 0.4 to 0.7 reached 320/360. Rotating the
mount +90° gave 284/361. Translating +0.25 m on X gave 291/362.
Use local +X forward and +Y right. Verify channel order and pose before
interpreting new-room errors. An integer-lag check on 60 direct impact
channels agreed with surveyed delays within half a sample. These are
scripted rigid mounts without body scattering or hardware calibration.

## 2G | Confidence and ambiguity

Inspect the [[topics/isaac-lab-integration|Lab masks]] and
[[topics/public-contracts-and-recording|Core fields]]. Activity-only is
the Lab default and requires a threshold. Enabling DOA alone uses
750 ms WPE for the multisource role. On the 531 nominal reads this
produced 382 complete sets. The 200 ms unfiltered, hard, peak contrast
and dynamic settings produced 154, 399, 415 and 439. New paired Core
and CUDA checks agreed within 0.003° across 3,360 replay reads.

The experimental square returned 5,690 bearings across 13,840 reads.
None had confidence. After startup, it completed 4,067/4,698 single-source
sets and 173/483 overlaps. Of those overlaps, 255 had only one bearing.
There were 185 directions in 6,612 quiet reads. A selected bearing
can therefore be wrong or incomplete. No detection probability was present.

Two 66 mm stereo baselines used the 250 ms scalar role. CUDA entity
localization rejected collinear geometry. Activity-only CUDA and the
scalar Lab reference ran. Across 4,326 resolvable reads with mirror
alternatives more than 40° apart, 3,967 returned pairs and 3,307 covered
both rays. Another 87 were unresolved without candidates and 272 had
no observation. There were zero unsupported selections. All 5,368
occupied stereo observations across the full timelines had numeric
zero confidence. Preserve the alternatives as one observation.

On the same square mixtures, separate single-estimate Core plugins used
the current 100 ms block. Of 4,698 resolvable single-source reads,
GCC-PHAT least squares selected 4,405 bearings and matched 3,787.
SRP-PHAT selected 3,523 and matched 3,240. GCC scores below 0.10 still
matched 397/945. A turning impact at 0.617 missed by 23.2°. SRP's
0.25–0.50 band matched 913/1,037, below 1,756/1,851 in the preceding
band. Neither score supports a common cutoff or probability claim.

At 400 ms on the first direct impact both plugins returned numeric
scores while the frame localization status remained `unavailable`.
The single-estimator branch of
[the pipeline](../../../src/isaac_audio_sensors/core/perception.py)
writes estimator diagnostics to the observation. Consumers relying
on the frame status alone would miss valid evidence. No fix was attempted.

## Reproduction and decision

The ignored `build/validation/sdk-2e-2g-20261215/` directory contains
`PLAN.md`, `COMMANDS.md`, `REPORT.md`, `reproduce.py`, `cases.csv`,
`scores.csv`, `windows.csv.gz`, `delivery.csv`, `transfer.csv`,
`stereo.csv`, `masks.csv`, `reliability.csv`, plots and raw outputs.
The [observation audit](../../../tools/validation/observation_audit.py)
keeps missing values and mirror alternatives distinct. Review reflected
tones and weak overlaps first, then useful delivery deadlines and how
consumers should treat unscored directions. Generalization to independent
rooms, robots and physical sound sources remains untested.
