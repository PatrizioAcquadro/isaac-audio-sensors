# SDK paper | Acoustic validation

December 14, 2026. Phases 1A and 1B use previously inspected development
inputs. [[experiments/sdk-paper-baseline|Phase 0]] owns the live operating
point. [[experiments/physical-signal-comparison|September campaign]] owns
the original captures. Keep future evaluation stimuli and placements separate.

## Phase 1A | Why did activity differ?

**Received level and background energy interact at the detector threshold.**
Several adjustments reproduced the −3 dB median. They failed on quieter
segments or on the older recordings. Keep the SDK defaults.

The audit matched both 48 kHz source files and all 25 raw files by digest,
then checked native microphone samples against all physical sessions.
All 50 sessions retained order, geometry, masks and 5,440 contiguous
timestamps per domain. The original decisions and resolved bearings matched
at every block. Correlation recovered the 22 stored received origins. These
align scoring across channels without measuring emission time.

- **Fixed cohort.** Sixteen 8 s recordings at eight bearings and one ambient
  control. Score 3–7 s only. The 9.5 s playback exceeds the captured duration.
  No full source stop or live processing trace is available for this cohort.
- **Sweep cohort.** Six 20 s recordings at 0° and 90°, with separate 8 s
  ambient recordings before and after. Keep full-stream state across levels.
  All arms use the same nominal 0.60 m radius and −0.135 m relative height.
  The older stimulus contains the sweep burst itself. Repeats at the same
  bearing need not be independent repositionings.
- **Perturbations.** First add a simultaneous recording of all four quiet
  channels at its recorded level. Repeat without channel shifts. Next estimate
  effective gains on the older 12 takes at the six bearings other than 0° and
  90°. Subtract contemporaneous quiet power per channel, compare with simulated
  power in dB and average repeats within each bearing. The median angle mean
  gives +1.20 dB. Median centered contrasts recentered across channels give
  −0.68, +0.61, −0.87 and +0.93 dB. Apply them to the source before mixing
  ambient. The remaining four older sources and all six sweeps check these
  estimates. The groups share a bench and stimulus material. All are exploratory.

Median activity by relative playback level. The last column counts positive
instantaneous margins in the −3 dB burst, 39 complete blocks per recording.

| Signal | 0 dB | −3 dB | −6 dB | −12 dB | Crossings / 234 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Recorded | 100% | 97.4% | 25.6% | 0% | 234 |
| Analytic free field | 98.7% | 0% | 0% | 0% | 0 |
| Earlier ambient | 98.7% | 14.1% | 0% | 0% | 19 |
| Later ambient | 98.7% | 32.1% | 0% | 0% | 43 |
| Common gain alone | 98.7% | 5.1% | 0% | 0% | 5 |
| Channel contrasts alone | 98.7% | 0% | 0% | 0% | 0 |
| Common gain + earlier ambient | 100% | 97.4% | 0% | 0% | 211 |
| Both gains alone | 100% | 97.4% | 0% | 0% | 206 |
| Both gains + earlier ambient | 100% | 98.7% | 0% | 0% | 234 |
| Both gains + later ambient | 100% | 98.7% | 5.1% | 0% | 234 |

**Ranked evidence and next measurements**

1. **Level and background.** At −3 dB the recorded median margin was +1.45 dB
   versus −1.64 dB nominal. The earlier ambient component below 300 Hz alone
   reproduced the 14.1% median. Its complement gave 0%. Neither recording
   isolates device self-noise. Repeating the same noise from an offset of 2 s
   gave 28.2% and 21.8% across the two beds. Repeat the setup with longer
   bracketing ambient recordings. No quiet control triggered activity.
2. **Placement and directional response.** Comparing the identical 1.9 s
   interior of the source burst in the 300–6000 Hz band, the median recorded
   minus simulated level changed from −0.67 to +1.18 dB at 0° and from
   −1.61 to +1.36 dB at 90° across sessions. Both specified 56% output.
   Both gains with ambient reduced median channel mean absolute error from
   2.02 to 0.44 dB on −3 dB sweeps but increased it from 1.37 to 2.18 dB
   on the older check takes. Rotate the array and laptop separately. Fixed
   channel sensitivity, playback output and actual placement remain confounded.
3. **Spectrum and decay.** At 0 dB, median paired deviations were −2.70 dB
   at 300–1000 Hz, near zero at 1–3 kHz and +2.89 dB at 3–6 kHz.
   In the 300–6000 Hz band, power 10–60 ms after stop exceeded 350–550 ms
   by 12.5 dB. The recorded response includes the playback device and room.
   Compare repeated sweeps at two distances and after translating both devices.
