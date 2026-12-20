# Implementation Plan 04 — Observed Direction Estimation

Status: 04.1–04.3 complete; 04.4 has a maintained bounded stable-source result, while general temporal/robust multisource qualification remains open.

## Objective

Estimate directions and observable event count from microphone mixtures alone. Keep unavailable, ambiguous, missing and extra events explicit; distinguish instantaneous DOA, tracking and separation.

## Subphase 04.1 — Mixture-Only DOA Boundary

#### Implementation

Defined `DoaEstimator.estimate(samples, microphone_positions_m, sample_rate_hz)` and independent `DoaEstimate` semantics.

#### Key Decisions

No source count, poses, IDs, schedules or private stems enter estimation.

#### Problems / Limitations

Array geometry and signal quality constrain observability; a contract does not qualify an algorithm.

## Subphase 04.2 — Estimator Qualification and Operating Semantics

#### Implementation

Qualified PyRoom SRP for nominal planar arrays and least-squares for two-mic ambiguity independently. SRP: 250 ms causal context, 512 FFT/256 hop, 300–6000 Hz, 2-degree grid, reliability 0.06. Nominal synthetic p95 1 degree; worst physical take p95 10 degrees.

#### Key Decisions

Reliability is estimator-local, not calibrated probability. Stereo candidates are alternatives, not separate sources.

#### Problems / Limitations

Robustness failed: degraded synthetic coverage 62.5–68.75% vs 90% gate; real occlusion yielded near-180-degree flips. Physical evidence was one campaign (11 calibration/24 validation takes), not session-independent accuracy. Optional 3D was not qualified at this stage.

## Subphase 04.3 — Selection, Integration, and Cleanup

#### Implementation

Integrated lazy, default-off standard DOA and 250 ms causal context; removed internal SRP. Stereo/retained single-event paths use explicit instability/confirmation semantics.

#### Key Decisions

No silent estimator fallback. Current 16 kHz multisource routing is the later 04.4 extension.

#### Problems / Limitations

Short compute time does not remove context-induced motion lag; nominal qualification is not occlusion robustness.

## Subphase 04.4 — Multi-Source Localization Qualification

#### Implementation

After 07.1, WPE plus group-sparse covariance fitting passed 24 stable-source geometry/condition groups on two fresh confirmation blocks. `EventLocalizer` produces multiple frame-local events from 750 ms past PCM at 16 kHz for planar/rank-3 arrays. Stereo and other planar rates retain their single-event roles.

#### Key Decisions

Unknown count must be inferred; no two-source cap, tracking IDs, ensemble or scene-specific selector. Keep physical and simulated claims separate.

#### Problems / Limitations

Weak speech, misses/extras and ~1–1.5 s response persist. The original combined 45-degree separation/6 dB imbalance/10 dB SNR/0.3 s RT60 domain is not generally qualified; planar elevation remains unobservable. Detailed accepted/failed candidates and motion results belong to the experiment record.

## Pre-07.2 Follow-up — Joint Count and Direction over Time

Motion/front-end candidates failed broad joint quality and were not integrated.
The user suspended general temporal research and admitted 07.2 on the maintained
bounded reference. 07.3 retired unshipped candidate interfaces while preserving
failures. Continuous acoustic timing is corrected separately; it does not qualify
fast moving-source DOA.

## Subsequent development in December 2026

These changes followed the 04.4 evaluation. They leave its original defaults
and results intact.

- **Overlap.** The [peak contrast study](../experiments/sdk-paper-overlap.md)
  added support for sustained, fading and returning speech. Delayed copies
  and matched stops test whether new directions have independent evidence.
- **Motion.** The [dynamic fit](../experiments/sdk-paper-motion.md) added
  turn, offset and late-arrival checks. Tests cover both turn signs,
  band-limited signals, independent noise, warm-up and custom detector timing.
- **Adaptive listening.** [Additional trials](../experiments/sdk-adaptive-localization.md)
  covered secondary rays, spatial aliases, stereo candidates and reflected
  tones during yaw. The optional [waveform filter](../topics/direction-estimation.md#suppressing-an-interfering-direction-in-recorded-pcm)
  operates independently. Its checks cover attenuation, preservation of a
  weaker signal, silence, geometry, channel order and CUDA agreement.
- **Joint broadband localization.** The December 16 follow-up added
  a [two-direction fit](../topics/direction-estimation.md#adaptive-localization)
  for the adaptive planar quad. Tests exercise two overlapping waves
  under independent channel noise, one wave, a close pair, short and
  long delayed copies and silence. The independence check applies
  only to this proposal. The sparse solver can still resolve an echo.
- **Intermittent sound.** The December 17 follow-up added a
  [two-sided check for independent rises](../topics/direction-estimation.md#adaptive-localization)
  in the adaptive planar quad. A regression test covers two modulated
  harmonic signals, an isolated source, a delayed copy and a stopped
  partner. A later revision added optional yaw samples, a long-delay
  predictor for the localization input and a check for pauses. Tests
  cover a turning array across the angle wrap, an invalid sample, a
  long reflected wave and periodic noise. Short, quiet returns remain
  difficult to separate from echoes.
- **Weak overlap.** The December 19 [integrated repeat](../experiments/sdk-paper-ghi.md)
  refined widely separated bearings with valid yaw. Its regression
  check covers angle wrap, disjoint neighborhoods and unchanged counts.
  A missing second detection still leaves the pair incomplete.
- **Second detection.** The subsequent recovery change checks simultaneous
  support in aligned slices before adding a second bearing. Regression
  cases include stopped, alternating and weak arrivals.
- **Joint angle refinement.** After a pair passes the direct-wave checks,
  use nearby fits to reduce jumps between competing angles in the low
  band. Tests cover an unordered pair crossing zero, an unrelated fit
  and the separation limit.

See [direction estimation](../topics/direction-estimation.md) for the operating
constraints and [event support](../topics/public-contracts-and-recording.md#adaptive-event-support)
for score semantics.

## Artifacts

[[experiments/04-4-multisource-localization|04.4 evidence]] owns protocols, numerical gates, rejected DP-RTF/weighted-SRP/ODAS/OnlineWPE and temporal controls. The maintained localizer passed actual RTX scalar/reference projection; CUDA adaptation belongs to Phase 07. Original 04.2 details remain in this path at `5cfe48d`.

## Files

- [Core localizers](../../../src/isaac_audio_sensors/core/plugins/) and [perception pipeline](../../../src/isaac_audio_sensors/core/perception.py)
- [Waveform filtering](../../../src/isaac_audio_sensors/core/beamforming.py)
- [Lab perception](../../../src/isaac_audio_sensors/lab/_torch_perception.py) and [CUDA localization](../../../src/isaac_audio_sensors/lab/_torch_localizer.py)
