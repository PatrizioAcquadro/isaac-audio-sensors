# Publication roadmap

**Working title.** *Isaac Audio Sensors: An Open-Source SDK for Robot Audition in Isaac Sim and Isaac Lab*.

**December 14, 2026 to January 4, 2027.** Target a first submission of a systems
paper. The checkboxes describe proposed work. [[status|Current status]] records
the evidence already available. Peer review and publication follow submission.

**Schedule update, December 14.** Use the accelerated schedule in
`output/pdf/isaac-audio-sensors-research-roadmap-en-US.pdf` for execution.
The dates below describe the earlier plan. The technical criteria remain
the reference. See [[experiments/sdk-paper-baseline|Phase 0 evidence and audit]].

## What the paper must establish

**Under which conditions can an Isaac user turn a moving microphone array into
reproducible, timely spatial observations, and what accuracy and compute cost
come with each configuration?** The contribution is a reusable sensor pipeline
and a measured guide to choosing its settings. A research group should be able
to reproduce a result, change the array or room, and detect when a measurement
is missing or unreliable. No policy, navigation score or partner dataset is required.

1. **System design.** Show how a USD scene and time-varying poses produce
   multichannel samples, how causal perception uses those samples and array
   geometry, and how Sim, Kit, Lab and Python expose or replay them. Explain the
   clock, channel order, masks, ambiguity, truncation, reset and separate truth
   stream. Credit the upstream solvers. Identify the SDK's integration work.
2. **Measured limits.** Plot complete-set accuracy against the 95th percentile
   of delay from scheduled window end to observation availability under load.
   Label the backend, camera rate, actual update rate and misses for each point.
   Plot only measurements from the same run.
   Include slow and inaccurate cases. Report scale separately.
3. **Reusable benchmark.** Release a small scene, moving mount, redistributable
   sounds, deterministic trajectories, saved microphone example, scorer,
   expected outputs and instructions to regenerate the figures. Demonstrate
   a second array or mounting without changing the perception interface.

A useful finding might be that a setting cuts latency but loses the weaker voice.
Report the tradeoff even if the new candidate loses. The physical comparison
tests specific microphone cues. It cannot establish general transfer to hardware.

## Work sequence

| Dates | Work and decision |
| --- | --- |
| Dec 14–15 | Reproduce the public baseline, check related systems, time a pilot, allocate compute and start methods. |
| Dec 16–18 | Diagnose level, timing, motion and competing voices. Select one perception change and one measured runtime bottleneck at most. |
| Dec 19–23 | Implement and test selected fixes. Prepare evaluation inputs separately. Freeze public code, workloads and scoring on Dec 23. |
| Dec 24–27 | Run matched experiments. Analyze completed runs while the GPU processes the next load. Preserve every attempt. |
| Dec 28–30 | Rebuild figures, complete the manuscript and have a second reader reproduce the main result. |
| Dec 31–Jan 3 | Resolve review findings, reserve time for one affected rerun and verify the submission package. |
| Jan 4 | Submit the approved manuscript if supported, otherwise record the missing evidence and revise the date. |

## 1. Build the public baseline on Dec 14–15

- [ ] Start from the [room](../../../examples/isaac_lab/indoor_single_voice_room.usda)
  and [array configuration](../../../examples/isaac_lab/indoor_single_voice.py).
  Use a public moving mount, one visible-path voice at 2.25 m, a four-channel
  square, 16 kHz samples, 60 Hz acquisition and 10 Hz observations. Start with
  200 ms of past context, coherence 0.98 and no WPE. Record the actual acoustic
  geometry, noise, camera, physics load and native builds. Keep the historical
  loaded run at `914a43c` separate from public v3.0.0 (`9aeaea4`) and the new candidate.
- [ ] For the first deliverable, run the same input through a clean v3 installation and
  the candidate. Save audio, observations, reference and timings separately.
  Replay off-simulator, compare with live CUDA output and regenerate one row of
  the main figure. Resolve missing assets and dependencies before tuning.
