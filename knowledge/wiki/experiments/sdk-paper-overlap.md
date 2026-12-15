# SDK paper | Overlap and reflection controls

December 14, 2026. Development measurements on the
[[experiments/sdk-paper-baseline|Phase 0]] microphone mixtures and three
additional single-voice runs. See the [benchmark guide](../../../examples/isaac_lab/indoor_benchmark.md#matched-overlap-and-reflection-checks)
for the reusable comparison. The local protocol, commands, per-window
records and summaries are in `build/validation/sdk-2a-2b-20261214/`.

## Comparison rules

Keep the original 16 kHz four-channel array, −60 dBFS activity detector,
200 ms context, 100 ms updates, no WPE and 0.025 peak threshold. Assign
directions one-to-one within 20°. Use the original room masks at 0 dB.
A direct component below the floor with received activity makes a window
unresolved. Exclude those windows and the first seven endpoints from the
main counts. Keep all timestamps and masks for replay. Rescore at ±3 dB
without changing the estimates. The same clips recur in different schedules.
The windows, controls and reruns are correlated.

## 2A | Where the quieter voice disappears

Re-rendering the three Phase 0 episodes with the qualified native libraries
reproduced all ten saved fields. The two isolated room signals summed with
the original residual reproduced every float32 sample. The isolated signals
serve only to measure how much support survives a filter derived from the
mixture. Source 1 has a −9 dB input gain. Instantaneous received levels vary.

The original scalar control reproduced 33 lost weak matches and one gain,
including 31 losses during overlap. All 33 were still active. The hard
filter applies two changes before the fit. It removes time-frequency cells
and changes which frequencies enter the 48-band sample. The separate
controls below isolate these effects. All use unmasked band power and the
original snapshot divisor. The soft alternative scales covariance power by
`0.02 / max(0.02, 1 − squared coherence)` on energetic cells. It keeps the
same threshold and introduces no source-count prior.

### Energy and spatial covariance

In the original 33 losses, the median fraction of the weak stem's eligible
spectral energy that survived hard masking was 11.8%. The corresponding
primary fraction was 27.3% across the 32 contexts with primary energy.
The energy floor alone retained a median 99.8% of eligible weak energy.
The median number of available bands fell from 365 to 43, with just six
selected frequencies in common. The mask is computed on the mixed channels,
then applied to the isolated channels for diagnosis. These are fractions
before thinning to 48 bands.

For each selected band form the spatial covariance with the original
mixture normalization. Evaluate its quadratic form along the unit steering
vector at the weaker source's endpoint bearing. Average over selected bands
within each window. This measures support before the sparse fit. It is
neither a probability nor the eventual peak score. The mixture includes
cross terms. The isolated projection measures only the weak stem's own term.

| Control | Median mixture projection | Median weak term |
| --- | ---: | ---: |
| Off | 0.400 | 0.147 |
| Hard-selected bands without masking | 0.621 | 0.234 |
| Hard mask on original bands | 0.035 | 0.007 |
| Hard mask and hard-selected bands | 0.215 | 0.047 |
| Soft weights on eligible bands | 0.097 | 0.033 |
| Soft weights on hard-selected bands | 0.371 | 0.109 |

The hard mask removed directional evidence before regularization. Selecting
the remaining coherent bands compensated for some of that loss. Holding
the bands fixed shows why changing the weights and the frequency set in
one step can hide a useful effect. The measurements cannot assign all
misses to the mask or separate every contribution of the sparse fit.

### Development decision

| Control | Complete / 190 | Weak / 72 | Weak during overlap / 64 | Misses | Active extras | Quiet events / 23 windows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | 51 | 47 | 40 | 34 | 185 | 8 |
| Hard-selected bands only | 101 | 35 | 28 | 46 | 76 | 12 |
| Hard mask only | 19 | 0 | 0 | 233 | 1 | 0 |
| Hard | 121 | 15 | 10 | 73 | 4 | 2 |
| Soft | 104 | 4 | 2 | 111 | 0 | 1 |
| Soft, hard-selected bands | 125 | 24 | 17 | 57 | 21 | 5 |

Of 219 endpoints after startup, six were unresolved. Against hard filtering,
the last row recovered 10 of the 33 original losses, gained one match
elsewhere and lost two existing ones. It gained 12 complete sets
and lost eight. Complete sets fell from 45 to 41 in the third episode. On
the additional single-voice inputs below, complete sets fell from 172 to
158 of 181, with 18 multiple-peak windows instead of three. On the original
speech input they fell from 34 to 32 of 36. The synthetic probe fell from
46 to 45 of 46. The extra-event cost persisted at both sensitivity cutoffs.

The unfiltered control found all five weak segment onsets in 200 ms each on
the scoring grid. Both the hard and fixed-band soft profiles missed one.
The latter changed the first response in one episode from 300 to 500 ms
and another from 800 to 400 ms. These are received-audio response delays.
No timestamps were shifted.

**Keep the original profiles.** Neither soft alternative met the replacement
criteria. Both remain in validation only. The SDK still uses its original
thresholds, context and normalization for each configured profile.

### A discrepancy at the separation boundary

At 1.6 s in the second overlap episode, the unfiltered CUDA profile returned
two peaks where Core returned three. With only the hard-selected bands,
the same episode at 6.7 s returned one peak where the independent scalar fit
returned two. Neither endpoint belonged to the 33 lost weak matches. In both
cases the difference was an extra direction. CUDA initially reported 184
active extras with filtering off and 102 complete sets with band selection
alone. The table above gives the scalar values.

The CUDA localizer built a grid exclusion table with a matrix product.
Core uses the dot product of each pair. At exactly 20°, one unit in the last
place changed which peak suppressed the next one. The two computations
disagreed on ten directed pairs in the 72-point planar grid. Pairwise products
matched all pairs on both the planar and 642-point spherical grids with
NumPy 2.4.6 and 2.5.1. The correction changes only initialization of the
exclusion table. It leaves the scoring gate, peak threshold and separation
angles unchanged.

## 2B | Do room reflections produce extra directions?

The original [[experiments/sdk-paper-acoustics|Phase 1 control]] used one
speech schedule. Three more eight-second runs used the development target
tracks from 2A alone in the public indoor room. Camera rate, trajectory,
distance, noise and array matched the original single-voice run. All three
passed the loaded short checks, with 240 updates and 360 valid RGB-D reads
in total. The reset prefixes are separate. Each replay kept its own exact
residual and original room labels. The native order-zero renderer reproduced
the archived direct-power reference in each case.

Scale the direct component before adding noise, with one gain pooled across
channels per 100 ms. A second comparison applies one constant per clip.
The original uses the earlier 5.2–5.5 s gain interval. The new inputs use
the entire clip. The original 2.8 s window had no direct component to scale.
The same limitation did not arise in the additional runs.

A duplicate is a peak beyond the first in a resolvable single-voice window.
A single wrong direction can count as both a miss and an extra without being
a duplicate. The table uses the hard filter and the original scoring masks.

| Input | Signal | Complete active sets | Duplicate peaks | Misses / active extras | Quiet events / windows |
| --- | --- | ---: | ---: | ---: | ---: |
| Original speech | Reflected | 34/36 | 2 | 0 / 2 | 1/35 |
| Original speech | Direct | 36/36 | 0 | 0 / 0 | 1/35 |
| Original speech | Level-matched direct | 36/36 | 0 | 0 / 0 | 2/35 |
| Additional speech | Reflected | 172/181 | 3 | 6 / 5 | 4/32 |
| Additional speech | Direct | 176/181 | 0 | 5 / 0 | 5/32 |
| Additional speech | Level-matched direct | 176/181 | 0 | 5 / 0 | 7/32 |
| Synthetic probe | All three controls, per control | 46/46 | 0 | 0 / 0 | 2/25 |

Two original, six additional and two synthetic endpoints were unresolved.
The original double peaks at 5.4 and 5.5 s disappeared in both gain controls.
The three added schedules each had one reflected double peak, at 1.9, 5.9
and 5.6 s respectively. In every case one estimate matched the voice. All
three disappeared with direct audio, with either gain control or without
scaling. This persisted at ±3 dB. A constant gain gave the same counts as
per-hop matching. For the additional inputs, the 95th percentile assigned
angular error fell from 14.4° to 10.6° with level matching.

The apparent gain has costs. Matched direct added quiet events at 6.4 and
7.5 s in the first additional schedule and 7.3 s in the third. One onset
response in the first slowed from 100 to 200 ms. The comparisons implicate
reflection-dependent structure beyond overall level in this simulated room.
They do not isolate the responsible path, establish real-room accuracy or
justify removing reflections. The direct controls use known simulation
components unavailable to a microphone-only estimator.

## Verification and limits

The [CUDA comparison](../../../tools/validation/indoor_weighting.py)
checked the pre-fit covariance against the actual solver inputs for all
72 eligible weak windows. One had no detector activity. Its separate fit
is a diagnostic only. For all 33 lost matches, the independent NumPy
calculation reproduced selected bands, energy fractions and projections
to floating-point precision. The hard mask drove every one of the
33 local scores below 0.025. With softer weights on the same bands, ten
again exceeded the threshold.

Rerunning after the grid correction at `14c3da2` changed exactly the two
reported control windows out of 4,240 predictions. Both changes restored an
extra peak present in Core. The current CUDA results matched 2,480 scalar
controls and 400 saved live outputs on activity, counts and source membership.
Maximum matched angular difference was below 0.000063°. Independent scalar
fits also agreed on the event sets of the four experimental variants.
These counts measure parity on reused inputs.

For the 219 post-startup overlap endpoints, the device-resident replay p95
was 5.94 ms for hard filtering and 6.06 ms for fixed-band soft weighting.
These are single-pass measurements of ingest through observation readiness
on the RTX 4090. They exclude simulation and rendering. The three additional
live runs used the original hard filter before the correction and delivered
9.97–9.98 updates/s with scheduled p95 of 21.3–21.8 ms. The corrected
replay used the saved PCM. See [[experiments/sdk-paper-runtime|runtime study]]
for the timing definitions and limits. No speedup or independent speech
generalization is established.

Local files include `PLAN.md`, `COMMANDS.md`, `REPORT.md`, `after-scores.csv`,
`after-episodes.json`, `after-transitions.json`, `support-stats.json`,
`independent-after.json` and `changes.json`. The first predictions are
preserved in `cuda/` and the corrected replay in `after/`.

## Engineering follow-up | Peak contrast

The original studies above used the earlier profiles. The subsequent
engineering trial added an opt-in estimator in Core and Lab. See
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|configuration and algorithm]],
the [two-source example](../../../examples/core/overlapping_sources.py) and
[loaded check](../../../examples/isaac_lab/indoor_benchmark.md#check-for-extra-bearings-with-peak-contrast).
The controls and defaults remain available. This decision applies to
development use on the tested square array.

### What separated real and spurious directions

In the second original mixture at 3.4 s, the recovered direction had 44
nearby coherent cells from 17 frequencies. Of those, 43 were below
2.6 kHz. A false direction 100 ms later had five cells, one below that
frequency. However, a duplicate at 1.9 s in the first added solo recording
had 45, all low. Counting coherent cells alone was insufficient.

[Coherent subtraction](https://arxiv.org/pdf/1906.02965) motivated removing
the covariance predictable from the strongest beam. The residual scan
produced 422 active extras on the original mixtures, including three
diagonal lobes at 1.2 s in the first episode. Independent cell votes
without reference to the main direction found 31 weak matches and
reported 22 extra directions. Comparing projections with the strongest
arrival reduced those totals to 27 matches and eight extras.

[Direct-path dominance](https://www.bgu.ac.il/en/researcher/acousticslab/publications/350732825/),
[single-wave consistency](https://www.eurasip.org/Proceedings/Eusipco/Eusipco2018/papers/1570431432.pdf)
and [false detections with few microphones](https://www.isca-archive.org/interspeech_2020/beiton20_interspeech.pdf)
informed the cell tests. The implementation uses the existing steering
grid. Limiting frequencies and checking the sparse fit still retained
12 of 14 extras on a further stationary solo placement. Emphasizing
rising energy removed those duplicates. A centroid computed only on
rises put a 225° voice at 204.7° in the first original mixture at 2.6 s.
Using the whole current window for refinement recovered the direction.
The selected estimator also requires local coherent evidence of a rise
and corroboration above the array sampling limit. These rules cannot
distinguish every echo from a speaker.

### Matched replay

Use the original study rules above. Compare to hard 0.98 with 200 ms,
no WPE. Each row shows hard → peak contrast. The reference group uses the
original three eight-second episodes. Three added placements reuse the
same clips. The confirmation uses new synthetic development utterances
with parameters fixed before scoring. Four Flite voices, new positions,
different noise and absorption, 60°, 100° and 150° separations and −6,
−9 and −12 dB input gains exercise overlap. A fourth schedule alternates
talkers. Each has a matching solo control. The input levels do not
determine the instantaneous received levels.

| Input | Complete | Weaker matches | During overlap | Misses | Active extras | Quiet events |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original mixtures | 121→144 / 190 | 15→37 / 72 | 10→32 / 64 | 73→50 | 4→3 | 2→2 / 23 |
| Added placements | 125→149 / 189 | 31→45 / 71 | 24→38 / 64 | 59→41 | 17→2 | 2→1 / 23 |
| Fresh mixtures | 39→53 / 110 | 19→28 / 71 | 18→27 / 70 | 79→65 | 0→0 | 0→0 / 98 |
| Original solo | 34→36 / 36 | — | — | 0→0 | 2→0 | 1→1 / 35 |
| Added solo speech | 172→175 / 181 | — | — | 6→6 | 5→2 | 4→4 / 32 |
| Fresh solo | 112→112 / 130 | — | — | 18→18 | 1→1 | 1→1 / 156 |
| Alternating | 29→29 / 32 | 15→15 / 17 | — | 3→3 | 0→0 | 1→1 / 38 |

All 22 new weaker matches on the originals occurred during overlap.
These included 17 of the original 33 losses. One additional primary
match and no losses gave 23 new complete sets. Weaker matches by episode
were 9→18, 4→13 and 2→6. Coverage stayed at 180/190. Assigned angular
p95 fell from 16.60° to 16.04°. Two weak onsets improved from 300 and
800 ms to 200 ms. One short segment remained unanswered. The probe
remained 46/46. All five solo speech duplicates disappeared. Removing
the closer of two valid directions increased original solo angular p95
from 12.33° to 13.65°. Single-source response was unchanged.

The additional placements gained 15 weak matches and lost one. Fresh
mixtures gained nine weak matches and six primary matches, losing one
primary at 4.3 s. One episode gained only primary matches. Coverage stayed
95/110. At +3 dB one new peak counted as an extra. The earlier fixed-band
soft control found 32/71 weak matches on these inputs, but produced six
active extras in the mixtures and six in the solo controls. Keep it in
validation. The pilot meets the original replacement criteria at 0 dB.
The new examples do not establish generalization to real speech or rooms.

### Regression and live checks

On the two [[experiments/sdk-paper-motion|motion stimuli]] repeated over
seven trajectories, replay complete sets rose from 705 to 753 of 791.
All 48 active duplicates disappeared, including 26 static and five yaw
extras. The 38 misses, fitted lags and all 63 individual burst response
times were unchanged. Each abrupt-turn input still had five stale misses.
The cue turn failed at 39/47. Quiet directions fell from 67 to 58 in
217 windows, with one new extra at 4.4 s during translation. Thirteen
of fourteen replays met the quality screen. Timing for the original
14 runs belongs to the earlier profile.

The live tests used one RTX 4090, a 15 Hz RGB-D camera and 64 moving
rigid bodies under the [[experiments/sdk-paper-runtime|runtime protocol]].
Each pair used two emitters separated by 90° with −9 dB input imbalance.
Within each backend, both runs received identical microphone samples.
These are short repeats of a development placement.

| Live backend | Complete | Weak during overlap | Active extras | Final block p95 ms | Scheduled p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qualified native Geometry | 36→47 / 64 | 10→14 / 28 | 11→1 | 10.21→10.53 | 20.37→20.71 |
| Analytic | 50→53 / 71 | 23→26 / 35 | 0→0 | 14.15→12.79 | 22.23→21.48 |

The native pair gained five weak matches and lost one. Both pairs still
failed the 90% completeness requirement. Two native errors lasted at least
500 ms. Static speech and yaw cues passed live with contrast at 65/66
and 44/47. All six launches met timing with no lost updates. Live CUDA
replay was exact on bearings, clocks and reset prefixes. Separate
device-resident replay on the original mixtures took 6.18 ms p95 for
each profile. Peak Torch allocation increased from 44.72 to 44.77 MiB.
Across 2,880 contrast updates Core and CUDA agreed on counts, activity
and source assignments, with maximum bearing difference below 0.00011°.

Of 32 weak misses during original overlap, 28 had contrast below 0.025
throughout the 20° neighborhood and four had no sparse anchor. Test
whether sustained energy unexplained by a delayed copy of the primary
can recover weak matches without restoring echoes. Compare matched
independent and delayed signals before changing the estimator.

Local evidence in `build/validation/sdk-overlap-repair-20261214/` includes
`PLAN.md`, `SELECTION.md`, `REPORT.md`, `COMMANDS.md`, `scores/`, `live.csv`
and `failures.csv`. Earlier controls and rejected prototypes are preserved.

## Sustained speech and missing directions

The second engineering pass starts from the first peak contrast
implementation at `48ef180`. Both the baseline and the revision use
the same opt-in configuration. The earlier tables above describe that
first version. See the
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|current estimator]]
for the rules for recent evidence and frequency support.

[Guo et al.](https://www.isca-archive.org/interspeech_2016/guo16c_interspeech.pdf)
informed the envelope and aliasing checks.
[Beit-On et al.](https://dael.euracoustics.org/confs/fa2023/data/articles/000677.pdf)
motivated comparing contributions across frequencies. In these short
windows, predicting residual magnitude from delayed copies of the
strongest beam at 0, 8 and 16 ms gave no net gain on weak voices and
added a false direction at 2.7 s in the third mixture. Weighting steady
energy everywhere recovered five more overlapping weak voices but
raised active extras from three to five and quiet events from two to
three. Frequency balancing still split a solo voice at 1.8 s.

The first proposed revision added a peak during a solo decay at 2.9 s
and four quiet events across repeated cue paths. Requiring a current
peak removed these. The second revision still found a false primary
from three neighboring bins near 375 Hz and a stale secondary from
18 earlier cells with no recent support. These failed confirmation
inputs became development cases. The final revision checks the
frequency span of a fallback primary and requires recent support
at each grid direction receiving extra sustained votes.

### Matched revision results

| Input | Complete sets | Weak matches | In overlap | Misses | Active extras | Quiet events |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original mixtures | 144→145 / 190 | 37→38 / 72 | 32→33 / 64 | 50→47 | 3→3 | 2→2 / 23 |
| Added placements | 149→152 / 189 | 45→48 / 71 | 38→41 / 64 | 41→38 | 2→2 | 1→1 / 23 |
| Earlier synthetic mixtures | 53→61 / 110 | 28→33 / 71 | 27→32 / 70 | 65→55 | 0→0 | 0→0 / 98 |
| First reopened group | 78→83 / 138 | 34→38 / 81 | 27→30 / 68 | 68→63 | 5→5 | 1→1 / 146 |
| Second reopened group | 76→83 / 133 | 43→46 / 82 | 37→40 / 70 | 57→50 | 5→5 | 0→0 / 148 |
| New confirmation | 76→82 / 126 | 46→49 / 77 | 44→47 / 75 | 50→44 | 3→3 | 3→3 / 157 |

The original improvement came from one episode. At 2.7 s the new
primary recovered both directions. At 2.8 s it recovered only the
louder voice. The four solo speech controls retained 211/217 complete
sets and zero duplicates. The probe retained 46/46.

The final check used new Flite utterances and placements in the same
simulated room with different absorption, noise and receiver motion.
Four pairs had 62°–135° separations and −6 to −11 dB input gain
differences. Three gained one overlapping weak match each. The fourth
gained a primary. The five corresponding solos stayed at 138/145
complete, and the alternating pair at 28/31. These are correlated
measurements on synthetic speech. No physical recordings, reserved
material or final paper inputs were used.

### Live gains and limits

In four short camera-loaded Isaac Lab runs the updated SDK and earlier
version received identical samples within each comparison. The native
pair recovered the weak voice at 2.3, 4.9 and 5.1 s. The analytic pair
recovered it at 4.8, 5.6 and 5.7 s. Neither lost matches nor added extras.
Each run produced 80 updates, 120 RGB-D frames and 30 reset updates.

| Live comparison | Complete sets | Weak in overlap | Misses | Active extras | Quiet events | Assigned p95 | Scheduled p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qualified native Geometry | 47→50 / 64 | 14→17 / 28 | 17→14 | 1→1 | 2→2 / 6 | 1.47→1.99° | 20.71→20.85 |
| Analytic | 53→56 / 71 | 26→29 / 35 | 19→16 | 0→0 | 0→0 / 2 | 0.41→0.51° | 21.48→21.22 |

All four met timing. CUDA replay matched every live bearing and clock.
All reset prefixes matched. The first native weak response improved from
300 to 200 ms. Native active errors lasting at least 500 ms went from
two to one. Both pair results remain below 90% complete. The native
static and yaw controls again passed both gates at 65/66 and 44/47.
On the two repeated motion stimuli, both versions passed
13/14 replay quality checks. All 63 burst matches and their response
times were preserved. Fast turns still produced five stale misses
per stimulus. Across all 66 replays with the original score, the
revision gained 40 source matches, including 19 weaker matches, and
lost none. The 5,280 reads
matched between Core and CUDA on counts, activity and assignments.
Maximum bearing discrepancy was 0.00011°. On the originals the
replay p95 rose from 6.18 to 6.64 ms. Peak allocation stayed 44.77 MiB.

The matched harmonic probes expose a remaining limit. Both versions
found both sources in 24/24 different-pitch pairs and 0/24 pairs with
the same spectrum but independent phases. All 24 of the latter weak
peaks fell below the score threshold. The delayed-copy control improved
from 19 to 20 of 24 complete sets with one duplicate still present.
Of the 31 original weak misses remaining during overlap, 29 had
insufficient contrast and two had no anchor. All eleven native live
weak misses were below the contrast threshold.

Local evidence in `build/validation/sdk-overlap-sustain-20261214/` includes
`PLAN.md`, the three selection notes, `REPORT.md`, `COMMANDS.md`, `paired.md`,
`scores/`, `live.csv` and `probe-diagnosis.csv`. The SDK revision is `c42fbb8`.

## Independent signals with shared spectra

SDK commit `be62a09` extends
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|opt-in peak contrast]]
from `b0458c0`. This comparison uses the same 200 ms, no-WPE, 0.98
profile, 100 ms updates and scoring. We used
[relative microphone transfer functions](https://link.springer.com/article/10.1186/s13636-021-00203-w)
to motivate testing whether the channel ratios vary over time.
[Recursive projection](https://neuroimage.usc.edu/paperspdf/Rap_Music_Final.pdf)
motivated projecting the steering table off the primary.

Simply nulling the primary found both independent signals on 20/24
matched probes and returned 13 extras on delayed copies. A fixed
complex transfer fit exposed the first useful difference. Independent
signals left 62–77% of the off-axis energy unexplained against 0.7–47%
for copies. Longer delays and strong narrow tones broke that distinction.
Checking delayed correlation and frequency breadth protected those
controls. A joint two-wave fit still introduced 15 extra directions in
earlier streams. The adopted rule requires one bearing to explain most
of the off-axis energy through changes in channel ratios.

### Replay and fresh simulation

The original same-spectrum probes improved from 0/24 to 24/24 complete.
Different pitches stayed at 24/24 and echoes at 20/24 with one duplicate.
On fresh synthetic pairs the fixed rule gained 66 weak directions,
from 6/72 to 72/72. Matched echoes stayed at 68/72 with two extra
directions. These are variations on six placements. In three longer
reflected harmonic episodes, weak overlap matches rose from 3 to 21
of 123 with zero active extras. All gains came from one episode at
0.85 absorption. Its weak onset response fell from 4,100 to 300 ms.
The other rooms gained nothing. All three solo controls stayed complete
on 153/153 active updates.

No earlier replay changed bearings. Original weak speech stayed at
33/64 during overlap and 38/72 overall, with 145/190 complete sets.
Three fresh Flite mixtures stayed at 24/49 during overlap and 44/75
complete. Solos and alternating speech had no loss. The two motion
stimuli retained all 63 burst matches, the same 0–80 ms fitted lag
where supported and five stale misses on each turn path. Core and
CUDA agreed on assignments, counts, availability, activity and clocks
across 6,400 updates. Maximum discrepancy was below 0.001°. Replay p95
rose from 6.64 to 7.36 ms on the original three episodes. CUDA peak
allocation stayed at 44.77 MiB.

### Short loaded comparisons

Each row compares the preceding and updated SDK on identical live PCM.
The harmonic pair used a 90° separation and −9 dB gain difference. Both
native rooms include third-order reflections. These short repeats and
their correlated windows do not establish generalization to other rooms.

| Live Isaac Lab | Complete | Weak during overlap | Misses | Active extras | Quiet events | Scheduled p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Harmonic, analytic | 29→61 / 61 | 9→41 / 41 | 32→0 | 0 | 0 / 12 | 20.97→22.54 |
| Harmonic, native 0.4 | 20 / 60 | 1 / 41 | 48 | 0 | 2 / 12 | 20.27→21.68 |
| Harmonic, native 0.85 | 22→33 / 60 | 3→14 / 41 | 38→27 | 0 | 0 / 12 | 21.96→22.45 |
| Speech, analytic | 56→59 / 71 | 29 / 35 | 16→13 | 0 | 0 / 2 | 21.22→23.29 |
| Speech, native 0.4 | 50 / 64 | 17 / 28 | 14 | 1 | 2 / 6 | 20.85→21.81 |

The three speech gains were the higher-gain emitter at 2.5, 3.7 and
4.6 s. Native static speech and smooth-yaw cues stayed at 65/66 and
44/47. Those two and the analytic harmonic pair passed both gates.
All seven met timing under 15 Hz RGB-D with 64 moving bodies. CUDA replay
matched live directions and reset prefixes reproduced PCM and observations.
Strong reflections remain limiting. Only one of eleven remaining native
speech misses had a residual maximum near the weak speaker. Equalizing
band powers placed more maxima near weak directions in the original
episodes but failed to supply reliable additional peaks. Next test
whether independent groups of frequency bands agree after accounting
for the room response, using new speech and matched solo controls.

Local evidence in `build/validation/sdk-overlap-phase-20261214/` includes
`PLAN.md`, `SELECTION.md`, `REPORT.md`, `COMMANDS.md`, `TABLES.md`, `LIVE.md`,
`scores/paired.csv` and `failure.csv`. All inputs were development only.

## Quieter speech in the standard room

December 14, 2026. Local SDK revision `872531c` compared with
`5be2728`. The existing [[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast option]]
now checks whether recent arrivals across several frequencies agree
with a second estimate weighted by power outside the primary beam.
It appends a supported direction after retaining existing detections.
No new setting, source-count assumption, history, clock or default.

### Why count occupied frequencies?

[Li et al.](https://arxiv.org/abs/1509.03205) motivated testing
per-frequency microphone transfer estimates in a reflective room.
[Hammer et al.](https://link.springer.com/article/10.1186/s13636-021-00203-w)
motivated checking agreement across time-frequency cells. On the
previous SDK's live PCM, a primary projection recovered nine weaker
overlaps but added four false directions. The transfer estimate
recovered eight with three extras. Both admitted fading reflections.
Requiring support in both high and low frequencies missed valid
low-band arrivals and still admitted a reflected direction.

The first revision found no extra weak matches on new speech.
The second added a spurious 345° during yaw. Ten of its twelve
coherent cells were in the earlier half of the window. The third
required a majority in the later half. It improved nine of twelve
pairs at the exact placement in replay but failed in live Geometry
under the microphone noise used in the benchmark. At 2.0 s it added
65° for a 90° target. Three widely separated bins had passed the
bandwidth test. Requiring more than four distinct recent occupied
bins removed that error and retained the correct arrivals at 2.2
and 3.2 s. This sacrificed some replay gains of the rejected version.
All earlier confirmations became development inputs.

### Frozen confirmation and replay

The final rule recovered 22 matches, 18 of them weaker overlaps,
on 148 earlier streams. The original three 2A episodes stayed at
145/190 complete sets and 33/64 weak overlaps. The reflected solo
controls stayed at 36/36 and 175/181 with no duplicates. The 440
controlled probe rows per version retained identical directions,
including a duplicate on one of the 24 equal-spectrum delayed copies.

The last confirmation used new lines across all twelve ordered pairs
of four synthesized voices and their primary-only controls. Eight
used the original placement, three varied placement and gain, and
one alternated. The same clips were repeated with different noise.
Only matched comparisons within each row share a denominator.

| Replay subset | Complete | Weak in overlap | Misses | Active extras | Quiet events |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard, original noise | 170→173/266 | 77→79/160 | 97→94 | 5 | 6/292 |
| Varied, original noise | 60→61/96 | 26/53 | 40→39 | 5 | 2/115 |
| Standard, live-derived noise | 180→184/263 | 81→84/157 | 82→78 | 3 | 7/292 |
| Varied, live-derived noise | 64→65/95 | 29→30/52 | 30→29 | 6 | 3/115 |

Solo and alternating results stayed unchanged. Two added directions
on unresolved reads were excluded. Across the 196 replay streams,
no resolved read lost a match or gained an extra at any of the three
presence settings. New matches can have larger errors. Assigned p95
on the varied live-noise subset rose from 11.22° to 12.36°. Core
and CUDA agreed on 15,680 updates within 0.00014°. The 14 motion
paths repeated two stimuli, preserving all 63 individual burst
responses and the existing five stale misses on each fast turn.

### Live Isaac Lab results

Unchanged Geometry room with absorption 0.4, order-three reflections,
−65 dBFS microphone noise and sources at 0° and 90°, 2.25 and 1.75 m
away. The second emitter had −9 dB gain. The array ran at 16 kHz
with 100 ms updates, 200 ms context, WPE off and coherence 0.98.
The 20° assignment gate, startup exclusions and scoring were unchanged.

| Live input | Complete | Weak in overlap | Misses | Active extras | Quiet events | Scheduled p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original speech | 50→55/64 | 17→22/28 | 14→9 | 1 | 2/6 | 21.81→22.31 |
| talk0 | 22→24/38 | 9→11/24 | 16→14 | 0 | 1/30 | 21.53→21.78 |
| study0 | 28→29/37 | 20→21/26 | 10→9 | 0 | 0/33 | 21.39→21.92 |
| final0 | 27/35 | 20/22 | 7 | 1 | 0/31 | 22.56→22.17 |
| exact0 | 28→29/37 | 19→20/24 | 8→7 | 1 | 1/32 | 21.93→22.40 |
| independent0 | 23/41 | 10/26 | 18 | 0 | 1/30 | 21.52→23.14 |
| Analytic speech | 59→60/71 | 29→30/35 | 13→12 | 0 | 0/2 | 23.29→22.88 |

Original weak matches including nonoverlap rose from 24 to 29 of 35.
The five additions were at 2.8, 4.7, 5.4, 5.5 and 5.7 s. The long
incomplete run disappeared. Coverage stayed at 63/64 and assigned
p95 fell from 1.99° to 1.96°. Onsets stayed within 200 ms. Replay
of the same live input with unfiltered, hard and fixed-band soft
controls returned 18, 10 and 16 of 28 weak overlaps with 77, 11
and 26 active extras respectively.

All ten revised runs met delivery timing with 64 moving bodies and
15 Hz RGB-D on the RTX 4090. The original pair used 4,729 MB peak
framebuffer before and after. PCM matched across versions. CUDA
replay matched live directions and resets reproduced both PCM and
observations. Only the stationary solo and smooth-yaw controls met
both quality and timing, at 65/66 and 44/47 complete. The harmonic
control still found one of 41 weak overlaps. The original pair's
85.9% complete sets still fall short of 90%. This is a partial
opt-in improvement on simulated development inputs.

Four of six remaining weak misses had a maximum within 5° but below
threshold. At 2.9 and 4.8 s a correct detection preceded the miss by
one update. Test whether fresh low-band evidence can confirm fading
speech without extending reflected tails or carrying stale bearings
through a turn.

Local evidence in `build/validation/sdk-room-speech-20261214/` includes
`PLAN.md`, `SELECTION-4.md`, `REPORT.md`, `COMMANDS.md`, `TABLES.md`,
`LIVE.md`, `scores/paired.csv`, `live-controls.csv`, `remaining.log` and
the rejected integrated version in `rejected-live/`.

## Fading speech and matched stops

December 14, 2026. Revision `3b620cc` compared with `89870b8`.
The opt-in [[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast check]]
can confirm a direction from consistent microphone evidence when its
support is fading. It uses the current context and keeps all previously
accepted bearings. No extra update of latency or stored tracking state.

### Why earlier evidence was misleading

At 2.9 and 4.8 s in the preceding live pair, the quieter speaker had
fewer coherent observations in the later half of the analysis frames.
Direct power changed by less than one dB. The distinct direction was
fading more than the signal level. At 5.3 and 5.6 s the actual direct
level dropped by about 12 and 7 dB. Both deeper fades remain misses.

[Madmoni and Rafaely](https://new.eurasip.org/Proceedings/Eusipco/Eusipco2018/papers/1570431432.pdf)
examined false selection of reverberant time-frequency bins.
[Hammer et al.](https://link.springer.com/article/10.1186/s13636-021-00203-w)
examined online multispeaker localization. These motivated testing
consistent plane-wave votes across intervals while preserving the
0.98 coherence cutoff and the existing peak and assignment thresholds.

Weighting by energy outside the primary recovered one original weak
overlap but added an opposite bearing on another pair. Consistent
counts recovered two but introduced duplicates near the primary.
Squaring the existing angular weight and requiring actual occupied
bandwidth in both halves removed those errors. The first apparent
new recovery during a 10 dB drop nevertheless repeated when the
speaker was stopped just before that update. The scorer marked the
tail unresolved. The same five bins came from frames 9–11 in both
signals. All three 64 ms frames straddled the cutoff. The version
was rejected and those inputs became development controls.

The revised check requires a rise below the array sampling limit
in a frame beginning in the newest half of the analyzed audio.
The 200 ms context has 18 frames, with indices 13–17 available for
this evidence. At 2.9 and 4.8 s there was support in frame 17.
A separate 32 ms transform found no clear target evidence at
5.3 s and one bin at 5.6 s. It added no reliable distinction and
stayed out of the SDK.

### Confirmation without retuning

The frozen revision was tested on 24 new development speech pairs,
their primary-only controls and matched earlier stops of the other
speaker. Two sets of ordered pairs reused four synthesized voices.
The fixtures used new text, standard and varied placements, different
gains, imposed ramps, yaw and alternating speech. The table counts
whole schedules. Gains can occur outside an imposed ramp. No new
false direction or lost match was found on resolved updates at any
of the original three presence settings.

| Schedule | Complete | Weak in overlap | Misses | Active extras | Quiet events |
| --- | ---: | ---: | ---: | ---: | ---: |
| Eight with 3 dB ramps | 183→184/270 | 89→91/159 | 85→83 | 10 | 4/280 |
| Eight with 6 dB ramps | 181→182/276 | 86→87/166 | 92→91 | 5 | 5/280 |
| Seven natural overlaps | 146→149/226 | 83→86/143 | 76→72 | 12 | 6/263 |
| Alternating speech | 24/25 | — | 1 | 0 | 2/44 |
| Earlier stops | 670→672/798 | 111→112/196 | 118→116 | 18 | 20/888 |
| Primary only | 794/818 | — | 17 | 11 | 19/894 |

Six of the seven new matches on fresh pairs were of the quieter
emitter. The two gains on earlier stops were shared prefixes before
the stop. Repeated prefixes, windows, noise conditions and motion
paths do not count as independent evidence. On the original three
2A episodes the earlier 145/190 complete sets and 33/64 weak overlaps
were preserved. The original and additional reflected solos stayed
at 36/36 and 175/181 complete with no duplicates. The 14 motion
paths repeated two stimuli. All 63 bursts kept their response times.
Five stale misses per fast turn remained.

Core and CUDA agreed on 25,040 reads across 313 replay streams.
Direction differences were below 0.00015° on 13,509 bearings.
All 440 synthetic probe rows retained their earlier directions.
The existing false delayed-copy detection is still possible.

### Standard-room live checks

Same 0.4 absorption, order-three native reflections, −65 dBFS
microphone noise, −9 dB second emitter, 16 kHz array and 100 ms
update. The 200 ms context, WPE off, 20° scoring gate, 20° peak
exclusion, 30° refined spacing and 0.025 threshold are unchanged.
The previous SDK and updated version used the same PCM in the live
comparison. The primary demonstration uses the original speech pair.

| Original pair | Previous | Updated |
| --- | ---: | ---: |
| Weak matches during overlap | 22/28 | 24/28 |
| Weak matches overall | 29/35 | 31/35 |
| Complete active sets | 55/64 | 56/64 |
| Missed directions | 9 | 7 |
| Extras and duplicates | 1 and 0 | 1 and 0 |
| Quiet events | 2/6 | 2/6 |
| Active coverage | 63/64 | 63/64 |
| Assigned direction error p95 | 1.96° | 2.15° |
| Scheduled delivery p95 | 22.31 ms | 22.63 ms |
| SDK p95 | 12.04 ms | 12.35 ms |
| Peak framebuffer | 4,729 MB | 4,729 MB |

The two additions at 2.9 and 4.8 s were at 85° for the 90° speaker.
A previously detected 180° echo at 2.9 s still prevented a complete
set. The existing 90% completeness target was missed at 87.5%.
On the live run with a controlled 3 dB ramp the rule recovered the
2.9 s match. The matched 6 dB replay did not improve. The new
preselected pair gained a direction at 2.0 and 4.8 s, the latter
during a 4.9 dB drop in direct power. Its matched stop at 2.4 s
shared only the earlier recovery. The previous apparent recovery
during a 10 dB drop is now absent with or without the early stop.

For each of the seven new matches on the fresh pairs, an additional
native render stopped the recovered source before the relevant
100 ms block. All seven additions disappeared in CUDA replay.
Across 43 other deliberate stops in replay and three in live runs,
all 2,095 and 162 post-stop updates respectively kept the previous
direction counts and angles within 0.1°. These checks include tails
that the usual presence score excludes. They test for new errors.
The previous SDK already produced some false directions.

All 17 updated live runs passed timing with the RTX 4090, 64 moving
bodies and 15 Hz RGB-D. Scheduled delivery p95 ranged from 22.10 to
23.65 ms. Each of the 1,360 measured updates agreed with CUDA replay.
All 510 post-reset updates had the expected clocks. The analytic
comparison was unchanged. The number of runs passing both quality
and timing rose from two to three. Only static speech, yaw and the
early-stop control of the new pair passed both. A missed onset in
the new pair and its shared prefix became a 200 ms response.
The incremental gain supports keeping the option. It does not
qualify a new default.

Next, test whether the microphone signals at 5.3 and 5.6 s contain
directional energy above a prediction of the previous sound's decay.
Compare the same speech continued and stopped before each block.
Keep the separate opposite-direction echo failure visible.

Local evidence in `build/validation/sdk-fading-speech-20261214/`
includes `PLAN.md`, `SELECTION-2.md`, `REPORT.md`, `COMMANDS.md`,
`TABLES.md`, `LIVE.md`, `scores/paired.csv`, `counter-sdk.csv`,
`cutoff-audit.csv`, `live-controls.csv` and `rejected/candidate.patch`.

## Predicting reflection decay

December 15, 2026. Revision `161fe19` compared with `9850410`. The
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|shared decay check]]
is enabled through the existing peak contrast option. The prior two
deep fades were still visible in the microphone mixture. At 5.3 s
the new energy arrived mainly after the first 50 ms of the update.
At 5.6 s it arrived mainly in the last 40 ms. The full-window peak
at 85° remained even when the second speaker stopped at 5.5 s.

### Separating new speech from a tail

[Habets, Gannot and Cohen](https://www.eng.biu.ac.il/~gannot/articles/Late%20reverberant.pdf)
describe exponential decay of reverberant energy in frequency bands.
The SDK uses a short local approximation. It estimates no room
parameters. Removing the primary beam alone missed both targets
and admitted a 105° extra in weak2. Removing its opposite too
exposed a rise in the low-frequency projection. For the second
fade the candidate finished 5.1 dB above background with continued
speech versus 1.6 dB when stopped. Testing just the rise also
admitted echoes with the primary rising or a similar spectrum.
The revision checks their envelopes and cross amplitude as well.

The method was frozen before 24 development pairs with new text,
controlled fades, natural and alternating speech, matched solo
speakers and earlier stops. Two sets of ordered pairs used the
same four synthesized voices. Some runs varied absorption, pose,
gain and yaw. The version omitting decay prediction produced
nine gains and seven false additions across those schedules
and controls, including repeated prefixes. Its first error was
at 2.8 s on the first new pair. The full rule raised weak overlap
matches from 300 to 301 of 498 and complete sets from 547 to 548
of 804 on the 24 pairs. The gain was outside the imposed ramps.
Active extras stayed at 27, including 11 duplicates. Quiet events
stayed at 22 in 843 quiet reads. Matched solos and stops were
unchanged. Evidence for broader improvement remains limited.

### Live room and matched cutoff results

The standard native room retained order-three reflections, absorption
0.4, −65 dBFS noise, −9 dB second emitter, 16 kHz four-microphone
array, 100 ms updates, 200 ms context, 0.98 coherence and WPE off.
Keep the 20° match and grid exclusion, 30° refined separation and
0.025 threshold. Measured runs used an RTX 4090 with 64 moving bodies
and 15 Hz RGB-D. Each before and after comparison used identical
microphone samples. Seven startup updates were excluded from quality
scoring. Three additional updates were unresolved on the main pair.

| Standard room | Previous | Updated |
| --- | ---: | ---: |
| Weak matches in overlap | 24/28 | 26/28 |
| Weak matches overall | 31/35 | 33/35 |
| Complete active sets | 56/64 | 59/64 |
| Misses | 7 | 4 |
| Active extras and duplicates | 1 and 0 | 1 and 0 |
| Quiet events | 2/6 | 2/6 |
| Active coverage | 63/64 | 63/64 |
| Assigned error p95 | 2.15° | 2.33° |
| SDK p95 | 12.35 ms | 13.07 ms |
| Scheduled delivery p95 | 22.63 ms | 23.60 ms |
| Peak framebuffer | 4,729 MB | 4,729 MB |

The added bearings were 90° at 5.3 s and 85° at 5.6 s for the 90°
speaker and 0° at 2.5 s for the other speaker. At 92.2% complete
the run passed the 90% screen with no 500 ms gaps and 100–200 ms
direction responses. The original 180° echo at 2.9 s remains. The
quieter voice still fails at 2.2 and 5.0 s. The first voice is
missed at 4.6 and 6.5 s. Quiet events remain at 6.4 and 7.5 s.

Both target gains disappeared on their respective live cutoffs.
The new pair improved from 11 to 12 weak overlaps of 24. Its
95° gain at 3.6 s also disappeared when stopped. All 98 post-stop
updates across the three live controls retained previous bearings
including unresolved tails. The analytic pair gained one primary
match. Static speech and yaw were unchanged. All eight updated runs
passed timing. Five passed both gates versus two previously, including
the two cutoffs with shared prefixes. The new pair, its stop and
the analytic pair still missed quality. All 640 measured updates
matched CUDA replay. The 240 post-reset updates passed clock checks.
One cutoff used 256 MB more peak framebuffer while Torch peak
allocations were unchanged.

### Replay limits

Across 385 schedules, previous and updated predictions differed by
21 added matches, 13 of them weak overlaps. No lost match or added
false direction on resolved reads at zero or ±3 dB. The +3 dB
score excludes one unresolved gain. The 67 deliberate stops kept
all post-stop bearings. Core and CUDA agreed across 30,800 reads
and 16,756 bearings within 0.00015°. The original 2A results stayed
at 145/190 complete and 33/64 weak overlaps. All 440 synthetic probe
rows and all 63 burst response times were unchanged. The peak contrast
control retained its fast-turn failures. The [later motion study](sdk-paper-motion.md#dynamic-localization-in-core-and-lab)
checks a separate opt-in setting on those same recordings.

Three independent microphone noise seeds per level gave the
following recoveries on the same two target updates in replay.

| Noise | 5.3 s | 5.6 s |
| --- | ---: | ---: |
| −68 dBFS | 2/3 | 3/3 |
| −65 dBFS | 1/3 | 3/3 |
| −62 dBFS | 0/3 | 0/3 |

Every seed still proposed a bearing within 5° of the speaker.
The first recovery often failed the earlier coherent-bin or power
check. The second failed only the excess over predicted decay.
Next compare the spatial background with a per-band estimate
from earlier quiet frames. Use matched cutoffs, small array
translations and controls without prior quiet audio. No change
to defaults or physical qualification.

Local evidence in `build/validation/sdk-decay-20261215/` includes
`PLAN.md`, `SELECTION.md`, `REPORT.md`, `COMMANDS.md`, `TABLES.md`,
`LIVE.md`, `live-controls.csv`, `scores/paired.csv`, `cutoff-audit.csv`,
`noise-limits.csv` and the rejected comparisons in `shape.csv`.
