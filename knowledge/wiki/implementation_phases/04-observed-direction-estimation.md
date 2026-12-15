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
fast moving-source DOA. Reopen perception research only for a concrete authorized task.

## Later SDK follow-up for overlapping speech

On December 14, 2026, the SDK added optional
[[topics/isaac-lab-integration#Peak contrast for overlapping speech|peak contrast]]
to Core and Lab. A later revision uses recent coherent arrivals to
recover missing primaries and support sustained secondary directions
in the same causal window. A further update uses changes in microphone
ratios and delayed-copy rejection when sources share frequency bands.
For quiet speech, an additional check requires agreement with a map
weighted by power outside the primary beam, growing support across
frequencies and a delayed-copy check across active bands.
Fading voices can also qualify through consistent direction across
the window with a low-band rise in newly received audio.
On December 15, 2026, a follow-up added a check for soft returns
above predicted reflection decay on arrays of four or more microphones.
The original 04.4 qualification and default
behavior stay separate.

On December 15, 2026, [[topics/isaac-lab-integration#Dynamic localization|dynamic localization]]
added a causal motion fit and a check for a return to steady noise.
Core tests cover both turn signs, a quiet ending, a softer continuation
and a 40 ms cue. A second update at `edb1660` tests a moving wave
against a switch between fixed bearings. Additional tests cover
band-limited turns, a late 30 ms arrival, independent noise, warm-up
and custom detector timing. Fast, intermittent speech remains difficult.

## Later SDK follow-up for adaptive listening

A subsequent change adds a longer stereo delay estimate when recent
broadband support is weak and interpolates isolated 3D lobes. It can
abstain on a dominant tone with physically inconsistent phase. The
four-channel planar check can also recover an arrival from local
spectral excess after removing a stable primary. It counts grid steps
to avoid CPU and CUDA disagreement at exact angular boundaries. See
[adaptive settings](../topics/isaac-lab-integration.md#adaptive-localization).

December 15, 2026. Recent steered power can qualify sparse directions, update a moving peak and retain stereo mirror candidates. Selected rays expose a bounded support score. This optional 16 kHz path leaves the historical phase defaults intact. See [[topics/public-contracts-and-recording|current contract and limitations]].

A later, independent [waveform filter](../topics/isaac-lab-integration.md#suppressing-an-interfering-direction-in-recorded-pcm)
uses a measured interference bearing and four horizontal channels.
The beamformer in `src/isaac_audio_sensors/core/beamforming.py` returns
mono audio. A two-tone test checks attenuation and preservation of
the weak waveform. Additional checks cover geometry, silence, channel
order and batched CUDA agreement. Localization still runs on the
original mixture.

## Artifacts

[[experiments/04-4-multisource-localization|04.4 evidence]] owns protocols, numerical gates, rejected DP-RTF/weighted-SRP/ODAS/OnlineWPE and temporal controls. The maintained localizer passed actual RTX scalar/reference projection; CUDA adaptation belongs to Phase 07. Original 04.2 details remain in this path at `5cfe48d`.

## Files

`src/isaac_audio_sensors/core/plugins/`, `core/perception.py`, `lab/_torch_perception.py`, `lab/_torch_localizer.py`; the experiment record owns replay locations.

The later adaptive four-channel path also checks sparse bands for
simultaneous arrivals. Tests distinguish an opposing arrival from
a half-wavelength spatial alias on the same array.

The adaptive stereo and raised-array paths can use an early tonal
arrival before a strong reflection. A delayed plane-wave test checks
the raised direction and preservation of the stereo pair.

Sustained tonal recovery additionally checks up to 1.6 seconds of
causal evidence. Raised arrays can also estimate a horizontal
rotation from changing pressure gradients. A later refinement shortens
the raised onset fit and checks both cycle count and settled spectral
concentration before accepting early confirmation. Stereo checks the
diffuse correction against leading edges and corroborates near-axis delays without selecting a mirror. For a
masked secondary planar source the optional transfer check estimates
channel ratios over 800 ms and requires continuing support on shorter
intervals. A later refinement allows a weaker peak when the short and
long windows agree and both arrivals retain recent support. A recent
impulse can correct a conflicting singleton. See the
[adaptive study](../experiments/sdk-adaptive-localization.md).
