# Knowledge Log

This log records milestones that changed how the SDK is used or what its evidence supports. The complete log before the November 23 compaction is available with `git show dc7ed2b:knowledge/wiki/log.md`. Subsequent entries are appended in date order.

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

## 2026-11-23 — update: Consolidate the developer and reviewer wiki

Reorganized current capabilities, evidence, open issues, and release status. Moved routine history to Git and retained the technical outcomes with their owning topics and experiments. [[index|Technical wiki]]

## 2026-11-23 — lint: Verify wiki navigation and release references

Checked page coverage, internal links and heading anchors, package-version synchronization, and the published release evidence.

## 2026-12-14 — update: Plan the first research submission

Added the [[decisions/publication-roadmap|publication roadmap]] and linked it from the index and status. Separated proposed comparisons from historical measurements and the listed Kit v1 extension from unverified v3 registry installation.

## 2026-12-14 — lint: Verify the publication roadmap

Checked the wiki structure, page index, links, heading targets, version references, trial counts and Markdown whitespace. Cross-checked the proposed indoor criteria against the maintained quality and timing tools.

## 2026-12-14 — update: Focus the paper on the SDK

Revised the [[decisions/publication-roadmap|publication roadmap]] around a portable microphone-to-observation benchmark, seven SDK work areas and a joint quality and delivery comparison. Removed the planned robot task evaluation. No new experimental results are claimed.

## 2026-12-14 — lint: Check the SDK paper plan

Verified wiki navigation, reference files, release documentation and version checks, trial counts and Markdown whitespace. Checked the proposed criteria against the existing scoring tools and both saved indoor reports.

## 2026-12-14 — update: Align SDK workflows, evidence and migration guidance

Consolidated the [[decisions/product-boundary-and-compatibility|upgrade guide]], corrected the frame version and separated measured results from planned work. The [[topics/onr-video-production|ONR guide]] distinguishes delivery, technical checks and review decisions. [[topics/validation-and-release|Validation]] covers optional CI and cleanup that preserves evidence.

## 2026-12-14 — lint: Check the maintained wiki

Verified index coverage, internal links and headings, repository references, package version and Markdown whitespace. Checked recording contracts and ONR review status against the retained evidence.

## 2026-12-14 — update: Correct the Lab screen comparison

