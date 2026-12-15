# Current Status

Updated: 2026-12-15. Package version: `3.0.0`.

Isaac Audio Sensors produces multichannel microphone signals, spatial observations
and replayable datasets in Python and Isaac. The strongest live indoor result
combines accurate directions and sustained 10 Hz delivery for **one voice in one
tested room**. Weak and overlapping speech, physical transfer and policy performance
remain open.

The results below identify their test conditions. The [published distributions](#distribution)
come from a tagged revision. Later changes on `main` require a source checkout.

## What can I run?

| Workflow | Supported use |
| --- | --- |
| Python and CLI | Model microphone arrays, simulate analytic propagation, detect activity, estimate direction, and export multichannel audio. Free-field and half-space runs use Core. Closed rooms use the optional room solver. [Getting started](topics/getting-started.md) |
| Recording and replay | Record aligned microphone samples and observed frames, store optional ground truth separately, validate recordings, recover interrupted sessions, and prepare learning splits. [Recording contracts](topics/public-contracts-and-recording.md) |
| Isaac Sim and Kit | Attach arrays to robots or scenes, discover sources, inspect observations, and record through the extension. Optional native Geometry providers model direct transmission and specular reflections, with selected-route diffraction and diffuse pressure available. [Sim and Kit](topics/isaac-sim-and-kit.md) · [Geometry setup](topics/geometry-acoustics.md) |
| Isaac Lab | Bind a batched sensor to simulated entities and read fixed-shape, masked observations on CUDA. A separate scalar binding provides a reference for parity checks. [Lab integration](topics/isaac-lab-integration.md) |

## What has been demonstrated?

| Evidence | Result and operating conditions |
| --- | --- |
| Single-voice indoor trial | Two 30-second runs on an RTX 4090 delivered 600 observations at about 10 Hz with no lost windows. The full set of active directions was correct on 97.71% and 94.87% of active windows. The trial used one planar array, one line-of-sight voice at 2.25 m, 60 Hz acquisition, a loaded Alex articulation, and 15 Hz RGB/depth. The opt-in profile used 16 kHz audio, 200 ms context, no WPE, and 0.98 coherence. [Combined quality and timing](experiments/consumer-audio-runtime-performance.md) |
| Free-field and competing voices | The short-context profile sustained 10 Hz in the tested free-field workload with a 30 Hz camera. A separate stable-source experiment demonstrated bounded multisource localization. With weak or overlapping indoor voices, the coherence filter can remove genuine directions. [Runtime measurements](experiments/consumer-audio-runtime-performance.md) · [Multisource reference](experiments/04-4-multisource-localization.md) · [Indoor failure cases](experiments/consumer-audio-indoor-quality.md) |
| Geometry | Native provider and live Sim, Lab, and Kit checks cover material transmission, specular paths, optional NLOS/diffuse combinations, motion, reset, and environment isolation in the documented test scenes. [Admission results and limits](experiments/geometry-acoustics-admission.md) |
| Physical comparison and ONR | A 25-take real/simulated comparison verified the common signal-processing path and exposed weak-signal activity disagreement. ONR videos 1–6 were delivered as demonstrations. The production page records the review status of each film and the remaining scenes. [Physical comparison](experiments/physical-signal-comparison.md) · [ONR demonstrations](topics/onr-video-production.md) |

## Open issues

- **Perception.** Reliable weak or overlapping speech, arbitrary rooms and levels, and a uniform 100 ms directional-response bound remain open. In a [two-source screen check](experiments/geometry-acoustics-admission.md#two-source-screen-check-2026-12-14), scalar and CUDA perception agreed on event counts. In all 16 copies of that scene, at least one source lacked a distinct estimate within 20°. [Operating envelope](experiments/consumer-audio-operating-envelope.md) · [Motion and lag](experiments/consumer-audio-dynamic-quality.md)
- **Acoustics.** Selected-route diffraction remains uncalibrated. Full-room moving pressure equivalence, general robot-body acoustics, hardware calibration, and physical transfer remain unverified. [Geometry evidence](experiments/geometry-acoustics-admission.md) · [Physical evidence](experiments/physical-signal-comparison.md)
- **Learning and scale.** The single-environment indoor result leaves other camera loads, multi-robot optimizer throughput, and downstream policy performance open. Robot mounting, queues, and task-level acceptance belong to each consumer. [Lab integration](topics/isaac-lab-integration.md) · [Consumer trial](implementation_phases/squadbot-audio-runtime-readiness.md)
- **Development.** Practical realism and randomization, product-wide validation, and semantic perception have separate roadmap phases. [Realism](implementation_phases/09-practical-realism-and-randomization.md) · [Product closeout](implementation_phases/10-end-to-end-validation-and-product-closeout.md) · [Future perception](implementation_phases/11-future-semantic-perception.md)

## Next milestone

The [publication roadmap](decisions/publication-roadmap.md) targets January 4, 2027
for a first submission. The [Phase 0 audit](experiments/sdk-paper-baseline.md)
and [reproducible indoor example](../../examples/isaac_lab/indoor_benchmark.md)
now cover simultaneous live quality and delivery, reset and offline replay.
Six of seven eight-second runs met both criteria. The first wheel run missed
its delivery target after a long simulation step. The reverse-order repeat
passed. Both SDKs returned 34/36 complete active sets on the same speech
input at 15 Hz RGB-D. The source also passed a synthetic 30 Hz probe.
Sustained performance and a version effect remain unresolved. The [Phase 1 development study](experiments/sdk-paper-acoustics.md)
reproduced the −3 dB activity gap and isolated a level and ambient interaction.
The −6 dB result and transfer across placements remain unresolved. Phase 1C
will test placement repeatability and a second distance. Independent installation
of the qualified Steam library is still open.

The [researcher workflow](decisions/publication-roadmap.md#what-a-researcher-should-be-able-to-do)
calls for opt-in live multichannel samples alongside Isaac Lab observations.
This is a planned addition to the public Lab interface.

The [2A and 2B comparisons](experiments/sdk-paper-overlap.md) found that
hard masking removes weak-source evidence before fitting. Softer weights
recovered some matches but increased extra directions and reduced single-voice
accuracy. Both alternatives remain validation-only. Reflected double peaks
recurred on three more speech schedules. Level-matched direct audio removed
them but added quiet events. A separate CUDA peak exclusion discrepancy
at 20° prompted a correction to match Core.

[Opt-in peak contrast](experiments/sdk-paper-overlap.md#sustained-speech-and-missing-directions)
can now supply a missing primary and support sustained speech. The
original 0.98 hard filter found the weaker voice in 10/64 overlaps.
Peak contrast raised that to 32/64 and the revision to 33/64.
Neither version reproduced the five duplicate peaks from the original
solo speech controls. The second revision raised weak
matches from 44 to 47 of 75 on new synthetic overlaps. In live native
Geometry it raised overlapping weak matches from 14 to 17 of 28 with
one active extra. Analytic rose from 26 to 29 of 35 with none.
Both passed timing and missed the 90% complete-set target.

The [shared-spectrum update](experiments/sdk-paper-overlap.md#independent-signals-with-shared-spectra)
recovered the weaker harmonic signal in 41/41 live analytic overlaps,
up from 9/41. Native Geometry rose from 3 to 14/41 with higher absorption
but stayed at 1/41 in the standard room. Analytic speech gained three
complete sets. Weak speech recall and delayed-copy errors were unchanged.
Three of seven loaded runs passed quality and timing.

The [standard-room speech update](experiments/sdk-paper-overlap.md#quieter-speech-in-the-standard-room)
raised live weak overlap matches from 17 to 22 of 28 and complete sets
from 50 to 55 of 64. The original active extra and two quiet events
remain. Four of six live native speech pairs improved and two stayed
unchanged. No new false directions or lost matches were observed on
resolved reads. All ten revised runs passed timing. Only the solo
and yaw controls passed both gates.

The [fading-speech check](experiments/sdk-paper-overlap.md#fading-speech-and-matched-stops)
raised weak overlap matches to 24/28 and complete sets to 56/64.
The original reflection at 2.9 s remains. The rule uses a fresh
low-frequency rise to confirm consistent directions. It recovered
six weak matches across 24 new simulated speech pairs.

On December 15 the [decay check](experiments/sdk-paper-overlap.md#predicting-reflection-decay)
recovered the 5.3 and 5.6 s fades in the standard live room and one
additional direction at 2.5 s. Weak overlaps reached 26/28 and
complete sets reached 59/64. No false directions were added in the
comparisons. One previous active extra, two quiet events and two weak
overlap misses remain. With independent microphone noise the target
gains survived in 3/9 and 6/9 replays respectively. Another 24 new
simulated speech pairs gained one weak match. See the
[checkout example](../../examples/core/overlapping_sources.py).
Peak contrast stays off by default.

The [2C and 2D motion study](experiments/sdk-paper-motion.md) separated
source motion, receiver yaw, translation, combined paths and abrupt turns.
Nine of fourteen original hard-filter runs passed both gates.
All met delivery targets.
Stationary controls produced extra opposite bearings, and abrupt turns
left estimates near earlier directions. The live profile answered all
nine bursts on each path but stayed active across a 100 ms pause.

The [dynamic follow-up](experiments/sdk-paper-motion.md#speech-turns-and-late-arrivals)
kept 14/14 replay quality passes on the same two signals across seven
paths. At 300°/s the original live speech and cue turns reached 65/66
and 47/47 complete active reads. The previous dynamic build passed 4/7
loaded comparisons. The revision passed those seven and three additional
paired checks. One recovered 40 ms cue was already over at delivery.
In four fresh speech turns stale misses fell from 11 to 6 of 41 eligible
reads. Only one speech path and one of four fresh cue paths passed the
full replay screen. Held activity, noise triggers and weak arrivals remain
open. Keep the setting experimental. See the
[Core example](../../examples/core/dynamic_localization.py).

After the [2E–2G assessment](experiments/sdk-paper-transfer.md), the
[adaptive profile](experiments/sdk-adaptive-localization.md) improved
nominal alarm coverage to 121/135 complete sets. All three loaded 10 Hz
runs passed quality and timing on one sequence. Each still delivered
5/11 events by offset. The experimental mode supports raised motion,
ambiguous horizontal stereo on CUDA and per-bearing spatial support.
The [follow-up](experiments/sdk-adaptive-localization.md#weak-arrivals-and-geometry-follow-up)
recovered more weak arrivals under steady noise and more raised 3D
directions. Two changing voices, tonal elevation and moving stereo
remain difficult. A 64-second native turn at 20 Hz missed 57 steady
delivery deadlines even though all events eventually matched. Its
repeat passed. The [subsequent SDK check](experiments/sdk-adaptive-localization.md#follow-up-on-changing-sources-reflections-and-dispatch)
reduced processing p95 from 18.3 to 13.9 ms on a matched 20 Hz turn.
It recovered ten additional two-voice sets and 64 more separated stereo
pairs on fresh simulated variants. The raised array avoided some severe
errors by returning fewer directions. No gain in fresh 3D completeness
was established. Historical profiles and defaults remain available.

The [December 15 continuity check](experiments/sdk-adaptive-localization.md#sustained-tones-masked-speech-and-30-hz)
recovered reflected tones on the raised array, including 142 → 188/316
complete 3D sets on new simulated variants. The optional 30 Hz path
delivered 72/88 repeated cues by offset on one loaded native turn.
Weak voices at −18 dB remain difficult. The new three-phrase group
stayed at 4/56 complete pairs. Stereo retains both candidates with
some losses on separated mirrors. The default profile is unchanged.

The [next comparison](experiments/sdk-adaptive-localization.md#intermittent-speech-and-turning-tones)
recovered 414 → 758/830 reflected turning tones in 3D. The new
intermittent-source check preserved all 404 competitor matches
on 36 synthetic pairs at −18 dB, but only improved complete
sets from 83 to 92/438. Four partial mixtures across levels lost
completeness in a separate follow-up. Stereo preserved both
candidates. Two [loaded 60 Hz turns](experiments/sdk-adaptive-localization.md#delivery-on-each-physics-step)
delivered all 88 repeated cues by offset. Each still exceeded its
16.7 ms work budget on more than 500 of 3,780 steady steps.

The [waveform and bearing comparison](experiments/sdk-adaptive-localization.md#waveform-separation-and-conservative-secondary-bearings)
at `86b281b` added optional interference suppression for horizontal
four-microphone recordings. With the stronger filter the
target-to-competitor ratio improved on 739 of 813 overlapping reads at −18 dB
source gain, but the target became louder than the competitor on only
263. Selecting the wrong direction can attenuate the desired voice.
Across 72 simulated phrase pairs complete bearing sets rose just
151 → 153/813 with unchanged extras. Reflected turning tones on the
prior raised arrays improved 758 → 790/830. Both stereo alternatives
remain unselected. The current evidence is development-only.

The [SDK paper runtime study](experiments/sdk-paper-runtime.md) established
a short 3A baseline at both camera rates. All 12 perception launches met the
existing timing and quality gates on one repeated signal. Acquisition led
at 15 Hz and camera work at 30 Hz. The 4A checks found no interference
across three matched environments. Native self-noise depends on the physical
slot. The 4C checks identified an onset boundary error in the timing tool
and a double count on recovery from a native pose gap. Both corrections
passed replay and live checks. A rerun briefly accumulated ten ticks of
backlog without losing samples. Two matched repeats ended with no backlog.
These results cover development regression checks only. Sustained timing,
exposure timestamps and generalization remain open.

## Distribution

The v3.0.0 GitHub release at `9aeaea4` includes the Linux x86_64 Kit archive for Kit 110.1 and Python 3.12. The extracted release passed 39 live Kit workflow checks. Native Geometry libraries require separate setup. The [NVIDIA Kit Community catalog](https://docs.omniverse.nvidia.com/kit/docs/kit-registry-reference/latest/community/extensions.html) lists `isaac_audio_sensors.omni` version 1.0.0. Discovery and installation of v3.0.0 through the registry remain unverified. [GitHub release](https://github.com/PatrizioAcquadro/isaac-audio-sensors/releases/tag/v3.0.0) · [Release validation](topics/validation-and-release.md)

PyPI published the wheel and source distribution on October 22, 2026, with provenance for both. The release workflow also passed public-index installation checks on Python 3.10, 3.11, and 3.12 and the Python 3.12 room/FLAC check. [PyPI release files](https://pypi.org/project/isaac-audio-sensors/3.0.0/) · [Release workflow](https://github.com/PatrizioAcquadro/isaac-audio-sensors/actions/runs/39832955999)
