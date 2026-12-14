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
