# Development log

See [current status](status.md) for capabilities and limits. Use
`git log -- knowledge/wiki` for individual changes and
`git show 26c90c2:knowledge/wiki/log.md` for the full log before the
December 20 consolidation. Earlier snapshots use the same path at
`f1f38ae` (December 15) and `dc7ed2b` (November 23).

## 2026-08-21 — update: Establish product and release boundaries

Separated reusable SDK code from downstream campaigns, defined validation lanes and organized the wiki by topic. [Product boundary](decisions/product-boundary-and-compatibility.md) · [Release engineering](implementation_phases/r6-packaging-and-release.md)

## 2026-09-04 — update: Separate signals, observations and truth

Introduced explicit acoustic environments, continuous analytic propagation, waveform-derived activity and direction, and independent recording supervision. [Acoustic modeling](topics/acoustic-modeling.md) · [Recording contracts](topics/public-contracts-and-recording.md)

## 2026-09-07 — experiment: Compare real and simulated signals

The 25-take comparison established common processing and exposed a weak-signal activity mismatch. [Physical comparison](experiments/physical-signal-comparison.md)

## 2026-09-10 — experiment: Validate localization and Lab observations

A bounded stable-source reference and scalar/CUDA parity checks established the roles of the localizer and masked Lab output. Dynamic and reverberant mixtures remained difficult. [Localization](experiments/04-4-multisource-localization.md) · [Lab perception](experiments/lab-perception-runtime.md)

## 2026-09-19 — update: Qualify bounded Geometry operation

Closed the documented Sim, Lab, Kit, and distribution gates for native Geometry. The trials retained moving-room and diffraction limits. [Geometry admission](experiments/geometry-acoustics-admission.md)

## 2026-09-21 — update: Deliver the first six ONR demonstrations

The warehouse multisource and Garage material comparisons completed videos 5 and 6. The production record owns media locations, reviewed revisions, and presentation limits. [ONR production](topics/onr-video-production.md)

## 2026-10-08 — update: Strengthen capture and consumer validation

Corrected guided recording channel order and Replicator teardown, made Kit configuration application transactional, and measured single-voice quality under source and receiver motion. [Sim and Kit](topics/isaac-sim-and-kit.md) · [Consumer assessment](experiments/consumer-audio-operating-envelope.md)

## 2026-10-14 — experiment: Qualify the single-voice indoor trial

The opt-in profile met quality and delivery criteria together in the tested interior. The original heavier room and weaker overlapping voices retained documented failures. [Loaded trial](experiments/consumer-audio-runtime-performance.md) · [Indoor quality](experiments/consumer-audio-indoor-quality.md)

## 2026-10-22 — update: Release version 3.0.0

Published the Python distributions and Linux Kit archive. [Distribution status](status.md#distribution)

## 2026-12-14 — experiment: Establish development baselines

The [indoor study](experiments/sdk-paper-baseline.md) paired quality with delivery.
[Physical replay](experiments/sdk-paper-acoustics.md) exposed the limits of
matching one sound level. The [roadmap](decisions/publication-roadmap.md)
separated development from reserved evaluation.

## 2026-12-15 — update: Expose and record received audio in Lab

Added batched CUDA waveform access, measured sample intervals and synchronized
[recording](topics/public-contracts-and-recording.md#recording-from-isaac-lab).
[Two robot mounts](experiments/sdk-paper-portability.md) exercised a replacement estimator and offline replay.

## 2026-12-16 — experiment: Measure concurrent listeners and rendering

[Parallel native rooms](experiments/sdk-paper-pipeline.md) showed how camera
layout and host copies change the number of listeners that can meet a deadline.

## 2026-12-17 — experiment: Test overlapping sources and portability

[Intermittent speech](experiments/sdk-paper-motion-echo.md) remained harder
than [broadband signals](experiments/sdk-paper-dual.md). A [second workstation](experiments/sdk-paper-reproduction.md)
reproduced recordings with different timing limits.

## 2026-12-18 — experiment: Compare accuracy and delivery on matched inputs

The [development pilots](experiments/sdk-paper-phase5.md) separated correct
estimates from results available on time and retained failed attempts.

## 2026-12-19 — update: Test independent readers and live image selection

[Reader replay](experiments/sdk-paper-readers.md) reproduced losses and resets.
[Camera crops](experiments/sdk-paper-gaze.md) showed the effect of stale
directions on a scripted robot.

## 2026-12-19 — experiment: Repeat ten minutes in four reflective rooms

[Both hosts](experiments/sdk-paper-recovery.md) met the study criteria.
Late deliveries and weak speech remained open.

## 2026-12-20 — update: Consolidate the SDK and reviewer guides

Unified [analytic rendering](topics/acoustic-modeling.md), clarified when
[split commands](topics/getting-started.md#session-commands) change a manifest
and consolidated [benchmark instructions](../../tools/validation/phase5/README.md).
The [index](index.md) groups studies by research question.

## 2026-12-20 — lint: Verify wiki navigation and release references

Checked the index, internal links, headings, repository paths, version
and Markdown whitespace. Raw sources remained unchanged.
