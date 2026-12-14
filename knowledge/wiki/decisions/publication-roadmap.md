# Publication roadmap

**Planning window: December 14, 2026 to January 4, 2027.** Target the first
submission in three weeks. Acceptance, revision and publication follow the
venue's schedule. All checkboxes below are proposed work. See
[[status|current evidence]] for what the SDK already demonstrates.

**Research question.** When a robot listens for a source outside its camera
view, does modeling room reflections predict real microphone localization
failures better than direct sound alone? What does that fidelity cost in Isaac?

The paper should give a lab a usable answer about when to choose each profile.
A well-supported negative result is useful. Keep three conclusions separate:
agreement with a real array, delivery under load, and the effect on a simulated
robot. Physical robot transfer requires a separate study.

## Schedule and decisions

| Dates | Work | Required output before moving on |
| --- | --- | --- |
| Dec 14–15 | Reproduce a baseline, agree on authorship, access, permissions and scope | A portable example, a measurement plan and a budget based on a timed pilot |
| Dec 16–18 | Diagnose physical mismatches and sensing failures | A usable bench setup, isolated causes or explicit unknowns, and a decision on which fixes to attempt |
| Dec 19–23 | Improve localization, profile the full loop and verify the package | One tested release candidate and a fixed evaluation protocol by Dec 23 |
| Dec 24–27 | Run the matched comparisons | A result or an explicit failure or unavailable reason for every scheduled case |
| Dec 28–30 | Analyze, reproduce and review | Regenerated figures, complete draft, independent check and publication decision |
| Dec 31–Jan 3 | Resolve review comments and prepare submission | Approved manuscript, supplement and release materials, with time for one affected rerun |
| Jan 4 | Submit if ready | Submission receipt or a concrete list of blocking evidence and a revised date |

**Capacity.** Start the methods draft, figure templates and attribution record on
day one. Use AI for code review, small changes, comparison scripts, plotting and
drafting. Have a person verify the physical setup, interpretation and final text.
While the GPU runs, analyze completed cases and prepare the next inputs. Time one
full episode per expensive workload, including startup and export. Multiply by
the planned repetitions and reserve room for a failed batch. Record GPU-hours,
wall time, storage and valid episodes per GPU-hour including failed attempts.
Book development captures for Dec 16–18, evaluation captures for Dec 21–23
and author review for Dec 28–30. Test unattended runs on development inputs
before relying on holiday GPU availability.

## 1. Make the SDK ready for evaluation

These tasks prioritize [[implementation_phases/09-practical-realism-and-randomization|practical realism]]
and [[implementation_phases/10-end-to-end-validation-and-product-closeout|product validation]].
Completing this paper would cover only the tested subset of those plans.

### Dec 14–15 · Establish a portable baseline

- [ ] Separate public v3.0.0 (`9aeaea4`), the historical loaded run (`914a43c`)
  and the planning checkout (`5d7ba3b`). Compare the released and current code
  on one identical input. Record the versions actually used for each result.
- [ ] Start with the [example room](../../../examples/isaac_lab/indoor_single_voice_room.usda)
  and [array profile](../../../examples/isaac_lab/indoor_single_voice.py).
  Provide a freely redistributable sound, a simple rotating mount, a camera and a
  visible target. Replace local-only paths and document native library builds.
  The historical Alex load and private clips cannot be prerequisites.
- [ ] From a clean checkout, replay a small multichannel recording without Isaac
  and run one live Isaac example on CUDA. Show what a user should see, how to
  interpret missing bearings and how to diagnose a missing native dependency.
  Record any difference in load from the historical benchmark.
- [ ] Write down the primary metric, trial unit, trial counts, independent inputs,
  reference uncertainty and exclusion rules. Check rights to every asset and
  arrange the required review of any partner-derived material. Choose the
  provisional venue and outline the paper before tuning any method.

### Dec 16–18 · Find the first physical discrepancy

