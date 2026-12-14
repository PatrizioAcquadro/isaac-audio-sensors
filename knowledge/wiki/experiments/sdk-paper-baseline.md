# SDK systems paper — Phase 0

December 14, 2026 · Development evidence only. The accelerated plan in
`output/pdf/isaac-audio-sensors-research-roadmap-en-US.pdf` supersedes the
dates in [[decisions/publication-roadmap|the technical roadmap]]. January 4,
2027 remains a submission target, subject to evidence and author approval.
No evaluation split, hardware capture or policy experiment was opened.

[Reproduction commands and table generator](../../../examples/isaac_lab/indoor_benchmark.md)
· [[topics/validation-and-release|Validation]] · [[status|Status]]

## Research question and method

Can a moving simulated array deliver useful spatial observations at 10 Hz
under concurrent rendering? Measure complete direction sets and scheduled
delivery delay **in the same run**. A correct scalar replay checks the observation
path. A calibrated physical microphone would be a different reference.

- **Input.** One four-channel XY square (±33 mm per axis), 16 kHz, fixed center
  and sinusoidal yaw, a source moving on a 2.25 m arc, direct line of sight.
  The public four-second mono probe loops twice. Bursts at 0.5–1.7 and 2.3–3.5 s
  use 300–5,000 Hz noise with RMS 0.1 and 0.035 and 20 ms ramps. Both the
  generator and separate −65 dBFS self-noise use seed 11700. This probe tests
  onset and motion. Its windows are correlated and do not estimate speech accuracy.
- **Sound.** Steam Audio 4.8.1 direct propagation with SDK arrival scheduling
  and a rebuilt Pyroomacoustics 0.10.1 bridge for third-order specular paths.
  The 6 × 5 × 3 m envelope has absorption 0.4, zero scattering, 12 triangles,
  a one-second delay budget and no diffuse or diffraction component. Geometry
  uses CPU-native propagation and transfers the mixture to CUDA. Changing poses
  update responses on the receiver clock. This approximation leaves moving
  pressure fidelity open.
- **Observation.** Every 60 Hz step contributes 266 or 267 samples per channel.
  Every six steps, the detector uses the received mixture (−60 dBFS). A causal
  200 ms context, coherence threshold 0.98, no WPE and a sparse fit yield
  masked azimuths with 32 slots. Inference sees no truth, count or stems.
  The separately rendered direct component and pre-noise mixture define
  audibility for scoring. The same producer supplies both acoustic references.
- **Denominators.** Compare bearings to the commanded array-local direction
  at the current endpoint. Maximize one-to-one matches within 20°, then minimize
  angle. A wrong angle costs a miss and an extra. Require every reference and
  no extra for a complete set. Exclude unresolved tails from that denominator.
  Include quiet intervals in the reported miss/extra totals over resolvable
  windows. Report all endpoints and the common cut starting at 0.8 s. Onset
  runs from the first direct-active 100 ms bin start to the first correct
  endpoint within that segment. It is quantized, with no retrospective shift.
- **Cost.** One shared 640 × 480 RGB-D camera and 64 moving rigid cubes in the
  visible scene. Acoustic geometry comes from the separate example stage.
  Per-frame validation, PCM capture, CUDA synchronization and observation copies
  are part of the workload. Steady samples start after 1 s. Scheduled delay
  includes simulation and queueing up to CUDA readiness. Processing starts
  just before final-chunk acquisition. Disk export and scoring follow capture.
  No synchronous SDK dataset writer or articulated robot is in this workload.

## First matched measurements

The first three live runs completed on the same RTX 4090 (24 GB) and
i9-14900KF host with driver 580.196.07, Torch 2.11.0+cu130, CUDA 13.0,
Isaac Sim 6.2.0 and the Lab 67fe128 launcher. PhysX and IsaacRtxRenderer
were active. The desktop was running. Exclusive host locks and a preflight
compute-process check preceded each job. Each measurement had 15 GPU monitor
samples with the runner visible and no detected competing compute client or
graphics client at ≥5% SM usage. Sampling cannot exclude shorter contention.

