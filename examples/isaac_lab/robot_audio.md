# Put microphones on a robot and compare two estimators

Start with the moving four-channel rover. Its first active read prints the
channel levels, the SDK's bearing and the independent beam scan. Then change
one option to use a rotating stereo head. Both use the same generated probe,
recorder, learning step and replay script.

## Install the matching build

Use a fresh directory on Linux x86-64. The **development wheel** and published
3.0.0 have the same version. Use the local file from the bundle or build from
the matching checkout. The scripts live alongside the wheel.

From a checkout, create a new working directory with these commands. **Skip
this block if you unpacked the bundle** and start in its top directory.

```bash
run=$(mktemp -d)
python3.12 -m pip wheel --no-deps -w "$run/dist" .
mkdir -p "$run/examples"
cp -R examples/isaac_lab "$run/examples/"
cd "$run"
```

For standalone replay, use a new environment outside Isaac.
On a minimal Ubuntu installation, see the [venv fallback](../../knowledge/wiki/topics/getting-started.md#python-312-on-a-minimal-ubuntu-host)
if Python lacks `ensurepip`. The base wheel
runs the scan and reads the saved SDK results. The room extra also allows
recomputing the built-in quad localizer with `--core`.

```bash
unset PYTHONPATH
wheel="$PWD/dist/isaac_audio_sensors-3.0.0-py3-none-any.whl"
ex="$PWD/examples/isaac_lab"
python3.12 -m venv replay-env
py="$PWD/replay-env/bin/python"
"$py" -m pip install "${wheel}[room]"
"$py" -m pip check
# The bundle includes two standalone sessions. With a checkout, capture below first.
if [ -d samples ]; then
  "$py" "$ex/replay_robot_audio.py" samples/rover --index 24 --core
  "$py" "$ex/replay_robot_audio.py" samples/turret --index 24 --core
fi
```

## Capture a moving array on CUDA

Use a working Isaac Lab launcher with Kit, Newton, RTX cameras, a CUDA GPU
and writable runtime caches. Tested with Lab 3 revision 67fe128, Sim 6.2
and Python 3.12. Replace `isaaclab` with your `isaaclab.sh` path if needed.
An SSH job needs the same Kit license configuration as your interactive
session. A prompt without input can stop Kit with exit code zero. Check
for `SUMMARY` and a nonempty sync file before replay. First-use shader
compilation can take several minutes.

Check that the command below prints `True`. Stage just the missing audio
modules and SDK in a new directory using the same Python ABI.

```bash
isaaclab -p -c 'import numpy, scipy, torch, click, cffi, pycparser, typing_extensions; print(torch.cuda.is_available())'
deps=$(mktemp -d "$PWD/deps-XXXXXXXX")
"$py" -m pip install --no-deps --only-binary=:all: --target "$deps" \
  "$wheel" auditok==0.5.2 nara-wpe==0.0.11 pyroomacoustics==0.10.1 soundfile==0.14.0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
PYTHONPATH="$deps" isaaclab -p "$ex/robot_audio.py" rover
"$py" "$ex/replay_robot_audio.py" rover --index 24 --score --core
PYTHONPATH="$deps" isaaclab -p "$ex/robot_audio.py" turret --mount turret
"$py" "$ex/replay_robot_audio.py" turret --index 24 --score --core
```

Use new output names for each run. Check that `DEVICE` names CUDA and the
package in `$deps`. The script creates the probe under the writable working
directory because Isaac resolves the asset relative to it. No asset service
or recorded speech is needed.

Expect `FIRST` near tick 32 (0.533 simulated seconds), then 120 records per
row, 40 shared images and a finite loss. At row 0, index 24, the analytic
rover gave 355° from Lab and 357° from the scan. The head gave roughly
324° and 216° from Lab as two alternatives for **one** event. An empty
selected bearing is correct. Numerical results can vary with the runtime.
Use the field masks even for a value of zero.

## Change one thing at a time

| Setting | Rover | Turret |
| --- | --- | --- |
| Rigid robot mount | Chassis root translates at 0.12 m/s and turns | Named Head body turns in place |
| Local translation in meters, yaw | (0.10, 0, 0.15), 0° | (0, 0, 0.12), 30° |
| Array and emitter height | 0.34 m | 0.97 m |
| Layout and channel order | `quad_cross`, front, right, rear, left | `stereo_y`, left, right |
| Microphone offsets | 8 cm from center along ±X and ±Y | ±8 cm along Y |
| Scan context at 16 kHz | 3,200 samples | 4,000 samples |

**Your robot.** In [robot_scene.py](robot_scene.py), replace the procedural
scene and scripted drive with your assets and controller. Set the sensor
parent path, `robot_entity_name`, body name (or `None` for the root), offset
and rotation in `bind`. Create the assets before the sensor, bind before
reset, and access data after initialization. These Lab 3 world pose views
use XYZW. The SDK reads bearings from +X toward +Y, in the array frame.
Check the sign with a known off-axis source when converting robot axes.

For a measured array set `microphone_layout=None` and pass an ordered tuple
of `MicrophoneSpec(mic_id=..., relative_position_m=...)` to `EntityBindingCfg`.
Verify channel order, baseline lengths, sensitivity, orientation and clock
alignment. Recheck the activity threshold for the new signal levels.
Both demos keep unity gain and the same threshold. The included scan
supports horizontal, noncollinear quads and horizontal pairs at 16 kHz.
It assumes 343 m/s and estimates azimuth only. Stereo cannot select between
mirror rays from time delay alone. Adapt the input width and model for
other geometries. The live entity binding currently uses 16 kHz.

**Your model.** In [robot_audio.py](robot_audio.py), replace `scan.cuda(device)`
with a batched consumer. `interval.samples` has shape [3, channels, 534].
Take the valid prefix of each row. `context.samples` is a trailing snapshot
ending at the same sample. Use the channel order and positions returned by
`sensor.read_audio`. Mask invalid channels, track episode and discontinuity,
and wait for complete context. The recorder checks that every valid PCM
prefix equals what the reader supplied. Inspect the SDK's `sensor.data`
in parallel using observation, direction, candidate and confidence masks.

For offline inference use `SessionDataset.read_signal_block(item)`.
[beam_scan.py](beam_scan.py) implements a Core event localizer and an
explicit Torch consumer. The scan averages delay-and-sum power over a
frequency grid and returns one event at most. The SDK's experimental
adaptive localizer can return multiple events and use up to 1.6 s of
history. Both see the same received stream. Activity logic and use of history
can differ. A Python plugin does not automatically run in the CUDA sensor.

**A second propagation provider.** Keep the robot, source, motion and
perception settings fixed. Supply separate qualified Steam Audio and
specular builds from the matching checkout's
`knowledge/wiki/topics/geometry-acoustics.md`, under “Build the qualified
providers”. Use the native instructions and build tools included with your bundle. It excludes native libraries. Set `IAS_STEAM_LIBRARY`
to the absolute path of `libphonon.so` and `IAS_PRA_LIBRARY` to
`libias_specular.so`. Both are required even at reflection order zero.

```bash
for m in rover turret; do
  PYTHONPATH="$deps" isaaclab -p "$ex/robot_audio.py" "$m-native" --mount "$m" --provider native
  "$py" "$ex/replay_robot_audio.py" "$m-native" --against "$m" --core --score --index 24
done
```

The analytic path runs on CUDA. Geometry prepares a separate empty room
envelope per row and transfers native host audio to CUDA. Both paths have
direct visibility. Reflections, diffuse sound and diffraction are outside
this comparison. `--against` checks pose, geometry, sample clocks, resets
and masks before reporting waveform RMS difference. With `--score` it also
checks the source trajectory. Different propagation can produce different
PCM. Compare estimators **within** each recording.

## Read the outputs

- `row-0` through `row-2` are ordinary SDK sessions. Each has 64,000 samples
  per channel. Replay one directory on its own without `--score` or
  `--against`. Use `--index` to inspect a zero-based record after processing
  its causal history. `lab` is saved perception, `scan` is the replacement
  and `core` is an optional fresh SDK estimate using the example profile.
- `sync.jsonl` joins row, global 60 Hz tick, session index, episode, local
  half-open sample range, scan readiness and output. Every second tick
  produces a 30 Hz interval of 533 or 534 samples. Every sixth tick has a
  shared `rgb-NNN.npy` image (480 × 640 × 3, uint8). Other RGB IDs are null.
  Use `frame.array_pose` at the acquisition time, separate from the quantized
  sample end. The global tick continues when the row clock restarts.
- At one second row 1 starts a new audio episode while row 2's speaker
  moves. Row 0 continues. A small CUDA linear model predicts the next
  10 Hz log microphone levels from the previous read. It excludes warm-up
  and reset crossings. Only measured levels and masks enter the update.
  This demonstrates batching and state management. It does not measure
  navigation or policy success.
- `reference.jsonl` is optional scoring data. No estimator or learner takes
  speaker coordinates as input. `--score` compares the nearest ray with the
  horizontal source direction at the acquisition endpoint on shared
  single-event windows only. This metric cannot resolve stereo ambiguity.
  Read active, multiple-event, truncation and live scan difference counts
  alongside it. A disagreement can reflect an FFT tie. Inspect the affected
  interval before attributing it to acquisition.