4. **Gross timing or geometry error.** This is less consistent with the
   preserved activity gap and pair delays. Median take mean absolute delay
   residual against spherical paths was 0.145 samples recorded versus 0.009
   simulated on fixed sources. All active segment pair peaks had positive
   relative polarity. Cross-correlation can select reflected paths.

**Robustness.** The six −3 dB recorded fractions ranged from 97.4 to 100%,
both angle medians 97.4%. Moving the scoring intervals by ±5 or ±50 ms
gave medians from 94.9 to 100% versus unchanged 0%. Dropping each estimation
bearing in turn gave common gains from 1.09 to 1.31 dB and 94.9–97.4% with
earlier ambient. At −6 dB, measured angle medians were 28.2 and 25.6%.
Changing only spherical gain in the joint control to represent 0.55 or
0.65 m gave 15.4 or 0%. These are scenarios. There is no observed physical
distance series. Windows, reused ambient intervals and repeated processing
add no independent units. Two sweep bearings do not support population bounds.

**Observation consequences.** Fixed sources yielded median take errors of
3.5° versus 0.5°. Eight of 1,280 measured directions exceeded 20°, each a
miss and extra. Shifting references by ±5° gave 8–14 misses. At −3 dB the
sweeps yielded 230/234 active blocks, four misses and zero extras versus 234
nominal misses. Conditional measured error was 2°. At −6 dB, 35 crossings
supported 63 active blocks and 171 misses. All −12 dB blocks missed the
scheduled signal. Initial and standalone quiet gave zero activity. Post-burst
quiet gave 36/570 measured active blocks versus 16 nominal and 26 with both
gains and earlier ambient. Median 0 dB onset/offset was 96/154 ms measured
versus 100/146 ms nominal. At −6 dB it was 441/49 ms measured. Intermittent
activity may already be off at the scheduled stop. No estimate is absolute
latency or calibrated SPL.

## Phase 1B | Independent controls and reproduction

**Speech.** On the single Phase 0 speech input keep the −60 dBFS indoor
profile, residual noise and original scoring masks. Match pre-noise direct
power to room power pooled over channels using one multiplier per 100 ms
or one 1.692× multiplier measured over 5.2–5.5 s. At 2.8 s there was room
energy but no direct signal to scale. Of 73 scored endpoints after startup,
36 were active, 35 quiet and two unresolved. Both matches removed the 5.4
and 5.5 s double peaks and raised complete active sets from 34/36 to 36/36.
Both retained the 2.6 s quiet extra and introduced one at 7.6 s relative
to unscaled direct. Broadband level alone did not explain the double peaks.
These are scalar controls on simulated speech. The
[[experiments/sdk-paper-overlap|Phase 2B follow-up]] tests whether the
effect repeats on three additional development schedules.

**Geometry.** A single-sample WAV at 48 ms checked direct distance and a
mirrored source across an infinite floor at 343 m/s. Across eight bearings
and four radii, maximum peak errors were 0.498 and 0.473 samples. Pairwise
residuals stayed below one sample. Splitting at 50 ms changed no samples.
The initial generated probe places its spike 4 ms into a tone, accounting
for an apparent 64-sample discrepancy. Native controls included a blocker,
split reads and two-sided plane reflections.

