# Getting Started

## Choose the Runtime

Use a fresh environment with Python 3.10–3.12. Start with the smallest
install that covers your experiment.

| Goal | What to install | First check |
| --- | --- | --- |
| Free-field microphones, activity, session recording and replay | Base package with NumPy, Auditok and Tomli on 3.10 | [First CLI workflow](#first-cli-workflow) |
| Closed rooms, SRP, multisource WPE, file codecs and FLAC | `[room]` adds pyroomacoustics, SciPy, NARA-WPE and SoundFile | `python tools/smoke/optional_audio.py` in the matching checkout |
| Live Sim sensors and Lab observations | Existing Isaac launcher, compatible GPU and [staged audio modules](#isaac-runtime-and-development) | Lab RMS, bearings and saved frames |
| Kit UI | [Extracted Linux archive](validation-and-release.md#offline-kit-archive), Kit with Python 3.12, NumPy and typing extensions | Enable the extension and open its window |
| Prepared USD Geometry | [Separate qualified builds](geometry-acoustics.md#build-the-qualified-providers) and a USD runtime | Verify both provider paths before loading a scene |

For a complete robot example, use the [moving rover and stereo head
guide](../../../examples/isaac_lab/robot_audio.md). It covers a matching local
wheel, live and offline model inputs, selective resets, synchronized images
and a provider swap. Use the development build for both capture and replay.

## Install the Stable Package

Install the base package from PyPI in a fresh Python environment.

```bash
python -m pip install "isaac-audio-sensors==3.0.0"
```

Use `python -m pip install "isaac-audio-sensors[room]==3.0.0"` when room acoustics or planar DOA is required. Isaac runtimes and optional native Geometry providers remain separate installations.

Follow the [migration guide](../decisions/product-boundary-and-compatibility.md#consumer-readiness-migration) when upgrading from 2.0. Use the documentation at the release tag for older versions.

## Install the Checkout

The checkout and published release both say **3.0.0**. Use matching source
for the live reader, dependency diagnostics and new native builds. Examples
and validation tools live in the repository, outside the wheel. Start in a
fresh checkout. For just the first example, omit `[dev]`.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --editable ".[dev]"
```

For optional room processing, add the room extra.

```bash
python -m pip install --editable ".[room]"
```

For [a newly built wheel](validation-and-release.md#build-and-audit), start
another environment without an editable install or `PYTHONPATH`. Check the
source revision in the build checkout and verify the import location.

```bash
git rev-parse HEAD
wheel="$PWD/dist/isaac_audio_sensors-3.0.0-py3-none-any.whl"
sha256sum "$wheel"
python -m pip install "$wheel"
python -m pip check
python -c 'import isaac_audio_sensors as sdk; print(sdk.__file__)'
python -m isaac_audio_sensors capabilities
```

## Check dependencies

Run `python -m isaac_audio_sensors capabilities` in the interpreter that will
run the sensor. Add `--json` for scripts. Check each feature's status, origin
and error. A successful report can include unavailable features. L2 describes
the built-in propagation code. Check Auditok separately for activity detection.
The WPE check imports its NumPy functions and SciPy. It does not launch CUDA.
A Geometry session checks the external libraries against a specific scene.

## First CLI Workflow

Run these commands at the checkout root. The example uses free-field
propagation and needs only the base package.

```bash
config=examples/configs/isaac_audio_sensors_demo.toml
isaac-audio-sensors validate-config "$config"
isaac-audio-sensors simulate "$config" --array-id rig_front \
  --energy-threshold-dbfs -60 --out build/analytic_trace.json
isaac-audio-sensors export-schema --out build/audio_sensor_frame.v4.schema.json
```

Expect four valid channels at 48 kHz and nonzero levels. The selected
array sets the sample rate. Choose a threshold for the input signal.
The default detector requires 100 ms of activity, so an initial 50 ms
block can have no events. Add `--enable-doa` for [direction estimates](direction-estimation.md).
Use `--max-observations` to limit reported events after perception.

### Session commands

Use `isaac-audio-sensors dataset validate SESSION` to check a recording and
`dataset stats SESSION` to print counts. To preview an episode split, run

```bash
isaac-audio-sensors dataset split SESSION --kind tvt --ratios train=0.8,test=0.2 --seed 7 --out plan.json
```

Only the full `--apply` flag updates the session manifest. A `fit-holdout` plan
stays separate. For splits across acquisitions, see the
[learning dataset guide](public-contracts-and-recording.md).

The `guided run-headless` workflow requires an initialized Isaac Sim stage
and an exported Kit JSON configuration. See [headless recording](isaac-sim-and-kit.md#headless-recording)
before invoking it from a simulator process.

## Examples

From the checkout root, inspect the two possible bearings from a stereo delay.

```bash
python examples/core/two_mic_ambiguity.py
```

With the `room` extra installed, compare room propagation, overlapping signals and a turning array. The last two [direction examples](direction-estimation.md) require the post-release checkout.

```bash
python examples/core/room_acoustics_demo.py
python examples/core/overlapping_sources.py
python examples/core/dynamic_localization.py
```

To record generated signals, split acquisitions and collate a supervised NumPy batch, run

```bash
python examples/core/learning_samples.py
```

The Core examples use generated audio identifiers, write no persistent output, and require no private recordings. The learning example creates and removes temporary sessions. See [[topics/public-contracts-and-recording|Public Contracts and Recording]] for policy inputs, masks, and split identity requirements.

Isaac examples under `examples/isaac_sim/` and `examples/isaac_lab/` are concise recipes for initialized compatible runtimes. Use the [moving-array benchmark](../../../examples/isaac_lab/indoor_benchmark.md) for a timed indoor workload and offline replay.

## Python 3.12 on a minimal Ubuntu host

Check that `python3.12 -m venv` has its matching `python3.12-venv` package.
When `ensurepip` is missing and the system Python already has pip with
`--python` support, these commands create a fresh environment without
changing system packages. Substitute the environment path from your guide.

```bash
python3.12 -m venv --without-pip replay-env
python3.12 -m pip --python replay-env/bin/python install pip
replay-env/bin/python -m pip --version
```

## Isaac runtime and development

Start from the checkout root, outside activated environments. Use a working
`isaaclab -p` or substitute the path to `isaaclab.sh -p`. This recipe uses
Linux x86-64, Python 3.12 and an existing CUDA Sim/Lab environment with
NumPy, SciPy, Torch, Click, CFFI, pycparser and typing extensions. Check the
launcher first. For noninteractive SSH, check the launcher's usual Kit
license and writable cache configuration in the actual job shell. Interactive
shell exports may be absent. Kit can exit with status zero at an unanswered
license prompt. Verify the expected output files before proceeding.
Use a separate Python of the same ABI to stage just the audio
modules. Never add a full host environment to Isaac's import path.

```bash
unset PYTHONPATH
isaaclab -p -c 'import numpy, scipy, torch, click, cffi, pycparser, typing_extensions; print(torch.__version__, torch.cuda.is_available())'
mkdir -p build
deps=$(mktemp -d "$PWD/build/isaac-deps-XXXXXXXX")
python3.12 -m pip install --only-binary=:all: --no-deps --target "$deps" \
  auditok==0.5.2 nara-wpe==0.0.11 pyroomacoustics==0.10.1 soundfile==0.14.0
audio="$PWD/src:$deps"
```

For a fresh **wheel** instead of source, run the following two lines after
staging. Use the exact wheel from the matching clean build.

```bash
python3.12 -m pip install --no-deps --target "$deps" dist/isaac_audio_sensors-3.0.0-py3-none-any.whl
audio="$deps"
```

These targeted installs cover the SDK's runtime imports only. Use normal pip
dependency resolution for standalone Python. The following commands use
the matching checkout as a client. The Lab test checks CUDA masks and
selective reset. Pick a new recording directory on each run.

```bash
PYTHONPATH="$audio" isaaclab -p -m isaac_audio_sensors capabilities
PYTHONPATH="$audio" isaaclab -p tools/smoke/live_isaac_sim_audio_smoke.py --out build/sim/report.json
PYTHONPATH="$audio" isaaclab -p tools/smoke/live_isaac_lab_audio_smoke.py --out build/lab/report.json
PYTHONPATH="$audio" isaaclab -p examples/isaac_lab/live_waveform.py --record build/my-session
.venv/bin/python examples/isaac_lab/recording_session.py build/my-session
```

Expect 40 consecutive four-channel frames at 16 kHz, including valid quiet
intervals. See [runtime validation](validation-and-release.md#live-runtime-gates)
for working directories, caches and Kit.

## Recover a failed setup

- If `auditok` is missing or file decoding reports `soundfile`, check
  `capabilities` with the **same launcher and path**. Stage all four modules
  in a fresh target. A bare `src` directory cannot supply the dependencies.
- For an incompatible pyroomacoustics version, missing WPE functions or
  broken libsndfile, remove any shadowing path. In standalone Python run
  `python -m pip install "$wheel[room]"` for a local wheel or
  `python -m pip install -e ".[room]"` for source. Run `pip check` and
  the optional audio smoke again. Use a clean environment if system packages
  are leaking in. In Isaac, check the launcher prerequisites above.
- If CUDA is unavailable, fix the launcher and GPU access before running Lab.
  If Kit shows enabled with no window, check its startup log, extraction
  directory and duplicate SDK paths. Run the clean manager test separately.
- A native digest mismatch requires the matching [build recipe](geometry-acoustics.md#build-the-qualified-providers).
  The room extra alone cannot load Geometry.
