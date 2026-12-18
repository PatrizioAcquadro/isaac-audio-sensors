# Validation and Release

## Test lanes

| Command | What it checks |
| --- | --- |
| `make check` | Version synchronization, Ruff, diff whitespace, then unit/contract, integration, and release tests. Runs in the host development environment. |
| `make test` | Core behavior and public contracts. |
| `make test-integration` | CLI, recording, codecs, analytic acoustics, and host-side Kit workflows. |
| `make test-release` | Python and Kit artifact contracts, versioning, documentation links, and content policy. |
| `make test-isaac` | USD, native-provider, and CUDA parity and isolation tests through the configured Isaac launcher. |
| `make smoke-optional` | Execution with installed room-acoustics and audio codec dependencies. |

The GitHub host matrix covers Python 3.10–3.12. The Python 3.12 room/FLAC job runs the unit, contract and integration suites with optional dependencies installed, followed by the audio smoke test. This covers optional cases that the base environment skips.

## Focused checks

Use `make validate-config` for the example TOML and `make validate-fixture` for the committed recording. `make export-schema` writes the three public schemas to `build/schemas/` by default. `make lint` runs Ruff.

`make clean` removes Python build intermediates, exported schemas in `build/schemas/`, test and lint caches, and coverage output. It preserves `dist/`, native libraries, qualification inputs, reports and validation evidence. Use a separate clean checkout for `make release` when existing distributions must be preserved.

## Live runtime gates

