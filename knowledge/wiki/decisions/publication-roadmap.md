# SDK product and publication roadmap

**Working title.** *Isaac Audio Sensors: An Open-Source SDK for Robot Audition in Isaac Sim and Isaac Lab*.

**December 14, 2026 to January 4, 2027.** The goal is a general-purpose robot
audition SDK that another lab can install, adapt to its robot and evaluate.
The systems paper will describe the design and quantify where it works.
January 4 is a target for first submission, subject to evidence and author approval.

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
already expose microphone samples. The public [Isaac Lab sensor](../topics/isaac-lab-integration.md)
exposes masked observations. **Direct, opt-in access to the live batched mixture
in Lab is a product target.** Define its buffering, device, lifetime and overflow
behavior before relying on it. Measure the cost when enabled and verify unchanged
behavior when disabled. A Core plugin does not automatically run on CUDA.

**Portability test.** Start with a four-channel moving mount. Repeat with a
different robot mount and microphone layout using public configuration and
redistributable inputs. Use a stereo example to show ambiguity where supported.
Record the required configuration changes, recalibration and unsupported modes.
A new user should be able to install, attach, inspect, export and replay from
the guide. Measure time to first usable output and record every manual fix.
SquadBot is one possible consumer. Its policies, private data, robot-specific
adapters and task evaluation stay outside the package and paper.

## What the paper must establish

**How accurately and how quickly can a moving microphone array deliver usable
signals and spatial observations under simulation load?**

1. **System design.** Trace a USD scene and moving poses through propagation,
   clocked microphone samples, causal perception, recordings and learning inputs.
   Credit upstream solvers and identify the SDK's integration work.
2. **Measured limits.** Plot complete-set accuracy against the 95th percentile
   of scheduled delivery delay from the same run. Label the backend, camera
   rate, actual update rate and misses. Include slow and inaccurate cases.
3. **Open benchmark.** Supply a small scene, moving mount, licensed sounds,
   trajectories, sample recording, scorer, expected outputs and figure commands.
   Show which settings transfer to the second setup. Scope hardware conclusions
   to the cues and conditions measured.

## Accelerated schedule

