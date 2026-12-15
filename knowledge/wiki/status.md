# Current Status

Updated: 2026-12-15. Package version: `3.0.0`.

Isaac Audio Sensors simulates what each microphone receives and derives activity
and direction from the combined audio. **One moving-array trial sustained 10 Hz
with a single indoor voice.** Weak overlapping voices, consistent delivery of
short cues and transfer to physical microphones remain open.

[Run the first example](topics/getting-started.md) · [Inspect the indoor benchmark](../../examples/isaac_lab/indoor_benchmark.md) · [Review the ONR films](topics/onr-video-production.md) · [Browse the wiki](index.md)

## What can I run?

| Workflow | Capability and boundary |
| --- | --- |
| [Python and CLI](topics/getting-started.md) | Configure standalone or robot-mounted arrays. Simulate free-field or half-space propagation, detect activity, estimate directions and export multichannel audio. Closed rooms use the optional room solver. |
| [Recording and replay](topics/public-contracts-and-recording.md) | Store aligned samples and frames, keep privileged supervision separate, recover interrupted sessions and prepare learning splits. |
| [Isaac Sim and Kit](topics/isaac-sim-and-kit.md) | Attach sensors, discover emitters, inspect results and record. Optional [native Geometry](topics/geometry-acoustics.md) adds material transmission, specular reflections, selected-route diffraction and diffuse pressure. |
| [Isaac Lab](topics/isaac-lab-integration.md) | Acquire from simulated entities and read fixed-shape, masked observations on CUDA. A scalar binding supplies a reference. On main, opt into batched received PCM, independent readers and [synchronized recording](topics/public-contracts-and-recording.md#recording-from-isaac-lab). |

## What has been demonstrated?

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

- **Overlap.** [Peak contrast](experiments/sdk-paper-overlap.md#predicting-reflection-decay)
  recovered the weak voice on 26/28 overlaps in one room, with 59/64 complete
  sets. The gain varied with microphone noise. On 72 simulated phrase pairs at
  −18 dB, [adaptive localization](experiments/sdk-adaptive-localization.md#waveform-separation-and-conservative-secondary-bearings)
  produced only 153/813 complete sets. Filtering improved the target-to-competitor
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
  on the physical environment slot. Session shard rollover delayed writing
  by tens of milliseconds. The 60 Hz scheduled p95 exceeded one physics tick.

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
3. **Delivery and scale.** Establish sustained throughput, camera exposure timing
   and independent native installation. Test portability on another workstation. [Consumer trials](implementation_phases/squadbot-audio-runtime-readiness.md)
   leave optimizer throughput, learned behavior and physical success open.
4. **Evaluation.** Keep development inputs separate from reserved comparisons.
   The [publication roadmap](decisions/publication-roadmap.md) targets a first
   submission decision on January 4, 2027. It defines the remaining experiments
   and the criteria for narrowing claims.

## Distribution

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