The [25-take comparison](../experiments/physical-signal-comparison.md) found
97.4% median real activity versus 0% in nominal free field in the six new
source takes at −3 dB relative to the stimulus. The detector threshold, level
reference and room differ from the live indoor trial.

- [ ] Use the existing Raspberry Pi 5, ReSpeaker XVF3800 and playback device.
  Confirm orientation and raw channel order, capture ambient sound and a known
  signal, and check clipping, continuity, gain stability and relative delay.
  Keep device configuration and original captures in the acquisition project.
- [ ] On development positions, compare received channel levels, timing between
  microphones, decay and detector decisions in that order. Vary playback level,
  background and reflection model separately. Keep the unmodified baseline.
  Adopt a correction only if it reduces the discrepancy on other development
  placements without increasing false activity in silence. Do not fit on
  evaluation audio.
- [ ] Check known distances, a reflecting plane, a moving source, rotating
  microphones and an opening or obstruction. Verify arrival timing, channel
  coherence, material response, tails and block continuity. For a blocked path,
  distinguish arrival direction from hidden source bearing. Follow the
  [existing acoustic tolerances](robot-audition-fidelity.md).

**Dec 18 decision.** If input timing, levels or orientation cannot be trusted,
repair the measurement first. If calibrated levels remain unavailable, restrict
the comparison to relative measurements. Reserve fresh positions, clips and a
second room where possible. Capture these by Dec 23 with technical integrity
checks only. Keep outcomes unseen until the evaluation protocol is fixed.

### Dec 19–23 · Improve accuracy and speed together

| Priority | Intervention | Decision rule |
| --- | --- | --- |
| Weak and overlapping speech | Replay the same four-channel signal with the 200 ms filter off and on. Identify where the second voice disappears. Test one alternative, such as weighting partially coherent bins instead of discarding them. | Keep a candidate only if it recovers weak directions on fresh development examples while preserving single-voice quality, false-direction control and latency. Otherwise retain the existing profiles and report the tradeoff. |
| Motion and short cues | Separate source motion, receiver rotation and joint motion. Measure first correct direction, loss after silence, stale estimates and long misses on the original timestamps. | Reject apparent improvements that require future samples or time shifts. Report misses alongside angular errors. |
| Runtime | Compare audio disabled, acquisition alone and the full pipeline. Profile native paths, host/device copies, CUDA localization, rendering and recording. Optimize the measured bottleneck first. | Preserve the supported 15 Hz RGB-D load. Target the same 10 Hz audio standard with a 30 Hz camera. If it fails, publish the measured limit and keep the 15 Hz result separate. |
| Robustness | Exercise silence, unavailable directions, channel faults, gaps, repeated reads, partial reset, concurrent environments, recording recovery and replay. Change hidden labels while holding microphone samples fixed. | Block the affected release on truth leakage, silent data loss, corrupted timing or cross-environment contamination. Preserve masks and ambiguity. |

The [indoor comparison](../experiments/consumer-audio-indoor-quality.md) shows why
the second voice needs a separate score. Filtering raised complete-set accuracy
from 26.8% to 63.7% in the weak-voice room while reducing weak-source matches
from 47/72 to 15/72. The [loaded trial](../experiments/consumer-audio-runtime-performance.md)
reached about 9.99 updates/s in two 30-second runs with one voice, a 15 Hz
camera and an RTX 4090. Neither result generalizes to other loads.

**Preserve the existing indoor checks.** For the declared single-voice case use
the [quality scorer](../../../tools/validation/indoor_runtime_quality.py) and
[timing runner](../../../tools/validation/audio_runtime_performance.py) on the
same run. Require nonempty scored activity, at least 90% complete direction sets
within 20° after common startup, no active error lasting 0.5 s or more, and
correct onset responses within 400 ms. Require a clean GPU measurement,
at least 9.8 updates/s, steady SDK-ready p95 at most 50 ms, no missed windows,
discontinuities or steady delivery over 100 ms, final backlog at most five
ticks and deadline drift at most 100 ms. Report startup and all-window results
too. These are engineering checks for that profile. The time to hear and turn
includes additional delays.

