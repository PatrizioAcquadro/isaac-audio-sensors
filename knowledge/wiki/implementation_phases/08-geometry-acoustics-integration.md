# Phase 08 — Geometry qualification

## Objective

Verify the [[implementation_phases/r10-geometry-acoustics-integration|R10 implementation]]
against the [[decisions/robot-audition-fidelity|acoustic and interface criteria]].
The phase closed on September 19, 2026 within the scenes and workloads below.

## Subphase 08.1 — Implement R10.1

#### Implementation

Completed prepared USD/native scene and shared authoring panel. Automatic scene
import, materials/proxies, selective updates and live PhysX poses are available.

#### Key Decisions

Preserve the shared scene preparation during propagation and operating integration.

#### Problems / Limitations

Preparation alone does not qualify propagated microphone signals.

## Subphase 08.2 — Implement R10.2

#### Implementation

Prepared the Office and Hospital proxies and tested direct and specular sound,
selected-route diffraction and shared diffuse pressure individually and together.
Native controls and live Sim and Lab checks covered motion, door changes,
continuity, source-stop tails, reset and isolation. See the
[[experiments/geometry-acoustics-admission|results by contribution]].

The December 15 paper follow-up reused [response transforms and decoded
files](../topics/geometry-acoustics.md) for moving native arrays. Tests compare
variable block lengths against full convolution and independent file clocks
through a batch boundary. A later static-pose test exposed stale direct
sound after removing a wall. Response invalidation now includes the number
of provider entries. Both serial and parallel tests restore the clear path
and compare it with the untouched room.

#### Key Decisions

Retain Analytic and the working direct/specular defaults. Extended NLOS/diffuse
coverage is opt-in. Sensor qualification uses acoustic and interface evidence;
application performance and physical hardware calibration remain separate.
Reuse valid evidence and rerun affected checks when a model or interface changes.

#### Problems / Limitations

Full-room moving pressure/observation equivalence is NOT VALIDATED and non-blocking
within this bounded admission. Cube/mirror diagnostic mismatches, selected-route
coverage and measured runtime limits remain explicit. Passing stream integration
or scalar/CUDA parity does not establish absolute localization accuracy, physical
transfer or learning performance.

## Subphase 08.3 — Implement R10.3

#### Implementation

Verified scene preparation, configuration, measured instruments, failure
recovery and stage replacement in Kit. The extracted extension passed the
live workflow with the separate native providers. Sim and CUDA Lab checks
covered the same producer. [[experiments/geometry-acoustics-admission#08.3 operating runtime and cost (2026-09-19)|Runtime measurements]]
separate preparation, warm-up, steady operation, reset and memory for one
and two environments.

#### Key Decisions

Slower-than-real-time simulation is permitted with coherent simulated clocks.
No acoustic GPU port, large-batch qualification, policy training or new physical
capture campaign is required. Use actual GPU execution for supported Isaac/CUDA paths.

#### Problems / Limitations

No remaining 08.3 gate is blocked. Full-room fidelity, calibrated diffraction,
large-batch scaling and real-time performance remain outside this bounded closure.
[[topics/onr-video-production#Remaining ONR deliveries|ONR deliveries]]
retain their own scenario/media gates; SDK completion does not approve a video.

## Artifacts

[[experiments/geometry-acoustics-admission|Admission evidence]] owns measurements and
limitations; [[experiments/geometry-acoustics-trial-protocol|simulation fixtures]]
owns prepared inputs and their verified boundaries.

## Files

See [[implementation_phases/r10-geometry-acoustics-integration#Files|R10 source files]]
and [[topics/validation-and-release#Geometry operating gate|live checks]].