These are paper milestones. The [repository implementation phases](../index.md#implementation-phases)
use separate numbering. The printable edition is
`output/pdf/isaac-audio-sensors-research-roadmap-en-US.pdf`.

| Dates | Work and decision |
| --- | --- |
| Dec 14 | Phase 0 and local 1A/1B complete. Preserve the reference runs. Start Phase 2 diagnosis, 3A profiling and early Phase 4 checks on development inputs. |
| Dec 14 evening | Phase 1C development recordings with the original setup and the existing Pi and ReSpeaker. Keep these inputs separate from evaluation. |
| Dec 15–16 | Analyze 1C. Test acoustic changes separately from localization and motion changes in Phase 2. |
| Dec 17–18 | Phase 3 optimization and scale tests. Rerun the selected Phase 2 quality checks after each change. |
| Dec 19–20 | Phase 4 public audio access, robustness, usability and two portable examples. |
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

| Step | Development work and decision |
| --- | --- |
| 2A · Overlap | [Matched overlap study](../experiments/sdk-paper-overlap.md#2a--where-the-quieter-voice-disappears). On the original 33 losses, hard masking removed energy and directional support before the fit. Softer weights on fixed bands recovered weak matches at the cost of more extra events. Keep both original controls. [Peak contrast with recent support](../experiments/sdk-paper-overlap.md#sustained-speech-and-missing-directions) improved overlap recall in replay and both live backends. Both live pairs still failed the completeness target. [Shared-spectrum checks](../experiments/sdk-paper-overlap.md#independent-signals-with-shared-spectra) subsequently improved independent harmonic pairs. [Recent broadband support](../experiments/sdk-paper-overlap.md#quieter-speech-in-the-standard-room) raised weak matches from 17 to 22 of 28 in live standard-room speech. [Fading speech](../experiments/sdk-paper-overlap.md#fading-speech-and-matched-stops) then reached 24/28 without new false directions. Complete sets at 56/64 still missed 90%. [Decay prediction](../experiments/sdk-paper-overlap.md#predicting-reflection-decay) reached 26/28 and 59/64 in that live room. Only one weak match was gained on 24 new pairs. |
| 2B · Reflections | [Direct and reflected speech](../experiments/sdk-paper-overlap.md#2b--do-room-reflections-produce-extra-directions). All three additional schedules had a double peak with reflections that disappeared in both direct controls. Level matching increased quiet extras. Peak contrast removed all five solo speech duplicates on the original and additional reflected inputs. The later residual fit retained those results and still duplicated one of 24 controlled delayed copies. Counting occupied frequencies rejected a false live bearing that passed the earlier span test. A matched stop reproduced an apparent fade recovery in overlapping frames. Requiring a fresh low-band rise removed that error. The two deeper fades later separated from matched stops in the original room. The first recovery remained sensitive to microphone noise. This profile still has opposite echoes and fast-turn errors. |
| 2C · Motion | [Speech turns](../experiments/sdk-paper-motion.md#speech-turns-and-late-arrivals). The optional fit reduced stale misses on both original turns and on fresh speech. Only one of four fresh speech paths passed. Keep the current revision as the experimental baseline. Test partial paths and multiple peaks against real overlap before broadening it. |
| 2D · Transients | [Late arrivals](../experiments/sdk-paper-motion.md#speech-turns-and-late-arrivals). Dynamic localization kept all 63 original bursts, cleared their quiet gap directions and recovered the combined-motion cue. Its bearing arrived after offset. Keep reporting delivery, held activity and matched omissions separately. |
| 2E · Sound variety | [Matched levels](../experiments/sdk-paper-transfer.md#2e--sound-variety) gave 161/163 complete speech sets and 57/135 alarm sets. Each live sequence delivered 5/11 events by binned offset. Review reflected tones and brief events. |
| 2F · Layouts | [Array and room transfer](../experiments/sdk-paper-transfer.md#2f--layout-mount-and-room) showed similar azimuth coverage on square and raised. Evaluate elevation separately and verify the mount and room. |
| 2G · Reliability | [Mask and score audit](../experiments/sdk-paper-transfer.md#2g--confidence-and-ambiguity) found no dynamic bearing confidence. Retain stereo alternatives and estimator-specific scores. These are the original assessment results. |

The later [adaptive study](../experiments/sdk-adaptive-localization.md)
improved reflected tones and moving arrays, preserved stereo ambiguity
and added spatial support scores. Keep this profile opt-in. Check weak
overlap, elevation errors and actual delivery separately. The original
10 Hz delivery result remained 5/11 despite passing whole-run quality.
The [longer follow-up](../experiments/sdk-adaptive-localization.md#sustained-delivery)
found better short-event delivery at 20 Hz and a deadline failure
under load. Preserve the failed run and report both latency and
completeness. Stronger single-direction coverage still leaves most
weak overlapping speech unresolved.

Evaluate weaker-source recall alongside misses, extras, silent false alarms,
single-source accuracy and latency. Preserve the original profiles and report
regressions even when an aggregate score improves.

## Phase 3. Measure performance and scale

The [3A baseline and early 4A/4C checks](../experiments/sdk-paper-runtime.md)
cover short development runs on one workstation. Keep the original measurements
separate from the reruns after the clock corrections.

| Step | Development work and decision |
| --- | --- |
| 3A · Profile | Compare audio off, acquisition only, full perception and recording enabled on the [same workload](../experiments/consumer-audio-runtime-performance.md). Measure propagation, copies, localization, rendering and writing. Count valid camera frames. |
| 3B · GPU execution | Investigate measured allocation, batching, transfer and synchronization costs. Compare equivalent work on the same GPU. |
| 3C · Component cost | Optimize propagation and localization separately. Check audio, masks, clocks and estimated directions after each change. |
| 3D · Live delivery | Target 10 Hz observations at 15 and 30 Hz RGB-D. Measure quality and delivery together using the criteria below. |
| 3E · Free field | Start at 1, 4 and 16 independent environments. Explore 32, 64 and larger batches only while isolation, memory and timing remain measurable. |
| 3F · Reflective rooms | Test 1 and 2 independent native sessions, then 4 if feasible. Compare each environment with a solo run. Distinguish shared and per-environment camera loads. |
| 3G · Endurance | Include a 10-minute drift run. Report startup, p50/p95/p99 latency, peak host and GPU memory, memory growth, dropped windows, backlog and clock drift. |
| 3H · Configuration guide | Publish settings by intended use with measured accuracy, responsiveness, throughput and limits. Report aggregate simulated seconds per wall second and rates per environment separately. |

## Phase 4. Make the SDK portable and dependable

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

- [ ] **Phase 6, December 29–31.** Finish the problem statement, related work, architecture,
  benchmark protocol, results and limits. Show the audio path, main quality/cost
  plot, weak-voice and motion failures, real-array discrepancies and scaling
  curves. Package figure inputs and commands for independent review.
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
