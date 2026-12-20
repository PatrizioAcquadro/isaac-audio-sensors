# SDK product and publication roadmap

**Working title.** *Isaac Audio Sensors: An Open-Source SDK for Robot Audition in Isaac Sim and Isaac Lab*.

**Paper direction agreed December 19, 2026.** The contribution is a
general-purpose robot audition SDK for Isaac Sim and Isaac Lab. Lead with
what another lab can build through its public interfaces, from mounting an
array to comparing estimators on the same recordings across environments.
Use acoustic measurements, live robot decisions and performance under load
to establish the operating limits of that workflow. A study of
learned policy benefits on SquadBot belongs in a separate paper.

January 4, 2027 is a target for first submission, subject to evidence and
author approval.

## What a researcher should be able to do

Imagine a lab teaching a mobile robot to turn toward a sound. Its first
prototype uses the SDK's bearings. A second prototype learns from the same
microphone samples. The lab should be able to compare the two without rebuilding
acquisition, changing the room or writing an adapter to private SDK internals.

| Researcher workflow | How to demonstrate it through public interfaces |
| --- | --- |
| Attach and configure | Mount an array on a robot link or place it in the scene. Set channel order, geometry, pose, sample rate, gain, directivity and acoustic backend. Inspect each channel and check the local bearing convention. |
| Read the signal | Request raw multichannel audio (PCM) in Isaac Lab, including timestamps, sample rate, valid sample counts, channel validity and discontinuities per environment. Keep stream timing independent of the policy read rate. |
| Use built-in perception | Read fixed-shape activity and direction observations. Preserve ambiguity, optional confidence, validity masks and truncation. Distinguish silence, warm-up, missing data and a valid zero-degree bearing. |
| Bring a model | Feed the same mixture and array geometry to a custom estimator, beamformer, classifier or neural network. Show a working replacement on saved audio, then a live consumer where supported. |
| Record and replay | Align sound with simulation time, poses and camera frames. Export a dataset, reopen it outside Isaac and reproduce a selected window. Keep scoring references and supervision separate from policy inputs. |
| Train across environments | Demonstrate a minimal batched policy input for a learning loop. Change one environment and reset another while unaffected streams continue. Report sensor throughput separately from optimizer speed or task success. |

