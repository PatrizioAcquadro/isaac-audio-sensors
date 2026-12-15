# SDK paper | Motion and transient response

December 14, 2026. The [benchmark guide](../../../examples/isaac_lab/indoor_benchmark.md#motion-and-transient-checks)
reproduces the public probe. The local study under
`build/validation/sdk-2c-2d-20261214/` includes the protocol, commands,
private speech controls, original timestamps, predictions and summaries.

## Matched inputs

Reuse one of the [[experiments/sdk-paper-overlap|2B speech schedules]]
and a public sequence of nine broadband bursts. Each signal follows the
same seven paths, in opposite run order. The 2.25 m source orbit sweeps
±35° at up to 1 m/s. The receiver rotates through ±90° at up to 90°/s
or moves laterally through ±0.75 m at up to 1 m/s. Its translation
changes the distance to the source. Joint combines orbit and yaw.
Combined adds translation. The last path uses four 60° turns at 300°/s
with abrupt starts and stops. These are scripted pose commands updated
at 60 Hz with quasi-static propagation. They do not measure robot dynamics
or physical Doppler accuracy.

Use one square array, four 16 kHz channels, qualified third-order native
Geometry in the public room, −65 dBFS self-noise with seed 11700 and the
−60 dBFS detector. Keep the 15 Hz RGB-D camera and 64 moving bodies.
The live CUDA control has 200 ms of context and 0.98 coherence filtering.
Replay also covers unfiltered 200 ms and the historical 750 ms WPE profile.
The latter changes both context and dereverberation. Timing applies only
to the live profile. These are repeated measures on two inputs.

Use the original 100 ms reads, room power and native order-zero direct
power against the received noise floor. Room-only activity is unresolved.
Match one-to-one within 20° of the current local bearing. A complete set
has a match and no extras. Report assigned errors including wrong bearings,
and count missing estimates separately. A quiet or unresolved bin ends
an active error streak. Keep the original warm-up in onsets and gaps.
Use the common endpoints from 0.8 to 8.0 s for profile comparisons.

## 2C | Accuracy at the endpoint

Nine of fourteen live runs passed both original gates. The five failures
were both stationary controls, both abrupt turns and the rotating receiver
with bursts. None failed timing. In the table each pair is **speech / bursts**.
Every row has 66 / 47 resolvable active reads after startup. The other 7 / 26
are 5 / 26 quiet and 2 / 0 unresolved. The angular p95 counts assigned
pairs, including assignments outside the gate. The longest gaps use all
80 endpoints. Missing means no valid match, even if an estimate was returned.

| Motion | Complete | Misses | Extra active peaks | p95 error (°) | Longest missing (ms) | Longest incomplete (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Static | 50 / 33 | 1 / 3 | 15 / 11 | 0.8 / 0.6 | 100 / 100 | 200 / 200 |
| Source only | 62 / 44 | 1 / 3 | 3 / 0 | 8.8 / 8.4 | 100 / 100 | 100 / 100 |
| Rotate receiver | 62 / 42 | 1 / 3 | 3 / 2 | 10.9 / 8.1 | 100 / 100 | 100 / 100 |
| Translate receiver | 65 / 44 | 1 / 3 | 0 / 0 | 7.9 / 5.8 | 100 / 100 | 100 / 100 |
| Joint | 64 / 44 | 1 / 3 | 1 / 0 | 14.1 / 11.7 | 100 / 100 | 100 / 100 |
| Combined | 64 / 44 | 1 / 3 | 1 / 0 | 13.6 / 14.6 | 100 / 100 | 100 / 100 |
| Abrupt turns | 53 / 34 | 6 / 8 | 12 / 10 | 26.9 / 28.1 | 200 / 200 | 200 / 300 |

The stationary controls have the lowest angular errors and many extra
directions near 180°. A moving source also changes reflection paths.
These runs cannot establish a general benefit from movement. On each speech
path the detector missed the first active bin at 1.1 s. With bursts the
common misses were at 2.9, 4.2 and 7.2 s, all with inactive detectors.
The two extra peaks at 1.5 and 4.9 s drop the rotating burst case to
42/47 (89.4%). The ±3 dB mask checks kept the same pass/fail split for
the active-set fraction. Thresholds stayed fixed.

A stale candidate fails the current gate but matches a direct bearing from
one to four reads earlier in the same segment, after more than 20° of
change. There was one such extra on combined speech. Smooth paths had no
missing match with a stale candidate. The test has no eligible windows
for the source-only, translation-only or static paths. During abrupt turns
5/19 eligible speech reads and 5/15 eligible burst reads had a stale
candidate and no current match. Restricting errors to successful matches
would give only 6.8° and 5.4° p95 over the full clips.

The existing diagnostic fits past directions on single-estimate reads
with at least 20°/s of motion. Smooth yaw fit 50 ms on 52 speech reads
and 80 ms on 36 burst reads. Joint fit 60 ms on 49 and 70 ms on 34.
Translation fit 80 ms on 28 and 10 ms on 19. The abrupt controls lack
ten eligible reads. These fits depend on content, motion and selection.
All scores use the original endpoint.

## 2D | Starts, stops and recovery

Every path had two speech and eight burst onsets on the 100 ms direct
grid. The live profile answered 70/70 with a correct direction, half
at 100 ms and half at 200 ms. The detector answered 42 at 100 ms and
28 at 200 ms. On the finer grid there were nine scheduled bursts per
path. All 63 had a correct direction in an overlapping read within
40–170 ms of the first 10 ms direct bin, including the 40 ms burst.
Each had a complete set within 200 ms. These include seven held responses.
The 100 ms pause at 5.65 s straddles the read boundary. On every path
the detector stayed active at the restart. There was no distinct rising
edge or whole quiet bin in that pause.

Across the other 56 gaps including the final stops, the first inactive
read occurred 240–300 ms after the end of the last direct 10 ms bin.
The detector remained active in 56/210 fully quiet bins with 63 directions.
The seven additional room-only bins were all active with nine directions.
The maintained 50 ms detector frames permit two trailing silent frames.
The measured delay also includes grid alignment and room response.
It is not a measured reverberation time.

| Turn stops at (s) | Speech recovery (ms) | Burst recovery (ms) |
| ---: | ---: | ---: |
| 1.40 | 100 | 100 |
| 2.20 | 0 | 0 |
| 5.20 | 100 | 100 |
| 7.05 | 50 | No direct reference |

First match and first complete set coincided in these live recoveries.
Zero means the estimate already matched at the stop read. At 1.4 s the
target was −60° and the speech estimate was −15.8°. The next read was
−48.1°. The final turn occurs during the controlled pause. The 7.15 s
restart on this path got its first match at 7.3 s. A later segment never
repairs a missed response.

## Delivery and validation

Each eight-second run had 480 ticks, 128,000 samples per channel, 120
valid RGB-D reads and 80 observations. All 14 three-second resets reproduced
the corresponding PCM and observation prefixes exactly. Reconstructing
the local bearing from 9,240 measured and reset poses differed from the
command by at most 0.000025°. No windows were lost. No discontinuities,
truncations, ambiguity flags or competing GPU work were observed.
The original joint speech PCM, observations and existing reference fields
matched the 2B archive exactly.

Startup took 7.82–8.21 s. Delivery averaged 9.97–9.98 Hz per run.
Over 70 steady reads per run the final-block p95 range was 9.9–11.8 ms.
The scheduled delivery p95 was 19.7–23.0 ms and no steady read was
over 100 ms late. From the scheduled start of each of the 70 live onset bins, the first
correct output was ready within 111–234 ms including processing. Each path was timed once.
The data cannot establish sustained throughput or a speed advantage.

## Profile comparison

These are pooled read counts on the common grid. The repeated signals
and overlapping windows do not supply independent trials. Quiet extras
use the same grid, so they exclude the early gap in the burst audit.

| Profile | Speech complete / 462 | Burst complete / 329 | Misses / active extras | Quiet directions / 217 |
| --- | ---: | ---: | ---: | ---: |
| 200 ms, 0.98 coherence | 420 | 285 | 38 / 58 | 67 |
| 200 ms, filter off | 42 | 15 | 35 / 1,186 | 155 |
| 750 ms, WPE | 190 | 146 | 124 / 596 | 89 |

The unfiltered profile missed three fewer directions but often returned
multiple estimates. Only 10/63 bursts got a complete set before their end.
The longer profile improved stationary speech to 64/66 and stationary
bursts to 44/47. It left speech without a match for up to 900 ms during
smooth yaw. It missed 9/70 direct segments and 10/63 individual bursts.
Seven of these bursts fell entirely within warm-up. The other three were
the 5.75 s joint restart and the 2.85 and 3.70 s combined bursts.
The coarse grid hides the joint restart. None of these results supports
changing an SDK default.

### Replay precision

The independent scalar paths agreed with live activity and counts on
1,120 reads. Maximum paired bearing difference was 0.00011°, within
the predeclared 0.1°. The first CUDA replay used nominal array coordinates.
Its first difference was stationary speech at 1.2 s. It differed on
331/1,120 reads by at most 0.000062°. The Lab binding stores microphone
offsets in float32. Using those same coordinates reproduced all 905
bearings, activity, masks, availability and truncation counts exactly.
No assignment changed for any profile at 0 or ±3 dB. The CUDA replay
helper now respects each localizer's context, keeping one or seven warm-up
reads unavailable. The production detector and localizer are unchanged.

## Diagnostic | Removing reflections

After the static failure, repeat the [[experiments/sdk-paper-overlap|2B direct controls]] for static, smooth yaw and abrupt turns on each input.
The six reflected CUDA replays first reproduced the matched predictions
exactly. Keep the original labels and noise. The second direct control
matches pooled clean power with one gain per 100 ms across channels.
On each burst path seven bins with a room tail and zero direct signal
could not be scaled. None of the speech bins had this limitation.

| Path | Complete in room | Direct only | Level-matched direct |
| --- | ---: | ---: | ---: |
| Static | 50 / 33 | 65 / 44 | 65 / 44 |
| Smooth yaw | 62 / 42 | 65 / 44 | 65 / 44 |
| Abrupt turns | 53 / 34 | 61 / 40 | 60 / 38 |

Pairs use the same 66 speech and 47 burst reads. Both direct controls
removed all 26 static and five smooth-yaw extra active directions.
Under level matching the turns still produced four speech and six burst
reads with only stale candidates. The corresponding unscaled counts were
three and four. Reflections contribute to duplicates in this room.
They cannot fully explain the error during rotation. The controls do
not isolate the effects of context length, detector state or solver behavior.

## Dynamic localization in Core and Lab

December 15, 2026. The optional
[[topics/isaac-lab-integration#Dynamic localization|dynamic setting]]
at `5532a8f` builds on peak contrast at `5a08ff1`. Both controls remain
available. See the [Core example](../../../examples/core/dynamic_localization.py)
and [Lab commands](../../../examples/isaac_lab/indoor_benchmark.md#motion-and-transient-checks).
The earlier sections describe the original hard filter and study.

### Selection

[LOCATA](https://arxiv.org/pdf/1909.01008#page=19) discusses the need for
enough speech context while geometry changes. The frequency-domain
beamformer of [Valin et al.](https://arxiv.org/abs/1602.08139) motivated
a short steered search within a longer event estimate.
[Wilson and Darrell](https://www.ee.columbia.edu/~dpwe/e6820/papers/WilsD06-preceff.pdf)
used spectral energy changes to weight localization evidence in rooms.
Here we tested changes in received energy together with spatial support.
The numerical criteria are empirical.

At 1.3 s during the first speech turn the 200 ms bearing was 354° for
330° truth. The last four 25 ms scans peaked at 355°, 345°, 330° and
325°. The new fit returned 320°. At 1.4 s it returned 305° for 300°
instead of 344°. Simply zeroing the older 100 ms lost 27 motion matches
and 26 on the three overlap schedules. Following the latest scan lost
85 motion matches. Monotonic movement of four peaks recovered eight
but lost five on other inputs. Comparing six slices with a static fit
recovered nine without those losses. A tenfold power drop and weak
spatial response alone lost 22 matches on other streams. Requiring a
steady diffuse floor preserved the soft continuations. We froze both
checks before generating new development scenes.

### Original inputs at the same endpoints

Both controls reproduced the archived counts, activity, masks and
assignments over 1,120 reads each on the same PCM. All profiles below
use 200 ms, WPE off, 0.98 coherence and the same 10 Hz observations.
The screens are **replay quality** on two inputs repeated over seven
paths. The live hard control separately passed 9/14 joint screens.

| Measure | Hard | Peak contrast | Dynamic |
| --- | ---: | ---: | ---: |
| Passing paths | 9/14 | 13/14 | 14/14 |
| Complete active sets | 705/791 | 753/791 | 762/791 |
| Speech turn at 300°/s | 53/66 | 60/66 | 64/66 |
| Burst turn at 300°/s | 34/47 | 39/47 | 44/47 |
| Extra active directions | 58 | 10 | 1 |
| Quiet directions in 210 gap reads | 63 | 54 | 0 |

From peak contrast to dynamic, stale misses fell from 5 to 1 of 19
eligible speech reads and 5 to 0 of 15 burst reads. Turn coverage
remained 65/66 and 44/47. The longest missing and incomplete runs both
fell from 200 to 100 ms. Recovery at the first and third turn stops
improved by one read. Assigned p95 fell from 26.88° to 8.06° on speech
and 28.14° to 9.25° on bursts. Valid-only burst p95 rose from 5.35° to
9.00° as five formerly wrong estimates became matches. At 7.0 s speech
still had a 38° error. All six other paths kept 65/66 and 44/47 complete.
Direct-only turns improved from 62 to 63/66 and 39 to 43/47. The
level-matched controls improved from 61 to 62/66 and 38 to 43/47.

The original 70/70 segments still received an accurate response within
200 ms and all 63 individual bursts within 170 ms. All seven 40 ms cues
matched at 100 ms, after the sound ended. In 49 of 56 observable gaps
the first empty direction set came 100 ms earlier. The remaining seven
were unchanged. The 54 prior quiet directions occupied 49 reads.
Detector activity stayed high on 56/210 quiet reads. Seven room-only
reads retained seven directions. Seven restarts crossed no full quiet
read and had activity held throughout. No extra edge was generated.

### Fresh development controls

Four new turning cue paths at −250, +200, −400 and +350°/s improved
from 170 to 188/204 complete and from 1 to 4/4 passing. Stale misses
fell from 18 to 1 of 74 eligible reads. The slowest correct burst
response fell from 430 to 230 ms. The other 39/40 were within 160 ms.
Eleven starts were held. Quiet directions fell from 20 to two in 94
gap reads with unchanged activity on 32. Static cues kept 190/204.
Four new speech turns stayed at 167/191 with 12/52 stale misses and
only one pass. Their static twins kept 180/191.

For a 47 ms pause, compare the returning cue with its omitted twin.
A shared endpoint counts only for the earlier burst. At the first
correct response, 2/8 then 4/8 pairs had a bearing only in the returning
case. By 200 ms this rose from 6/8 to 8/8. Activity was still high on
both sides at the first response in all eight. Two of four omitted
turning schedules still failed the quality screen.

Across 476 dependent replay streams there were no lost matches or new
extras on resolved common reads at zero or ±3 dB presence. The
[[experiments/sdk-paper-overlap|overlap controls]] retained 145/190
complete sets and 33/64 weak overlaps. The previous 24 speech pairs
kept 301/498 weak overlaps and 45 noise variants kept 724/1,001.
All three archived soft returns stayed distinct from their paired
cutoffs. Across 67 cuts only 33 of 3,159 subsequent reads changed,
all quiet. The 440 delayed-copy and independent-source checks kept
their previous failures. Silence and noise alone yielded zero reports.

### Live comparison under load

Each pair had identical PCM and used the original 15 Hz RGB-D load.
Six peak contrast controls and seven dynamic trials were new. The
standard-room pair used the preceding live control. Each cell gives
complete active reads. Both profiles passed timing in all seven cases.

| Scene | Peak contrast | Dynamic | Dynamic joint gate |
| --- | ---: | ---: | --- |
| Native original speech turn | 60/66 | 64/66 | Pass |
| Native original cue turn | 39/47 | 44/47 | Pass |
| Native new cues at 360°/s | 41/49 | 46/49 | Pass |
| Analytic new cues at 360°/s | 40/49 | 44/49 | Fail |
| Native new speech at 240°/s | 53/61 | 53/61 | Fail |
| Native combined motion with new cues | 44/50 | 44/50 | Fail |
| Native standard speech pair | 59/64 | 59/64 | Pass |

The standard pair kept 26/28 weak overlaps. Joint passes rose from
2/7 to 4/7. SDK p95 ranged from 13.07–14.59 ms before to 13.92–18.93 ms
after. Scheduled delivery p95 rose from 23.35–25.52 to 24.06–30.99 ms.
Peak framebuffer stayed at 4,729 MB. The original 40 ms cue reached
the SDK about 122 ms after binned arrival. All reset prefixes reproduced
the first 30 reads exactly. Loaded CUDA replay matched all 1,120 reads.
A separate 195-stream scalar comparison covered 15,600 reads with
equal counts, activity and matches, maximum deviation under 0.00011°.

On the new voice the fit at 1.3 s pointed to 335° for 336° truth but
had weak support in one slice. The old 357.8° bearing remained. Three
analytic doubles survived because motion refinement protects multiple
sources. In combined motion the detector missed the 2.9 s read of a
40 ms cue. At 3.0 s a bearing arrived in an unresolved window. Neither
version earned a match. The follow-up below uses these failures for development.

Local evidence in `build/validation/sdk-current-20261215/` includes
`PLAN.md`, `SELECTION.md`, `REPORT.md`, `COMMANDS.md`, `TABLES.md`,
`episodes.csv`, `paired.csv`, `bursts.csv`, `restart.csv`, `turns.csv`,
`live.csv`, `live.json` and `diagnostics.log`.

## Speech turns and late arrivals

December 15, 2026. Compare the first dynamic implementation at
`5ecc8ee` with `edb1660` using the same PCM and endpoints. Both are
opt-in. Hard filtering and plain peak contrast reproduced 705/791
and 753/791 complete sets in CUDA replay. All counts below retain the
preceding 73-read comparison, 80-read response audit and 20° assignment.

### Why the two changes

At 1.3 s the 240°/s speech path had minimum slice support 0.283.
[Valin et al., section 4.2](https://arxiv.org/pdf/1602.08139#page=7)
explain why equal phase weighting gives noise-dominated bins too much
influence. Our [motion check](../topics/isaac-lab-integration.md#dynamic-localization)
uses a local spectral median. It retained the original path and raised
minimum support to 0.542. The estimate changed from 357.8° to 335°
for 336° truth. Fitting on the weighted spectrum alone lost eight
development matches, including a change from 0.8° to 80° error.
The selected fallback also compares the path to a switch between
fixed directions. On this stream the motion change alone recovered
one complete set, the arrival change alone recovered another, and
together they moved the result from 53 to 55/61.

[Wilson and Darrell](https://www.ee.columbia.edu/~dpwe/e6820/papers/WilsD06-preceff.pdf)
studied energy increases as localization cues in rooms. A single 10 ms
threshold crossing would have activated 61 quiet development reads.
Requiring a sustained rise across microphones and a coherent final
slice recovered the 40 ms cue in combined motion. At 2.9 s the bearing
was 356.3° for 359.1° truth. The read came 30 ms after the first direct
bin. Delivery added 19.2 ms, past the last direct bin. Activity was
already high at the preceding read.

### Matched outcomes

| Development set | Complete before | Complete after | Stale misses before → after |
| --- | ---: | ---: | ---: |
| Original 300°/s speech | 64/66 | 65/66 | 1 → 0 of 19 |
| Original 300°/s cues | 44/47 | 47/47 | 0 of 15 both |
| Four earlier speech turns | 167/191 | 171/191 | 12 → 10 of 52 |
| Four earlier cue turns | 188/204 | 199/204 | 1 of 74 both |
| Four fresh speech turns | 164/200 | 171/200 | 11 → 6 of 41 |
| Four fresh cue turns | 111/144 | 127/144 | 4 → 3 of 46 |

All 14 original replay screens still passed on two signals repeated over
seven paths. Complete sets rose from 762 to 784/791. All 70 segments
responded within 200 ms and all 63 bursts within 170 ms. Twenty-one
responses advanced from 150 to 50 ms. The original 40 ms cue still took
100 ms. Quiet gaps retained zero directions, activity on 56/210 reads
and seven held restarts. Seven additional room-only reads kept a bearing.

After freezing both rules, we generated four new sentences and four
impact and sweep schedules with varied grid offsets at +280, −330, +430
and −190°/s. Matched static, omitted, alternating and overlapping speech
controls bring the count to 32 streams. Assigned speech p95 on turns fell
from 25.8° to 19.2°. Active extras fell from 17 to 12. Worst gap stayed
300 ms. Only one speech and one cue turn passed the whole screen, up
from none. All four static cue twins passed. The turning schedules went
from 45 to 48/48 individually matched bursts, including 14 to 16/16
at 40 ms. Only 34/48 matched by the binned offset. Held starts rose from
4 to 7. At the first correct read 15/16 omitted twins had no bearing.
One omission still produced a bearing at 60 ms and cleared by 160 ms.

No lost matches or added extras appeared at nominal or ±3 dB presence
across the earlier 476 streams or the 32 new ones. The original weak
overlaps stayed at 33/64, standard pairs at 301/498 and independent
noise at 724/1,001. All three soft returns remained distinct from
matched cuts. The 440 echo and independent-source outputs stayed
unchanged. Five detector negatives retained 118/365 active reads
and five directions, all five from continuous near-threshold noise.

### Loaded delivery and limits

Seven matched loaded paths improved from 4/7 to 7/7 joint passes.
Three new native pairs improved from 0/3 to 3/3. Speech at 320°/s
rose from 42 to 45/48, combined motion with new cues from 29 to 35/36,
and the omission control from 25 to 29/30. All four omitted sounds had
no bearing at the paired first correct read. Six of twelve new bursts
were delivered by binned offset, up from five. Across the ten revised
runs SDK p95 ranged from 15.0 to 16.1 ms and scheduled delivery p95
from 24.3 to 26.5 ms. Peak framebuffer was 4,729 MB. All 800 revised
reads reproduced on CUDA. Core agreed on counts, activity and assignments
within 0.00006° on these runs. Reset prefixes matched the first 30 reads.

At 430°/s one long cue took 290 ms. Two early slices preceded arrival,
then two simultaneous estimates blocked correction even with a good
motion path. Next test paths starting at the first coherent slice and
check whether a second independent wave remains after explaining motion.
Keep true overlaps, abrupt switches and omitted returns in that comparison.
This pilot supports an experimental setting only.

Local evidence in `build/validation/sdk-arrivals-20261215/` includes
`PLAN.md`, `SELECTION.md`, `REPORT.md`, `COMMANDS.md`, `TABLES.md`,
`ablation.csv`, `diagnose.csv`, `groups.csv`, `changes.csv`, `bursts.csv`,
`restart.csv`, `turns.csv`, `live.csv` and `live-response.csv`.