| Run in execution order | RGB-D frames / wall Hz | Correct active sets | Miss / extra | Updates/s | Processing p95 | Scheduled delay p50 / p95 / p99 | Steady >100 ms | Joint result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| PyPI v3.0.0, 15 Hz | 120/120 · 14.97 | 46/46 | 0 / 2 | 9.980 | 11.5 ms | 15.9 / 204.7 / 319.9 ms | 6/70 | **Failed timing** |
| Source 60a1d03, 15 Hz | 120/120 · 14.97 | 46/46 | 0 / 2 | 9.979 | 11.4 ms | 15.0 / 22.0 / 22.7 ms | 0/70 | Passed |
| Source 60a1d03, 30 Hz | 240/240 · 29.94 | 46/46 | 0 / 2 | 9.981 | 11.6 ms | 20.1 / 22.1 / 30.0 ms | 0/70 | Passed |

The [unchanged criteria](../decisions/publication-roadmap.md#a-quality-and-speed-in-one-live-run)
apply to these short probe runs only. Process exits were zero and reports said
`measured`. The first run retained `measurement_only` and a failed combined
gate. All three produced 80/80 updates, 128,000 samples per channel, no lost
windows, no discontinuities, no final backlog and no truncation. Each reset
repeated the first 48,000 samples and 30 observation frames exactly, including
all 18 tensor fields. One explicit reset notice was expected. The first three
runs had byte-identical PCM, scoring and observation archives. The independent
CPU replays agreed on activity and count for 80/80 windows per run. Across 52
returned directions per run the maximum difference was below 0.00006°.
The observed angular p95 against the current reference was 11.4°.

**Accounting.** Of 73 endpoints after the common cut, 46 were active and
resolvable, 25 reference-quiet and two unresolved. Including startup, 48/48
active sets were correct, with two extras, two unresolved tails and one
unavailable first read across all 80 windows. All four direction onsets
responded after one 100 ms bin. The 10 ms received-energy timing screen in
`report.json` is separate. Its first scheduled onset-to-ready interval was
602 ms for v3 and 117/112 ms for source at 15/30 Hz. The late delivery is
visible even though the audio-time onset response is correct.

**Two extra directions.** At 3.6 and 7.6 s the lower-level burst had stopped.
Received energy was 2.59 and 1.86 dB below the reference floor. The activity
token persisted and the 200 ms history still included the burst. Both estimates
count as extras. At the existing −3 dB sensitivity setting those tails become
present but directionally unresolved. No score was retimed or threshold changed.
The stronger burst's tails at 1.8 and 5.8 s were already unresolved.

### Rendering and timing diagnosis

The interrupted `build/validation/sdk-paper-pilot-20261214/dev15` has a failed
report with zero RGB mean, variance and valid depth. Its adjacent log records
unwritable cache paths and RTX shader database initialization failure. A zero
process exit masked the failure. The launcher cache fix at `669d5c4` was
retained. The benchmark now forwards failure status to Kit fast shutdown.
The failure branch has not been deliberately retriggered in Kit. In the new
runs, the minimum frame mean was 232.37/255, minimum variance 128.24 and
minimum finite positive depth coverage 64.23%. Actual readout counts and
nonblank contents do not establish unique exposure timestamps. The earlier
attempt used a different harness and native build. Cache errors are the
strongest evidence for that failure, without a one-factor causal test.

The first v3 stall was at zero-based tick 15, a camera update at 0.267 s
before the first burst. Simulation, render, pose update and synchronization
together took 653.9 ms. That tick's subsequent acquisition took 3.63 ms.
The 0.3 s read was 637.5 ms late, with 5.89 ms of final-chunk processing.
The backlog persisted through the first six steady updates. It cleared by
the end. First-to-last steady drift was −330 ms as the queue drained.
The 15 Hz source run's longest simulation step was 15.0 ms. The stall is
localized before audio acquisition. Shader work, synchronization or host
scheduling remain hypotheses. Run order and cache state confound a version
comparison.

For source at 15 versus 30 Hz, the median steady camera step was 9.78 versus
9.19 ms. Non-camera steps were 1.82 ms in both. Mean measured work per six-step
window rose from 48.7 to 59.6 ms, while the audio part changed from 25.5 to
25.9 ms. The higher cadence takes more window time. The short sample leaves
long-run stability open.

### Reverse order and natural speech

After another workload released the GPU, a second block reversed the SDK order
on the same probe, then used a separate eight-second speech asset. Each row
used 15 Hz RGB-D. Every run recorded 120/120 valid frames (14.97 Hz), 15 clean
GPU samples and 80/80 observations, with zero lost windows, discontinuities
or steady deliveries over 100 ms. All four passed the short joint check.

| Run in order | Correct active sets | Miss / extra | Updates/s | Processing p95 | Scheduled p50 / p95 / p99 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Source, probe repeat | 46/46 | 0 / 2 | 9.980 | 11.5 ms | 14.3 / 21.3 / 23.9 ms |
| v3, probe repeat | 46/46 | 0 / 2 | 9.980 | 11.4 ms | 14.8 / 21.7 / 24.0 ms |
| Source, speech | 34/36 | 0 / 3 | 9.980 | 11.4 ms | 14.1 / 21.6 / 22.5 ms |
| v3, speech | 34/36 | 0 / 3 | 9.980 | 11.3 ms | 14.1 / 21.1 / 21.6 ms |

Within each input, all saved NumPy archives matched byte for byte across
runs. The reset prefix and replay checks also held in this block. Across
all seven runs the scalar and CUDA paths agreed on count and activity at
560/560 endpoints. These are repeated measurements on **two signals**.
The first stall did not recur. The v3 repeat's longest simulation step
was 29.1 ms. No version speedup or inherent v3 failure is established.
The smallest timing follow-up is to instrument simulation, camera readback
and the fence separately on matched first and repeat launches of one SDK.
Keep initialization, cache state and competing processes in the record.

**Speech.** The asset was a single moving source playing two development
clips. Both runs had 36 resolvable active, 35 quiet and two unresolved
windows after startup. Including startup still gives 34/36 complete,
zero misses and three extras. Angular p95 was 12.3°. All three direct-active
segments responded in 100 ms at audio resolution. A brief loss of direct
support at 7.2 s splits the last utterance in this metric. The separate
10 ms energy screen groups gaps up to 200 ms and found two onsets. Their
scheduled responses were 121 and 112 ms on source, 121 and 110 ms on v3.

Both SDKs found the target but returned two directions at 5.4 and 5.5 s.
The 200 ms error lasted two updates. A scalar control rebuilt the order-zero
waveform and added the same residual noise (live PCM minus pre-noise PCM).
Both power traces matched the saved reference exactly. On the 36 common
active windows, the two extra peaks disappeared and the score rose from
34/36 to 36/36. The extra in a quiet window at 2.6 s persisted with the
detector still active. Reflections or the resulting changes in level and
spatial covariance matter for the double peaks in this clip. To separate
them, compare against a level-matched direct signal while preserving
interchannel ratios. The scalar diagnostic has no live timing result.

## Audit and order of investigation

The ranking prioritizes threats to an interpretable paper. Effort is relative
to this three-week schedule. Each row names the prerequisite for its next test.
Evidence below distinguishes measured results from available interfaces.

| Rank and area | Verified behavior and evidence | Gap and smallest next test | Impact / effort |
| --- | --- | --- | --- |
| 1. Reproducibility | The PyPI wheel and CI artifact agree. The local distribution differs. The isolated replay needs the `room` extra. `SteamScene` checks the actual binary digest. | A clean second-lab native installation is unverified. Supply a redistributable qualified build or validate an independent build before claiming live portability. | Critical / medium |
| 2. Acoustic realism | `_analytic/arrival.py` solves retarded paths. Native tests cover split reads, a single plane, blockage and slow motion. Existing physical takes disagree in level and activity. | Separate gain, ambient and reflections on the existing placements first. Absolute SPL, emission latency, diffraction and general moving-room fidelity remain open. | High / high |
| 3. Localization | With filtering enabled, `GroupSparseCovariance.localize` lost weak-source support in simulated mixtures. On a separate screen, 16/16 copies returned two events and 0/16 complete sets. | Compare retained weak-bin support before the fit on fixed mixtures. Report both recall and extra peaks. No general two-voice claim. | High / medium |
| 4. Runtime | `run`, `summarize` and `window_work` separate actual rate, deadlines and inference. Two older 15 Hz trials passed on a different workload. | Require clean GPU samples and valid camera frames. Compare acquisition only, rendering and full perception before attributing a delay to a component. | High / medium |
| 5. Motion | `motion_driver` updates both poses. Retained 200 ms free-field receiver trials fit 100, 120 and 130 ms lag. Historical 750 ms trials fit 390, 360 and 420 ms in a different set. | Hold signal and trajectory fixed, isolate rotation versus source motion and include a pause. No universal 100 ms response or translation result. | High / medium |
| 6. Robustness | Recording tests cover time gaps, truth alignment, interruption and recovery. Fixed-mixture reference perturbation preserved scalar outputs. Existing Lab checks include partial resets. | Replay a reset during a sound with a changed neighbor and compare with a solo continuation. Hidden-label invariance across all live backends remains untested. | High / medium |
| 7. Scalability | `GeometryEntityAudio` owns per-environment producers. The retained combined screen reports partial-reset continuation and at most 5.59e−9 reversed native replay error. | Validate different concurrent inputs against solo runs before scaling. The historical 16-environment free-field shared camera is a separate throughput workload. Native room scaling remains open. | High / high |
| 8. Generalizability | The microphone layout and entity binding accept other array geometries. A retained 16-environment raised-array check matched scalar event counts. Stereo ambiguity is preserved. | Change one mounting or room with the same source first. Recheck geometry, masks and score dimensionality. No cross-robot calibration or room-independent accuracy claim. | Medium / medium |
| 9. Usability | CLI and guided recording tests exercise inspection, errors, recovery and export. The new instructions document isolated imports, optional file decoding and the writable cache. | Time an unaided first attach, inspect and export in a fresh environment after resolving the native prerequisite. No human completion time yet. | Medium / low |
| 10. Extensibility | Core registry and estimator tests check factories, capabilities, optional dependencies and mixture-only inputs. Analytic and Geometry share a signal contract. | Swap one estimator on saved PCM and validate outputs and masks. Geometry needs a prepared session. The batched CUDA implementation does not automatically execute arbitrary Core plugins. | Medium / medium |

### Evidence behind the audit

Under `build/validation/`, use `maintenance-20261214/lab-scored.json`
for the screen and isolation checks, `sdk-dynamic-quality/quality-summary.json`
for fitted lags and `phase07_2/practical/raised-16-final.json` for the historical
count comparison. Use only count parity from the latter. Older directional
scoring had a receiver-origin defect.
[[experiments/geometry-acoustics-admission|Geometry admission]] and
[[experiments/consumer-audio-runtime-performance|runtime results]] describe
their original workloads. The earlier natural speech runs at `914a43c` under
`indoor-runtime-readiness/alex-interior-view-01` and `-02` yielded 128/131 and
148/156 correct active sets. Each logged 300 updates, 450 camera frames and
zero lost windows. Replays reproduced the live scores and event counts.
These observations came from an older software stack with an articulation.

## Failure diagnosis

### Weaker voice in a room

The old confirmation archives were absent. Reconstructed three development
episodes from retained speech and the [[experiments/consumer-audio-indoor-quality|documented schedule]]
using the retained room and current native build. The historical aggregate
counts were reproduced. Original PCM byte identity cannot be established.
Within this reconstruction both profiles received **identical** four-channel
mixtures. The detector, 200 ms context, no-WPE setting and scorer were fixed.

| Scalar development profile | Complete active sets | Weaker voice matched | Misses / extras on active windows |
| --- | ---: | ---: | ---: |
| Coherence off | 51/190 (26.8%) | 47/72 | 34 / 185 |
| Coherence 0.98 | 121/190 (63.7%) | 15/72 | 73 / 4 |

Activity was unchanged. Of 33 lost weak matches, 31 occurred during overlap.
One match was gained. In all 33 losses the maximum smoothed score within 20°
of the weak direction fell below the fixed 0.025 threshold before local maxima,
separation or centroid refinement. The median local maximum fell from 0.0786
to −0.0030. This score is mean-centered. The loss is already visible at the
input to peak selection. The contribution of bin removal versus the subsequent
regularized fit is unresolved. Next, compare retained energy by stem in the
rejected bins and inspect pre-fit covariance on those same windows. Use stems
only in analysis. Keep the existing thresholds fixed.

### Real and simulated activity

Replayed the six historical 20 s source takes and their nominal simulations
from `../squadbot-av-phase1/outputs/phase06_3/{reference_campaign,targeted_comparison}`.
All saved segment fractions matched the current detector. The fixed threshold
was −40.5 dBFS on 50 ms windows with a 100 ms minimum token duration. Values
below are medians across takes, except the pooled count of above-threshold
windows. Each level contributed 39 fully contained windows per take.
The level labels are relative stimulus levels.

| Level | Physical / simulated activity | Median margin in dB, physical / simulated | Above threshold, physical / simulated (234 each) |
| --- | ---: | ---: | ---: |
| 0 dB | 100% / 98.7% | +4.39 / +1.36 | 234 / 234 |
| −3 dB | 97.4% / 0% | +1.45 / −1.64 | 234 / 0 |
| −6 dB | 25.6% / 0% | −0.55 / −4.64 | 35 / 0 |
| −12 dB | 0% / 0% | −3.83 / −10.64 | 0 / 0 |

The −3 dB inputs lie on opposite sides of the detector boundary. Token history
explains why instantaneous crossings and activity need separate denominators.
The margin offset grows toward quieter levels. A single constant offset cannot
describe the medians. The [[experiments/physical-signal-comparison|25-take study]]
has measured ambient energy while nominal simulation has digital silence.
First compare the unchanged simulation with an ambient-only addition at
measured levels, including the silent controls. Keep gain and geometry fixed.
Gain, source directivity, placement and reflections remain possible contributors.
No correction was fitted and no new hardware was used in Phase 0.
The [[experiments/sdk-paper-acoustics|subsequent acoustic study]] reports
the ambient and gain controls and the level-matched speech comparison.

## Initial comparison with related systems

Primary sources checked December 14, 2026. Entries describe what the cited
authors or vendors document. A question mark means the source did not establish
the property. No competing system was measured under a matched Isaac workload.

| System | Channels, motion and model | Attachment and isolated batching | Truth, recording, replay and access |
| --- | --- | --- | --- |
| [SoundSpaces 2.0](https://arxiv.org/pdf/2206.08312) | Configurable channels including arrays of mono microphones. Continuous poses and geometric impulse responses with reflections, transmission and diffraction. | Habitat-Sim integration. Independent sensor reset and masked batch semantics ? | Research release described. Truth isolation and observed-frame replay ? |
| [Sonicverse](https://arxiv.org/pdf/2306.00923) | Binaural listener with head-related filtering, occlusion and room effects via Resonance Audio. Arbitrary raw arrays ? | Moving embodied listener in iGibson. Batch isolation ? | Paper and audiovisual examples. Public replication of a raw-array recording, separate truth and replay ? |
| [DynamicSound](https://arxiv.org/abs/2601.15433) · [public implementation](https://github.com/vlsi-nanocomputing/dynamic-sound) | Multichannel synthesis along source and microphone paths. Flight time, Doppler, attenuation, air absorption and first-order reflections. | Offline Python example. Live simulator attachment and isolated observations ? | WAV recording and public code. Truth separation and causal observation replay ? |
| [Arena-Rosnav auditory](https://docs.arena-rosnav.org/en/latest/arena_auditory/) | Per-robot microphone PCM, room responses, listener poses and source stems. | ROS fleet array renderer and microphone diagnostics. Independent batched reset ? | Public recipe documents input traces and offline rerendering. Estimator truth boundary and observation parity ? |
| [Treble](https://www.treble.tech/insights/book-a-meeting-at-ces-2027) | Vendor announcement describes device geometry and microphone placement. Raw channel API and moving poses ? | Isaac Sim integration announced. Live attachment details and batching ? | Publicly reproducible recording, truth separation, replay and timings ? |
| [Omniverse USD Audio](https://docs.omniverse.nvidia.com/kit/docs/omni.usd.schema.audio/latest/Overview.html) | Multichannel asset playback, spatial source and listener transforms, distance and cone effects. | USD listener or camera. Passive array and isolated observations ? | Public schemas. Microphone recording, truth and observed-frame replay ? |
| [Isaac Sim RTX Acoustic](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/sensors/isaacsim_sensors_rtx_acoustic.html) | GPU ultrasonic sensing with GenericModelOutput. Different signal and task from passive audible PCM. | RTX sensor in Isaac Sim. Passive-audio batching outside this comparison. | Public documentation. No like-for-like passive-audio score. |

**Implication.** Custom arrays and trace replay already have precedents.
Focus on the Isaac sensor boundary, sample clock, causal masked observations
and the measured relation between direction quality and delivery. Arena is
especially relevant for trace replay. DynamicSound provides a plausible
offline direct-path control. Its example uses 48 kHz, source and microphone
paths, WXYZ quaternions and environmental parameters. Before comparing delays,
verify 16 kHz waveform input, sound speed, attenuation, air loss, XYZW conversion
and per-microphone trajectories. Compare relative levels and interchannel
delays only after those checks. A live throughput ranking would be misleading.

## Local evidence

All new files below are relative to `build/validation/sdk-phase0-20261214/`
and ignored by Git. The tracked workflow works from the repository root.
Development fixtures and previous recordings stay separate from evaluation.

- `public/` contains the downloaded v3 wheel (SHA-256
  `134f4287bd1338534067c847fb21c2225848c28d9721915a291b830d58115be7`).
  Use `v3/` for the isolated install and `src/` for the exported
  `60a1d030280acaf389454bb9b100999cf623a2b4` SDK. The harness is `ee199cc`.
  The local `dist/` wheel begins with `cd475540` and was excluded.
- `native.log`, `profile-v3.log` and `profile-src.log` cover the bridge build
  and example room. The shared bridge hash is
  `850120cb90e72353a6caba2a7d8f37a9ea30e0641f453e9e661257f379e5172c`.
  The generated WAV hash is
  `7b6e3dc77829d9e0bcb44724a89a965441e8a4e11c85488918c389f5b56437ad`.
- `host-tests.log` covers 253 focused host checks. `native-tests-02.log`
  covers 29 geometry, specular and stage-motion checks with the new bridge.
  The first native test environment lacked pytest. The first direct example
  import required Lab. Deferring Lab imports until binding lets replay consume
  the same array definition. `legacy-01.json` and `legacy-02-checked.json`
  are independent read-only replays. The clean wheel needed Pyroomacoustics
  even for planar replay. See `offline-install-02.log` and `room-install-02.log`.
- `weak_inputs.py`, `weak-02/received/`, `weak_score.py`, `weak-rows.json`
  and `weak-score.log` retain the reconstruction, both scores and pre-peak
  measurements. The first attempt lacked SoundFile (`weak-generation.log`).
  `truth-check.py` reversed scoring directions and zeroed reference direct power
  and scheduled counts on episode 1. References changed in 66 windows.
  Scalar activity, directions, counts, ambiguity, truncation and time stayed
  identical in all 80 (`truth-check.log`). This is a joint perturbation.
- `physical.py`, `physical.log` and `level-recheck.json` retain the per-take
  controls. The source recordings remain in the sibling project. Run
  `python physical.py PATH_TO_TARGETED_COMPARISON` from a fresh copy with
  the SDK and SoundFile installed. Do not redistribute the speech or real takes
  with the synthetic probe.
- `queue-01.log` records live runs `v3-15`, `dev-15` and `dev-30` in order.
  Each contains the raw report, rendered preview, process samples, PCM, reset
  and observation archives, reference and quality rows. Adjacent `.time`,
  `.score.time` and `.replay.time` files record wall time and exit status.
  `isolation.log` records 19 selected CUDA tests, including batch independence,
  partial resets and native order-zero effects. These component tests use the
  repository test fixture libraries, separate from the rebuilt pilot bridge.
- `queue-02.log` records the start of a 20-minute lock wait that timed out
  before capture (exit 75). `queue-03.log` covers `dev-15b`, `v3-15b`,
  `dev-speech` and `v3-speech`. To reproduce the speech control locally,
  use `local/sdk-dynamic-quality/assets/target_2.wav` instead of the probe
  and fresh run names. The development preparation lists clips `S1_axb5`
  and `S1_axb4`. See `speech-check.log`, `speech-direct.py`,
  `speech-direct-02.log` and `speech-direct-rows.json`. The native reader
  requires a checkout-relative asset path. The first absolute path failed.
- `all-runs.csv` is the guide's table for all seven runs. `metrics.csv`
  includes startup, export, reset, memory, replay, timing and file sizes.
  `analysis-all.log` records archive comparisons and clock checks.
  Run `python quality-latency.py` with Matplotlib inside the evidence
  directory to draw `quality-latency.png` from `all-runs.csv` in acquisition
  order. A split horizontal scale keeps the first failure and six nearby
  points visible.
  `first-table.csv` and `first-pilot.png` cover the initial block.
  To reproduce the timing figure, run `python figure.py .` inside
  the evidence directory with Matplotlib. `offset.py` and `offset.log` cover
  the two reference-quiet extras. `indoor-synthetic-replay.zip` includes only
  the initial three synthetic captures, portable replay code and expected
  summaries. Extracted copies reproduced all summary fields using the public
  wheel alone with its room dependencies (`verify.log`). Host paths and the
  process inventory were omitted from the report copies. No release was made.

## Resource estimate

Measured seconds on this host, excluding time waiting for the lock. Start
covers application initialization, scene setup and warmup through the start
of the measurement. Live total includes three additional seconds after reset,
shutdown and launcher overhead. Export covers in-memory captures written to
the PCM and observation archives. Disk flush durability was not benchmarked.

| Probe | Start | Measurement | Export | Live total | Reference and score | Offline replay | Saved directory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v3, 15 Hz | 8.45 | 8.02 | 0.004 | 20.46 | 2.55 | 1.08 | 8.81 MB |
| Source, 15 Hz | 8.28 | 8.02 | 0.004 | 20.28 | 2.51 | 1.20 | 8.81 MB |
| Source, 30 Hz | 8.22 | 8.02 | 0.004 | 20.34 | 2.50 | 1.14 | 8.81 MB |
| Source, 15 Hz repeat | 8.44 | 8.02 | 0.004 | 20.48 | 2.38 | 1.07 | 8.81 MB |
| v3, 15 Hz repeat | 8.15 | 8.02 | 0.004 | 20.25 | 2.30 | 1.07 | 8.81 MB |
| Source, speech | 8.17 | 8.02 | 0.004 | 20.31 | 2.20 | 0.89 | 9.17 MB |
| v3, speech | 7.98 | 8.02 | 0.004 | 20.11 | 2.17 | 0.88 | 9.17 MB |

Peak process RSS was about 7.4 GiB, sampled framebuffer 4,725 MiB and
Torch allocations about 54 MB. Total process memory and Torch allocation
cover different scopes. The seven launches used 142 s (0.040 GPU-hours)
and saved 62.4 MB of run data. The first wait for the shared host was about
18 minutes. The next block required another 20 minutes of waiting.
Queue time can dominate the reservation budget.

- **Paced workload.** Allow 12.5 s overhead per launch plus measured duration
  at 1×. Fifteen 60 s trials and one 600 s drift run imply about 0.47 GPU-hours.
  One failed batch of three more 60 s trials raises that to 0.53 GPU-hours.
  Using 0.86 MB/s plus 2 MB per launch gives about 1.5 GB including that retry.
  This estimate stores frame statistics and one preview, excluding video.
- **Other simulation.** If 72 episodes each last 8 s at the same cost, budget
  another 0.41 GPU-hours and 0.64 GB. The three profiles are repeated analyses
  of each input. Their runtime, WPE, SRP and extra stem storage need a separate
  pilot. Fifteen 30 s scaling trials would consume 0.18 GPU-hours at 1× with
  the same overhead. That is a planning scenario. Neither the throughput nor
  the memory of multiple native rooms has been measured here.
- **Storage decision.** If 48 takes last 20 s at 16 kHz with four float32
  channels, their raw PCM alone would use 246 MB, or about 0.98 GB with
  three simulated counterparts. Ambient, per-environment PCM, metadata,
  caches and retries add to this estimate. About 4.5 GiB remained locally
  after setup. Reserve separate capacity and GPU time before freezing counts.
  No new recordings, scale runs or long trials were started.