**Current boundary.** [Core and recordings](../topics/public-contracts-and-recording.md)
expose microphone samples. The [Lab entity sensor](../topics/isaac-lab-integration.md#received-audio-on-cuda)
on main provides opt-in batched CUDA reads alongside masked observations.
The scalar binding remains observation-driven. A Core plugin does not automatically run on CUDA.

**Portability test.** Start with a four-channel moving mount. Repeat with a
different robot mount and microphone layout using public configuration and
redistributable inputs. Use a stereo example to show ambiguity where supported.
Record the required configuration changes, recalibration and unsupported modes.
A new user should be able to install, attach, inspect, export and replay from
the guide. Measure time to first usable output and record every manual fix.
SquadBot is one possible consumer. Its policies, private data, robot-specific
adapters and task evaluation stay outside the package and paper.

## What the paper must establish

**Can a researcher use the same microphone stream to compare perception
methods, reproduce a decision and determine when a moving robot can act
on the result?**

| Priority | Evidence the paper should present |
| --- | --- |
| Scientific contribution (G) | Demonstrate a live robot using sound to select camera regions. Compare waiting for a fresh estimate, skipping a late update and reusing an earlier estimate with and without an age limit. Measure actual reads, correct selections, extra regions, missed cues and slowdown. |
| Product capability (H) | Trace the public path from a scene and robot pose to multichannel samples, observations and replay. Swap estimators on identical audio. Show what independent readers receive through gaps, overflow and selective resets on two mounts. Verify masks, clocks, loss reporting and isolation. |
| Algorithms and performance (I) | Compare matched inputs before and after each change. Report weak-source recovery alongside false detections, long gaps and delivery delays. Show which configurations sustain quality and timing together, with hardware, camera and recording loads specified. |

The [proposed Phase 5 protocol](phase5-protocol.md) defines the matched
comparisons. Phase 5E tests when observations are ready. A live application
must separately establish which observations the robot actually reads and
what decisions follow. Keep offline estimates of reader behavior distinct
from live observations. Limit physical fidelity claims to the cues, rooms
and placements measured.

For independent reproduction, supply a small scene, moving mount, licensed
sounds, trajectories, sample recording, scorer, expected outputs and figure
commands. Identify upstream solvers and the SDK's own contributions.

## Accelerated schedule

These are paper milestones. The [repository implementation phases](../index.md#implementation-phases)
use separate numbering. The [status page](../status.md) summarizes current
evidence. Dates below are planning targets, subject to lab access and results.

| Dates | Work and decision |
| --- | --- |
| Dec 14–16 | Preserve baseline runs, diagnose acoustic mismatches and test localization, profiling and isolation on development inputs. Phase 1C placement recordings remain pending. Analyze them separately when available. |
| Dec 17–18 | Phase 3 optimization and scale tests. Rerun the selected Phase 2 quality checks after each change. |
| Dec 19–20 | Compare live robot decisions, test public readers and investigate localization and endurance limits. Plan the Phase 1C development session for Dec 20. |
| Dec 21–22 | Independent installation, replay, live checks and additional physical validation. Prepare reserved inputs using technical integrity checks only. |
| Dec 23–24 | Resolve regressions. Freeze the candidate and evaluation protocol before opening outcomes. |
| Dec 25–28 | Phase 5 matched comparisons. Preserve every attempt. |
| Dec 29–31 | Phase 6 analysis, figures and complete manuscript draft. |
| Jan 1–3 | Phase 7 independent review, reproduction and corrections. |
| Jan 4 | Phase 8 first submission decision. Narrow unsupported claims or revise the date as needed. |

**Order of work.** Preserve baseline samples, masks, scores and failures first.
Profile unchanged code and add reset, replay and isolation checks while the
physical work proceeds. Compare perception changes on identical mixtures before
combining them with acoustic or runtime changes. Run timed trials one at a time
on the same GPU. Use development data for all design choices. Budget space for
recordings and retries before scaling up.

## Phase 0. Preserve the baseline

- [x] The [baseline audit](../experiments/sdk-paper-baseline.md) covers the
  [public room](../../../examples/isaac_lab/indoor_single_voice_room.usda),
  [configuration](../../../examples/isaac_lab/indoor_single_voice.py), matched
  short trials of v3.0.0 and source `60a1d03`, resets and independent offline
  processing. Keep the historical loaded run at `914a43c` separate. The short
  probes establish neither sustained performance nor a version advantage.
- [x] Preserve the [initial related-systems comparison](../experiments/sdk-paper-baseline.md#initial-comparison-with-related-systems).
  Distinguish documented, tested, unsupported and unknown capabilities.
- [ ] Refresh comparisons before submission, including live attachment, channel
  access, motion, acoustic models, batch isolation, truth separation and replay.
  Avoid priority claims. Start methods early. Use AI for code review, analysis
  and drafting. Authors verify measurements, interpretation and attribution.

## Phase 1. Test acoustic realism

- [x] **1A. Diagnose the mismatch.** The [paired study](../experiments/sdk-paper-acoustics.md)
  checked 25 historical files and the geometric references. Gain plus ambient
  noise matched the recorded median activity of 97.4% at −3 dB but yielded 0%
  at −6 dB versus 25.6% recorded. Retain the original defaults.
- [x] **1B. Prepare reproduction.** Same-host replay, a synthetic pair, geometric
  controls, playback sequence and offline capture checks are ready. Independent
  reproduction and qualification of a fresh native build remain open.
- [ ] **1C. Gather development evidence.** Use the Pi 5 and ReSpeaker XVF3800.
  Check each take before moving the equipment. Keep all attempts and reserve
  fresh placements and stimuli for the separate Phase 5C evaluation.
  Bracket four source takes with two quiet recordings. Start at 0.60 m and 0°,
  double distance, test 90° at 0.60 m, then replace the array at the first
  position. If feasible, rotate the array and speaker separately and translate
  the setup. Check gain, orientation, clipping, polarity and clock continuity.
  Compare relative levels, interchannel delays, spectral shape, decay and silent
  false alarms across placements. Apply [existing tolerances](robot-audition-fidelity.md)
  only to their intended references. Keep changes only if they transfer to other
  development placements. Absolute calibration and emission timing require
  independent references.

## Phase 2. Improve localization and motion response

Keep the [experimental profiles](../topics/direction-estimation.md) opt-in.
Use identical mixtures and retain the original controls. A gain on one
measure must be reported alongside regressions on the others.

| Development question | Evidence and next comparison |
| --- | --- |
| 2A–2B · Overlap and reflections | [Speech and reflection controls](../experiments/sdk-paper-overlap.md). Compare weak-source recall with solo accuracy, false partners, quiet extras and delayed copies. Test microphone noise and new placements. |
| 2C–2D · Motion and transients | [Moving arrays and cues](../experiments/sdk-paper-motion.md). Distinguish a moving source from a handoff. Count stale directions, held activity, missed onsets and delivery after offset. |
| 2E–2G · Sounds, layouts and confidence | [Transfer checks](../experiments/sdk-paper-transfer.md). Vary levels, room and mount independently. Evaluate elevation, mirror ambiguity and score coverage separately. |
| Adaptive follow-up | [Speech, tones and timing](../experiments/sdk-adaptive-localization.md). Test weak speech and reflected tones on new inputs. Compare complete direction sets, response before offset and sustained deadlines. Score the optional waveform filter separately from localization. |

## Phase 3. Measure performance and scale

The [3A baseline and early 4A/4C checks](../experiments/sdk-paper-runtime.md)
cover short development runs on one workstation. Keep the original measurements
separate from the reruns after the clock corrections.

The [pre-3E campaign](../experiments/sdk-paper-runtime.md#before-phase-3e)
improved combined-motion set accuracy from 383 to 441 of 470 and met
scheduled and full-tick p95 in both short installed candidate trials at
30 Hz RGB-D. It used receiver yaw, a bounded parity spool and explicit
thread placement. One further speed combination failed the half-second
criterion. In [ten minutes](../experiments/sdk-paper-runtime.md#ten-minutes-of-combined-motion-at-30-hz-rgb-d)
scheduled p99 was 15.55 ms, with 189 late deliveries and ten short cues
after offset. Full-tick p99, launch reliability, weak speech and transfer
remain open.

The [3E and 3F development study](../experiments/sdk-paper-scaling.md)
measured up to 128 independent free-field listeners and 32 native rooms
on one GPU. With a shared 30 Hz RGB-D camera, six free-field listeners or
two serial native rooms met the scheduled 60 Hz criteria for one minute.
The [parallel native follow-up](../experiments/sdk-paper-scaling.md#parallel-native-rooms)
added independent propagation workers. With [concurrent CUDA and camera tuning](../experiments/sdk-paper-pipeline.md),
five-minute trials passed at 20 native rooms without cameras, nine sharing
one view or four with tiled views. Keep the one-minute scheduled limits
separate from the longer results including host copies. The quad used
receiver yaw and one moving source per room. The original two-source
failure prompted a [joint direction fit](../experiments/sdk-paper-dual.md).
In five minutes with two changing sounds the four-room trial reached
92.43% complete sets at 60 Hz. In one-minute broadband trials, seven
rooms passed the scheduled 60 Hz checks and six also met p95 with
copies and recording. Eight failed timing. A [development follow-up](../experiments/sdk-paper-speech.md)
recovered 42.59% of the original intermittent pairs. Keep the 90% criterion
and test pauses, fast joint motion and long delayed copies separately.
The [motion and echo follow-up](../experiments/sdk-paper-motion-echo.md)
reached 44.75% with receiver yaw and reduced false partners just after
speech stops. Missed onsets and weak overlap still preclude a reliable
two-voice claim.
These single-workstation measurements remain separate from Phase 5.

**3H completed for the measured development settings on December 18.**
The [configuration guide](../experiments/sdk-paper-operating-limits.md) separates
signal agreement, processing, scheduled delivery and completion through
recording. The two workstations shared a short 10 Hz recorded control and
a four-room 20 Hz broadband control with 15 Hz shared RGB-D. The
integrated candidate did not sustain the 60 Hz pair criterion consistently.

| Step | Development work and decision |
| --- | --- |
| 3A · Profile | Compare audio off, acquisition only, full perception and recording enabled on the [same workload](../experiments/consumer-audio-runtime-performance.md). Measure propagation, copies, localization, rendering and writing. Count valid camera frames. |
| 3B · GPU execution | Investigate measured allocation, batching, transfer and synchronization costs. Compare equivalent work on the same GPU. |
| 3C · Component cost | Optimize propagation and localization separately. Check audio, masks, clocks and estimated directions after each change. |
| 3D · Live delivery | Retain the 10 Hz controls at 15 and 30 Hz RGB-D. Compare 20, 30 and 60 Hz observations. Measure quality and delivery together using the criteria below. |
| 3E · Free field | Start at 1, 4 and 16 independent environments. Explore 32, 64 and larger batches only while isolation, memory and timing remain measurable. |
| 3F · Reflective rooms | Test 1 and 2 independent native sessions, then 4 if feasible. Compare each environment with a solo run. Distinguish shared and per-environment camera loads. |
| 3G · Endurance | The [ten-minute development run](../experiments/sdk-paper-runtime.md#ten-minutes-of-continuous-recording) met scheduled p95 and p99 on one setup. Recheck the tail, memory growth, queue, clock and shutdown on each claimed system. |
| 3H · Configuration guide | Publish settings by intended use with measured accuracy, responsiveness, throughput and limits. Report aggregate simulated seconds per wall second and rates per environment separately. |

## Phase 4. Make the SDK portable and dependable

December 15 development evidence covers [4F, 4C, 4A and 4B](../experiments/sdk-paper-runtime.md#december-15-follow-up-with-public-readers)
on the prepared workstation. The [streaming follow-up](../experiments/sdk-paper-runtime.md#streaming-at-60-hz)
adds measured intervals, ordered background writing and recovery after
interruption. The single-host trials address 3B–3D and 3G. Report the
delivery tail, producer stalls and shutdown costs separately. [Phase 4D](../experiments/sdk-paper-runtime.md#clean-installation-on-december-15)
verified clean Python, launcher, local Kit and native builds on the same host.
[4E and 4G](../experiments/sdk-paper-portability.md) reproduced two robot
mounts, matched direct-path providers, live and offline model comparisons
and selective resets from the installed bundle. The combined-screen failure
remains at 0/2 complete sets. [Phase 4H](../experiments/sdk-paper-reproduction.md)
reproduced the development signals and both robot examples on eLab3.
The 3090 missed the matched 60 Hz delivery gates and passed one of two
30 Hz controls. Limit timing claims to the measured host and settings.
The Kit target version and freeze remain open.

The [December 18 installed comparison](../experiments/sdk-paper-candidate.md)
preserved waveform and replay checks. The 20/15 endurance timing passed on
the 3090 but the longest errors exceeded half a second. Desktop activity
invalidated the 4090 endurance timings on that build.

In the [December 19 follow-up](../experiments/sdk-paper-endurance.md),
30 Hz observations with one shared 15 Hz RGB-D view and an eight-second
camera preflight passed ten minutes on each workstation. Preserve the
failed unprimed 3090 timing, the fresh 20 Hz quality failure and the
4090 exclusions. In the [integrated repeat](../experiments/sdk-paper-ghi.md)
with new input blocks and a fresh motion phase, only the 3090 had a
clean timing pass. The [subsequent SDK changes](../experiments/sdk-paper-recovery.md)
passed 30/15 on both hosts in clean windows. Keep the earlier failures
and five new timing exclusions. Measure concurrent application load
and investigate remaining 3090 delays before broadening the claim.
Weak speech and the 60 Hz comparison remain open.

**4I review prepared, freeze pending.** The [candidate checks](../experiments/sdk-paper-operating-limits.md#4i-readiness-decision)
cover the measured readers, sample clocks, reset behavior, solo controls
and host-specific failures. Review each proposed analysis and learning
path, endurance requirements and exact claim boundaries before approving
the protocol. Keep the formal inputs sealed.

| Step | Acceptance test |
| --- | --- |
| 4A · Isolation | Reset one environment during sound and change a neighbor's input. Compare unaffected environments with solo runs and replay. Alter hidden labels while fixing audio and require unchanged observations. |
| 4B · Fault handling | Test silence, clipping, missing channels, gaps, repeated reads and excess detections. Interrupt recording and verify recovered sample ranges, masks, labels and split boundaries. |
| 4C · Synchronization | Reconcile audio sample indices with physics ticks, camera frames and observations, including resets, delayed reads and partial blocks. Flag gaps and stale data explicitly. |
| 4D · Installation | Test the [documented installation](../topics/validation-and-release.md), optional dependencies and Kit loading. Resolve the Steam Audio rebuild mismatch while preserving native qualification. |
| 4E · Extensibility | Swap a propagation provider with matched settings, then swap estimators on identical received audio. Verify public recording compatibility and document device-specific limits. |
| 4F · Public interfaces | Demonstrate the opt-in live Lab waveform path and the existing observation path side by side. Check timing, validity, buffer lifetime, error messages and disabled-mode overhead. |
| 4G · Examples | Run the two setups above using public APIs. Include a custom model input, integrated perception, synchronized recording, standalone replay and a batched learning example. Record first-use friction and time to first output. |
| 4H · Independent reproduction | Use a clean second workstation. Reproduce the synthetic pair, native setup and a live CUDA trial. Check deterministic samples, channel order, masks and clocks exactly. Declare tolerances for numerical differences and report failed or unavailable stages. |
| 4I · Freeze | Resolve truth leakage, silent loss, corrupt clocks and cross-environment coupling for each claimed mode. Preserve failed cases. Freeze code, builds, hardware, workloads, sample sizes, thresholds, exclusions, scoring and analysis by December 24. |

Protect separate evaluation clips, trajectories and placements. Keep development
recordings out of the final sample counts. Freeze or narrow the supported scope
before examining evaluation outcomes.

## Phase 5. Run matched comparisons on Dec 25–28

The following counts are pilot-dependent targets. They describe distinct
workloads. Replays of the same signal do not increase the sample size.

### A. Quality and speed in one live run

- [ ] Use the release and candidate, two RGB-D loads (15 and 30 Hz) and three
  matched 60-second repetitions. These **12 paced runs** keep the same GPU,
  physics, array, room, seeds and recording setting. Alternate version order.
  Measure the full pipeline with the filtered 200 ms profile. Repeat the
  candidate at 15 Hz with the filter off for three more matched runs. This
  puts a design choice on the main plot even if version differences are small.
  Add one 10-minute nominal run for drift, memory growth and lost data.
- [ ] Run the [quality scorer](../../../tools/validation/indoor_runtime_quality.py)
  and [timing runner](../../../tools/validation/audio_runtime_performance.py)
  on the same evidence. Report every repetition, p50/p95/p99, startup, actual
  frame counts and failures. Distinguish last-chunk processing time, scheduled
  delivery delay and acoustic onset response.

Retain the single-voice checks for each claimed indoor interactive load.

| Check | Existing criterion |
| --- | --- |
| Accuracy after the common 750 ms startup | Nonempty active reference, at least 90% complete direction sets within 20°, no active error lasting 0.5 s or longer, every onset answered correctly within 400 ms |
| Processing | Clean GPU measurement, at least 9.8 updates/s, steady final-chunk-to-ready p95 at most 50 ms |
| Continuity | No missed windows, discontinuities or steady deliveries over 100 ms past schedule, final backlog at most five ticks and deadline drift at most 100 ms |

Show all-window results too. Report which runs satisfy every check. If the 30 Hz
load fails, publish its bottleneck and restrict the supported load accordingly.

### B. Localization under motion and interference

- [ ] Target **72 simulated episodes** across free field and one reflective room,
  four motions (static, source, receiver rotation, joint), three speech conditions
  (one voice, two equal, second at −9 dB) and three independent examples per cell.
  Keep fixed silent intervals and add separate short-cue controls.
- [ ] Replay identical four-channel audio through 200 ms unfiltered, 200 ms
  filtered and 750 ms WPE profiles. For the 24 single-voice episodes also run
  [SRP-PHAT](https://pyroomacoustics.readthedocs.io/en/stable/pyroomacoustics.doa.srp.html)
  with the existing [single-direction adapter](../../../src/isaac_audio_sensors/core/plugins/pyroomacoustics.py).
  Match causal access, geometry, activity rules and evaluation times. Give no
  method the true source count. State context lengths and startup differences.
- [ ] Use [one-to-one matching](../../../tools/validation/lab_perception.py)
  within 20°. A complete set has every active reference matched and no extra
  estimates. Report misses, extras, weak-voice recall, silent false alarms,
  response gaps and matched angular p95. Derive scoring references independently
  of the output being evaluated. Preserve unavailable and ambiguous cases.

### C. Physical checks

- [ ] Target **48 source takes** across two rooms, six azimuths (±30°, ±45°,
  ±60°), two distances (1 and 2 m) and two fresh placements per cell. Add
  ambient controls before and after each session. Keep nominal and attenuated
  segments in each take. Record poses, room dimensions and placement uncertainty.
  With one room, report 24 takes and limit conclusions to that room.
- [ ] Compare real signals with analytic free field, Geometry direct only and
  Geometry with third-order reflections. Match the source, array, gain convention
  and background assumptions. Use a common alignment across channels and one
  frozen detector per protocol. Report per-take differences in relative level,
  interchannel delay, activity coverage and correct direction coverage by level.
  Include silence and placement sensitivity. Keep independent geometric checks.
  The SDK uses Pyroomacoustics internally, so agreement with a shared solver
  alone cannot validate physical accuracy.
- [ ] For an external simulation comparison, repeat the static and moving-source
  direct-path controls with [DynamicSound](https://github.com/vlsi-nanocomputing/dynamic-sound).
  Verify feasibility in the pilot. Match sample rate, waveform, array, trajectory,
  sound speed and gain convention. Compare interchannel delays and relative
  levels against geometry and run the same estimator on both outputs. Disclose
  unmatched settings. If equivalence is impossible, document the mismatch and
  retain SRP-PHAT as the external algorithm comparison. Avoid a speed ranking
  between offline synthesis and a live Isaac workload.

### D. Scale and cost

- [ ] Run without pacing at 1, 4 and 16 active free-field environments and
  1 and 2 native rooms with isolated sessions. Repeat each point three times
  for 30 simulated seconds. Keep one shared camera and its rate fixed. Stop
  increasing load on isolation faults or resource exhaustion. Preserve the last
  valid point and the first failure. Treat 32 or 64 free-field environments and
  four native rooms as separate exploratory loads if capacity permits. Report
  valid runs per GPU-hour including failed attempts. Avoid claims about training speed.

**Analysis.** Keep every attempted case and its status, including contamination,
unsupported modes and exclusions. Report paired differences and 95% intervals
by resampling independent placements or episodes with variants together.
Cluster reused examples and show each room separately. With three repetitions
show individual results and ranges. Avoid population claims from sparse cells
or adjacent windows. Mark inconclusive comparisons explicitly.

## Phases 6–8. Write, review and submit the systems paper

- [ ] **Phase 6, December 29–31.** Revise the draft around the public SDK
  workflow. Show the signal path, an estimator swap, replay across a reset
  and the live decision example. Use the strongest validated results on
  physical agreement, localization, timing and scale to explain the limits.
  Package figure inputs and commands for independent review.
- [ ] **Editorial decision.** Confirm the venue against the results. Consider [IEEE RA-L](https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/)
  for an original robotics systems result, or [JOSS](https://joss.readthedocs.io/en/latest/submitting.html)
  for research software with documented use, history and community guidance.
  Keep the SDK central in either format. Verify current submission rules, AI
  disclosure, anonymity, asset licenses and author approval. Use one venue at a time.
- [ ] **Phase 7, January 1–3.** Have a second reader use clean instructions to
  reproduce the main figure and check one live run. Reconcile figures with raw
  counts, review limitations and prepare installation instructions, a short sensor demo,
  citation metadata and a versioned archive. Identify which evidence can be
  redistributed. Check the selected venue's release policy before publishing.
- [ ] **Phase 8, January 4 and later.** Submit only with a supported contribution,
  reproducible comparison, independently checked figure and approved manuscript.
  Track reviewer requests and affected reruns. When permitted, publish the
  reviewed package with a version DOI, link the article and preserve old results.

**If time runs short**, remove the largest batches, additional variants and new
optimizations first. A failed speed target is a publishable limit if the
measurement is sound. Protect the public example, simultaneous accuracy and
timing, meaningful external comparison, bounded physical test, failure accounting
and independent reproduction. Narrow claims or revise the date if a core check
is missing. Defer arbitrary-room equivalence, calibrated diffraction, robot-body
acoustics and [[implementation_phases/11-future-semantic-perception|semantic perception]].
