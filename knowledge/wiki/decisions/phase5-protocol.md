# Phase 5 protocol for approval

**Development review, December 18, 2026. No freeze or evaluation authorized.**
This proposal adds a direct test of the deadline claim to the publication
roadmap at `da653f9`. It separates signal correctness, scheduled delivery
and a possible consumer's behavior. The primary contrast was selected after
development observations. Test it prospectively only on new, disjoint
blocks. Results are conditional on these machines, inputs and paths.

## Decision requested

Approve the workloads, unit of analysis, exclusions and primary contrast
below, or narrow the claim before releasing any reserved material. The initial
pilot used D's integrated control `d71ee53` with a local Phase 5 overlay.
The [matched repeat](../experiments/sdk-paper-phase5.md#repeat-on-the-selected-runner)
used the `e0779f3` SDK and `b6a51ed` runner with revised host buffer
allocation on both hosts. Before opening evaluation
inputs, record the approved SDK wheel, shared runner, overlay, native libraries,
host versions, schedules and disjoint input groups. Changing acquisition,
render order, copying or writing requires a new development timing comparison.
Never mix timings from different builds in a matched block.

**Recommended disposition.** Retain both 60/30 Hz hosts and both writer
modes. The eLab3 60/30 runs serve as overload tests. In a separate
development comparison at 20 Hz audio and 15 Hz RGB-D, all short runs
at four and six rooms passed. Seven rooms had mixed results and eight
overloaded the host. Longer trials on changing inputs failed sustained
quality at four rooms. Keep 20/15 exploratory. Adding this setting to
evaluation would require an explicit amendment. Do not search evaluation
runs for a usable rate.
The current launcher generates development seeds only, including when
`--blocks` is increased. Its output cannot serve as reserved evidence.

**Primary question.** With WAV recording enabled on eLab1, does increasing
load from four to eight rooms reduce the fraction of scheduled sets that are
both correct and ready within one 60 Hz period on the same four listeners?
Compute eight minus four within each block, in percentage points. A negative difference means a
loss. Establish exact signal and output identity before attributing any
difference to delivery. The 4090 is the host of the original observation.
Report eLab3 separately even if both loads give zero. Both endpoints at zero
make the one-period contrast uninformative about further degradation.

**Secondary questions.** Show the two intermediate loads, the same comparison
with recording disabled, on minus off at each fixed load, all listeners, the
two extra budgets, camera phase and the retained-read controls below. A
within-run change from ready to appended does not isolate writing. In an
overloaded serial loop, a writer may delay future observations. A zero floor
or a ceiling can hide this effect.

## Workloads and scope

| Part | Proposed matched units and settings | What the comparison answers |
| --- | --- | --- |
| 5A | eLab1, 10 Hz single source. Three 60 s paired repetitions per 15 and 30 Hz RGB-D load with release and selected 200 ms filtered candidate, alternating order. Three more runs per 15 Hz candidate variant with filtering disabled, adaptive audio alone or adaptive with yaw. One 600 s filtered drift run at 15 Hz. 22 launches. | Joint accuracy and scheduled delivery at 100 ms. In-memory capture on, continuous waveform polling and WAV/session writes off. Use the three-second reset check. Repeating the known probe estimates timing variability only. |
| 5B | Two propagation settings × four motions × three speech conditions × three independent source groups. 72 four-second episodes. Identical PCM per episode across unfiltered, filtered, WPE and two adaptive arms. Add SRP-PHAT only to the 24 singles. Score short cues separately. | Causal localization, weak-source recall and responses during interference. SRP has capacity one. Only the assisted arm receives receiver yaw. |
| 5C | Two rooms if available, six signed angles (±30°, ±45°, ±60°), 1 and 2 m, two fresh placements per cell. 24 takes per room, bracketed ambient recordings. Compare captured, analytic, direct Geometry and third-order Geometry. Compare two deterministic direct-path controls separately with DynamicSound. | Placement-conditional discrepancies at 0, −3, −6 and −12 dB. Limit the claim to available measured rooms. Without new placement data, omit physical transfer claims. |
| 5D | eLab1, one continuous source per listener. Three unpaced 30 s repetitions at each of 1, 4 and 16 free-field listeners and 1 and 2 native rooms. Two adaptive arms, one shared 30 Hz RGB-D stream, 60 Hz observations. 30 launches. | Per-listener updates/s, aggregate simulated s/wall s and valid runs per GPU-hour including failed launches. No deadline or training-speed inference. |
| 5E | Both hosts, 4/6/7/8 native rooms, two moving broadband sources per room, recording on/off. Eight matched 60 s input blocks per host, 128 launches overall. | Fixed-listener invariance and deadline losses. The pilot has only three eight-second blocks. |

Use the original 5A gates. From the 0.8 s endpoint require nonempty active
references, ≥90% complete sets, no active error spanning 0.5 s and every
onset answered within 400 ms. Require clean GPU monitoring and camera clocks,
≥9.8 updates/s, steady final-block processing p95 ≤50 ms, zero missed windows,
unexpected discontinuities or steady delays above 100 ms, final backlog ≤5
physics ticks and drift ≤100 ms. Separate all-window results and steady
timing after one second. Keep the original 60 Hz runner gates separate from
the continuous primary outcome. For 5E require each listener to pass the
same quality limits after the 45-tick startup cut, using both sources for
onset. The existing timing check requires ≥58.8 Hz, scheduled p95 within one
period, processing p95 ≤50 ms, no steady delivery beyond 100 ms, end backlog ≤5
ticks and final minus first steady delay ≤100 ms. A timing failure remains
part of the primary comparison.

For B, keep the common −60 dBFS activity gate and 100 ms hops. Use only past
context (200 ms, 750 ms WPE or adaptive history up to 1.6 s). Determine activity
and resolvability independently from received and direct component power
against simultaneous noise. Report unresolved tails, unavailable outputs,
silent false alarms, misses, extras, complete sets, matched-only angular p95,
gaps, missed onsets and the ±3 dB reference sensitivity with denominators.
Weak-source recall requires a resolvable overlap. An endpoint matching the
cue and a complete set before offset are distinct. These offline responses
have no measured wall delivery time. Keep speech and well-separated continuous
broadband results separate.

For C, use a single marker alignment across channels, a fixed −40.5 dBFS
detector, 50 ms bins and all valid blocks including misses. Hold gain and
background assumptions fixed, and vary angle and distance within measured
uncertainty. Score three interchannel level differences relative to channel 0 and six pairwise
delays. For direct controls match 16 kHz, 343 m/s, trajectory, layout and
pressure conventions (analytic × 4π). Preserve the external air filter and
integer-output caveats. There is no live speed comparison.

## Paced experiment

1. Use one RTX 4090 on eLab1 and one RTX 3090 on eLab3. Use identical
   installed SDK and runner sources, 16 kHz planar 66 mm square quad,
   adaptive 200 ms profile with yaw, seeded −65 dBFS self-noise, independent
   third-order Geometry sessions and one pinned worker per room. Keep the same self-noise seed 11700
   across blocks. Inference is conditional on this noise realization. The main
   thread uses CPU 2. Worker order is 4, 6, 8, 10, 12, 14, 0, 16 with four
   Kit threads. CPU 16 shares a physical core with CPU 0 on eLab3. This
   comparison changes the full workload, including worker placement. It
   cannot identify a GPU model effect.
2. Generate two distinct, nonlooping 300–5000 Hz noise streams per block at
   RMS 0.08 and draw a fresh starting motion phase independently. Share
   this pair and phase across both hosts, all loads and both modes. Listener
   phases advance by 0.3 radians per slot. Two sources travel on a 2.25 m
   arc with a fixed 100° angular offset and 35° excursion. The array translates
   laterally and turns. Use signed atan2 of source minus receiver, minus yaw.
   Motions are synchronized and well separated. The rendered RGB-D workload
   is a separate scene. No controller or robot task is running.
3. Use the balanced load order 4, 6, 8, 7, then cyclically relabel the
   four loads by one step for each of the next three blocks. Repeat those
   four orders with the writing order inverted. Pair recording on/off in
   adjacent launches. Start off at four rooms in the first block, alternate
   by load index in 4, 6, 7, 8 and block, and reverse the whole sequence
   within each block on eLab3. Assign fresh independent examples at random
   to block positions before outcomes. Each host sees each load twice in
   each position and each writer order four times per load. Eight blocks
   complete both cycles. This count gives full order balance. Statistical power is unknown.
4. Before each launch acquire the four host reservation locks and the
   exclusive project GPU lock once, check reservations, free space, GPU
   clients and imports, then release after exit. Keep unrelated work off
   measured cores. Use a fresh process, 180 warm-up steps, a 78-tick
   batch-versus-solo exercise with a source perturbation in the first room and a
   selective last-row reset. Stop expansion on isolation, clock, resource
   or import failure. Both modes capture the same host tensors, clocks and
   PCM. Only recording on appends one WAV per listener synchronously. Verify
   all reopened files exactly. Report close time separately. Use the
   existing GPU monitor. It must see the trial process with no sampling
   errors, foreign compute processes or other processes using ≥5% SM.
   Review every flagged interval independently of the timing results.
5. Use 60 Hz physics and observations with one shared 640 × 480 RGB-D view
   every second physics tick. Start the monotonic clock once. Never reset
   the origin when late. Keep all scheduled ticks. Check render and frame
   counts, contiguous frame indices, image and depth validity, observation
   windows, 266/267-sample blocks, channel masks, episode transitions, lost
   samples and unexpected discontinuities. Save all fields and timings.
6. Within a block, require exact numerical equality of all saved fields on
   the common listener prefix across loads, modes and hosts. Compare episode
   changes relative to the initial per-row ID because preflight resets the
   last slot. Keep absolute IDs for audit. Independently regenerate each
   input waveform and geometric reference. Supply the yaw schedule with the
   trace. Raw PCM and an episode ID alone cannot reconstruct assisted inference.

## Endpoints and interpretation

At tick k use its scheduled instant s = start + k/60, synchronized ready time
r after observation and any due camera work, host-copy completion c and loop
finish d. Define L = r − s, K = c − s and H = d − s. Recording on includes
all synchronous appends in H. Recording off includes loop overhead only.
Append return does not establish disk durability. Processing starts just
before final-block acquisition. Report its delay separately.

For the first four rows, C is one when exactly two unambiguous bearings
match the two scheduled sources one-to-one within 20° inclusive in either
order. Missing, extra, unresolved and truncated sets earn zero. Use ticks
after tick 60 for both quality and timing, so a minute has 3,540 shared
deadlines and 14,160 row-endpoints. Also show all ticks, all listeners and
the unchanged runner quality gate after tick 45. One batch shares one delay. Report onset from the start of the
probe and longest incomplete streak by listener from the raw quality
reports, separately from latency.

- Report the fraction correct, marginal on-time batch counts and the
  fraction of **all scheduled sets** both correct and on time. Join C to
  each batch indicator directly. The primary budget is one period
  (1000/60 ms) inclusive for L. Also report K and H under that budget,
  2 and 3 periods, camera-due vs intervening ticks, longest late streak,
  p50/p95/p99, >100 ms, achieved rate, drift, backlog and frames.
- Model separate readers at scheduled ticks 62 through the end, evaluated
  against that query's current pose. Strict requires the immediately
  preceding batch. Latest uses the newest entire batch already available,
  even when its estimates are wrong. Compare both rules at r and again at
  c. Never look ahead, search for a better older output, update yaw after
  estimation or reuse across reset. Missing reads earn zero. Report stale
  and absent rows and the distribution of sample age in ticks separately
  from wall latency. This is an optimistic offline model of independent
  reads from retained snapshots. The live observation buffer is mutable.
  No task success, control benefit or action age is measured.

## Independence, failure and release rules

Use paired differences in percentage points, equal weight per input block,
and separate results by host and recording mode. Show every run, paired
difference, mean and range. The two hosts reuse the same blocks. They do
not double the input sample size. Neither do listeners, overlapping windows,
camera strata, six microphone pairs or repeated variants. A and D reuse a
probe and estimate timing variability only. In B, keep every utterance,
speaker, derived mixture, motion and room from a source group together.
Three independent examples require disjoint speakers and clips. In C, retain
placement IDs across repeated captures and levels. Keep room and session
conditions explicit. Shared ambient beds and geometry limit inference.

For the proposed primary contrast also report an exploratory paired 95%
percentile interval from 10,000 whole-block resamples with seed 501.
Resample complete paired placements within room for C, conditional on the
measured sessions. Keep the same sampled units for related variants.
Report individual values and ranges only for three or fewer independent
units, repeated timing-only controls and deterministic comparisons. Sparse
intervals cannot establish population effects. Report mixed, null and floor
results as such. Do not search budgets, hardware or subsets for a positive
result. A clean reduction supports a deadline-specific loss only. A claim
about a real consumer requires a live application test.

Preserve the full plan, every started attempt, warnings, launch time and
unlaunched cells. Timing and quality failures remain observations. Flag
contamination before comparing results and exclude it from paired timing.
An invalid clock, broken trace, failed isolation or identity mismatch
invalidates the matched claim. Never delete failed evidence, silently
shorten the grid, impute an entire invalid run or select the better of two
attempts. Retain measurement failures as missing with reason and report
both planned and valid pairs. A missing output on an otherwise valid tick
still scores zero. A replacement needs a recorded technical cause, a new
attempt directory and the same planned input. No retries for poor performance.

For the primary estimate require both valid members of each pair and
show the full denominator. An unresolved identity failure or missing primary pair leaves the planned test incomplete.
Analyze surviving pairs descriptively. To describe a consistent loss,
require a negative primary mean and the proposed interval wholly below zero,
conditional on the approved input-generating procedure. With eight
blocks the bootstrap is descriptive and its coverage is uncertain. Check
that the direction of the mean persists when leaving out each block. An interval crossing
or touching zero is inconclusive. Never treat a zero floor as equivalence.

**Release decision remains open.** Before evaluation, obtain explicit
approval, confirm disjoint materials and acquisition permission, check
that the build matches the verified candidate on both hosts and record
whether an amended secondary comparison was approved. Keep the 60 Hz comparison intact.
None of the development seeds, clips, placements or repeated runs count
toward the reserved sample.