The [[topics/validation-and-release#Geometry operating gate|Lab smoke]] now uses the receiver position and distinct direction matches. Earlier screen accuracy scores are invalid. Timing and same-signal comparisons remain separate.

## 2026-12-14 — lint: Verify scoring references

Checked the documented metric against the scorer and translated-receiver regression. Wiki links, anchors and release documentation checks passed.

## 2026-12-14 — experiment: Test two nearby sources behind a screen

The [[experiments/geometry-acoustics-admission#Two-source screen check (2026-12-14)|corrected comparison]] found two events in every copy of the scene and no complete directional match. Added guidance on shared Kit caches and preserving qualified native libraries during rebuilds.

## 2026-12-14 — lint: Check the evidence and build instructions

Verified the screen report, native build inputs, wiki navigation, release tests and version references.

## 2026-12-14 — update: Add a portable indoor replay workflow

Linked the generated probe and matched-run recipe from [[topics/validation-and-release|validation]]. The benchmark checks camera output during measurement, isolates SDK imports and compares saved observations with scalar replay.

## 2026-12-14 — experiment: Audit the SDK paper baseline

Added [[experiments/sdk-paper-baseline|Phase 0]] with ten priorities, primary-source comparisons, matched measurements, deterministic replay, resource estimates and the first diagnoses. Marked the older roadmap dates as superseded.

## 2026-12-14 — lint: Verify Phase 0 references and results

Checked all 49 wiki pages, index coverage, internal links and headings, benchmark references, retained measurements, Markdown whitespace and version sync. Raw material is unchanged.

## 2026-12-14 — update: Prepare development capture checks

Linked the offline checker, playback recipe and lab handoff. Kept capture and hardware validation open.

## 2026-12-14 — update: Add paired scalar replay

Documented per-block masks, timing, the independent synthetic example and direct-path extraction.

## 2026-12-14 — experiment: Measure the development acoustic mismatch

Recorded the paired interventions, disjoint angle checks, speech and geometric controls, native rebuild failure and lab handoff. Updated current status without changing operating thresholds or opening evaluation.

## 2026-12-14 — lint: Verify Phase 1 evidence and navigation

Checked all 50 wiki pages, index coverage, headings, local links, version sync, primary counts, archived commands, kit contents and whitespace. Raw material and evaluation inputs are unchanged.

## 2026-12-14 — update: Define the researcher workflow and accelerated roadmap

Updated the [[decisions/publication-roadmap|SDK product and publication roadmap]] with public waveform and observation paths, acceptance tests for two setups, coordinated phases and a conditional submission date. Clarified the current Lab interface and linked the schedule from the index, status and Phase 0.

## 2026-12-14 — lint: Check roadmap consistency and navigation

Verified headings and index coverage across 50 pages, 361 local links, schedule dates, all 24 Phase 2–4 items, development counts, evaluation targets and Markdown whitespace. Reviewed all six PDF pages and their navigation. Raw material and implementation pages are unchanged.

## 2026-12-14 — experiment: Profile Lab delivery and verify independent streams

Added the [[experiments/sdk-paper-runtime|SDK paper runtime study]] and
linked the 3A, 4A and 4C results from status, the roadmap and the index.
Updated [[topics/isaac-lab-integration|Lab integration]] and Phase 07 for
native gap counting. Retained original timings, comparison failures, the
onset correction, reruns and the unexplained scheduling excursion separately.

## 2026-12-14 — lint: Check runtime evidence and wiki navigation

Verified the index, headings, 374 local links across 51 pages, source and
test references, measurement groups, before/after evidence and Markdown
whitespace. Only Phase 07 needed a maintenance note. Raw material is unchanged.

## 2026-12-14 — experiment: Measure overlap losses and reflection duplicates

Added the [[experiments/sdk-paper-overlap|2A and 2B comparisons]] and linked
the earlier studies, status and roadmap. Documented the CUDA grid correction
in Phase 07 and Lab integration. Both soft weighting variants remain
experimental. The production profiles retain their original settings.

## 2026-12-14 — lint: Verify the overlap study and correction

Verified 52 pages, 388 local links, headings, index coverage, source and
test references, scoring denominators and Markdown whitespace. Checked
reproduction command syntax and preserved raw inputs.

## 2026-12-14 — experiment: Separate motion, onset and delivery errors

Recorded the [[experiments/sdk-paper-motion|2C and 2D development study]],
updated the roadmap, status, index and earlier baseline, and extended the
indoor guide. Recorded the nominal-coordinate replay discrepancy and the
exact Lab replay. The original SDK settings and perception code are unchanged.

## 2026-12-14 — lint: Check the motion study and benchmark guide

Checked 53 pages and 397 local links, index coverage, command syntax,
evidence paths, timing and accuracy gates, profile tables, burst counts
and whitespace. No raw source or implementation phase changed.

## 2026-12-14 — update: Opt-in directional contrast

Documented the Core and Lab estimator option, sampling heuristic, causal
window, configuration and failure modes as a later Phase 04 follow-up.

## 2026-12-14 — experiment: Confirm peak contrast on overlapping voices

Updated the [[experiments/sdk-paper-overlap|overlap and reflection study]],
status, roadmap and index. Recorded rejected candidates, paired gains and
losses, new synthetic checks, motion replay and six loaded runs. Retained
the defaults and the failed two-speaker quality results.

## 2026-12-14 — lint: Check the peak contrast evidence and public usage

Verified 53 pages and 410 local links, phase attribution, index coverage,
reproduction syntax, paired counts, replay and live gates, paths and
whitespace. The original controls and raw materials remain intact.

## 2026-12-14 — update: Support sustained speech in peak contrast

Updated the Lab integration topic and the later follow-ups in Phases
04 and 07. The opt-in estimator uses recent evidence for missing primaries
and sustained speech. The Core example now includes a reflected solo
and a quieter signal sharing most of its band with the louder source.

## 2026-12-14 — experiment: Validate recent support on overlapping speech

Recorded both rejected revisions, new synthetic confirmation, exact
replay, live camera-loaded results and failures on shared spectra in
the [[experiments/sdk-paper-overlap|overlap and reflection study]].
Updated status and the publication roadmap without changing evaluation
boundaries or defaults.

## 2026-12-14 — lint: Verify sustained speech measurements and links

Checked 53 pages and 412 local links, the example, reproduction commands,
per-episode changes, all 63 burst matches, loaded timing, live observations,
clock and reset parity. The two-voice quality failures remain explicit.

## 2026-12-14 — update: Distinguish independent waves with shared spectra

Updated the Core and Lab follow-ups and the
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast topic]]
for the causal residual test, delayed-copy guard and matched example.

## 2026-12-14 — experiment: Check independent signals with shared spectra

Recorded the preserved speech and echo controls, harmonic gains,
standard-room failures and loaded checks in
[[experiments/sdk-paper-overlap|the overlap study]]. Updated the current
status and the 2A and 2B decisions.

## 2026-12-14 — lint: Check shared-spectrum references and comparisons

Verified the index and internal links, checked whitespace and reconciled
the results with matched CUDA and Core replay, loaded runs and resets.

## 2026-12-14 — update: Check the recent frequency support of quiet speech

Updated the [[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast topic]],
Core and Lab phase follow-ups, the index and the runnable example for
quieter overlapping speech with early reflections.

## 2026-12-14 — experiment: Verify quieter speech in the standard room

Recorded the failed live noise case, final confirmation, paired gains,
remaining misses and loaded controls in the
[[experiments/sdk-paper-overlap|overlap study]]. Updated the current
status and the 2A and 2B decisions.

## 2026-12-14 — lint: Check standard-room claims and links

Verified page coverage, links, headings, whitespace and configuration
names. Checked the results against per-source changes, stored live PCM,
timing and reset reports, including the rejected revision.

## 2026-12-14 — update: Distinguish a fading arrival from an earlier bearing

Updated the Core and Lab follow-ups, index and
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast topic]]
for the within-window consistency check, fresh support and matched
fade and stop example.