- [ ] Time startup, simulation, recording, export and replay for one case per
  workload. Budget GPU-hours and disk from measured costs times planned counts
  plus a failed batch. Check available GPU slots and capture days. If the pilot
  cannot support the target matrix, reduce optional loads before fixing counts.
  Draft methods and plots now. Use AI to speed up analysis and test preparation.
  Have people verify measurements, interpretation and authorship.

### Establish originality before optimizing

- [ ] Build a dated comparison table against [SoundSpaces 2.0](https://arxiv.org/abs/2206.08312),
  [Sonicverse](https://arxiv.org/abs/2306.00923), [DynamicSound](https://arxiv.org/abs/2601.15433),
  [Arena-Rosnav](https://docs.arena-rosnav.org/en/latest/arena_auditory/) and
  [Treble](https://www.treble.tech/insights/book-a-meeting-at-ces-2027).
  Distinguish [USD playback](https://docs.omniverse.nvidia.com/kit/docs/omni.usd.schema.audio/latest/Overview.html)
  and [RTX ultrasound](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/sensors/isaacsim_sensors_rtx_acoustic.html)
  from passive robot audition.
- [ ] Check per-channel access, moving arrays, acoustic models, live attachment,
  isolated batched observations, truth separation, recording, replay and public
  reproducibility. Mark each entry tested, documented, explicitly unsupported or
  unknown. An announcement cannot establish performance. Avoid priority claims.
  If a close system already provides the same workflow, explain the measured
  design differences or narrow the contribution before submission.

## 2. Improve the SDK on Dec 16–23

These seven work areas cover a subset of [[implementation_phases/09-practical-realism-and-randomization|practical realism]]
and [[implementation_phases/10-end-to-end-validation-and-product-closeout|product validation]].
Use development inputs for every correction. Record failures before changing code.

### Acoustic realism

- [ ] In the [25-take comparison](../experiments/physical-signal-comparison.md),
  the six new source takes at −3 dB relative to the stimulus showed 97.4% median
  activity in real audio and 0% in nominal free field. Check raw order, polarity,
  gain stability, clipping, ambient noise and interchannel delays on the Raspberry
  Pi 5 and ReSpeaker XVF3800. Change level, background and reflections separately.
  Retain corrections only if they improve other development placements without
  increasing silent false alarms. Keep the original settings as a control.
- [ ] Check arrival delay against distance and sound speed, pairwise delay against
  path differences, and the first echo against a single reflecting plane. Test a
  blocked path, source stop and a block boundary. Separate arrival direction from
  hidden source position. Apply the [[decisions/robot-audition-fidelity|existing tolerances]]
  only to their intended references. If absolute gain or emission timing is
  unknown, report relative measurements.

### Localization

- [ ] Reproduce the [weak-voice result](../experiments/consumer-audio-indoor-quality.md)
  on identical samples. In the room at −9 dB, filtering raised complete-set
  accuracy from 26.8% to 63.7% but reduced weak-source matches from 47/72 to
  15/72. Locate the first loss in detection, spatial filtering or peak selection.
  Try one targeted change, such as weighting low-coherence bins. Check weak
  recall, extra directions, single-voice accuracy and latency together. Keep
  existing profiles if the change only trades one failure for another.

### Dynamics

- [ ] Isolate source motion, array rotation and joint motion. Include direction
  changes, short bursts, silence and resumption. Measure received onset to first
  correct estimate, misses, stale estimates, worst gap and angular error at the
  actual observation time. Report diagnostic lag separately. The [earlier motion
  tests](../experiments/consumer-audio-dynamic-quality.md) do not establish a
  uniform 100 ms response. Never shift predictions to improve the score.

### Performance

- [ ] Profile the [full workload](../experiments/consumer-audio-runtime-performance.md)
  with audio disabled, acquisition only and full perception. Add a recording-on
  check. Instrument missing controls in the benchmark if necessary. Separate
  native propagation, device copies, CUDA, rendering and writer costs. Compare
  identical trajectories and count actual camera frames. Optimize the largest
  measured cost without changing the signal or silently removing work.
- [ ] Preserve the existing indoor 15 Hz RGB-D test and attempt 30 Hz at the same
  audio standard. Two historical 30-second runs on an RTX 4090 achieved about
  9.99 updates/s and 97.71% and 94.87% complete sets with one voice at 15 Hz
  RGB-D. The public scene must earn its own result.

### Scalability

- [ ] Check independent poses, source signals and partial resets before increasing
  the batch. Compare per-environment output to an isolated run. Track aggregate
  simulated seconds per wall second, per-environment rates, peak host and GPU
  memory, dropped windows and startup. Keep shared-camera throughput separate
  from interactive timing. The historical 16-environment result used free field
  and one shared camera. Test native rooms separately.

### Robustness

- [ ] Test silence, two-microphone ambiguity, invalid channels, gaps, repeated
  reads, excess detections and a reset during a sound. Interrupt a recording,
  recover it and check sample ranges, masks, labels and split boundaries.
  Keep signals fixed while changing hidden IDs and annotations. Then change
  one environment and verify that others stay unchanged. Block affected claims
  on truth leakage, silent loss, timing corruption or cross-environment coupling.

### Reproducibility

- [ ] From a clean installation run the [host, optional, Sim, Lab and Kit checks](../topics/validation-and-release.md)
  for the claimed workflows. Supply offline replay and live CUDA instructions
  with no private paths. Check native dependencies and packaged extension loading.
  Compare saved samples, clocks and masks exactly where deterministic. Report
  numerical tolerances and actual scalar/CUDA disagreements separately from
  acoustic accuracy. Validate the second array using its supported output,
  including unresolved bearings.

**December 23 decision.** Capture evaluation inputs on December 21–23 using
technical integrity checks only. Keep clips, placements and trajectories separate
from development. Freeze code, hardware and software versions, sample sizes,
thresholds, scoring, permitted exclusions and analysis before opening outcomes.
Discard failed changes, retain their results and stop feature work.

## 3. Run matched comparisons on Dec 24–27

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
  valid point and the first failure. Try 32 free-field environments or four
  native rooms only if the pilot leaves capacity. Report valid runs per GPU-hour
  including failed attempts. Avoid claims about training speed.

**Analysis.** Keep every attempted case and its status, including contamination,
unsupported modes and exclusions. Report paired differences and 95% intervals
by resampling independent placements or episodes with variants together.
Cluster reused examples and show each room separately. With three repetitions
show individual results and ranges. Avoid population claims from sparse cells
or adjacent windows. Mark inconclusive comparisons explicitly.

## 4. Write and submit the systems paper

- [ ] **December 28–30.** Finish the problem statement, related work, architecture,
  benchmark protocol, results and limits. Show the audio path, main quality/cost
  plot, weak-voice and motion failures, real-array discrepancies and scaling
  curves. Have a second reader start from clean instructions and reproduce the
  main figure from the released inputs. Check one live run separately.
- [ ] **Editorial decision.** Choose a provisional venue on day one and confirm
  it against the results. Consider [IEEE RA-L](https://www.ieee-ras.org/publications/ra-l/ra-l-information-for-authors/)
  for an original robotics systems result, or [JOSS](https://joss.readthedocs.io/en/latest/submitting.html)
  for research software with documented use, history and community guidance.
  Keep the SDK central in either format. Verify current submission rules, AI
  disclosure, anonymity, asset licenses and author approval. Use one venue at a time.
- [ ] **December 31–January 3.** Reconcile figures with raw counts, review
  limitations and prepare installation instructions, a short sensor demo,
  citation metadata and a versioned archive. Identify which evidence can be
  redistributed. Check the selected venue's release policy before publishing.
- [ ] **January 4 and later.** Submit only with a supported contribution,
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
