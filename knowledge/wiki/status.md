# Current Status

Updated: 2026-12-19. Package version: `3.0.0`.

Isaac Audio Sensors simulates microphone signals and derives activity
and direction from combined audio. The [latest ten-minute test](experiments/sdk-paper-recovery.md)
passed quality and timing on the RTX 4090 and RTX 3090. Four moving
arrays in reflective rooms recovered **95.78% of complete pairs** with
a 433 ms maximum gap at **30 Hz observations, shared 15 Hz RGB-D,
recording and eight seconds of camera warmup**. The 3090 missed 29 of
17,970 readiness deadlines. Longer stalls in earlier trials remain
relevant. We retained the [earlier integrated results](experiments/sdk-paper-ghi.md)
and all five 4090 runs excluded for external activity on the latest build.

On fresh attenuated synthetic speech the SDK recovered 749 of 2,012
complete pairs, up from 744 on identical inputs. False partners held
steady in the tested controls. Most weak overlaps still lacked a
second detection. The [earlier candidate](experiments/sdk-paper-candidate.md)
reproduced every tested policy field from the WAVs and receiver
orientation. Keep the freeze pending.

On an earlier build, a ten-minute [combined-motion trial](experiments/sdk-paper-runtime.md#ten-minutes-of-combined-motion-at-30-hz-rgb-d)
sustained 60 Hz perception and recording with 30 Hz RGB-D on one RTX 4090.
Scheduled p99 was 15.55 ms. Full-tick p99 was 16.99 ms. Individual
deadlines, weak overlapping voices, transfer to new motion and physical
microphone behavior remain open.

[Run the first example](topics/getting-started.md) · [Inspect the indoor benchmark](../../examples/isaac_lab/indoor_benchmark.md) · [Review the ONR films](topics/onr-video-production.md) · [Browse the wiki](index.md)

## What can I run?

| Workflow | Capability and boundary |
| --- | --- |
| [Python and CLI](topics/getting-started.md) | Configure standalone or robot-mounted arrays. Simulate free-field or half-space propagation, detect activity, estimate directions and export multichannel audio. Closed rooms use the optional room solver. |
| [Recording and replay](topics/public-contracts-and-recording.md) | Store aligned samples and frames, keep privileged supervision separate, recover interrupted sessions and prepare learning splits. |
| [Isaac Sim and Kit](topics/isaac-sim-and-kit.md) | Attach sensors, discover emitters, inspect results and record. Optional [native Geometry](topics/geometry-acoustics.md) adds material transmission, specular reflections, selected-route diffraction and diffuse pressure. |
| [Isaac Lab](topics/isaac-lab-integration.md) | Acquire from simulated entities and read fixed-shape, masked observations on CUDA. A scalar binding supplies a reference. On main, opt into batched received PCM, independent readers and [synchronized recording](topics/public-contracts-and-recording.md#recording-from-isaac-lab). |

## What has been demonstrated?

The [independent reader study](experiments/sdk-paper-readers.md) reproduced
2,268 live row polls from six sessions. Both mounts retained all nominal
irregular reads with 2,400 samples. The 800-sample budget prevented the
four-tick replacement from warming up at that cadence. This development
check used a single source and direct native propagation.

In a separate [live image selection study](experiments/sdk-paper-gaze.md),
the robot cropped exactly the active emitters on 755 of 1,239 active views
under normal service. With injected stalls the latest reader fell to 417.
Synchronous waiting kept 755 exact choices, but only 160 of those crops
were ready within one camera period. The motion was scripted in free field.

The [Phase 5 development pilots](experiments/sdk-paper-phase5.md) cover live
accuracy and latency, synthetic speech, archived captures, external controls,
unpaced scaling and a two-host paced comparison. In the [candidate repeat](experiments/sdk-paper-phase5.md#repeat-on-the-selected-runner),
the first four listeners had identical signals and estimates across loads.
With recording enabled on eLab1, correct pairs ready within 16.67 ms fell
from 92.30% at four rooms to zero at eight. At 60/30 Hz eLab3 missed
the deadline even at four rooms. At 20/15 Hz it passed all 12 short
runs at four and six rooms. Earlier ten-minute trials at four rooms
failed sustained localization quality. The retained reader was modeled
offline. The [approval proposal](decisions/phase5-protocol.md)
leaves reflective-room consumer behavior, physical placements and reserved evaluation open.

| Evidence | Result and scope |
| --- | --- |
| [Loaded indoor trial](experiments/consumer-audio-runtime-performance.md) | Two 30-second runs on an RTX 4090 delivered 600 observations with no lost windows. Complete direction sets were correct on **97.71% and 94.87%** of active windows. One planar array heard one line-of-sight voice at 2.25 m, with an Alex articulation, 60 Hz acquisition and 15 Hz RGB-D. This used an opt-in 16 kHz, 200 ms profile with WPE off and coherence 0.98. |
| [Separate free-field and multisource trials](experiments/04-4-multisource-localization.md) | Stable simulated sources supported bounded multisource estimation. A separate [free-field workload](experiments/consumer-audio-runtime-performance.md) sustained 10 Hz with a 30 Hz camera. Neither test establishes indoor multi-voice performance. |
| [Geometry checks](experiments/geometry-acoustics-admission.md) | Native, Sim, Lab and Kit checks covered motion, reset and environment isolation in prepared scenes. In the two-source screen test, matching scalar and CUDA counts still left at least one direction missing within 20° in every one of 16 copies. |
| [Physical comparison](experiments/physical-signal-comparison.md) | A 25-take comparison exercised the same processing on captured and simulated audio. At −3 dB the original detector was active in 230/234 physical windows and 0/234 simulated windows. |
| [ONR demonstrations](topics/onr-video-production.md) | Six revised demonstrations were delivered. Review status varies by film. The audio–vision, dataset and physical comparison revisions remain open. |

## Development results on main

The [direction profiles](topics/direction-estimation.md) are opt-in. Changes after
the [release](#distribution) require a matching checkout or a build from it. The following measurements
guided development and use different inputs and denominators.

- **Second workstation.** [Phase 4H](experiments/sdk-paper-reproduction.md)
  rebuilt all three native providers and reproduced both robot recordings
  on an RTX 3090. The four-room one-minute quality results transferred.
  The 3090 missed 60 Hz and passed one of two 30 Hz controls. Keep
  throughput claims host-specific.
- **Independent listeners.** On one RTX 4090, [concurrent CUDA and native rooms](experiments/sdk-paper-pipeline.md)
  sustained 60 Hz for five minutes with 20 listeners without cameras,
  nine sharing a 30 Hz RGB-D view or four with one tiled view each.
  Each passed p95 with host copies. One more room in each mode passed
  a one-minute scheduled trial but exceeded that budget with copies.
  These scripted loads use one moving source per room.
  With [two moving broadband sources](experiments/sdk-paper-dual.md)
  per room, the adaptive quad improved from 68.10% to 96.44% on
  the original four-room trial. With changing spectra, four rooms
  sustained 60 Hz for five minutes with 92.43% complete sets.
  Seven rooms reached 96.70% on steady broadband sound and
  passed scheduled 60 Hz for one minute. Six also passed full p95.
  Eight failed timing. A [later intermittent speech study](experiments/sdk-paper-speech.md)
  improved synthetic pairs from 877 to 1,127 of 2,646. Live simulated
  overlap reached 1,673/2,587 with more false partners during pauses.
  The [motion and echo update](experiments/sdk-paper-motion-echo.md)
  reached 1,184/2,646 with receiver yaw and 1,764/2,587 live. False
  partners during one-voice intervals fell from 259 to 235 of 5,457.
  The five clean final trials met scheduled 60 Hz for one minute.
  Speech remains below the accuracy and onset criteria. Earlier timing
  and accuracy failures remain in both studies.
  The [earlier free-field study](experiments/sdk-paper-scaling.md#one-minute-capacity)
  reached six with a shared view and 19 without cameras.
- **Robot portability.** The [moving rover and stereo head](experiments/sdk-paper-portability.md)
  ran with analytic and native propagation on one RTX 4090. The custom CUDA
  scan reproduced all 1,440 intervals in standalone replay. Built-in
  perception produced 12 and 27 extra rover events respectively. The
  reflective-screen control still failed at 0/2 complete sets.
- **Overlap.** [Peak contrast](experiments/sdk-paper-overlap.md#predicting-reflection-decay)
  recovered the weak voice on 26/28 overlaps in one room, with 59/64 complete
  sets. The gain varied with microphone noise. On 72 simulated phrase pairs at
  −18 dB, [adaptive localization](experiments/sdk-adaptive-localization.md#waveform-separation-and-conservative-secondary-bearings)
  originally produced 153/813 complete sets. A
  [stricter arrival check](experiments/sdk-adaptive-localization.md#rising-speech-under-a-stronger-talker)
  recovered two more. Filtering improved the target-to-competitor
  ratio on 739/813 reads, but the target was louder on only 263.
- **Motion and latency.** The [motion study](experiments/sdk-paper-motion.md)
  found stale bearings and late cues. Adaptive localization recovered 790/830
  reflected turning-tone cases. Two [loaded 60 Hz runs](experiments/sdk-adaptive-localization.md#delivery-on-each-physics-step)
  delivered all 88 repeated cues by offset. Each exceeded the 16.7 ms work
  budget on more than 500 of 3,780 steady steps.
- **Runtime.** Six of seven short [baseline runs](experiments/sdk-paper-baseline.md)
  met both quality and delivery criteria. The first wheel run missed delivery.
  The [public reader trials](experiments/sdk-paper-runtime.md#public-access-cost-under-load)
  matched baseline audio and observations in 16 short runs. Development
  checks covered two moving signals, three environments, selective reset
  and byte-identical recovery from known input. Seeded noise still depends
  on the physical environment slot. The original synchronous recorder
  spent tens of milliseconds on some rollovers.
- **Streaming.** [Measured intervals and background writing](experiments/sdk-paper-runtime.md#streaming-at-60-hz)
  support synchronized 16 kHz recording at 10, 20, 30 and 60 Hz.
  A [ten-minute turn](experiments/sdk-paper-runtime.md#ten-minutes-of-continuous-recording)
  with 15 Hz RGB-D delivered 36,000 observations at 59.999 Hz. Scheduled
  readiness p95 was 14.19 ms, with 149/35,940 steady deliveries over one
  tick. All 825 repeated cues arrived before offset. The separate combined
  source and receiver motion case failed set accuracy at 383/470.
- **Combined motion.** With [receiver yaw](topics/isaac-lab-integration.md#compensating-for-array-rotation),
  the matched result reached 441/470. Changing rotation, translation and
  orbit speeds gave 450/470. A [further speed change](experiments/sdk-adaptive-localization.md#when-the-first-correction-failed)
  failed the half-second rule. Both installed
  [short trials](experiments/sdk-paper-runtime.md#before-phase-3e) with
  30 Hz RGB-D met scheduled and full-tick p95. Full-tick p99 still exceeded
  16.67 ms. Over ten minutes 16,479/17,705 active sets were complete
  and 815/825 repeated cues arrived before offset. The camera readout
  dominated the largest stall. The audio-only profile remains available.

## Open issues

1. **Physical fidelity.** The [level and ambient study](experiments/sdk-paper-acoustics.md)
   reproduced the −3 dB activity rate after adjustment but missed the −6 dB
   result. Repeat placements and a second distance are pending. Diffraction,
   moving-room pressure, robot-body acoustics and hardware calibration remain
   unverified outside the documented controls.
2. **Perception.** Test [weak speech and reflections](experiments/consumer-audio-indoor-quality.md),
   [directional lag](experiments/consumer-audio-dynamic-quality.md) and
   [array and room transfer](experiments/sdk-paper-transfer.md). A uniform 100 ms
   response, source identity and general speech separation remain unsupported.
3. **Delivery and scale.** Repeat near-capacity trials with varied rooms,
   independently rendered robots, intermittent speech and longer recordings.
   Check exposure timing and sustained delivery on each claimed host. [Consumer trials](implementation_phases/squadbot-audio-runtime-readiness.md)
   leave optimizer throughput, learned behavior and physical success open.
4. **Evaluation.** Keep development inputs separate from reserved comparisons.
   The [publication roadmap](decisions/publication-roadmap.md) targets a first
   submission decision on January 4, 2027. It defines the remaining experiments
   and the criteria for narrowing claims.

## Distribution

- **Robot examples.** The [second-host bundle](experiments/sdk-paper-reproduction.md)
  includes a current SDK build and synthetic sessions. The original [guide](../../examples/isaac_lab/robot_audio.md)
  uses an unpublished wheel from `7a757e8` and the examples at `997bbab`.
  The extracted bundle includes two standalone sessions. Use the matching
  [development build](experiments/sdk-paper-portability.md#retained-failure-and-reproduction)
  for live and offline use.

- **Pre-3E candidate.** The local build from `58f4b96` passed the
  [installed controls](experiments/sdk-paper-runtime.md#before-phase-3e)
  in clean Python 3.12 and the prepared Isaac Lab runtime. Use the wheel
  digest in `build/validation/sdk-pre3e-20261215/final/hashes.txt` to
  distinguish it from other 3.0.0 builds. It remains unpublished.

- **Streaming candidate.** The local wheel from `df95c9b` passed the
  [installed streaming controls](experiments/sdk-paper-runtime.md#installed-controls-and-the-final-wheel)
  on Python 3.12 and the prepared Isaac Lab launcher. It shares the 3.0.0
  version with earlier builds. No new release was published.

- **Development build.** [Clean installs on eLab1](experiments/sdk-paper-runtime.md#clean-installation-on-december-15)
  passed on Python 3.10–3.12, with and without the room extra. The candidate
  from `82f00b4` uses the same version as PyPI. Its installed Lab reader
  reproduced 40 frames exactly. The extracted ZIP ran on Kit 110.4.0.
  [External native builds](topics/geometry-acoustics.md#build-the-qualified-providers)
  reproduced on this host. Testing on Kit 110.1 and on a
  second workstation remains open for this candidate.
- [PyPI v3.0.0](https://pypi.org/project/isaac-audio-sensors/3.0.0/) was published
  October 22, 2026 with wheel and source provenance. The [release workflow](https://github.com/PatrizioAcquadro/isaac-audio-sensors/actions/runs/39832955999)
  verified Python 3.10–3.12 installations and room and FLAC support on 3.12.
- The [GitHub release](https://github.com/PatrizioAcquadro/isaac-audio-sensors/releases/tag/v3.0.0)
  at `9aeaea4` includes the Linux x86_64 archive for Kit 110.1 and Python 3.12.
  The extracted extension passed 39 live checks. Native Geometry libraries need
  [separate setup](topics/geometry-acoustics.md).
- The last recorded [Kit Community catalog](https://docs.omniverse.nvidia.com/kit/docs/kit-registry-reference/latest/community/extensions.html)
  entry was `isaac_audio_sensors.omni` 1.0.0. Discovery and installation of
  v3.0.0 through that registry remain unverified. See [release validation](topics/validation-and-release.md).
