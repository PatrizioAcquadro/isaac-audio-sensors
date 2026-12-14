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