**Dec 23 decision.** Run the [relevant host, release and live checks](../topics/validation-and-release.md)
on a clean candidate, including optional audio, Sim, Lab, Kit and scalar/CUDA
agreement. Record actual hardware and runtime versions. Lock the version,
settings, assets, sample sizes and scoring before comparisons. Drop unsuccessful
optimizations. Preserve their outcomes. Stop development of new features here.

## 2. Run the comparisons on Dec 24–27

The counts below are proposed resource targets. Use the pilot to check timing,
variability and achievable precision before fixing them. Report uncertainty
even when the study is too small to distinguish two methods.

### A. Does the room model predict measured failures?

- [ ] Target **48 source takes** across two rooms, six azimuths (±30°, ±45°,
  ±60°), two distances (proposed 1 and 2 m) and two independent placements
  per condition. Document dimensions, surfaces and device poses in each room. Add
  ambient-only controls before and after each session. Include a common
  nominal and attenuated segment in each stimulus. Keep calibration positions
  and speakers outside this set. If only one room is available, report the
  24-take single-room study and its limits.
- [ ] Render the measured setup with analytic free field, Geometry direct only,
  and Geometry with third-order reflections. Hold the signal, gain convention,
  array, background model and detector fixed. The direct-only control isolates
  differences between producers. Use the existing filtered 200 ms profile for
  the primary result, with one fixed activity threshold chosen on development
  inputs. Keep any new estimator as a separate comparison.
- [ ] **Primary comparison.** For each take, compute the fraction of prespecified
  source-active windows with exactly one estimate within 20° of the measured
  bearing. Include undetected windows as misses. Compare each simulator's
  absolute gap from the real fraction at each level. Subtract the free-field
  gap from the reflection-model gap. Negative values favor reflections.
  Use the same stimulus alignment for all channels. Check
  sensitivity to placement and alignment uncertainty. Report silent false
  alarms, signed level and interchannel delay errors, angular p95 and onset
  separately. This measures prediction of localization behavior.

### B. Which errors come from perception?

