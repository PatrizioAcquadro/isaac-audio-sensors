# Isaac Audio Sensors wiki

**[Current status](status.md)** covers supported workflows, measured results,
open issues and the published release. Start with the [first CLI example](topics/getting-started.md#first-cli-workflow)
to generate a sensor frame without a simulator.

| Goal | Route |
| --- | --- |
| Review the project | [ONR demonstrations](topics/onr-video-production.md) · [Evidence and limits](status.md#what-has-been-demonstrated) · [Open issues](status.md#open-issues) |
| Evaluate a robot application | [Audio-guided camera crops](experiments/sdk-paper-gaze.md) · [Independent readers](experiments/sdk-paper-readers.md) · [Two robot mounts](../../examples/isaac_lab/robot_audio.md) |
| Choose a sensor model | [Acoustic models](topics/acoustic-modeling.md) · [Direction profiles](topics/direction-estimation.md#configure-a-profile) · [Frame contract](topics/public-contracts-and-recording.md) |
| Connect a simulator | [Isaac Sim and Kit](topics/isaac-sim-and-kit.md) · [Isaac Lab](topics/isaac-lab-integration.md) · [Native Geometry](topics/geometry-acoustics.md) |
| Reproduce an experiment | [Indoor benchmark](../../examples/isaac_lab/indoor_benchmark.md) · [Scoring and validation](topics/validation-and-release.md#lab-perception-checks) · [Physical comparison](experiments/physical-signal-comparison.md) |
| Develop or upgrade | [Architecture](topics/system-architecture.md) · [Migration](decisions/product-boundary-and-compatibility.md#consumer-readiness-migration) · [Release checks](topics/validation-and-release.md) |
| Plan the next study | [Publication roadmap](decisions/publication-roadmap.md) · [Comparison protocol](decisions/phase5-protocol.md) |

## Topics

- [Getting Started](topics/getting-started.md) — installation, first audio, minimal Ubuntu setup and SSH launcher checks.
- [System Architecture](topics/system-architecture.md) — component responsibilities, data flow, and dependencies.
- [Acoustic Modeling](topics/acoustic-modeling.md) — microphone geometry, analytic propagation, effects and fidelity limits.
- [Direction Estimation](topics/direction-estimation.md) — Core and Lab profiles, supported geometries, motion, ambiguity and waveform filtering.
- [Geometry Acoustics](topics/geometry-acoustics.md) — USD preparation, materials, native providers, and configuration.
- [Public Contracts and Recording](topics/public-contracts-and-recording.md) — signals, measured intervals, asynchronous recording, recovery, truth and learning datasets.
- [Isaac Sim and Kit](topics/isaac-sim-and-kit.md) — live sensors, authoring, instruments, and lifecycle.
- [Isaac Lab Integration](topics/isaac-lab-integration.md) — CUDA waveform readers, tensors, masks, clocks and localization.
- [Validation and Release](topics/validation-and-release.md) — host and GPU checks, reference parity, directional accuracy and isolated wheel audits.
- [ONR Video Production](topics/onr-video-production.md) — delivered demonstrations, evidence, and remaining reviews.

## Experiments

Start with the [two-host results](experiments/sdk-paper-recovery.md) for
the latest sustained workload. Each study records the configuration,
denominators, failures and scope of its own measurements.

### Robot behavior and reusable audio

- [Live audio-guided image selection](experiments/sdk-paper-gaze.md) — actual camera crops, cue response and stale errors with two moving heads and independent reader timing.
- [Independent waveform readers](experiments/sdk-paper-readers.md) — equal history budgets, two robot mounts, loss, isolation and exact estimator replay through faults.
- [Robot portability](experiments/sdk-paper-portability.md) — matched providers, live and offline estimators, two robot mounts, synchronized recordings and selective learning resets.
- [Second-workstation reproduction](experiments/sdk-paper-reproduction.md) — clean native builds, robot and CUDA replay, speed by hardware and reproduction limits.

### Localization with motion and competing sounds

- [Simultaneous moving sources](experiments/sdk-paper-dual.md) — joint direction recovery, matched 60 Hz trials, single-source controls, isolation and speech limits.
- [Intermittent voices](experiments/sdk-paper-speech.md) — quieter voice recovery, false partners, recorded speech in simulated rooms and 60 Hz repeats.
- [Turning arrays and speech pauses](experiments/sdk-paper-motion-echo.md) — receiver rotation, long echo prediction, weak voices, false partners and live timing.
- [Overlap and reflections](experiments/sdk-paper-overlap.md) — quieter voices, reflection decay, matched stops, shared spectra, delayed copies and peak contrast.
- [Motion and transients](experiments/sdk-paper-motion.md) — receiver and source motion, speech turns, late arrivals, matched omissions and live delivery.
- [Sound, array and confidence assessment](experiments/sdk-paper-transfer.md) — sound levels, mount and room transfer, stereo candidates, delivery and confidence masks.
- [Adaptive localization](experiments/sdk-adaptive-localization.md) — masked speech, optional waveform filtering, turning tones, stereo ambiguity, support scores and 10–60 Hz delivery.

### Delivery, recording and capacity

- [Second directions and delivery stalls](experiments/sdk-paper-recovery.md) — clean 30/15 runs on both hosts, low-band angle errors, speech controls and RTX timing.
- [Choosing a configuration on two workstations](experiments/sdk-paper-operating-limits.md) — accuracy, throughput, deadline misses and recording integrity.
- [Phase 5 development benchmark](experiments/sdk-paper-phase5.md) — live, speech, physical and scaling pilots, a matched 60/30 repeat on both hosts and a 20/15 test on eLab3.
- [Runtime checks](experiments/sdk-paper-runtime.md) — combined motion, 60 Hz delivery, timing tails, ten-minute recordings and interruption recovery.
- [Native rooms with concurrent CUDA and RGB-D](experiments/sdk-paper-pipeline.md) — five-minute listening trials, per-room cameras, timing tails, quality checks and launch settings.
- [Independent listeners on one GPU](experiments/sdk-paper-scaling.md) — parallel native rooms, free-field capacity, solo and reset checks, camera and recording costs, and timing failures.
- [Integrated timing and speech controls](experiments/sdk-paper-ghi.md) — nonlooping signals, 3090 delivery, 4090 exclusions and weak speech with unchanged source counts.
- [Localization gaps and ten-minute recording](experiments/sdk-paper-endurance.md) — matched 30/15 runs, bandwidth and motion, weak speech, camera stalls and delivery through WAV append.
- [Installed audio candidate and endurance](experiments/sdk-paper-candidate.md) — paired live speech, recording and replay, long gaps and timing exclusions on both hosts.
- [Baseline](experiments/sdk-paper-baseline.md) — reproducible indoor workflow, comparison scope and failure diagnosis.

### Acoustic providers and physical references

- [Acoustic validation](experiments/sdk-paper-acoustics.md) — paired development measurements, replay and lab checks.
- [Provider Evaluation](experiments/acoustic-provider-evaluation.md) — selection evidence and alternatives inspected.
- [Geometry Trial Protocol](experiments/geometry-acoustics-trial-protocol.md) — fixtures, controlled references, and preparation limits.
- [Geometry Admission](experiments/geometry-acoustics-admission.md) — native and RTX results, motion controls, two-source screen limits and room equivalence.
- [Physical Signal Comparison](experiments/physical-signal-comparison.md) — real/simulated signal parity and level mismatch.

### Localization and delivery under load

- [Multisource Localization](experiments/04-4-multisource-localization.md) — stable-source reference and failed temporal candidates.
- [Lab Perception Runtime](experiments/lab-perception-runtime.md) — scalar/CUDA parity, numerical corrections, and batch cost.
- [Operating Envelope](experiments/consumer-audio-operating-envelope.md) — baseline natural-speech quality under motion and competition.
- [Dynamic Audio Quality](experiments/consumer-audio-dynamic-quality.md) — context selection, independent confirmations, and lag.
- [Indoor Audio Quality](experiments/consumer-audio-indoor-quality.md) — spatial coherence, single-voice gains, and weak-voice failures.
- [Runtime Performance](experiments/consumer-audio-runtime-performance.md) — combined quality and delivery under load, clocks, and scaling.

## Key Decisions

- [Phase 5 protocol for approval](decisions/phase5-protocol.md) — workloads, primary contrast, matched inputs, consumer assumptions, exclusions and analysis.
- [SDK Product and Publication Roadmap](decisions/publication-roadmap.md) — public robot audition workflow, live decisions, reader reliability, performance limits and publication plan.
- [Product Boundary and Compatibility](decisions/product-boundary-and-compatibility.md) — supported interfaces and v3 migration.
- [Robot-Audition Fidelity](decisions/robot-audition-fidelity.md) — supported domain, acceptance budgets, and provider limits.
- [Continuous Acoustic Clock](decisions/continuous-acoustic-clock.md) — arrival timing, motion, and lifecycle assumptions.
- [Maintained Repository Surface](decisions/minimal-maintained-repository-surface.md) — criteria for retaining code and tools.

## Implementation Phases

These pages record what each implementation phase introduced. The paper
roadmap has a separate numbering scheme.

### Product capabilities

- [01 · Provider qualification](implementation_phases/01-geometry-provider-qualification.md) — provider evaluation sequence.
- [02 · Signal and perception](implementation_phases/02-signal-and-perception-architecture.md) — separation of acquisition and observation.
- [03 · Activity detection](implementation_phases/03-audio-activity-detection.md) — fixed-threshold Auditok integration.
- [04 · Direction estimation](implementation_phases/04-observed-direction-estimation.md) — estimator roles and bounded multisource results.
- [05 · Learning datasets](implementation_phases/05-ground-truth-and-learning-datasets.md) — independent truth and learning splits.
- [06 · Signal parity](implementation_phases/06-simulated-and-real-signal-parity.md) — common processing for captured and simulated signals.
- [07 · Lab observations](implementation_phases/07-isaac-lab-observation-integration.md) — tensors, CUDA reference checks, and Kit presentation.
- [08 · Geometry acoustics](implementation_phases/08-geometry-acoustics-integration.md) — bounded native integration and runtime qualification.
- [09 · Practical realism](implementation_phases/09-practical-realism-and-randomization.md) — planned consumer-driven variation.
- [10 · Product closeout](implementation_phases/10-end-to-end-validation-and-product-closeout.md) — planned product-wide validation.
- [11 · Semantic perception](implementation_phases/11-future-semantic-perception.md) — deferred classification, tracking, and separation.

### Engineering and distribution

- [R2 · Test lanes](implementation_phases/r2-fast-test-architecture.md) — responsibility of each validation environment.
- [R3 · Product boundary](implementation_phases/r3-product-boundary-cleanup.md) — separation of SDK and campaigns.
- [R4 · Documentation](implementation_phases/r4-documentation-consolidation.md) — wiki ownership and structure.
- [R5 · Runtime ownership](implementation_phases/r5-semantic-component-refactor.md) — subsystem refactor.
- [R6 · Packaging and release](implementation_phases/r6-packaging-and-release.md) — clean-source distributions and publication.
- [R7 · Environments](implementation_phases/r7-acoustic-environment-contract.md) — topology and environment resolution.
- [R8 · Analytic propagation](implementation_phases/r8-analytic-acoustics-backend.md) — solvers, timing, and direct occlusion.
- [R9 · Provider selection](implementation_phases/r9-geometry-acoustics-provider-selection.md) — retained provider roles.
- [R10 · Geometry implementation](implementation_phases/r10-geometry-acoustics-integration.md) — native components and integration criteria.

### Downstream integration

- [Consumer audio readiness](implementation_phases/squadbot-audio-runtime-readiness.md) — SDK changes and handoff for bounded listening trials.

## Sources

No standalone source summaries have been published. The experiment pages
identify their inputs and references. The [development log](log.md) records
milestones. Use Git history for routine changes.