## 2026-12-14 — experiment: Measure fading speech against matched stops

Recorded the [live comparison and stop controls](experiments/sdk-paper-overlap.md#fading-speech-and-matched-stops)
and updated status and roadmap. The original pair gained two weak
overlaps. One extra direction and four weak misses remain. The earlier
rule that added a direction on a stopped voice was rejected.

## 2026-12-14 — lint: Check fading speech evidence

Checked wiki structure, coverage, links and changed references against
the SDK, examples, test logs and per-run measurements. Verified the
replay and loaded comparisons, cutoff controls and Markdown whitespace.

## 2026-12-15 — update: Check soft returns against decaying reflections

Updated the Core and Lab follow-ups, index and
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast documentation]]
for the shared decay calculation and runnable soft-return example.

## 2026-12-15 — experiment: Check reflection decay against matched stops

Recorded [two live fade recoveries](experiments/sdk-paper-overlap.md#predicting-reflection-decay),
a fresh pair, matched stops, mixed noise results and the unchanged
motion limitations in the overlap study. Updated status and roadmap.

## 2026-12-15 — lint: Verify reflection decay results

Checked wiki structure, links, coverage, code, thresholds and
measurements. Verified the two target counts by noise level against
the per-update records and checked Markdown whitespace.

## 2026-12-15 — update: Add optional dynamic localization

Updated the Lab interface, Core direction and CUDA integration histories,
index and benchmark guide for motion refinement and quiet bearings.

## 2026-12-15 — lint: Check the dynamic localization interface

Checked the allowed tree, phase attribution, links, index, configuration
names, mask semantics, whitespace and both runnable examples for the
new option. The motion scorer also read the captured turn.

## 2026-12-15 — experiment: Compare motion, offsets and held restarts

Recorded matched controls, fresh speech and cue paths, loaded timing,
weak overlap checks and residual failures in the motion study. Updated
the overlap cross-reference, status, roadmap and index.

## 2026-12-15 — lint: Verify matched motion and transient results

Checked tree shape, page coverage, links, phase attribution, whitespace,
the sample and replay commands, and study references. Recomputed the
reported pass counts, bursts, quiet directions and weak overlaps from
the recorded tables.

## 2026-12-15 — update: Speech turns and late arrivals

Recorded the opt-in pipeline activity change, motion corroboration,
same-PCM controls and loaded timing in the motion study, linked topics,
Phases 03, 04 and 07, roadmap, status and index.

## 2026-12-15 — lint: Check speech motion and onset evidence

Checked the wiki structure, index coverage, headings, links, phase
attribution and whitespace. Recomputed matched screens, omissions and
regression counts from the saved rows. Verified the Core example and
the public combined-motion replay against the committed implementation.

## 2026-12-15 — experiment: Assess sound, array and confidence transfer

Recorded the 2E–2G development study, linked the publication roadmap and
status, and distinguished masked confidence, stereo alternatives and
actual live delivery. The SDK and prior controls remained unchanged.

## 2026-12-15 — lint: Verify the 2E–2G assessment

Checked the allowed tree, page index, links, headings and whitespace.
Verified the study counts against saved observations, including unavailable
scores, ambiguity, startup, parity and failed quality screens. Confirmed
that the implementation and earlier benchmark files are unchanged.

## 2026-12-15 — update: Correct single-estimator frame status

Documented the distinction between post-policy resolution and raw
estimator output in the public contract. Reviewed the 400 ms impact
reproduction and checked inactive, missing, warm-up and ambiguous states.

## 2026-12-15 — update: Document adaptive event support in Core

Recorded the experimental activity, score, stereo and geometry contract
and linked the later change from Phases 03 and 04. Verified scalar
contexts, ambiguity and trace round trips against the implementation.

## 2026-12-15 — update: Explain adaptive Lab observations

Documented CUDA and reference bindings, masks, cadence, effective modes
and capacity limits. Verified the live square paths and the horizontal
stereo entity and reset tests. Linked this update from Phase 07.

## 2026-12-15 — update: Distinguish competing spherical directions

Explained the noncoplanar support margin and valid zero in the public
contract. Verified unchanged rays on the original and two additional
development groups. The strongest half improved in all three groups,
with losses at wider coverage on the last two seeds.

## 2026-12-15 — experiment: Review adaptive localization and delivery

Linked the 2E–2G follow-up from status, roadmap, assessment and index.
Recorded paired gains and losses, the stationary WPE advantage, score
tradeoffs, new development groups and loaded 10 and 20 Hz results.
Checked the evidence against the local tables and kept the historical
assessment separate.

## 2026-12-15 — update: Check adaptive stereo delays and vertical support

Documented the stereo integration interval, spherical interpolation and
abstention on inconsistent tones. Compared both microphone orders and
the two earlier stereo methods. Tested simultaneous phase and steep
physical plane waves separately.

## 2026-12-15 — update: Recover weak arrivals during broadband interference

Described the second planar check and its limits. Compared target
recovery, dominant retention and false partners against the previous
adaptive implementation on identical input signals. Added a Core
check for an isolated broadband wave and a weaker delayed onset.

## 2026-12-15 — update: Compare planar grid separations exactly

Recorded the Core/CUDA boundary at 215° and 155°. The strict
separation test now counts azimuth grid steps. Clarified where
adaptive support differs from legacy confidence availability.

## 2026-12-15 — experiment: Check weak arrivals, geometry and sustained delivery

Linked the follow-up from status, roadmap, index and the practical
benchmark. Recorded paired gains and losses, uncertainty about reflected
tones, the corrected grid boundary and the extra 35-example challenge.
Kept all seven sustained runs, including the failed timing check and
the final two matched native turns.

## 2026-12-15 — lint: Check adaptive follow-up and current limits

Checked 55 wiki pages and 477 links, the changed configuration guidance,
the seven loaded summaries and the corrected per-layout tables. No
unresolved links or whitespace errors. Raw sources were unchanged.

## 2026-12-15 — update: Capture single-array adaptive localization

Updated Lab guidance and Phase 7 after comparing eager CUDA and graph
outputs on a saved turn and checking reset and output ownership.

## 2026-12-15 — update: Distinguish sparse arrivals from spatial aliases

Documented the shared Core and CUDA check after the stop controls
exposed duplicate directions near half-wave spacing. The earlier
broadband checks and public defaults remain unchanged.

## 2026-12-15 — update: Use early tonal evidence on stereo and raised arrays

Updated Phase 4 and the public and Lab guidance. Direction selection can
use an onset, while confidence still describes the recent spatial field.

## 2026-12-15 — experiment: Recheck adaptive transfer and delivery

Updated the adaptive experiment, current status, index and indoor
guidance after 944 variants, ten supplemental in-room checks, earlier
controls and seven loaded 64-second trials. Preserved the invalid
placements and contaminated repeat. Reduced compute time did not
improve the first correct endpoint on the repeated sequence.

## 2026-12-15 — lint: Verify adaptive follow-up

Checked 55 wiki pages, 480 links, 47 local evidence references, the
changed phase and usage guidance, paired tables and working diff.
No unresolved links or whitespace errors. Raw sources were unchanged.

## 2026-12-15 — update: Track sustained tonal support

Updated the adaptive localization and public context guidance for the
optional causal onset history, stereo delay correction and unchanged
point-confidence semantics. See [[topics/isaac-lab-integration]].

## 2026-12-15 — update: Separate weak and reflected partners

Documented the longer causal transfer estimate and recent independent
support used to supplement a single planar direction in
[[topics/isaac-lab-integration]]. Existing directions keep precedence.

## 2026-12-15 — update: Support adaptive reads at 30 Hz

Documented the 533, 533, 534 sample cadence, partial-tail energy,
absolute endpoints and actual delivery in [[topics/isaac-lab-integration]],
[[topics/public-contracts-and-recording]] and the indoor benchmark.

## 2026-12-15 — experiment: Check tonal continuity, masked speech and 30 Hz

Updated [[experiments/sdk-adaptive-localization]], the status page,
phase notes and index. Recorded the fixed and turning 3D results,
limited weak-source transfer, separated stereo losses and the cost of
earlier delivery. Retained negative trials and all previous recordings.

## 2026-12-15 — lint: Verify the continuity study

Checked 55 pages, 490 wiki links, 51 local report and trial references,
the phase notes, example settings and working diff. No unresolved links
or whitespace errors. Prior evidence and raw sources were unchanged.

## 2026-12-15 — update: Follow sustained lines during yaw

Documented the waveform-derived rotation and its limits in
[[topics/isaac-lab-integration]]. Checked both signs of rotation,
a sudden switch, the earlier raised-array recordings and the unchanged
stereo stability requirement.

## 2026-12-15 — update: Recover intermittent secondary directions

Updated [[topics/isaac-lab-integration]] with the dual observation
intervals and current support requirement. Verified matched motion,
weak sources, partial fades, hard stops and earlier burst controls.

## 2026-12-15 — update: Support one audio read per 60 Hz physics step

Documented absolute boundaries, current energy and delivery cost in
[[topics/isaac-lab-integration]], [[topics/public-contracts-and-recording]],
phase 07 and the example. Checked mixed block lengths, reset and 3,840
loaded observations against CUDA replay and Core.

## 2026-12-15 — update: Cross-check stereo delays against rising energy

Recorded the bounded correction and two-candidate requirement in
[[topics/isaac-lab-integration]]. Replayed both axes and three
additional spacings. No separated pair became a selected direction.

## 2026-12-15 — update: Check brief evidence at the read boundary

Documented the planar singleton correction, temporal limits on a
masked partner and current geometry handling in
[[topics/isaac-lab-integration]] and phase 04. Added checks for a
weak return, the edge of the analysis window and pair preservation.

## 2026-12-15 — experiment: Recheck speech interference, turns and delivery

Updated [[experiments/sdk-adaptive-localization]], status and index
with 36 synthetic speech pairs, bounded 3D and stereo results,
remaining partial-overlap errors and the two loaded 60 Hz repetitions.

## 2026-12-15 — lint: Verify the additional transfer results

Checked 55 indexed pages and 500 links, including the new delivery
section. Verified evidence references, practical configuration,
profile boundaries, tests and diff whitespace. Raw sources are unchanged.

## 2026-12-15 — update: Qualify earlier tonal onsets and near-axis delays

Updated the direction estimation phase and Lab integration guidance.
The raised onset fit uses 4 ms. The stereo correction requires agreement
between raw power and leading edges. Both candidates stay unselected.

## 2026-12-15 — update: Reduce adaptive planar CUDA dispatch costs

Recorded the optional Triton path, device requirements, reduction-order
limits and sparse solver tests in Phase 07 and the Lab integration topic.

## 2026-12-15 — update: Document optional interference suppression

Linked the standalone planar beamformer from Phase 04. Added a practical
example, input and output units, latency and source selection limitations
to the Lab integration topic.

## 2026-12-15 — update: Expose optional coherent interference attenuation

Added postfilter guidance to the Lab topic and indoor example. Both
settings preserve the original event path. Stronger filtering can
attenuate wanted speech.

## 2026-12-15 — update: Check delayed copies before reporting masked arrivals

Updated the direction phase and Lab guidance for temporal and frequency
checks on new secondary bearings. Earlier confirmation of a raised
onset also requires a concentrated line on the settled slice.

## 2026-12-15 — experiment: Compare masked speech and reflected arrivals

Updated the adaptive study, status and index with 72 simulated phrase
pairs, echo-only checks, negative results, 3D and stereo coverage,
filter tradeoffs and final loaded delivery times.

## 2026-12-15 — lint: Verify the separated audio and timing record

Checked 55 pages and 503 links, the changed implementation references,
the final evidence tables, measurement limitations and diff whitespace.
No raw sources changed.
