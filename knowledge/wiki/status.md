# Current status

Updated: 2026-12-20. Package version: `3.0.0`.

Isaac Audio Sensors turns simulated microphone signals into activity and
direction estimates, recordings and inputs for robot learning. The SDK
can also process recorded audio. It keeps source identities and simulator
truth separate from what a robot can observe.

**The strongest result is sustained localization of two broadband sources
in a specific simulated workload.** On two GPUs the SDK recovered both
directions in 95.78% of the scored observations. In a separate study of
overlapping synthetic speech with a quieter second voice, the SDK
recovered 37.23% of pairs. Both results come from development inputs.
Formal evaluation and the release of the latest changes remain open.

[Run a first example](topics/getting-started.md#first-cli-workflow) · [Review the ONR demonstrations](topics/onr-video-production.md) · [Browse all studies](index.md#experiments)

## What can I run?

| Workflow | Supported capabilities |
| --- | --- |
| [Python and CLI](topics/getting-started.md) | Configure standalone or robot-mounted arrays, simulate signals, detect activity and optionally estimate directions. Analytic free field and half space work in the base package. Closed rooms require the room extra. |
| [Isaac Sim and Kit](topics/isaac-sim-and-kit.md) | Attach sensors, discover emitters, monitor and record a scene. [Native Geometry](topics/geometry-acoustics.md) adds material transmission, specular reflections, selected-route diffraction and diffuse pressure in prepared USD scenes. |
| [Isaac Lab](topics/isaac-lab-integration.md) | Read fixed-shape observations with validity masks, reset individual environments and compare with a scalar reference. The checkout adds independent readers of batched microphone samples on CUDA. |
| [Recording and replay](topics/public-contracts-and-recording.md) | Save aligned audio and frames, recover interrupted sessions, validate and split datasets, and supply optional supervision. The checkout adds [synchronized Lab recording](topics/public-contracts-and-recording.md#recording-from-isaac-lab). |

## What has been demonstrated?

### Two sources in reflective rooms

In the [ten-minute comparison](experiments/sdk-paper-recovery.md), each
of four rooms had a moving four-microphone array and two moving broadband
sources. The setup used 60 Hz acquisition, 30 Hz localization, shared
15 Hz RGB-D, eight seconds of camera warm-up and synchronous WAV recording.
A complete pair required exactly two unambiguous bearings, each within
20° of a different source.

| Measure per host | RTX 4090 | RTX 3090 |
| --- | ---: | ---: |
| Complete pairs after localization warm-up | 68,874 / 71,912 | 68,874 / 71,912 |
| Longest gap in complete pairs | 433 ms | 433 ms |
| Scheduled readiness, 95th percentile | 15.75 ms | 24.33 ms |
| Batches ready later than 33.33 ms | 0 / 17,970 | 29 / 17,970 |
| Correct pairs appended by deadline | 68,842 / 71,880 | 68,652 / 71,880 |

Quality scoring starts after 22 observations. Timing starts after one
second and counts one batch for four rooms. File close and disk persistence
fall outside the timed loop. Both runs met the study criteria. Five other
4090 trials were excluded for external GPU activity. Earlier [timing and
quality failures](experiments/sdk-paper-ghi.md) remain part of the record.

### Other evidence and limits

| Question | Finding |
| --- | --- |
| Can it hear a quieter voice? | On [synthetic speech](experiments/sdk-paper-recovery.md#speech-stops-and-solo-controls) at −6 to −15 dB relative level, complete pairs rose from 744 to 749 of 2,012. The SDK returned fewer than two directions in 1,247 windows. |
| Can an application use the estimates? | In [scripted free-field motion](experiments/sdk-paper-gaze.md), audio selected exactly the active objects in 755 of 1,239 views, versus 525 for the better fixed single-object choice. Under injected stalls the latest estimate gave 417. Waiting restored 755, but only 160 were applied within one camera period. |
| Can a second estimator use the same audio? | [Six recorded sessions](experiments/sdk-paper-readers.md) reproduced all 2,268 reader polls on two mounts. A 2,400-sample history covered the irregular schedule. An 800-sample history lost data. |
| How close is simulation to a microphone? | In the [25-take comparison](experiments/physical-signal-comparison.md), the original detector fired in 230 of 234 physical windows at −3 dB and zero simulated windows. [Level and ambient adjustment](experiments/sdk-paper-acoustics.md) recovered the −3 dB rate but missed the −6 dB result. |
| What can be shown to ONR? | [Six films](topics/onr-video-production.md#deliveries-and-review) illustrate sensing and camera pointing. Review varies by film. The hospital sequence awaits review, and the audio–vision, dataset and physical comparison revisions remain open. |

## Open issues

1. **Localization and acoustics.** Test weaker voices, intermittent sounds,
   new rooms, mounts and motion. The [two-source screen test](experiments/geometry-acoustics-admission.md)
   missed at least one direction in all 16 copies. Diffraction, robot-body
   acoustics and microphone calibration still need physical validation.
2. **Delivery under load.** Measure exposure-to-use delay with a live
   consumer in reflective rooms. [Capacity and missed deadlines](experiments/sdk-paper-phase5.md#repeat-on-the-selected-runner)
   depend on host, camera load, reader behavior and recording.
3. **Independent evaluation.** Agree on the [comparison protocol](decisions/phase5-protocol.md)
   before freezing the implementation or using reserved inputs. Repeat
   physical placements at a second distance. The [publication roadmap](decisions/publication-roadmap.md)
   targets January 4, 2027 for a submission decision, subject to evidence
   and author approval. Learned policy benefit and physical task success
   require separate downstream studies.

## Distribution

**The published release and the development checkout both report 3.0.0.**
Use the Git revision to match a build to its examples. Independent Lab
readers, the latest [direction profiles](topics/direction-estimation.md)
and the studies above require their corresponding development builds.

- [PyPI 3.0.0](https://pypi.org/project/isaac-audio-sensors/3.0.0/) was published
  October 22, 2026. The [release workflow](https://github.com/PatrizioAcquadro/isaac-audio-sensors/actions/runs/39832955999)
  checked Python 3.10–3.12 and the room and FLAC features on 3.12.
- The [GitHub release](https://github.com/PatrizioAcquadro/isaac-audio-sensors/releases/tag/v3.0.0)
  at `9aeaea4` includes the Linux x86_64 extension for Kit 110.1 and Python 3.12.
  [Native libraries](topics/geometry-acoustics.md#build-the-qualified-providers)
  require separate setup.
- Installation of 3.0.0 through the Kit Community Registry remains
  unverified. Use the [offline archive guide](topics/validation-and-release.md#offline-kit-archive).
