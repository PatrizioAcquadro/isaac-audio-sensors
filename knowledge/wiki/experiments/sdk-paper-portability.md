# SDK paper — Two robot mounts and interchangeable perception

December 15, 2026. [Paper 4E and 4G](../decisions/publication-roadmap.md#phase-4-make-the-sdk-portable-and-dependable)
worked on one prepared workstation. The [runnable guide](../../../examples/isaac_lab/robot_audio.md)
starts with a moving quad, changes the robot and layout, then replaces the
provider. It includes the model input, exact commands and expected results.
The two estimators agreed on activity in this short probe. The built-in
estimator gave lower median directional error on common single-event windows
but sometimes returned extra events. The scan can only return one.

## First use and repairs

The starting checkout was clean at `565fdd7`, including streaming and
motion work. The installed pre-3E wheel from `58f4b96` reproduced all 40
[4D control frames](sdk-paper-runtime.md#clean-installation-on-december-15)
including channel masks, samples and observations. Its simple four-channel
demo first gave nonzero RMS at sample 9,600 and a bearing at 12,800, about
7 s after launch by whole-second logging. It had no robot or camera workload.

The first real robot did not reach a usable output. These issues mattered
when moving from a tensor demo to a Lab scene.

| Where it stopped | What changed |
| --- | --- |
| The binding read state before physics initialization and expected legacy tensors. Manually matched paths also failed to select the Newton clones. | Use an InteractiveScene, bind after creating the assets, resolve deferred Lab 3 pose views at initialization and explicitly select XYZW. Record the actual array pose at acquisition. |
| The shared camera counter advanced with empty or unusable views. | Author the camera overhead, disable per-environment RTX partitioning for this shared view and check image contents. |
| Canonical recording rejected the rotating mount. | Preserve already normalized quaternions through repeated reads. Keep the exact trace check. |
| Standalone clients had to reconstruct signal metadata by hand. | [SessionDataset.read_signal_block](../topics/public-contracts-and-recording.md) restores channel-first float PCM, local geometry, masks, clock and breaks without labels. |
| The screen harness required output below its working directory. A staging command looked in the wrong wheel directory. | Launch from the evidence root and use the absolute candidate wheel. Keep both failed attempts. |

The first successful rigid-body prototype took 53.5 s through exit, including
18.8 s for solver initialization. Subsequent runs used warm simulator caches.
The SDK and audio modules were installed afresh. The simulator, CUDA stack
and [qualified native libraries](../topics/geometry-acoustics.md#build-the-qualified-providers)
were already present. No installation measurement includes downloading or
building those dependencies.

## What the clocks measure

eLab1, Linux x86-64, Python 3.12, Sim 6.2.0, Lab 3 revision `67fe128`,
Newton, RTX 4090. A base virtual environment plus staged Lab modules took
3.35 s from local wheels. Repeating from the extracted bundle took 5.37 s
for a fresh room environment including dependency checks, then 1.95 s to
finish the first standalone rover replay. The second sample and staging
brought the total to 8.62 s. Standalone replay ran the NumPy Core path
without Torch or Isaac.

`FIRST` measures wall time from script entry through usable row-0 RMS and
both estimators, including simulator launch inside Python. Every run first
returned both directions or candidate pairs at tick 32, 0.533 simulated
seconds. The two times below are separate installations, in run order.
The remaining figures use the extracted ZIP run.

| Robot and provider | First output (s) | Sensor time (s) | Aggregate row intervals/s of sensor work | Learner (ms) | Loop (s) | Sim s/s per row / aggregate | Launch to exit (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rover, analytic | 12.22 / 12.00 | 1.33 | 270 | 38 | 3.05 | 1.31 / 3.94 | 14.91 |
| Rover, native | 12.99 / 12.94 | 1.72 | 209 | 39 | 3.46 | 1.16 / 3.47 | 16.24 |
| Head, analytic | 11.61 / 11.61 | 1.24 | 289 | 67 | 2.97 | 1.35 / 4.04 | 14.34 |
| Head, native | 12.51 / 12.58 | 1.53 | 235 | 66 | 3.30 | 1.21 / 3.63 | 15.56 |

The sensor timer includes acquisition, built-in perception, CUDA waveform
reads and synchronization across three rows. The learner timer includes
masked prediction, loss and SGD. The loop also includes simulation, shared
RGB, the external CUDA scan, host checks, writes and background submission.
Recorder close and launch are outside the loop. Each row simulates 4 s.
These are small synchronized examples with no sustained deadline claim.

## Keep acquisition fixed when changing models

The robots are procedural rigid mounts with scripted motion. The rover
translates and yaws. The head yaws above a pedestal. Both use 16 kHz, a
generated two-burst probe, unity gain and a direct line of sight at array
height. Each analytic CUDA run has a native host Geometry counterpart
feeding the same CUDA perception. Native uses a separate USD envelope per
row and reflection order zero. Neither trial models body scattering.

Within each mount, source coordinates, acquisition poses, layouts, sample
ranges, clocks, discontinuities and validity and clipping flags matched
across providers. The RMS waveform difference was 0.000779 on the rover
and 0.000601 on the head in unit digital amplitude, including silence.
This checks interchangeability. It does not calibrate either propagation
model. Cross-layout comparison was rejected.

Within each recording, the live reader prefix matched the submitted PCM
exactly. Both offline models used the same restored block. The independent
scan uses a horizontal delay-and-sum grid, 200 ms on the quad and 250 ms
on stereo. It gates the current interval at −60 dBFS. The experimental
[adaptive SDK profile](../topics/direction-estimation.md#adaptive-localization)
uses its own detector and history. Neither used pose compensation, source
coordinates or identity. Only the scorer reads separate speaker references.

| Recording | Shared single-event windows | Additional SDK events | SDK error p50 / p95 (°) | Scan error p50 / p95 (°) |
| --- | ---: | ---: | ---: | ---: |
| Rover, analytic | 204 | 12 | 1.26 / 3.67 | 1.75 / 4.25 |
| Rover, native | 189 | 27 | 0.94 / 2.53 | 1.60 / 4.03 |
| Head, analytic | 216 | 0 | 0.92 / 1.96 | 2.06 / 4.72 |
| Head, native | 216 | 0 | 0.84 / 1.55 | 1.94 / 4.25 |

Each run had 216 active intervals and 144 without events in all three
outputs. These agreed with the emission schedule by interval start.
Errors use the nearest ray to the horizontal direction at the acquisition
endpoint only when every model returned exactly one directional event.
This excludes the extra-event intervals listed above. It measures neither
arrival-corrected latency nor complete-set accuracy. In all 432 active
stereo intervals both estimators retained two mirror candidates and left
the selected bearing absent. Lab's zero confidence was present. The scan
supplied no confidence. No events or candidates were truncated.

Across 1,440 intervals, the live CUDA scan and standalone NumPy scan had
zero activity or ray differences. Recomputed SDK Core counts matched Lab.
The maximum paired direction difference was below 0.00002°. Reinstalling
from the ZIP reproduced the exact PCM, frames, sync entries and reference
files. Repeated outputs are checks on the same development stimuli.

## Recording and learning checks

Each environment had 120 intervals of 533 or 534 samples, totaling
64,000 per channel. Every 60 Hz tick had a pose update. The 30 Hz records
use the acquisition pose and separate sample bounds. The shared 10 Hz
camera yielded 40 nonblank 640 × 480 RGB frames per run. The row-2
speaker moved at tick 61 and first appeared at the new location in
image 11 at tick 66. This validates the scripted join at camera cadence.
Physical exposure timing remains unmeasured.

Row 1 restarted its audio clock after 30 records during sound. The other
two rows continued. Suppressing both interventions left all 480 row-0
records identical in samples, observations and pose. The learning loader
matched the saved waveform and exposed no supervision by default. Changing
hidden record fields left the restored model input unchanged. Replay also
read the original 4D session and the 120-frame, 31,999-sample streaming
control without altering their clocks.

A CUDA linear predictor took consecutive measured log microphone levels
at 10 Hz, excluding reset crossings and incomplete contexts. Each rover
run made 38 updates from 112 pairs and each head run made 37 from 108.
Losses were finite. This provides no evidence of policy or hardware success.

## Retained failure and reproduction

The [reflective-screen control](sdk-paper-runtime.md#clean-installation-on-december-15)
again returned two estimates for one source in each environment.
**0/2 complete sets within 20°**, nearest-direction p95 20.17°. Agreement
on all four scalar/CUDA count checks did not fix accuracy. The original
and rerun remain separate from the direct-path comparisons. No reserved
evaluation inputs were used. [Phase 4H](sdk-paper-reproduction.md) subsequently repeated
the examples and this failure on a second machine. The evaluation freeze remains open.

- Use the [guide](../../../examples/isaac_lab/robot_audio.md) at `997bbab`
  and the SDK wheel built from `7a757e8`. All 195 packaged Python modules
  matched the installed Lab staging directory and source. The development
  3.0.0 wheel SHA-256 is
  `b3b7c9bf93a52631983eb5f4228aa5d4d4e4fa4c005522cbf6825a5cdc21c0b6`.
- `make check` passed 686 default, 456 integration and 56 release tests.
  The installed wheel passed 308 Isaac tests. The guide's optional native
  builds reused the previously qualified libraries on this host.
- Under `build/validation/sdk-4eg-20261215/`, use `robot-audio.zip`,
  `REPORT.md` (including the screen command), `timing.txt`,
  `bundle-compare.log`, `bundle-replay-*.log`, `audit-2.log`,
  `boundaries.log` and `screen-fixed/report.json`. The earlier pilot
  angular scores used independent denominators. Use the paired scores above.
- eLab3 verified 2,639 files in `audio-sdk-4eg-20261215-elab1`. Restoring
  156 files into a fresh eLab1 directory and replaying the analytic rover
  against native reproduced the same comparison report byte for byte.
  All worker files were retained.
