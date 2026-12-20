# Isaac Audio Sensors

[![CI](https://github.com/PatrizioAcquadro/isaac-audio-sensors/actions/workflows/ci.yml/badge.svg)](https://github.com/PatrizioAcquadro/isaac-audio-sensors/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/isaac-audio-sensors?color=76b900)](https://pypi.org/project/isaac-audio-sensors/)
[![Python](https://img.shields.io/pypi/pyversions/isaac-audio-sensors)](https://pypi.org/project/isaac-audio-sensors/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

**Isaac Audio Sensors** is an open-source robot audition SDK for Python,
Isaac Sim, Isaac Lab and NVIDIA Kit. Place microphones on a robot, simulate
the sound that reaches each channel and read the resulting waveforms,
activity and direction estimates.

[Website](https://isaac-audio.vercel.app) · [Documentation](knowledge/wiki/index.md) · [Results and limitations](knowledge/wiki/status.md) · [Get started](#quickstart) · [Demos](https://isaac-audio.vercel.app/demos/) · [Releases](https://github.com/PatrizioAcquadro/isaac-audio-sensors/releases)

[![Simulated robot between a fan and compressor, with received microphone levels and two estimated sound directions](https://isaac-audio.vercel.app/media/multiple.webp)](https://isaac-audio.vercel.app/media/introduction.mp4)

**[▶ Watch the 60-second project film](https://isaac-audio.vercel.app/media/introduction.mp4)** — off-camera events, moving sources, occlusion, overlapping sounds, and acoustic materials. Six controlled simulation demonstrations with received microphone audio. [Full demos and model boundaries](https://isaac-audio.vercel.app/demos/) · [Media credits](https://isaac-audio.vercel.app/credits/).

## How it works

```text
Scene + microphone array → Propagation → Multichannel audio → Perception → Observations
                                                 │                              │
                                                 └──── Recording and replay ────┘
```

Start with analytic propagation or prepare a USD scene for
[native acoustics](knowledge/wiki/topics/geometry-acoustics.md).
Perception uses the microphone mixture and array geometry. A separate
supervision path lets you train or score a model without exposing source
identities and simulator truth to the policy.

## Quickstart

Use Python 3.10 or newer. The first example runs without Isaac or a GPU.
Clone the repository for the example configuration and run the commands
from the checkout.

```bash
git clone https://github.com/PatrizioAcquadro/isaac-audio-sensors.git
cd isaac-audio-sensors
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --editable .

isaac-audio-sensors capabilities
isaac-audio-sensors validate-config examples/configs/isaac_audio_sensors_demo.toml
isaac-audio-sensors simulate examples/configs/isaac_audio_sensors_demo.toml \
  --backend analytic_acoustics --array-id rig_front --energy-threshold-dbfs -60
```

Look for four valid channels at 48 kHz with nonzero levels. The threshold
is specific to this example. A detector can report no events during warm-up.
Run `python examples/core/learning_samples.py` to record, split and replay
generated audio. [Getting started](knowledge/wiki/topics/getting-started.md)
covers room acoustics, direction estimation, CLI options and Isaac setup.

### Install a release

Current source version: `3.0.0`. The [published tag](https://github.com/PatrizioAcquadro/isaac-audio-sensors/tree/v3.0.0)
and the checkout share this version number. Use the checkout for independent
CUDA waveform readers and the latest localization profiles. See
[distribution status](knowledge/wiki/status.md#distribution) and the
[v3 migration guide](knowledge/wiki/decisions/product-boundary-and-compatibility.md#consumer-readiness-migration).

Install the published SDK with `python -m pip install "isaac-audio-sensors==3.0.0"`.
See [installation options](knowledge/wiki/topics/getting-started.md#install-the-stable-package)
for closed rooms, planar direction estimation and FLAC.

## Choose your workflow

| Workflow | Use it for | Start here |
| --- | --- | --- |
| **Python / CLI** | Configuration, analytic simulation, perception, recording, and replay without a simulator | [Core examples](examples/core) · [Setup guide](knowledge/wiki/topics/getting-started.md) |
| **Isaac Sim** | Live USD scenes, moving sources, and robot-mounted arrays | [Scene binding recipe](examples/isaac_sim/live_audio_lab.py) · [Sim guide](knowledge/wiki/topics/isaac-sim-and-kit.md) |
| **Isaac Lab** | CUDA waveforms and masked observations for learning | [Live PCM example](examples/isaac_lab/live_waveform.py) · [Observation recipe](examples/isaac_lab/isaac_lab_audio_observation.py) · [Lab guide](knowledge/wiki/topics/isaac-lab-integration.md) |
| **Kit extension** | Interactive scene authoring, monitoring, recording, and export | [Extension setup](knowledge/wiki/topics/isaac-sim-and-kit.md) · [Release archive](https://github.com/PatrizioAcquadro/isaac-audio-sensors/releases/tag/v3.0.0) |

Isaac Sim, Isaac Lab, Kit, CUDA, and Torch are user-managed runtime dependencies. The Python core imports without them. The packaged Kit extension targets **Linux x86_64, Kit 110.1, and Python 3.12** and includes its audio dependencies. Native Geometry providers require [separate setup](knowledge/wiki/topics/geometry-acoustics.md).

[Stage the audio dependencies](knowledge/wiki/topics/getting-started.md#isaac-runtime-and-development)
before running live examples. Then try [recording and replay with independent readers](knowledge/wiki/topics/validation-and-release.md#lab-perception-checks),
[replacing the estimator on two robots](examples/isaac_lab/robot_audio.md)
or [selecting camera regions from sound](examples/isaac_lab/look_at_sound.md).

### Build a physical test rig

The [ZED 2i and ReSpeaker XVF3800 mount](https://github.com/PatrizioAcquadro/zed-respeaker-mount)
includes eight printable parts, STEP models, a hardware list and assembly
instructions. Check the camera shelf fit before mounting the sensors. The
[XVF3800 profile](examples/calibration/respeaker_xvf3800_nominal.v1.json)
uses nominal geometry. Measure and calibrate your own assembly before comparing
recordings with simulation.

## Validation and scope

The [project status](knowledge/wiki/status.md) summarizes measured accuracy,
delivery deadlines, physical comparisons and open issues. The
[technical wiki](knowledge/wiki/index.md) links the architecture, interfaces,
experiments and decisions behind those results. The demonstrations illustrate
sensing workflows. Physical calibration and learned task performance require
separate evidence.

## Development and contributions

Bug reports, focused fixes, and reusable examples are welcome. [Open an issue](https://github.com/PatrizioAcquadro/isaac-audio-sensors/issues) with the SDK/runtime versions, a minimal configuration, the expected behavior, and the actual output. Use issues for setup questions and feature proposals after checking existing reports.

From a source checkout, install development dependencies and run the host checks.

```bash
python -m pip install --editable ".[dev]"
make check
```

`make check` runs version synchronization, Ruff, whitespace checks, and unit, contract, integration, and release tests. For live Isaac and GPU checks, follow the [validation guide](knowledge/wiki/topics/validation-and-release.md).

Keep changes focused, preserve lazy optional dependencies and public contracts, and update the affected canonical documentation when behavior changes. Add tests for meaningful behavior. In a pull request, explain the problem, the resulting behavior, and what you validated. Keep private recordings, generated evidence, and robot-specific policies outside the public package.

For security concerns, contact the [maintainer](https://github.com/PatrizioAcquadro) privately. Keep vulnerability details, credentials, and private recordings out of public issues.

## License and credits

Licensed under [Apache 2.0](LICENSE). See [NOTICE](NOTICE) for third-party notices and [media credits](https://isaac-audio.vercel.app/credits/) for the demonstration assets and their licenses.
