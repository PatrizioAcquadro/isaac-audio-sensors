# Development log

This log records changes to supported workflows and evidence. Use
`git log -- knowledge/wiki` for routine edits. For prior full logs, run
`git show f1f38ae:knowledge/wiki/log.md` (December 15) or
`git show dc7ed2b:knowledge/wiki/log.md` (November 23).

## 2026-08-21 — update: Establish product and release boundaries

Separated reusable SDK code from downstream campaigns, defined validation lanes and organized the wiki by topic. [[decisions/product-boundary-and-compatibility|Product boundary]] · [[implementation_phases/r6-packaging-and-release|Release engineering]]

## 2026-09-04 — update: Separate signals, observations and truth

Introduced explicit acoustic environments, continuous analytic propagation, waveform-derived activity and direction, and independent recording supervision. [[topics/acoustic-modeling|Acoustic modeling]] · [[topics/public-contracts-and-recording|Recording contracts]]

## 2026-09-07 — experiment: Compare real and simulated signals

The 25-take comparison established common processing and exposed a weak-signal activity mismatch. [[experiments/physical-signal-comparison|Physical comparison]]

## 2026-09-10 — experiment: Validate localization and Lab observations

A bounded stable-source reference and scalar/CUDA parity checks established the roles of the localizer and masked Lab output. Dynamic and reverberant mixtures remained difficult. [[experiments/04-4-multisource-localization|Localization]] · [[experiments/lab-perception-runtime|Lab perception]]

## 2026-09-19 — update: Qualify bounded Geometry operation

Closed the documented Sim, Lab, Kit, and distribution gates for native Geometry. The trials retained moving-room and diffraction limits. [[experiments/geometry-acoustics-admission|Geometry admission]]

## 2026-09-21 — update: Deliver the first six ONR demonstrations

The warehouse multisource and Garage material comparisons completed videos 5 and 6. The production record owns media locations, reviewed revisions, and presentation limits. [[topics/onr-video-production|ONR production]]

## 2026-10-08 — update: Strengthen capture and consumer validation

Corrected guided recording channel order and Replicator teardown, made Kit configuration application transactional, and measured single-voice quality under source and receiver motion. [[topics/isaac-sim-and-kit|Sim and Kit]] · [[experiments/consumer-audio-operating-envelope|Consumer assessment]]

## 2026-10-14 — experiment: Qualify the single-voice indoor trial

The opt-in profile met quality and delivery criteria together in the tested interior. The original heavier room and weaker overlapping voices retained documented failures. [[experiments/consumer-audio-runtime-performance|Loaded trial]] · [[experiments/consumer-audio-indoor-quality|Indoor quality]]

## 2026-10-22 — update: Release version 3.0.0

