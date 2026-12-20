# Implementation Plan 07 — Isaac Lab Observation Integration

Status: 07.1–07.3 complete within the agreed 2026-09-10 baseline; general temporal/physical qualification remains open.

## Objective

Project actual observed activity/events/directions into finite fixed-shape policy tensors, preserving uncertainty and isolation. Keep scalar perception as semantic reference and CUDA as a measured execution role.

## Subphase 07.1 — Observation-to-Tensor Contract

#### Implementation

`AudioArraySensorData.from_observations()` replaces the old six-tensor source-conditioned surface. Separate masks cover scores, DOA/confidence, azimuth/elevation alternatives and padding; explicit counts report truncation.

#### Key Decisions

Capacity is not source-count knowledge. No source truth, arbitrary diagnostics or mixture RMS in policy projection. Confidence null differs from zero.

#### Problems / Limitations

Warm-up/unavailable/ambiguous observations remain valid states. Initial empty entity output was superseded by 07.2.

## Subphase 07.2 — Reference, Scalable, and Stateful Paths

#### Implementation

Reference uses elapsed audio, compensated episode time and sample cursors. Entity mode renders explicit 16 kHz free-field file mixtures, maintains 750 ms context on CUDA and runs observed-only WPE/group-sparse perception. Acquisition continues between policy reads; partial reset affects selected environments only.

#### Key Decisions

Float64 WPE retained: float32 improved speed but failed raised-array count parity. Per-environment floors and convergence prevent cross-batch coupling. Normalize/sort bearings before truncation.

#### Problems / Limitations

CUDA propagation uses quasi-static pose interpolation, not Core retarded trajectories. Physics gaps >100 ms clear unavailable history explicitly. Indoor supplied-PCM parity does not qualify GPU indoor propagation; weak speech and 1–1.5 s response remain.

#### Baseline and subsequent changes

The September 10 baseline measured audio-only p95 of about 64 ms planar and
99 ms raised at 16 environments per 100 ms update. At 128 environments the
means were about 250 and 472 ms. Physics, rendering and learning add cost.
The earlier 4,096-environment measurement used empty tensors.