**Reproducibility.** A new same-host environment using the saved public
3.0.0 wheel and freshly installed room dependencies matched all summary
fields for three Phase 0 synthetic captures. The freshly compiled specular
bridge matched byte for byte. All 1,122 host and 29 selected native tests
passed. An isolated Steam source rebuild using the existing dependency tree
failed exact qualification. The build ID, compiler comment and debug link
differed. The SDK rejected it. [Phase 4D](sdk-paper-runtime.md#clean-installation-on-december-15)
subsequently verified a [new public build](../topics/geometry-acoustics.md#build-the-qualified-providers)
with separate exact identities. The Phase 1 rebuild remains rejected.
[Phase 4H](sdk-paper-reproduction.md) subsequently reproduced the synthetic
pair and native builds on a second host. Transfer of the physical study
remains open.

**Local evidence.** Under `build/validation/sdk-phase1-20261214/`, see
`plan.md`, `REPORT.md`, `COMMANDS.md`, `paired/inventory.csv`, `effects.csv`,
`sensitivity.csv`, `robust.csv`, `matched.csv`, `geometry.csv`, `speech.json`,
`native-check.log`, `coverage.png` and `direction.png`. Only the synthetic
fixture is prepared for sharing. The lab kit is for development. No Phase 1C,
Phase 2 or final evaluation input was opened.

## Lab handoff

[Offline checker](../../../tools/validation/capture_check.py) uses the room
dependencies. Append two identical logarithmic sweeps and a distinct closing
marker to a 15 s mono 48 kHz PCM16 level sequence. The local development file
preserves every original sample. Check each six-channel 16 kHz PCM16 WAV
before moving the setup. Zero-based inputs 2–5 follow the nominal square
in the September campaign. The tool performs no acquisition.

```bash
python tools/validation/capture_check.py reference.wav --append-probes development.wav
python tools/validation/capture_check.py A.wav --seconds 28 --reference development.wav --angle 0
python tools/validation/capture_check.py quiet1.wav --seconds 30
```

- Exit 2 covers invalid format, wrong length, repeated or flat 50 ms blocks,
  duplicate channels, digital endpoints or unreliable alignment. Verify inputs
  before repeating. The marker screen retains the historical minimum absolute
  correlation 0.05 and maximum channel spread 5 ms.
- Exit 1 requests review. A 3 dB change flags a doubling of power, a 5 ms
  bookend shift exceeds the alignment screen and 1.5 samples is about half
  a side's maximum path delay. These are inspection cues, not acceptance
  limits. The checker compares chirp levels, or nominal burst halves for
  the older probe. Pair signs and delays use the nominal noise burst.
- Exit 0 still requires checking overruns, orientation on two axes, gain,
  playback settings, interference and analog distortion. A WAV alone cannot
  prove continuous capture or separate device clocks. The sweeps include
  the loudspeaker, surroundings and receiver together.

The local handoff in `build/validation/sdk-phase1-20261214/lab/` contains
`CHECKLIST.md` and `development.wav`. No capture took place. Six existing
level takes and two ambient controls were clear. Eight corrupted copies
triggered repeat or review, including a swap, inversion, level step and
bad marker. A synthetic round trip checks both bookends. The extended
sequence remains untested on the device.

## Reusable paired replay

Run at the checkout root with the SDK `room` extra. See the
[indoor installation](../../../examples/isaac_lab/indoor_benchmark.md)
for pinned dependencies. Use a fresh folder. Both WAVs in this example
are synthetic. The pair exercises a three-sample interchannel delay, a
change in level and a quiet tail.

```bash
export PYTHONPATH="$PWD/src:$PWD" OPENBLAS_NUM_THREADS=1
python -m tools.validation.paired_audio --fixture build/demo-pair
python -m tools.validation.paired_audio build/demo-pair/pair.json > build/demo-pair.json
```

[The scorer](../../../tools/validation/paired_audio.py) accepts relative
`recorded` and `simulated` WAV paths and a list of `segments` in the JSON.
Each row gives start and end in seconds and a clockwise bearing in degrees.
Use null only for scheduled quiet. Set `timed_bursts` only for isolated
bursts with known edges and a second of subsequent quiet or the end of the
file. Optional `ambient` adds a third replay at recorded level, repeating
all channels together. Input WAVs require matching channel order at 16 kHz.
Optional `positions_m` gives XYZ rows in that order. Default geometry is the
nominal four-channel square.

Set `recorded_origin_s` and `simulated_origin_s` to each stream's single
received reference origin. This adds an offset to scoring intervals only.
For a nonzero sample clock include `recorded_timestamps_ms` or
`simulated_timestamps_ms` with integer block starts. Supply channel masks
as Boolean rows under `recorded_validity` or `simulated_validity`.
Defaults are zero-based clocks and all channels valid. The tool rejects gaps
and partial blocks. Start a new replay for each uninterrupted take.

- Per-block output keeps the timestamp, masks, margin, decision, azimuth
  and ambiguity. The unchanged detector uses −40.5 dBFS on any channel,
  50 ms blocks, a 100 ms minimum and 100 ms allowed silence. Maintained DOA
  uses 250 ms of causal history. An invalid block without a decision is
  excluded from coverage. A missing bearing on a valid source block costs
  a miss. A bearing outside 20° costs both a miss and an extra.
- Per-segment summaries count only contained blocks. Response times use the
  first active contained endpoint and first inactive endpoint after the stop
  within one second, when detected. Signal statistics use the sample interval.
  These include channel RMS in dBFS, Welch power below 300, 300–1000, 1000–3000,
  3000–6000 and 6000–8000 Hz, and interpolated correlation lags in samples for
  lexicographic pairs, second channel relative to first. Null marks unavailable
  values including digital silence. Invalid channels suppress signal summaries.
- The fixture yields 20 crossings and 19 active blocks versus zero and zero
  during the burst. Two quiet extras persist on the louder side. The clean
  wheel and checkout agreed on every block. See the local `synthetic-pair.zip`
  for portable inputs, expected output, commands and source.