Published the Python distributions and Linux Kit archive. [[status#Distribution|Distribution status]]

## 2026-12-14 — update: Define the publication and reproduction plan

The [roadmap](decisions/publication-roadmap.md) separates development inputs
from evaluation and identifies live Lab waveform access as a product target.

## 2026-12-14 — experiment: Establish the SDK baseline

The [indoor benchmark](experiments/sdk-paper-baseline.md) paired quality with
delivery and retained a missed deadline. [Physical replay](experiments/sdk-paper-acoustics.md)
isolated a level mismatch. [Runtime checks](experiments/sdk-paper-runtime.md)
exposed timing and gap-counting errors that were corrected.

## 2026-12-15 — experiment: Evaluate optional listening profiles

[Overlap](experiments/sdk-paper-overlap.md), [motion](experiments/sdk-paper-motion.md)
and [transfer](experiments/sdk-paper-transfer.md) trials motivated the
[adaptive study](experiments/sdk-adaptive-localization.md). Weak simultaneous
speech and sustained delivery remain unresolved.

## 2026-12-15 — update: Consolidate the developer and reviewer guides

The [status page](status.md) separates release capabilities from development
results. One [profile guide](topics/direction-estimation.md) serves Core and
Lab. [Parity checks](topics/validation-and-release.md#lab-perception-checks)
now require measured direction pairs and recompute verdicts on replay.

## 2026-12-15 — lint: Verify navigation and contracts

Checked all 54 indexed pages, internal links and headings, repository paths,
release references and Markdown whitespace. Raw materials were unchanged.

## 2026-12-15 — update: Public Lab waveform readers

Documented the bounded entity history, consumer clocks, ownership and scalar
boundary in the Lab guide, status, roadmap and Phase 7 follow-up.

## 2026-12-15 — update: Fractional observation windows

Documented episode-local detector ranges, deferred 30 and 60 Hz boundaries
and timing controls. A pulse just before the previous exclusive end reproduced the
off-by-one error before the fix.

## 2026-12-15 — experiment: Isolation with public PCM

Recorded independent native and analytic comparisons with reversed microphones,
a second moving signal, selective reset and perturbed scoring references.

## 2026-12-15 — update: Row-local acquisition faults

Documented native saturation, invalid channel handling, sample loss,
per-row pose faults, cache invalidation and context recovery.

## 2026-12-15 — update: Record the current Lab observation and mixture

Added the fixed-window recording recipe, standalone reader and guidance on
reset, interruption and replay. The session and frame schema versions stand.

## 2026-12-15 — experiment: Public Lab delivery and recovery

Recorded the loaded access comparisons, corrected motion control, selective
reset, standalone recovery and shard timing. Linked current status, validation
and roadmap to the measured scope and open limits.

## 2026-12-15 — lint: Check Lab evidence and navigation

Verified the 54 indexed pages, all 501 internal links, changed paths,
headings, recording and waveform interfaces, timing definitions and Markdown
whitespace. The raw tree is unchanged. The eLab3 restore passed standalone
deep audio validation.

## 2026-12-15 — update: Clean installation and native builds

Added [first-run recovery](topics/getting-started.md), [local Kit checks](topics/validation-and-release.md#offline-kit-archive) and [qualified provider builds](topics/geometry-acoustics.md#build-the-qualified-providers). The checkout and public 3.0.0 require separate checks.

## 2026-12-15 — experiment: Verify installation on one host

Linked the [4D evidence](experiments/sdk-paper-runtime.md#clean-installation-on-december-15)
to the distribution status, acoustic controls and roadmap. Preserved the
screen accuracy failure and the boundary between local Kit and registry
installation. Restored a 40-frame session from the verified eLab3 batch.

## 2026-12-15 — lint: Verify installation documentation and evidence

Checked the wiki structure, index, headings, links, release boundaries,
example paths, qualification rules and Markdown whitespace. Confirmed the
package inputs match the audited build and the raw tree is unchanged.

## 2026-12-15 — update: Record synchronized streaming and measured delivery

Updated the recording and Lab contracts, phases 05 and 07, status, validation
and roadmap. Added the [camera-loaded measurements](experiments/sdk-paper-runtime.md#streaming-at-60-hz),
including failed trials, recovery, the installed controls and the ten-minute
run. The new evidence covers a single development system.

## 2026-12-15 — lint: Check the streaming evidence and interfaces

Verified wiki structure, page indexing, internal links and headings,
example paths, phase notes and Markdown whitespace. Checked the operating
limits against installed replay and timing evidence. Raw inputs are unchanged.

## 2026-12-15 — update: Document rotation, timing tails and recording before Phase 3E

Updated the Lab and recording contracts, phase 07, geometry and inference
guidance, validation, status, roadmap and index. Recorded the
[combined-motion study](experiments/sdk-adaptive-localization.md#simultaneous-rotation-translation-and-source-motion)
and [loaded runs](experiments/sdk-paper-runtime.md#before-phase-3e),
including the failed launch, contaminated run, further speed failure,
recovery and limits of the long-run result.

## 2026-12-15 — lint: Check pre-3E evidence and documentation

Verified page indexing, wiki links, headings, cited symbols, benchmark
options, phase notes, results and whitespace. Confirmed the source package
matches the final wheel revision. The raw tree is unchanged.

## 2026-12-15 — update: Restore observed signal blocks from recordings

Documented manifest ordering, signal metadata checks and standalone replay
in the recording contract and the Phase 05 and 06 version notes.

## 2026-12-15 — update: Bind Lab assets after their pose views initialize

Updated the entity and recording guides and Phase 07 with the tested Lab 3
quaternion convention, initialization order and acquisition pose.

## 2026-12-15 — update: Preserve canonical rotating poses

Documented the last-bit quaternion round-trip defect exposed by the rover.
A regression reproduces the original rejection and checks exact frame equality.

## 2026-12-15 — update: Attach, record and replay two robot mounts

Linked the runnable rover and stereo head from both setup guides. The examples
use the installed SDK for synchronized acquisition, external inference, matched
provider comparisons and selective resets.

## 2026-12-15 — experiment: Paper 4E and 4G on two robot mounts

Recorded the installed provider and estimator comparisons, usable output
times, repeated CUDA and standalone results, eLab3 restore and unresolved
screen failure. Updated status, navigation and the publication roadmap.

## 2026-12-15 — lint: Robot examples and publication links

Checked 57 wiki pages and 589 local links, including page titles, section
targets, navigation and allowed directories. No issues found.

## 2026-12-15 — update: Bounded CUDA localization for larger listener batches

Documented the reusable capture workspace, selective reads and padding cost
in the Lab integration guide. The live scaling tool records every row.

## 2026-12-15 — update: Independent room convolution and source clocks

Recorded the per-stream response transform and per-acquisition file reuse,
including the lifetime of shared inputs and the checks against full convolution.

## 2026-12-15 — update: Planar beam projection

Recorded the CUDA projection reduction, first-maximum rule and batch tests
in the Lab reference and Phase 07 history.

## 2026-12-15 — experiment: Independent listening capacity on one GPU

Recorded Phase 3E and 3F results, including the 60 Hz capacity with shared
and separate cameras, solo and reset controls, native and free-field
throughput, timing failures, two-source limits and replay commands.

## 2026-12-15 — lint: Listener scaling study and evidence

Checked all 58 wiki pages and 603 local links, index coverage, source
references, phase boundaries and whitespace. Reconciled the tables with
the retained trials and verified a restored two-room recording.

## 2026-12-15 — update: Independent native room workers

Documented Lab worker ownership, selective resets, process startup and
shutdown, and corrected cache invalidation after obstacle removal.

## 2026-12-15 — update: Adaptive CUDA direction checks

Extended the planar projection to short and medium secondary-direction
checks and documented the separate steering grids for residuals.

## 2026-12-16 — update: Worker startup and collection pauses

Recorded the separation between long-lived worker objects and streaming
allocations. The Lab interpreter keeps its normal collection policy.

## 2026-12-16 — experiment: Parallel reflective rooms at 60 Hz

Recorded repeated serial controls, concurrent native processing, CPU
placement, CUDA refinement, collection pauses, the two-minute limit
check, waveform and localization comparisons, and retained failures.

## 2026-12-16 — lint: Parallel room results and archive

Checked 58 wiki pages, 613 links, index coverage and code references.
Matched the published timing tables to the CSV records and verified
clock and localization results from a restored 15-room trace.

## 2026-12-16 — update: Planar CUDA beam calculations

Documented shared power maps, fixed steering terms and the two-tile
scan in the Lab guide and Phase 7.

## 2026-12-16 — update: Per-listener RGB-D views and varied probes

Added the tiled camera configuration, frame checks and continuous
development probe to the Lab guide.

## 2026-12-16 — update: Concurrent CUDA checks and viewport cost

Recorded the stream dependencies and the headless viewport option.

## 2026-12-16 — update: Kit thread limits in the listener benchmark

Documented how to set Kit thread limits separately from native room
worker counts and CPU affinity.

## 2026-12-16 — experiment: Concurrent CUDA and camera capacity

Recorded the native listening study on the same RTX 4090, including
one-minute limits, five-minute varied sound, per-room views, timing
failures, isolation and the two-source localization failure.

## 2026-12-16 — lint: Native capacity results and restore

Checked 59 wiki pages, 625 links, index coverage, code references,
74 table lines and the matched trace results. Reproduced the clock
and localization checks for all 360,000 listener updates in the
20-room trace restored from eLab3.

## 2026-12-16 — update: Joint localization of overlapping broadband signals

Documented the adaptive planar fit, delayed-copy checks, shared Core
and CUDA implementation, output ordering and remaining ambiguity.

## 2026-12-17 — update: Directional evidence in reflective rooms

Recorded frequency weighting for closely aligned steering vectors
and the bounded correction for unequal residual energy.

## 2026-12-17 — experiment: Simultaneous sources on the adaptive quad

Linked the matched direction and timing study, including five-minute
trials, scaling limits, single-source controls, earlier failures and the
separate synthetic speech comparison. Updated the Lab benchmark guide.

## 2026-12-17 — lint: Simultaneous-source evidence and archive restore

Checked 60 wiki pages, 642 links, index coverage, 60 report table lines
and 36 launch commands. Verified the eLab3 archive and reproduced the
original score and clocks for 72,000 updates from its restored trace.

## 2026-12-17 — update: Intermittent sound in Core and CUDA

Documented the shared independent rise check, its placement before the
broadband fit, regression coverage and limits on a moving planar quad.

## 2026-12-17 — experiment: Two intermittent voices

Recorded the original replay, separate moving-room challenge, delayed
copies and matched 60 Hz trials. Preserved missed onsets, one-voice
losses, invalid GPU measurements and a clean timing failure.

## 2026-12-17 — lint: Intermittent speech results and archive

Checked navigation, internal links and headings, paired source and sample
comparisons, live decisions and whitespace. Verified the 1,926-file
archive on eLab3, restored the updated speech trace and reproduced all
14,400 endpoint verdicts using the separate reference stems.

## 2026-12-17 — update: Motion and delayed reflections in speech

Documented the optional scalar yaw input, Lab pose history, long-delay
prediction and pause checks in the adaptive planar quad. Preserved the
original single-tone behavior and the earlier phase results.

## 2026-12-17 — lint: Adaptive speech implementation

Checked topic and phase links, heading targets, index coverage, unchanged
raw sources, Markdown whitespace and the public Core and Lab tests.

## 2026-12-17 — experiment: Turning arrays, long echoes and speech pauses

Recorded matched motion and audio-only replays, separate image paths,
new synthetic rooms and four-room live trials. Kept false partners in
silence, missed onsets, the broadband loss and invalid or late trials.
Linked the previous study, status, index and publication roadmap.

## 2026-12-17 — lint: Motion and echo results

Verified the 62-page index, internal links and section targets, unchanged
raw material, Markdown whitespace, paired scores, timing and isolation
decisions. Checked the archive receipt and all 14,400 restored endpoints.

## 2026-12-17 — update: Launch and replay on minimal Ubuntu

Documented local CMake, Eigen and pip setup, the noninteractive Kit
startup check and the import path for independent listeners. Robot replay
now reports incomplete captures and rejects extra synchronization rows.

## 2026-12-17 — update: Isolated wheel checks without ensurepip

The release audit now uses the host pip to install into an empty temporary
environment when the Python distribution omits ensurepip. Verified both
development wheels and the original release test on the affected host.

## 2026-12-17 — update: Scaling asset prerequisites

Documented the default Lab ground plane and texture cache seen during
headless scaling. Kept the measured workload and rendering settings.

## 2026-12-17 — experiment: Second workstation reproduction

[Phase 4H](experiments/sdk-paper-reproduction.md) rebuilt the native
providers and repeated the paired fixture, both robot examples and live
CUDA trials on eLab3. The development scores transferred. Both primary
runs missed 60 Hz and only one of two 30 Hz controls passed. Kept the
reflective failure and limited 4I recommendations to measured modes.

## 2026-12-17 — lint: Second workstation report

Checked 61 wiki pages, 649 internal links, the six new section references
and 39 trial entries across both workstations. Reconciled the report
against the raw trace scores and timing verdicts.

## 2026-12-18 — update: Integrate the second-host work with speech improvements

Applied the four eLab3 changes through `a99dbc6` to `6fe6f48`. Kept the
later speech studies and their opt-in profiles. The 4H measurements still
refer to the earlier SDK.

## 2026-12-18 — lint: Integrated 4H evidence

Checked 63 pages and 698 links, complete index coverage, unchanged raw
sources and whitespace. The replay example and release checks passed (62).

## 2026-12-18 — update: Validate the native input before CUDA ingestion

A block carrying a different clock domain or microphone geometry was
accepted with no break in two eLab3 injections. Reject both with the
existing per-row fault. Fourteen CUDA fault tests passed on eLab3 and
both new cases passed on eLab1 after the repair.

## 2026-12-18 — update: Separate complete sets from delivery

Applied the inclusive angular boundary consistently to assignment and
scoring, kept incomplete event sets out of successes, checked render
counts and separated paced timing from joint listener success.

## 2026-12-18 — lint: Fault handling and scoring

Checked 63 pages and 699 links, complete index coverage, raw sources and
whitespace. Host suites passed 689 default, 464 integration and 56 release tests.

## 2026-12-18 — update: Run the timing probe from an archive

The indoor timing runner now checks its own checkout and leaves Git
fields null in an extracted package. The installed SDK import guard
remains active. Checked checkout and nested archive behavior.

## 2026-12-18 — lint: Archive instructions

Checked the benchmark guide, 63 pages, 699 links, index, raw inputs and whitespace.

## 2026-12-18 — update: Compare independently recorded listener trials

Added an offline trace comparison with the same observation checks as the
indoor replay. Confirmed agreement on 14,400 recorded updates and detection
of a different episode, invalid padding and a changed PCM sample.

## 2026-12-18 — lint: Listener comparison

Verified 63 pages, 700 links, guide anchors, index, raw sources and whitespace.

## 2026-12-18 — update: Preserve incomplete output in sensitivity results

The comparison and ±3 dB rescoring paths now reuse the same saved-row
check. They preserve truncation and unresolved observations when the
energy reference changes. Checked both cases at all three thresholds.

## 2026-12-18 — lint: Sensitivity checks

Checked 63 pages and 700 links, complete index, raw inputs and whitespace.

## 2026-12-18 — experiment: Integrated 3H controls and 4I review

Recorded the same installed candidate on eLab1 and eLab3. All six paired
listener traces matched across hosts, including the speech failure.
Published measured configurations, independent timing decisions, replay
and restore results and the remaining scope decisions. Kept formal inputs
sealed and both the 60 Hz failure and its passing repeat.

## 2026-12-18 — lint: Operating limits and readiness

Checked 64 pages, 718 links, index coverage, raw inputs, command syntax,
table structure and whitespace. Perturbing hidden labels left all policy
inputs unchanged on 1,260 recorded examples per host.

## 2026-12-18 — update: Phase 5 physical and external controls
Added offline placement, alignment and signal comparison methods, including
a synthetic reader check and static and moving DynamicSound controls.

## 2026-12-18 — experiment: Normalize direct-path gain
The initial static and moving comparisons exposed the analytic 1/(4πr)
versus DynamicSound 1/r difference. Preserved the initial trials and checked
the converted comparison with unchanged detector settings.

## 2026-12-18 — update: Matched live and unpaced development plans
Added the launch schedule, common evidence and scoring definitions, adaptive
arms and interrupted-run handling to the Phase 5 experiment.

## 2026-12-18 — experiment: Paired synthetic speech and cue replays
Documented the shared activity rule, causal windows, per-source reference
construction, independent examples and separate receiver-yaw condition.

## 2026-12-18 — update: Paired analysis and replay checks
Documented the development tables, failure accounting, cluster intervals,
matched capture checks, reference sensitivity and figure regeneration.

## 2026-12-18 — experiment: Phase 5 development results and limits
Recorded installed candidate checks, failed controls, physical assumptions,
separate adaptive results, verified archive and remaining validation.

## 2026-12-18 — lint: Development benchmark and evidence
Checked the index, 63 pages, 696 internal links and targets, unchanged raw
material and SDK, command paths and whitespace. Reconciled failure counts,
paired results and plots with the independent restore.

## 2026-12-18 — update: Integrate benchmark controls and fuse the CUDA projection

Merged the pinned Phase 5 tools through 96bacd1, preserving both validation
histories. The adaptive planar solver now keeps the residual in one kernel
for the correction step. All 69 batched audio tests passed on the RTX 4090.

## 2026-12-18 — update: Corroborate intermittent pairs from recent energy

Development GPU replay recovered 33 additional complete human pairs with
one additional false partner during partial speech. Keep this tradeoff
visible in the installed comparison.

## 2026-12-18 — update: Clarify Lab azimuth and yaw replay inputs

Checked independent left and right sources at two receiver headings.
Documented the difference between the serialized label and the
right-handed Lab mount. The scaling runner retains measured render
generations and the orientation driver outside policy data. Short runs
on both hosts matched the scripted input and expected schedule.

## 2026-12-18 — experiment: Compare the installed candidate under sustained load

Linked the [speech, replay and endurance comparison](experiments/sdk-paper-candidate.md).
The revised runner uses CPU-backed trace arrays. Speech gains and the
five 4090 timing exclusions remain explicit. Both 3090 endurance trials
passed timing and missed the maximum-gap criterion. Verified the eLab3
collection, restored a complete trial and compared eight cross-host traces.

## 2026-12-18 — lint: Check candidate evidence and operating boundaries

Checked all 66 pages, 755 links and index coverage. Verified the two merge
parents, unchanged raw materials, tested runner, archived evidence,
timing exclusions, workspace changes, Ruff and whitespace.

## 2026-12-18 — experiment: Matched paced delivery on two hosts
Documented the 48 usable development trials, excluded graphics overlap,
replacement and four separate SDK checks. Reconciled earlier benchmarks,
reused speakers and channel errors. Added an approval proposal and
reproduction commands. Reserved evaluation remains closed.

## 2026-12-18 — lint: Phase 5 protocol and reproduction
Checked 64 pages and 702 internal links, index coverage, scope, raw
preservation, paths, commands, figures, version boundaries and whitespace.
The restored pilot reproduced all six tables and three figure pairs.

## 2026-12-18 — experiment: Candidate repeat and lower observation rate
Recorded all 72 development launches on the installed candidate, including
51 timing failures. Compared identical scheduled inputs across builds,
loads, WAV settings and shared observation endpoints. Documented the eLab3
short-run limit and separate sustained failures. Evaluation remains sealed.

## 2026-12-18 — lint: Candidate repeat and commands
Checked 64 pages and 707 links, index coverage, source preservation,
commands, paired counts and revision boundaries. The restored evidence
reproduced 16 CSVs and four figure pairs. The review bundle regenerated
the eight figure files and five report tables.

## 2026-12-19 — update: Integrate the Phase 5E comparison

Integrated the [paced benchmark](experiments/sdk-paper-phase5.md#repeat-on-the-selected-runner)
and [proposed protocol](decisions/phase5-protocol.md) from `4523192`.
The repeat covers development inputs. Formal evaluation remains sealed.

## 2026-12-19 — lint: Check the combined benchmark

Verified index coverage and 768 internal links across 67 pages, both
histories, unchanged raw material, whitespace and the 72 archived launch
rows including 51 timing failures. All 1,231 repository checks passed.

## 2026-12-19 — update: Center the paper on the public SDK workflow

Aligned the [roadmap](decisions/publication-roadmap.md) with the agreed
scientific, product and performance priorities. Separated live decisions
from deadline measurements and development recordings from formal evaluation.

## 2026-12-19 — lint: Check publication scope and lab preparation

Checked index coverage, 770 internal links across 67 pages, whitespace
and raw material preservation. Verified the development kit against the
current checker, playback signal, session sheet and capture instructions.

## 2026-12-19 — update: Corroborate uneven directional returns

Updated the adaptive direction profile with grouped spectral support,
directional switches, renewed speech evidence and false-partner limits.

## 2026-12-19 — lint: Check adaptive support documentation

Verified the profile against both implementations, 768 local links, index coverage, raw material and whitespace.

## 2026-12-19 — update: Measure paced camera startup separately

Documented the optional camera preflight, its clock checks and recorded startup times in the Isaac Lab integration guide.

## 2026-12-19 — lint: Check camera preflight guidance

Checked runner options, live warmup traces, all 768 wiki links, index coverage, raw material and whitespace.

## 2026-12-19 — experiment: Trace missing directions and qualify four-room recording

Recorded the first missed bearings, matched bandwidth and motion, weak
speech controls, all eight ten-minute outcomes and the two-host 30/15
configuration. Updated status, navigation, operating guidance and the
roadmap while preserving earlier results.

## 2026-12-19 — lint: Verify the endurance report

Checked the eight long runs, paired controls, archive receipt and reader
restore, all 780 wiki links, index coverage, raw material and whitespace.

## 2026-12-19 — experiment: Measure live image selection

Added a [co-located camera and array](experiments/sdk-paper-gaze.md).
Checked every crop and replayed the consumer on identical SDK estimates
across three free-field development blocks. Retained all overload results.

## 2026-12-19 — lint: Check the live consumer report

Checked index coverage across 68 wiki pages and 821 local references
including the README and example guide. Reconciled the tables against
12 audited runs and verified the archive receipt. SDK and raw material
were unchanged.

## 2026-12-19 — update: Isolate independent session reads

Documented the cross-session guard and support for reopening the same recording.

## 2026-12-19 — update: Partial microphone activity

Recorded the adaptive short-arrival correction and the separate fixed-array readiness rule.

## 2026-12-19 — update: Independent estimator example

Linked the two-reader streaming example and standalone signal replay.

## 2026-12-19 — experiment: Independent reader budgets and fault replay

Added matched live reader and standalone replay results for both mounts, including the failed control setup, irrecoverable samples and limits on timing claims.

## 2026-12-19 — lint: Reader study and public contracts

Checked the wiki tree, index coverage, links, headings, code references and Markdown whitespace. Raw inputs were unchanged.

## 2026-12-19 — update: Integrate the consumer, reader and endurance changes

Combined the development trees at 09c80a0, 5896f73 and 4e7fdb9 in a
separate checkout. The studies retain their original build attribution.

## 2026-12-19 — lint: Check integrated guide entries

Verified 803 links, navigation, shared version notes, raw materials and whitespace.

## 2026-12-19 — update: Refine two existing speech directions

Documented the 400 ms average and the yaw requirement. Unaligned
averaging lost complete pairs on moving development recordings.

## 2026-12-19 — lint: Check the bearing refinement

Verified all 803 links, index coverage, raw inputs and whitespace.

## 2026-12-19 — experiment: Repeat ten minutes on the integrated SDK

Recorded the new motion and signals, clean 3090 delivery, excluded
4090 attempts, weak speech gains and remaining single-bearing misses.
Linked the reader, live crop and archive checks.

## 2026-12-19 — lint: Check the integrated repeat

Verified 817 links across 71 pages, index coverage, phase and version
notes, timing exclusions, archive records, raw inputs and whitespace.

## 2026-12-19 — update: Recover missed second directions

Documented aligned simultaneous evidence, recent sparse support and
the limits of distinguishing overlapping talkers from room returns.

## 2026-12-19 — lint: Check the recovery criteria

Verified 817 links, phase and version notes, index coverage, raw inputs and whitespace.

## 2026-12-19 — update: Center near-tied broadband pairs

Documented joint angle refinement after independent-wave validation.
The acceptance decision and number of directions are unchanged.

## 2026-12-19 — lint: Check joint angle refinement

Checked 817 links, phase notes, index coverage, raw inputs and whitespace.

## 2026-12-19 — experiment: Repeat 30/15 with fresh speech, signals and motion

Recorded the failed low-band trial, paired CUDA comparisons, clean
ten-minute passes, timing exclusions and remaining acquisition,
rendering and recording delays. Recorded the archive verification and speech controls.

## 2026-12-19 — lint: Check the two-host recovery report

Verified 827 links across 72 pages, index coverage, version notes,
raw input preservation, signal and timing totals, restore and whitespace.

## 2026-12-19 — lint: Verify the G, H and I merge into main

Verified both wiki histories, the SDK roadmap, all 829 links across 72
pages, index coverage, whitespace and unchanged raw inputs. All 1,243
repository tests passed with the code from `45f961a`.