- September 16. Correlated channels exposed unstable WPE solutions. The
  [numerical correction](../experiments/lab-perception-runtime.md#measurement-reliability-correction-2026-09-16)
  changed the solve and peak reduction precision. The earlier costs describe
  the original solver.
- December 14. The [overlap study](../experiments/sdk-paper-overlap.md)
  exposed a mismatch at exactly 20°. The [grid regression](../../../tests/isaac/test_batched_audio.py)
  checks every planar pair. The [clock study](../experiments/sdk-paper-runtime.md)
  corrected double counting after a native pose gap while keeping boundary flags.
- December 14–15. Core and CUDA gained optional peak contrast and motion
  checks. Late arrivals can advance activity without changing the sample
  clock. Tests cover single-channel spikes, deferred reads, selective reset,
  warm-up and missing pose intervals.

## Subphase 07.3 — Lab Migration and Cleanup

#### Implementation

Consolidated observed Kit presentation, simultaneous frame-local events, dashed ambiguity candidates, independent confidence availability and truncation. Reset/failure clears current data; history/freshness differs from perceptual latency. New GUI arrays default to 16 kHz.

#### Key Decisions

Keep all observed events, no arbitrary first-source selection or persistent track identity. Retain scalar/CUDA roles; remove rejected temporal injection/campaign code.

#### Problems / Limitations

GUI correctness cannot improve acoustic recall. Geometry path diagnostics belong to 08.3; realism controls to 09.

#### Adaptive listening follow-up in December 2026

Optional 16 kHz processing added stereo mirror candidates, raised-array
motion and support scores through existing tensor fields. Tests compare
single-array CUDA graph results and resets against batched execution,
including full, partial and empty fits. Environments can occupy different
phases of the [30 and 60 Hz sample clock](../topics/isaac-lab-integration.md#observation-cadence).
See [adaptive evidence](../experiments/sdk-adaptive-localization.md) for
limits on weak arrivals, reflection rejection and sustained delivery.

#### Live PCM follow-up on December 15, 2026

Paper step 4F added [owned reads](../topics/isaac-lab-integration.md#received-audio-on-cuda)
from both entity producers. The same contiguous history supplies observations
and independent waveform readers. Scalar acquisition remains lazy.
Steps 4C, 4A and 4B corrected fractional window alignment, checked isolated
sessions, exposed per-row acquisition faults and added [synchronized recording](../topics/public-contracts-and-recording.md#recording-from-isaac-lab).
See [the development controls](../experiments/sdk-paper-runtime.md#december-15-follow-up-with-public-readers).

The follow-up records the actual number of samples consumed by each
observation. The [streaming example](../../../examples/isaac_lab/streaming_session.py)
uses 60 Hz acquisition and perception, an independent 20 Hz reader, a
selective reset and an ordered background writer. See the
[loaded measurements](../experiments/sdk-paper-runtime.md#streaming-at-60-hz)
for the separate camera scheduling experiment.

#### Rotation compensation before Phase 3E

Entity bindings can optionally use the [array yaw](../topics/isaac-lab-integration.md#compensating-for-array-rotation)
to align recent tonal bearings. The correction keeps the event count,
channel order, audio clock and policy tensor shapes. CUDA tests cover
wraparound, frame changes, selective reset, tilt between slice centers
and a sharp arrival preceding a stronger reflection. The [development
experiment](../experiments/sdk-adaptive-localization.md#simultaneous-rotation-translation-and-source-motion)
separates the initial circular mean from the later onset correction.

#### Paper 4G follow-up

The December 15 [entity binding update](../topics/isaac-lab-integration.md#entity-binding)
supports deferred Lab asset initialization and Lab 3 pose views. Recorded
frames retain the mounted pose at acquisition and episode physics time.
The observation tensors remain unchanged.

#### Paper 3E and 3F follow-up

The December 15 scaling changes extended the [adaptive CUDA path](../topics/isaac-lab-integration.md#cuda-execution)
to groups of independent listeners. Tests exercise multi-group reuse with
partial resets, dense projection parity and tied directions. Acquisition,
activity, masks and episode clocks stay outside the captured localization.

A subsequent [Lab update](../topics/isaac-lab-integration.md#cuda-execution)
added persistent native room workers. CUDA checks covered exact seeded
PCM against Core, partial reset, invalid poses, obstacle insertion and
removal in one room, and worker shutdown. Propagation remains on CPU.
The follow-up CUDA optimization applies the same planar projection to
secondary-direction votes. Dense controls cover shared and row-specific
grids, silence, ties and partially filled tiles. A December 16 follow-up
moved full collection of startup objects to worker initialization after
traces showed coincident collection pauses in independent rooms.

A second December 16 update [reused CUDA steering calculations](../topics/isaac-lab-integration.md#cuda-execution)
within a read and split the 72-direction search into two unpadded tiles.
Dense CUDA comparisons covered weighted and unweighted powers, zero
weights, silence and residual scans at the azimuth wrap. Each listener
still computes its own motion decisions and secondary-source evidence.
The next optimization overlapped independent checks inside the same
graph. Validation included chunk reuse across 35 arrays, partial resets,
native geometry effects and acquisition faults.

The subsequent planar [joint broadband fit](../topics/direction-estimation.md#adaptive-localization)
shares its numerical implementation with Core. Lab uploads the steering
overlap once and uses the existing captured streams. Checks include
live independent rooms and a selective reset during simultaneous sound.

On December 17 the adaptive quad also gained Core's intermittent sound
check inside the [captured CUDA path](../topics/isaac-lab-integration.md#cuda-execution).
The subsequent motion and echo update extended the optional yaw history
from 500 to 800 ms. It aligns speech votes separately from the earlier
singleton tone correction. The shared echo predictor operates on a
temporary localization buffer. The read still uses the same PCM history,
acquisition clock and fixed observation slots.

#### Paper 4I preparation

The integrated native Lab path also rejects a block labeled with a
different clock domain or different local microphone positions. This
uses the existing [row-local fault and recovery contract](../topics/isaac-lab-integration.md#acquisition-faults-and-recovery)
before the mixture reaches perception or a recording.

The December 19 adaptive detector correction excludes unavailable channels
from the common 10 ms energy test. A stereo regression separates a missing
channel from an available silent channel. The direction solver still requires
the complete layout.

## Artifacts

The December 19 [reader comparison](../experiments/sdk-paper-readers.md)
extends the public entity workflow to matched polling, explicit history
limits and a portable replacement on the rover and rotating head.

The [36-recording reference](../experiments/lab-perception-runtime.md)
covered 1,440 updates. Activity and count agreed on every update, with
direction difference p95 below 0.00018°. The [validation guide](../topics/validation-and-release.md#lab-perception-checks)
explains the difference between preserving these results and measuring
directional accuracy, including how to interpret zero paired directions.

## Files

- [Lab integration](../../../src/isaac_audio_sensors/lab/) and [Kit presentation](../../../src/isaac_audio_sensors/kit/)
- [Received-audio comparison](../../../tools/validation/lab_perception.py) and [live Lab smoke](../../../tools/smoke/live_isaac_lab_audio_smoke.py)