- [ ] Replay each recorded or simulated mixture unchanged through unfiltered
  and filtered 200 ms profiles, the retained 750 ms WPE reference and
  [SRP-PHAT](https://pyroomacoustics.readthedocs.io/en/stable/pyroomacoustics.doa.srp.html).
  Give each method the same geometry and causal input access. Specify the
  SRP peak and activity rule on development data. Supply no true source count.
  If a baseline requires one source, restrict it explicitly to that task.
- [ ] Include silence, one voice, equal-level overlap, a second voice at −9 dB,
  short cues and joint motion. Keep unseen speakers and trajectories. Score
  [one-to-one matches](../../../tools/validation/lab_perception.py), misses,
  extras, weak-source recall, lag and intervals without a valid direction.
  Two-source simulation remains separate from the one-speaker physical test.
  A second borrowed playback device enables a physical overlap check.

### C. What does it cost, and does the robot benefit?

- [ ] **Runtime.** With the same GPU, physics, camera, recording and seeds,
  compare the released and candidate versions at 15 and 30 Hz RGB-D. Target
  three fresh 60-second runs per version and load in alternating order, plus
  a 10-minute nominal run for drift and memory growth. Report p50/p95/p99,
  actual frame counts, peak memory, dropped windows, onset delay and backlog.
  Measure unpaced
  throughput separately for 1/4/16 active free-field environments and start
  native Geometry at 1/2. Report shared cameras and CPU work explicitly.
- [ ] **Robot.** Use a simple simulated head with a fixed visual confirmation
  rule and identical motion limits. Target 24 paired scenarios (two rooms,
  two sides, speech or knock, three independent examples) with a target
  initially outside the camera view. Run a visual search, the same search
  with direct sound, with room reflections and with an ideal bearing as a
  diagnostic reference. This gives **96 main runs**. Recompute audio and images
  after each movement. Define visual confirmation, the allowed time and
  retention duration on development scenes before inspecting test outcomes.
  Include silence and a distractor as separate controls. Score initial turn,
  visibility, correct confirmation, retention and wrong-target time separately.
  Report timeouts alongside time to confirmation.

Use independent, shareable assets. SquadBot can provide a separate downstream
case study subject to permission. Its learned policy consumes microphone samples
and estimates spatial information itself. A better SDK direction estimator alone
cannot establish a learned-policy gain. Keep consumer code, restricted recordings
and task labels outside the SDK. No new training or physical motion is needed.

**Analysis.** Preserve every attempt, including contaminated runs and unavailable
measurements. Identify the reason for exclusions and retain original denominators.
Report paired differences and 95% intervals by resampling whole independent
placements or episodes within rooms, keeping matched variants together. Show
each room, level and failure type. Never count adjacent windows as independent
replicates. Keep simulated references, measured results and ideal inputs labeled.

## 3. Write, submit and publish

- [ ] **Dec 28–30.** Rebuild the results from clean inputs and have a second
  reader reproduce the main figure. Prepare a system diagram, real-versus-simulated
  errors, the weak-voice tradeoff, a quality-versus-cost plot and a table of
  robot outcomes. Include representative failures and reproducible commands.
- [ ] **Choose the manuscript.** Target [IEEE RA-L](https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/)
  if the matched experiments support an original robotics finding, including
  a clear limitation. If the strongest contribution is the reusable SDK, use
  [JOSS](https://joss.readthedocs.io/en/latest/submitting.html) once research
  use, public history and community guidance are documented. Avoid duplicate
  submission. Distinguish [USD playback](https://docs.omniverse.nvidia.com/kit/docs/omni.usd.schema.audio/latest/Overview.html)
  and [RTX ultrasound](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/sensors/isaacsim_sensors_rtx_acoustic.html)
  from passive robot listening. Compare [SoundSpaces](https://arxiv.org/abs/2206.08312),
  [Sonicverse](https://arxiv.org/abs/2306.00923), [DynamicSound](https://arxiv.org/abs/2601.15433)
  and [Arena-Rosnav](https://docs.arena-rosnav.org/en/latest/arena_auditory/)
  with the SDK and [Treble](https://www.treble.tech/insights/book-a-meeting-at-ces-2027)
  by documented capabilities. Reserve quantitative rankings for matched runs.
  Cite dated releases and avoid unverified priority claims.
- [ ] **Dec 31–Jan 3.** Check figures against the records, limitations,
  asset licenses, partner clearance, contributions, conflicts, AI use and
  author approval. Prepare a short demo, installation guide, citation file,
  versioned archive and DOI plan. Follow the selected venue's current
  [anonymity rules for RA-L](https://www.ieee-ras.org/publications/rules-for-the-double-anonymous-review-process/)
  or [public review format for JOSS](https://joss.readthedocs.io/en/latest/paper.html).
- [ ] **Jan 4 and later.** Submit the approved paper, track reviewer requests,
  rerun affected comparisons and preserve the original results. At the
  permitted release stage, publish the reviewed software, reusable evidence
  and version DOI. Link the final article, repository and project site.
  Consider outreach only after publication.

**If time runs short**, cut the larger batches, extra devices, new estimator
variants and any partner-dependent demonstration first. Preserve a reproducible
baseline, the primary comparison, full failure accounting and independent review.
If those cannot support the chosen claim, narrow it or move submission. Defer
general moving-room pressure validation, calibrated diffraction, robot-body
acoustics and [semantic perception](../implementation_phases/11-future-semantic-perception.md).