Run from the checkout root, outside unrelated virtual environments. First
[stage the audio dependencies](getting-started.md#isaac-runtime-and-development).
For the **source** Make targets below, set `export PYTHONPATH="$deps"`.
Make prepends the checkout source. For wheel tests, use the guide's direct
commands with only the isolated wheel target. If the
launcher is on your path, set `export ISAAC_LAB_PYTHON="isaaclab -p"` before
using Make. With a source installation, set `ISAAC_LAB_ROOT` to the directory
containing `isaaclab.sh` (default `~/IsaacLab`). For direct commands below and
in the experiment recipes, substitute your working launcher for `isaaclab -p`.

| Command | What it exercises |
| --- | --- |
| `make smoke-isaac-sim` | Stage discovery, transforms, sensors, diagnostics, and frame output. |
| `make smoke-isaac-lab` | Real Lab bindings, fixed-shape observations, per-environment reset, and CUDA placement. |
| `make smoke-kit` | Extension Manager, configuration and attachment, instruments, OmniGraph, recording, screenshots, and shutdown. |

On a read-only Isaac installation, the Sim, Lab and Kit smokes and the rendered
performance benchmark use `ISAAC_SHARED_KIT_ROOT` when the launcher supplies
it. If needed, set it to a writable directory for Kit data, logs and shader
caches before launch. A CUDA device can be visible while RTX viewport creation
fails because Kit cannot initialize its shader cache.

For a custom `--out` with generated audio, put the report **inside the working directory** or one of its subdirectories. The smoke writes its signal files beside the report and records their paths relative to the working directory. The Kit application output root is a separate setting, `ISAAC_AUDIO_SENSORS_OUTPUT_ROOT`. For packaged validation use the extracted extension as the import source.

## Offline Kit archive

Use the ZIP from a [clean build](#build-and-audit) and matching checkout
tools. The package targets Kit 110.1 on Linux x86-64 with CPython 3.12.
Use a host with its own RTX support and installed Isaac extensions. These
commands turn off pip indexes and the tests disable Kit registry lookup.
They exercise local loading without installing packages into the host.

```bash
unset PYTHONPATH
mkdir -p build
trial=$(mktemp -d "$PWD/build/kit-XXXXXXXX")
ext="$trial/isaac_audio_sensors.omni"
unzip -q dist/PatrizioAcquadro-isaac-audio-sensors-linux-x86_64-v3.0.0.zip -d "$ext"
export ISAAC_AUDIO_SENSORS_OUTPUT_ROOT="$trial/output"
mkdir "$ISAAC_AUDIO_SENSORS_OUTPUT_ROOT"
export PIP_CONFIG_FILE=/dev/null PIP_NO_INDEX=1
isaaclab -p tools/smoke/kit_registration.py "$ext"
PYTHONPATH="$ext" isaaclab -p tools/smoke/live_omniverse_extension_ux.py \
  --extension-path "$ext" --require-screenshot --out "$trial/ui/report.json"
unset PIP_NO_INDEX PIP_CONFIG_FILE ISAAC_AUDIO_SENSORS_OUTPUT_ROOT
```

First check for a registered window action and its removal on shutdown.
Kit can report enabled after a Python startup failure. The second process
imports the extracted client directly for attachment, instruments, recording
and screenshots. Its room check creates a new tone source after the missing
object test and requires four finite, nonzero WAV peaks. The stereo device
mix and the separate FLAC recording fixture exercise different paths.
Inspect the report, dependency origins and exit status.
The archive includes SciPy, but a manager that already loaded host SciPy
can retain it. Neither check verifies Community Registry availability.

## Lab perception checks

For the checkout's [live waveform interface](isaac-lab-integration.md#received-audio-on-cuda),
run `examples/isaac_lab/live_waveform.py` with the CUDA launcher. Add
`--record build/my-session` with a new path and open it in the core environment
with `examples/isaac_lab/recording_session.py`. Check 40 consecutive four-channel
frames, including valid silence. The [loaded benchmark](../../../examples/isaac_lab/indoor_benchmark.md)
records continuous WAV separately. Compare public and disabled acquisition
on the same inputs and camera load. Inspect scheduled delay, lost ranges
and reset prefixes in addition to throughput. The [session measurements](../experiments/sdk-paper-runtime.md#faults-and-recording)
include the cost of shard rollover.

For a variable-width end-to-end check use a new destination under an
existing directory. Activate the installed SDK in each environment. In
the Lab command, keep the staged wheel dependencies on the launcher path.

```bash
out="$PWD/build/validation/stream-$(date +%s)"
PYTHONPATH="$deps" isaaclab -p examples/isaac_lab/streaming_session.py "$out"
python -I examples/isaac_lab/streaming_session.py "$out" --replay
```

Check for 120 frames split at a selective reset, 49 in the first episode
and 71 in the second. Each new episode starts with 266 samples. Verify
every valid range and the independent waveform reader. Run the recording
and fault tests with the optional audio dependencies for FLAC coverage.

```bash
python -m pytest -q tests/integration/test_async_recorder.py tests/integration/test_recording*.py
```

The [loaded trials](../experiments/sdk-paper-runtime.md#streaming-at-60-hz)
also measure RGB-D, shutdown time and the published prefix. Distinguish
queue acceptance, append completion, shard publication and a complete
session. Replay lost input only when the original data are available.

For tensor semantics, clocks and isolation, use `make test-isaac`. If
the launcher lacks pytest, stage it separately. On the Python 3.12 host
with packaging already installed, run from the checkout with the audio
target above and the [native paths](geometry-acoustics.md#build-the-qualified-providers)
exported for Geometry coverage.

```bash
testing=$(mktemp -d "$PWD/build/isaac-tests-XXXXXXXX")
python3.12 -m pip install --only-binary=:all: --no-deps --target "$testing" \
  pytest==8.4.2 iniconfig pluggy pygments
PYTHONPATH="$deps:$testing" make test-isaac ISAAC_LAB_PYTHON="isaaclab -p"
```

Review skips. The native tests use `IAS_STEAM_LIBRARY`, `IAS_PATHING_LIBRARY`
and `IAS_PRA_LIBRARY`. Keep the checkout examples available as test clients.
For a live check, `make smoke-isaac-lab` exercises 16 active environments by default.
Use `isaaclab -p tools/smoke/live_isaac_lab_audio_smoke.py --help` for layout,
source count, batch size and duration. With `--perf-substeps 6` each observation
covers six 60 Hz acquisition steps. The default uses one interval. Measure
profiling separately. `--perf-budget-ms` adds an optional time limit.

The nominal smoke requires 95% complete sets. `--perf-reference-check` instead
gates on scalar agreement on identical samples outside the timed region. It
still reports the nominal score. The smoke compares retained slots in order.
For offline replay, [lab_perception.py](../../../tools/validation/lab_perception.py)
matches directions one to one, maximizing matches within 20° before minimizing
total angular error. A 10⁻¹² degree allowance at the inclusive boundary
covers double-precision rotation and inverse cosine roundoff. Reported
angles are unchanged. Out-of-tolerance assignments still enter the percentile.
A truncated or unresolved event prevents a complete set even if all visible
rays match. Keep individual matches for source recall. The same rule applies
when rescoring saved rows with those fields.

For matched live listener trials, use the [offline comparison](../../../examples/isaac_lab/indoor_benchmark.md#compare-listener-signals-offline).
It shares the indoor tensor checks, validates clock ranges and reopens each
requested recording. It does not assign a timing or acoustic verdict.

Both smoke and offline perception checks require matching activity, at least 97% count agreement and a
95th-percentile difference of at most 5°. Without any measured pairs the
report records `direction_pairs=0` and a null percentile. Directional parity
then fails even when both lanes agree on silence. Successful parity can
preserve the same acoustic errors in both implementations.

With the local [stationary recordings](../experiments/lab-perception-runtime.md),
the `room` extra and the SDK on the launcher path, run from the checkout root.
These recordings are separate from the public example.

```bash
inputs=local/lab/received_stationary
out=build/validation/perception
export PYTHONPATH="$PWD/src:$PYTHONPATH"
isaaclab -p tools/validation/lab_perception.py --inputs-dir "$inputs" \
  --include-rows --out "$out/paired.json"
python tools/validation/lab_perception.py --inputs-dir "$inputs" \
  --rescore-report "$out/paired.json" --out "$out/rescored.json"
```

Choose a fresh output directory. Rescoring requires complete rows aligned to 100 ms
endpoints and the original input archives. It tolerates floating-point
roundoff and rejects offsets of one sample or more. It recomputes quality, activity, counts,
direction errors and the verdict without new inference. Both commands return
a nonzero exit status for failed parity. Use `--layouts` and `--input-glob`
with `{layout}` to select inputs. Inspect active-only sets, misses, extras,
ambiguity, truncation, warm-up and ±3 dB reference sensitivity. The [onset analysis](../experiments/consumer-audio-operating-envelope.md) uses 100 ms
bins. Its clock differs from replay computation and wall-clock delivery.

## Indoor benchmark

The [moving array example](../../../examples/isaac_lab/indoor_benchmark.md)
generates a deterministic test signal and measures loaded delivery and direction
quality together. The live runner checks the selected SDK import, usable RGB-D
frames and the process in GPU samples. Its report separates startup, paced
capture, file export and reset. Check the report even when Kit exits normally.

For the [pre-3E measurements](../experiments/sdk-paper-runtime.md#before-phase-3e),
report the motion-driver revision, yaw input, thread affinity, temporary
spool and garbage collection schedule along with the actual import path.
Use identical driver precision in both arms. Keep failed launches in the
attempt count and distinguish full tick, completed SDK delivery and
submission costs. Check pose tolerances before scoring. For compensated
inference retain the receiver quaternion trace and compare like batch sizes.

After the native reference pass, use `indoor_runtime_quality.py --replay` with
the saved directory and the SDK's `room` extra. Replay verifies the recorded
clocks, mixture, planar masks and deterministic reset prefix before comparing
scalar directions to saved CUDA results. These checks apply to this benchmark's
planar array and deterministic inputs. They do not define a general recording
format. See [[topics/public-contracts-and-recording|Recording contracts]] for
the SDK session API.

For paired offline WAVs, use the [[experiments/sdk-paper-acoustics|acoustic validation guide]] and its synthetic fixture. Its 50 ms historical detector
is separate from the live 100 ms observation cadence. The indoor scorer also
exposes `direct_pcm` for level controls without writing to a saved run.

## Version Authority

`pyproject.toml` is authoritative for the package version.

The version gate synchronizes the package `__version__`, Kit manifest, root README, canonical wiki status, root changelog, and extension-specific changelog.

The frame, dataset-manifest, and calibration-profile schema versions remain independent from the package version.

## Build and Audit

Use a disposable clone of the committed revision. **Release clears
`dist/`**. Keep previous artifacts elsewhere. In the clone with a fresh
Python 3.12 environment and `.[dev,room]` installed, run

```bash
mkdir -p build
locked=$(mktemp -d "$PWD/build/locked-XXXXXXXX")
python -m pip download --require-hashes --only-binary=:all: --no-deps \
  --dest "$locked" -r tools/release/kit_dependencies.lock
make check smoke-optional
make release WHEELHOUSE="$locked"
sha256sum dist/*
```

The `dev` extra installs the build frontend, Setuptools 77 or newer, and wheel, matching the default non-isolated source/wheel build and its PEP 639 license metadata.

`make release WHEELHOUSE=<path>` runs one preflight for version synchronization, clean Git source, and the locked wheelhouse before clearing `dist/`. It builds the source distribution, builds the universal wheel from that source distribution, creates the self-contained Kit ZIP, and requires those exact synchronized filenames as the complete flat outbox. It never publishes, tags, or pushes.

The source-distribution audit requires safe tar paths, exact source and generated-metadata inventories, matching root files, package metadata, licenses, console entry point, and README description. It rejects repository-only and project-specific content. The wheel audit derives the complete package and schema inventory from the maintained source tree, then installs the exact wheel without dependency downloads or checkout import paths and verifies the import, CLI, schemas, exact Core requirements, and `room` metadata.

On minimal Python installations without `ensurepip`, run the audit with
a host pip that supports `--python`. The host installer targets a fresh
virtual environment with the index disabled. The import and CLI probes run
inside that environment. See [minimal Ubuntu setup](getting-started.md#python-312-on-a-minimal-ubuntu-host).

The Kit build creates `PatrizioAcquadro-isaac-audio-sensors-linux-x86_64-v<version>.zip`. The explicit wheelhouse must match the hashes and exact eight-distribution inventory in `tools/release/kit_dependencies.lock`: Auditok, NARA-WPE, Click, `pyroomacoustics`, SciPy, SoundFile, CFFI, and pycparser. Acquisition verifies hashes while downloading; the preflight, builder, and post-build audit independently validate their input or artifact boundary.

Temporary staging contains the direct Python package, Kit configuration/resources/docs/entrypoint, licenses, and the locked Auditok/room/FLAC dependencies under `isaac_audio_sensors/_bundled`. The audit derives the complete first-party inventory from source, reconstructs the complete bundled inventory from the eight hash-locked wheels, and compares both file-for-file. It also verifies Auditok's module, metadata, and MIT license; required native libraries; no bundled NumPy or `typing_extensions`; and no retired release surface.

The shared policy rejects first-party tests, tools, scripts, local datasets, evidence, outputs, phase paths/content, downstream project identifiers, and absolute workstation paths. Bundled third-party content receives safe-path and dedicated dependency/license audits instead of project-semantic filtering.

## Release Checklist

Run `make check` and `make release WHEELHOUSE=<path>`. Add the runtime gates appropriate to changed behavior, regenerate schemas when contracts change, update `CHANGELOG.md`, and inspect all three artifacts before publication. Preserve installed native providers and local evidence; a whole-build cleanup is unnecessary.

Builds must originate from one clean committed tree; do not publish, tag, or push based on uncommitted artifacts or skipped required lanes.

Publishing a matching non-prerelease GitHub release builds and audits all three artifacts, runs `twine check` once, and transfers only the immutable sdist and wheel artifact to a protected PyPI upload job with `id-token: write`. One post-publication matrix verifies base installations on Python 3.10–3.12 and the Python 3.12 `room`/FLAC path.

After publication, verify the remote tag and immutable GitHub asset against the release commit and digest. Verify the PyPI JSON and Integrity APIs expose only the expected sdist and wheel with provenance, then repeat base and optional-extra installation checks from the public index. Community Registry closeout additionally requires discovery, installation, enable/disable, and launch from the registry; a valid GitHub release is only the crawler input, not proof of registry publication.

Before closeout, extract the ZIP into an `isaac_audio_sensors.omni` directory so Extension Manager resolves its identifier. Run the packaged Kit smoke with offline pip settings, no checkout package path, and a precreated `ISAAC_AUDIO_SENSORS_OUTPUT_ROOT`. Use the working-directory layout in the live runtime instructions above. Verify Extension Manager enable/disable, first-party and bundled origins, Kit-owned NumPy and `typing_extensions`, fixed-threshold Auditok detection, room waveform, FLAC, and shutdown.

## Interpretation

Passing software gates establishes the implemented contract within their environments; it does not establish physical acoustic fidelity, hardware calibration, downstream policy quality, or sim-to-real behavior.

Current verified results and exact limitations belong in [[status|Current Status]], while release chronology belongs in the root `CHANGELOG.md`.


## Native scene gate

`tests/isaac/test_acoustic_scene.py` uses real USD. Native cases additionally
require the local qualified Steam binary and skip explicitly if it is absent.
The live GPU/panel gate is:

```bash
PYTHONPATH="src:tools/smoke:exts/isaac_audio_sensors.omni:$deps" CUDA_VISIBLE_DEVICES=0 \
  isaaclab -p tools/smoke/live_acoustic_scene.py \
  --library "$IAS_STEAM_LIBRARY" \
  --out build/validation/r10/scene
```

Use the [isolated launcher target](getting-started.md#isaac-runtime-and-development)
for `$deps`. Keep Isaac's native packages and CUDA PyTorch authoritative.
Check both the exit status and `result.json`. A failed provider verification
reports the panel error and exits with a failure code.
The gate compares native exported coordinates, exercises PhysX poses without
USD writes, tests shared Kit edits and Undo/Redo, and captures the actual panel.
It does not qualify propagation PCM or perceptual accuracy.

## Geometry operating gate

The optional native libraries are external dependencies of both Python and Kit
artifacts. Building a Kit ZIP does not bundle or qualify them. Keep the pinned
recipes and ABI checks in [[topics/geometry-acoustics|Geometry Acoustics]].

Pass `--geometry-library <qualified-libias_pathing.so>` and
`--specular-library <qualified-libias_specular.so>` to the maintained Sim and Kit
smokes. The Kit gate additionally exercises prepared scene → configured sensor →
observed instruments, combined NLOS/diffuse, closed/open/closed screen motion,
source-stop/tail, widget recreation, configuration failure and stage replacement.
Use `--require-screenshot` for the actual UI gate. The same options apply when
running from the extracted archive; package/dependency origin checks must pass.

For bounded Lab cost, use the same library arguments with `--geometry-screen`
(base) or `--geometry-combined`, `--perf-envs 1` or `2`,
`--perf-steps 30 --perf-sources 1 --perf-reference-check --perf-reference-steps 2`.
GPU access is required. Acquisition/perception timing is separate from lazy native
warm-up, preparation and reset; host RSS and CUDA allocator peaks have distinct
scopes. [[experiments/geometry-acoustics-admission#08.3 operating runtime and cost (2026-09-19)|The operating results]]
own measured costs and limitations. There is no real-time threshold or inference
to complex rooms, large batches or physical transfer.

The Lab smoke reports two independent comparisons. `entity_reference_parity`
compares scalar and CUDA perception on identical microphone samples.
`entity_quality` compares a snapshot of observed directions with the directions
from the array to the emitters. For the one- and two-source fixtures, a complete
set requires the correct count and a distinct estimate within 20° of each
source. The nearest-direction percentile alone cannot establish this.

Earlier screen runs measured direction from the world origin and could count
one estimate for two nearby emitters. Discard those screen accuracy scores
when comparing profiles. The recorded samples, timings and same-signal parity
measurements remain independent of this scoring change.
