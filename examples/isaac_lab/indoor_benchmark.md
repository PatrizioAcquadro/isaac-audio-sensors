# Moving indoor array benchmark

Use this development probe to measure direction accuracy and delivery on the
same audio. It uses two noise bursts, silence and a level change. Speech needs
a separate run with a licensed mono WAV and a new output directory. Keep future
evaluation clips and placements separate.

For a recorded 10 Hz trial or four moving listeners, start with the
[measured configurations on two hosts](../../knowledge/wiki/experiments/sdk-paper-operating-limits.md).
The guide includes scheduled delivery, completion through WAV append,
offline signal comparison and limits on the speech results.

## Start with a saved run

Run commands from the source checkout on Linux. A completed run directory
contains `report.json`, `received-reference.npz`, `received-pcm.npz`,
`observations.npz`, `reset-pcm.npz` and `reset-observations.npz`. Keep them
together. No simulator, GPU, native libraries or original absolute paths are
needed for this step. Use the benchmark tools from this checkout for both SDKs.

```bash
export B=build/indoor-dev
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3.12 -m venv "$B/offline"
py="$B/offline/bin/python"
"$py" -m pip install 'isaac-audio-sensors[room]==3.0.0' \
  numpy==2.4.6 scipy==1.17.0 auditok==0.5.2 pyroomacoustics==0.10.1
# Set run to an existing directory, or acquire one below.
run="$B/v3-15"
PYTHONPATH="$PWD" "$py" tools/validation/indoor_runtime_quality.py \
  --run "$run" --replay > "$run.replay.json"
```

For checkout replay, use `PYTHONPATH="$PWD/src:$PWD"`. The wheel and development
tree both say 3.0.0. Identify them by the actual import location, wheel hash and
source revision. The report's branch and commit describe the runner checkout.
They are null for an extracted source archive or when Git is unavailable.
Record the wheel identity separately, including when using `--sdk-root`.
The replay checks PCM against the scoring archive, array order,
60 Hz ticks, 10 Hz readouts, planar masks, returned bearings and the reset
prefix. It repeats scalar inference on the mixture, compares it to saved CUDA
observations and recalculates quality. Timing comes from the live report.
A discrepancy above 0.1° or a count/activity difference is listed separately
from the 20° accuracy test.

## Acquire a new run

Use a fresh relative directory below the checkout. The pilot used Isaac Sim
6.2.0, Isaac Lab with its Python 3.12 launcher, CUDA and one available RTX GPU.
Use a writable Kit cache. Honor the host scheduler and GPU locks. Set
`ISAAC_SHARED_KIT_ROOT` if the launcher does not provide it. Use your Lab
launcher in place of `isaaclab -p` and set `LAB_PY` to its Python interpreter.
The latter needs USD Python bindings for the reference pass.

1. Obtain the [qualified Steam Audio build](../../knowledge/wiki/topics/geometry-acoustics.md#build-the-qualified-providers)
   and set `STEAM` to the absolute path of its `libphonon.so`. The historical release comparison used SHA-256
   `eaf2a6420d8c8e7822795a79dab455df70512e367a70d2d0d53ffc32dd0fd445`.
   Use the original binary for that comparison. Current reproducible builds
   require the matching development SDK. The library is outside the Python package.
2. Install a C++ compiler, Eigen and nanoflann headers. Set `NANOFLANN` to
   the directory containing `nanoflann.hpp`. Build the bridge once for both
   lanes. Use the clean environment above to supply the PRA sources.
3. Provide the optional audio packages to Lab without replacing Lab's NumPy,
   SciPy, Torch or USD. The following uses isolated import directories for Lab
   with NumPy, SciPy, Click and typing_extensions already available.

```bash
"$py" -m pip install --no-deps --target "$B/deps" auditok==0.5.2 \
  pyroomacoustics==0.10.1 soundfile==0.14.0 cffi==2.1.1 pycparser==3.0 nara-wpe==0.0.11
"$py" -m pip install --no-deps --target "$B/v3" isaac-audio-sensors==3.0.0
"$py" tools/native/build_specular.py \
  --source "$B/deps/pyroomacoustics/libroom_src" --eigen /usr/include/eigen3 \
  --nanoflann "${NANOFLANN:?}" --output "$B/libias_specular.so"
"$py" examples/isaac_lab/indoor_probe.py "$B/probe.wav"
# Pin only the SDK under test. Keep the same benchmark and native builds.
git archive 60a1d03 src/isaac_audio_sensors | tar -xC "$B"
```

The [example room](indoor_single_voice_room.usda) supplies 12 acoustic triangles.
Its six visual boxes are acoustically disabled. A separate live scene has
64 moving rigid cubes, ground, lights and a shared 640 × 480 RGB-D camera.
The array matches [the nominal binding](indoor_single_voice.py). Here the
robot root is a scripted pose tensor. No robot asset or head articulation is
needed. The array center stays at (0, 0, 1.2) m and yaw is 90 sin(t) degrees.
At a radius of 2.25 m the source sweeps ±35° with peak speed 1 m/s.

```bash
run_indoor() (
  set -eu
  sdk="$PWD/$B/$1"
  if [ "$1" = checkout ]; then sdk="$PWD/src"; fi
  trace=()
  if [ "$#" -ge 5 ]; then trace=(--trace-poses); fi
  profile=()
  if [ "$1" = checkout ] && [ "${7:-}" = contrast ]; then profile=(--peak-contrast); fi
  if [ "$1" = checkout ] && [ "${7:-}" = dynamic ]; then
    profile=(--peak-contrast --dynamic-localization)
  fi
  if [ "$1" = checkout ] && [ "${7:-}" = adaptive ]; then
    profile=(--peak-contrast --dynamic-localization --adaptive-localization)
  fi
  run="$B/$2"
  export PYTHONPATH="$sdk:$PWD/$B/deps:$PWD"
  export CUDA_VISIBLE_DEVICES=0
  isaaclab -p tools/validation/audio_runtime_performance.py \
    --sdk-root "$sdk" --asset "${4:-$B/probe.wav}" --out "$run" \
    --seconds 8 --reset-seconds 3 --paced --camera-hz "$3" --camera-depth \
    --camera-eye 0 -2.2 1.8 --camera-target .3 .6 1.3 --camera-aperture-mm 32 \
    --motion "${5:-joint}" "${trace[@]}" --translation-speed-m-s 1 \
    --distance-m 2.25 --head-speed-deg-s "${6:-90}" --source-speed-m-s 1 \
    --context-s .2 --spatial-coherence .98 "${profile[@]}" --noise-dbfs -65 \
    --geometry-library "${STEAM:?}" --specular-library "$PWD/$B/libias_specular.so" \
    --acoustic-stage examples/isaac_lab/indoor_single_voice_room.usda \
    --diagnostic-updates 0
  "${LAB_PY:?}" tools/validation/indoor_runtime_quality.py --run "$run"
  PYTHONPATH="$sdk:$PWD" "$py" tools/validation/indoor_runtime_quality.py \
    --run "$run" --replay > "$run.replay.json"
)
run_indoor v3 v3-15 15
run_indoor src dev-15 15
run_indoor src dev-30 30
```

The acquisition writes raw tensors and PCM after the paced loop. Its timing
includes in-memory capture, fences and per-frame RGB-D checks. It excludes file
export, reset, order-zero reference synthesis and scalar scoring. These are
benchmark archives, separate from SDK dataset sessions. Inspect `status`,
`error`, `sdk_import`, `render.png`, `camera_minima`, actual frame counts and
`gpu_load`. Preserve every attempt. Use a new name for a retry. A measured
run can fail the timing or quality criteria.

### Check for extra bearings with peak contrast

The checkout supports opt-in peak contrast. Keep the room, input and clock
fixed and compare the same single source with and without the option.
The replay reads the setting from each report. Earlier reports default to off.

```bash
run_indoor checkout static-hard 15 "$B/probe.wav" static 90
run_indoor checkout static-contrast 15 "$B/probe.wav" static 90 contrast
PYTHONPATH="$PWD/src" "$py" examples/core/overlapping_sources.py
```

The [Core example](../core/overlapping_sources.py) compares two simultaneous
signals with reflections, a quieter source with overlapping frequency bands
and one reflected source alone. It also compares independent signals with
the same spectrum against a 42 ms echo from the same second bearing.
The four-echo examples simulate a voice at 15°. With peak contrast
on, the solo should have one
bearing. A quieter voice rising at 105° should add a second bearing.
The fading and stopped mixtures have identical first halves. During the last
100 ms the quieter voice either fades or stops. With peak contrast
enabled, expect a second bearing near 105° only for the fading voice.

In the final pair the quieter voice starts at 90°, fades and pauses.
The first 150 ms are identical. Only the soft return should add 90°
beside the main bearing near 0°. This check uses four or more
microphones to compare the new energy with the predicted reflection
tail and the remaining background. It adds no new configuration or
waiting period.

The benchmark allows 32 observations. Inspect validity and truncation before
comparing counts. See the [profile settings](../../knowledge/wiki/topics/direction-estimation.md#configure-a-profile)
and [matched speech comparisons](../../knowledge/wiki/experiments/sdk-paper-overlap.md).

## Rebuild the quality versus latency table

```bash
"$py" - "$B"/*.replay.json <<'PY'
import csv, json, sys
out = csv.writer(sys.stdout)
out.writerow(["run", "backend", "RGB-D Hz", "complete", "active", "misses", "extras",
              "scheduled p95 ms", "processing p95 ms", "updates/s", "lost", "clean", "pass"])
for name in sys.argv[1:]:
    with open(name) as file:
        r = json.load(file)
    a = r["live_after_750ms"]
    out.writerow([r["run"], r["backend"], r["camera_hz"], r["active_complete_sets"],
                  a["active_resolvable_updates"], a["misses"], a["extras"],
                  (r["scheduled_delay_ms"] or {}).get("p95"), r["processing_ms"].get("p95"),
                  r["updates_per_wall_s"], r["lost_windows"], r["gpu_clean"], r["combined_pass"]])
PY
```

Quality uses the first endpoint after 750 ms onward. Count every resolvable
active window with exactly one direction within 20°. Misses and extras use
all resolvable windows, including quiet intervals. Received energy above the
noise floor defines presence. If only reverberation remains, report that window
as unresolved. The order-zero reference uses the same native producer and
commanded motion. It cannot validate physical propagation. See `all_windows`
and `onset` for startup and first correct responses. Steady timing excludes the
first second. Scheduled delay starts at the intended endpoint and includes
lateness. Processing starts after the last simulation step, before acquiring
the final chunk. Neither is onset latency.

## Matched controls and clock checks

For a short checkout pilot, use the same `isaaclab -p` invocation above with
`--sdk-root "$PWD/src"` and put that directory first on `PYTHONPATH`. Set
`--seconds 4 --reset-seconds 1 --diagnostic-updates 0`. Use a new output
directory per launch. Keep the entire motion and camera command in every arm.
Run one job at a time on a free GPU. Run the four modes in the following order
at 15 and then 30 Hz. Reverse both orders in the second block.

| `--audio-mode` | Work inside the paced loop |
| --- | --- |
| `off` | Physics, RGB-D checks and scripted poses. No audio sensor, acquisition or policy read. |
| `acquire` | Add native propagation, pose transfers, effects, transfer to CUDA and in-memory copies. The benchmark intercepts the mixture at ingest and skips the perception history and all reads. Startup still initializes the sensor. |
| `full` (default) | Add history, detection, localization, projection and copying all Lab fields to the host. |
| `record` | Also copy each received block from CUDA, construct the signal block and append to a continuous float WAV using the SDK writer. The writer follows any observation read on the tick. |

The checkout uses the [public waveform reader](../../knowledge/wiki/topics/isaac-lab-integration.md#received-audio-on-cuda)
for full and recorded runs. The benchmark checks every returned range and
channel mask. For cost comparisons, `--pcm-access disabled` and `enabled`
keep the old scoring tap, with reader support respectively off and on.
`--pcm-access public` consumes the stream. The acquisition-only control and
older SDKs still require the tap. The native pre-effect scoring reference
is always separate. The acquisition fence includes capture submission and
the device checks. WAV writing happens after readiness and affects the next tick.

Use `--observation-hz 10` (default), `20`, `30` or `60` for timing. The target
is 98% of the requested rate with unchanged 50 ms processing and 100 ms
scheduled delay limits. Passing does not imply a one-tick deadline at 60 Hz.
The maintained indoor quality scorer requires 10 Hz.
Use the quality and replay commands only for `full` and `record`. Check the
actual latest-sample and observation timestamps, physics steps, render generations,
camera frame numbers and valid pixels in `report.json`. Adjacent identical RGB
images are flagged for review. These are Lab readout checks. They cannot establish
the optical exposure time. For this fixture compare every audio arm's
`received-pcm.npz` with the full arm and compare reset prefixes exactly.
The writer checks every returned sample range and reopens both `received.wav`
and `reset.wav` for exact comparison. Its cost includes the first file open.
The timed loop ends before writer close and NPZ export. File close flushes
library buffers. No durable-storage barrier or dataset session is measured.

`tick_work_ms` includes the consumer and writer. Sum it over six ticks to
compare total work. `sdk_ready_ms` and `deadline_to_sdk_ms` end at CUDA readiness
before the last consumer copy and append. Fence times are included in their
parent stages. The PCM capture submission is asynchronous. Use a separate
`full` launch with `--diagnostic-updates 4` for synchronized stage attribution.
It profiles active windows starting at 1 s after a separate sensor reset.
Use `--export-trace` only when the large profiler timeline is needed. Do not
add nested costs or substitute profiled times for paced times.

### Overlap RGB-D with localization

Use `--overlap-camera` with full or record mode. The default remains serial.
On joint ticks, sensor processing uses a second CUDA stream after acquisition.
Camera readout starts after dispatch. Delivery waits for both. The SDK wall
interval therefore includes concurrent camera work. Compare
`deadline_to_sdk_ms` across schedules and inspect `tick_delay_ms` for the
entire step, including the consumer. Overlapping stage times cannot be summed.
The diagnostic profiler still fences stages separately for attribution.
See the [Lab loop](../../knowledge/wiki/topics/isaac-lab-integration.md#overlap-independent-camera-readout).

### Synchronized sessions and collection pauses

For a live float WAV dataset with per-frame observations, add these options
to the loaded benchmark command. Use a fresh output path and the updated
wheel or source tree.

```bash
--audio-mode full --pcm-access public --observation-hz 60 \
  --camera-hz 15 --camera-depth --overlap-camera --session-shard-frames 20
```

The launcher records row zero in two directories below the run, named
after the run and prefixed with `reset-` for the restart. Other rows
continue to participate in inference. Use the
[standalone example](streaming_session.py) with `--replay` for either path.
Use distinct run names when building a corpus. The benchmark uses
synthetic development inputs. Set the correct asset rights and provenance
before collecting other data. Inspect `session_ms` on each due row,
`session.stats`, `drain_ms` and `close_ms`. A full queue can delay a tick.
The existing `record` mode adds a separate live WAV sink.

In a dedicated, finite Python 3.12 trial, compare `--defer-full-gc` against
the default. Full Python garbage collection can pause both the simulator
and the writer. This option collects before and after each trial, leaving
young-generation collection active. It changes thresholds process-wide
and restores them on exit, including errors. Inspect `full_collection` in
the report and monitor memory. Keep the default for shared processes or
unbounded sessions. Include setup, shutdown and both collection costs
when budgeting repeated episodes. See the
[streaming study](../../knowledge/wiki/experiments/sdk-paper-runtime.md#streaming-at-60-hz).

### Simultaneous receiver and source motion

For the optional [receiver yaw correction](../../knowledge/wiki/topics/isaac-lab-integration.md#compensating-for-array-rotation),
keep the four-microphone horizontal profile and use the following options
with the paced indoor command. These replace the timing and motion options
above. Keep a separate audio-only control without `--yaw-compensation`.

```bash
--audio-mode full --pcm-access public --observation-hz 60 \
  --camera-hz 30 --camera-depth --overlap-camera --session-shard-frames 20 \
  --motion combined --head-speed-deg-s 300 --translation-speed-m-s 1 \
  --source-speed-m-s 1 --distance-m 2.25 --trace-poses --spool-capture \
  --peak-contrast --dynamic-localization --adaptive-localization \
  --spatial-coherence 0.98 --yaw-compensation
```

The new input is the array orientation at acquisition. Keep the pose
trace if you plan to rerun inference from the mixture. Dataset replay
uses the stored observations. Check sustained errors as well as average
accuracy. One of the [speed variations](../../knowledge/wiki/experiments/sdk-adaptive-localization.md#when-the-first-correction-failed)
exceeded 90% complete sets but had a half-second error.

### Longer measurements on hybrid CPUs

For long combined-motion runs, keep `--trace-poses` enabled. The driver
computes the phase in float64 before storing the simulated pose in
float32. On this workload the older float32 time calculation first missed
the pose tolerance at tick 1,120. Recreate both arms with the same driver
when comparing recorded samples.

Use `--spool-capture` to write timing rows, sensor outputs, poses and both
PCM references to temporary files in the output directory during the trial.
Allow space for both temporary data and exported results. Include
`capture_spool_ms` in the tick budget. Report generation reads back the
complete trial into host memory after the session closes. Budget for that
peak and `restore_capture_s`. Use the session directories for recovery.
The temporary buffers only support measurement.

On Linux, compare the default scheduler with `--measurement-cpu N` on
an available performance core identified with `lscpu -e=CPU,CORE,MAXMHZ`.
To allow migration within a group, pass a space-separated list. The
development workstation used `--measurement-cpu 2 4 6 8 10 12 14`, one
logical CPU per selected physical core.
The runner pins its calling thread after setup and restores the original
affinity when the trial exits. Existing worker threads keep their own
affinity. Check the actual CPU topology, contention and per-tick tails
before choosing a setting. The SDK leaves scheduling to the application.

## Independent streams and reset

Use the development probe, libraries, Lab environment and GPU reservation
above. This check drives the sensor clock directly, outside paced timing.

```bash
PYTHONPATH="$PWD/src:$PWD/$B/deps:$PWD" isaaclab -p tools/validation/lab_isolation.py \
  --asset "$B/probe.wav" --out "$B/isolation" \
  --geometry-library "$STEAM" --specular-library "$PWD/$B/libias_specular.so"
```

Omit both libraries to check analytic CUDA alone. Add `--second-asset path.wav`
for a second signal moving on a different trajectory in each environment.
The probe uses public readers and snapshots and reverses channels together
with their geometry. It checks masks, padding, sample endpoints, reset
generations and repeat reads before comparing signals. Each lane compares three
distinct source positions with solo runs, reverse order, a different hidden
source ID, a pose change in B, and the same pose change plus a reset in C
after tick 49. A remains untouched. The saved NPZ files contain unpadded PCM,
block lengths, clocks and all 18 fields at every tick. Replaying the received
blocks in isolation checks the policy tensors without source inputs. Compare
valid bearings within 0.1° across batch shapes and other values exactly.
The report identifies the first difference by logical environment. Read
`passed` per lane and retain exceptions and failures.

One deferred read skips two delivery opportunities while acquisition continues.
The boundary sequence tests sub-sample steps, forced partial delivery, exactly
100 ms and a gap one sample longer. Use `elapsed_s` and `last_processed_s`
to distinguish cached observations from newly computed ones. The saved `consumed` index is now the episode-local observation endpoint.
Check `window_valid` before using it after a gap. Explicit reset starts a new episode.

Geometry's seeded self-noise uses the physical row's stage ID. In the noisy
lane the one-row reference uses the corresponding stage key, including after
a permutation. The live batch is unchanged. A separate native lane disables
self-noise and compares the permuted batch directly with the original.
Source IDs and scoring annotations do not select the noise stream. Changing
the number of ready rows after a reset can switch the localization dispatch
path, so the same cross-shape angular tolerance applies to those neighbors.

## Matched overlap and reflection checks

Use a scored development capture from the checkout. Run this example with
the native libraries available, the same GPU reservation as above, and
Isaac's Python with CUDA. Keep paths to source WAVs checkout-relative.

```bash
PYTHONPATH="$PWD/src:$PWD/$B/deps:$PWD" "$LAB_PY" - "$B/dev-15" <<'PY'
from pathlib import Path
import sys
from tools.validation.indoor_comparison import prepare_reflections, metrics, score_predictions
from tools.validation.indoor_weighting import make_perception, replay

data, controls, info = prepare_reflections(Path(sys.argv[1]))
print("Unmatched endpoints, one-based", info["unmatched_steps"])
for profile in ("off", "hard", "soft", "soft_fixed"):
    pipeline = make_perception(data["positions"], profile)
    for label, pcm in controls.items():
        if label != "room" and profile != "hard":
            continue
        predictions = replay(pipeline, pcm)
        rows = score_predictions(predictions, data)
        print(profile, label, metrics(rows[7:]))
PY
```

For an existing two-voice archive, use `lab_perception.load_input(path)`
and pass only `data["samples"]` to `replay`. The detector, 200 ms context,
no-WPE profile, original power and snapshot normalization, sparse solver
and peak thresholds are fixed. The validation module compares the following
choices before fitting. None adds a public sensor setting.

| Profile | Amplitude applied to each time-frequency cell | Frequency selection |
| --- | --- | --- |
| `off` | Unchanged | Original active bands |
| `hard` | Binary coherence and energy mask | Bands passing the mask at least once |
| `bands_only` | Unchanged | Same as hard |
| `mask_only` | Hard mask | Same as off |
| `soft` | Square root of the capped power weight | Active bands with energetic cells |
| `soft_fixed` | Same as soft | Same as hard |

On energetic cells with squared coherence *c*, weight power by
`0.02 / max(0.02, 1 − c)`. This retains full power at and above 0.98.
Apply the existing 48-band limit after selection. For a single 3,200-sample
context, `diagnose_context` takes a mapping of profile names to the initialized
localizers, the mixture, two aligned stems, array positions and endpoint
direction vectors. Only the mixture enters the fit. Verify that stems plus
the original residual reconstruct the mixture before using the diagnostic.

The reflection controls use the same received residual and room labels.
`matched` scales the direct component by one shared gain per hop before adding
the residual. `constant` uses one gain over the clip or a specified slice.
Both use pooled power over all channels. A missing direct component cannot
be amplified into a tail. Use the original unresolved mask. Count multiple
peaks only on fully resolvable single-source windows. A single wrong bearing
can be an extra without being a duplicate. Score quiet events separately.

## Motion and transient checks

Use the same room, dependencies, GPU reservation and `run_indoor` settings
as above. The `checkout` option selects the current development SDK.
Keep the 8 s capture, 3 s reset and original 200 ms live profile.
Run each path in a new directory.

```bash
"$py" examples/isaac_lab/indoor_probe.py --transients "$B/cues.wav"
for motion in static source receiver translate joint combined turn; do
  speed=90
  if [ "$motion" = turn ]; then speed=300; fi
  run_indoor checkout "cues-$motion" 15 "$B/cues.wav" "$motion" "$speed"
done
run="$B/cues-turn"
PYTHONPATH="$PWD/src:$PWD" "$py" tools/validation/motion_response.py \
  --run "$run" --transients > "$run.motion.json"
```

For the two opt-in profiles, reuse the same cue file and turn. The Core
example needs just the checkout and the room extra.

```bash
PYTHONPATH="$PWD/src" "$py" examples/core/dynamic_localization.py
for profile in contrast dynamic; do
  run="$B/cues-turn-$profile"
  run_indoor checkout "cues-turn-$profile" 15 "$B/cues.wav" turn 300 "$profile"
  PYTHONPATH="$PWD/src:$PWD" "$py" tools/validation/motion_response.py \
    --run "$run" --transients > "$run.motion.json"
done
```

For the [dynamic profile](../../knowledge/wiki/topics/direction-estimation.md#dynamic-localization),
use the pipeline to include the activity check. Compare selected bearings
with active reads and actual delivery. A cue can end before the answer
arrives. See the [motion study](../../knowledge/wiki/experiments/sdk-paper-motion.md).

### Adaptive listening at 16 kHz

Run the same 10 Hz cue trial with `adaptive` as the final argument.
The standard indoor scorer checks confidence masks and replays the
selected processing mode. Keep the checkout, asset, scene and schedule
fixed for a paired comparison.

```bash
run_indoor checkout cues-turn-adaptive 15 "$B/cues.wav" turn 300 adaptive
```

For a Lab array, start with the following sensor options. Supply the prim
path, binding and backend for your scene. Keep microphone offsets in meters,
in the order of the PCM channels, in the array frame.

```python
options = dict(
    doa_enabled=True, energy_threshold_dbfs=-60, update_period=0.1,
    localization_context_s=0.2, localization_dereverberation=False,
    localization_spatial_coherence=0.98, localization_peak_contrast=True,
    localization_dynamic=True, localization_adaptive=True,
    max_observations=4, max_doa_candidates=2,
)
```

The command above uses a 100 ms grid. To evaluate faster reads, use the
[Lab sample clock](../../knowledge/wiki/topics/isaac-lab-integration.md#observation-cadence).
Measure wall-clock delivery over all acquisition steps, rendering and
consumer work. Record peak backlog and individual deadline misses.
An average rate can hide [late observations](../../knowledge/wiki/experiments/sdk-adaptive-localization.md#sustained-delivery).

Check observation, bearing, elevation and [confidence masks](../../knowledge/wiki/topics/public-contracts-and-recording.md#adaptive-event-support)
independently. Compare full sets with isolated controls. Inspect both stereo
candidates and check truncation. For raised arrays report empty reads and
elevation errors. If the interfering direction is known, compare both
[planar waveform filters](../../knowledge/wiki/topics/direction-estimation.md#suppressing-an-interfering-direction-in-recorded-pcm)
with channel zero at the same endpoint. Keep the unfiltered PCM for scoring
and report filtering time separately.

For a separate speech comparison repeat with a licensed eight-second
mono WAV, fresh output names and omit `--transients` from scoring.
`receiver` rotates in place. `translate` moves the receiver along world Y
by 0.75 sin(t / 0.75) m at the specified 1 m/s peak. The orbit stays
anchored at the initial receiver position. `joint` combines orbit and yaw.
`combined` adds translation. `turn` alternates four 200 ms yaw ramps
starting at 1.2, 2, 5 and 6.85 s. The endpoint pose drives each 60 Hz
acoustic step. The quality tool checks the first environment's traced poses
against the reference, including reset.

To compare the historical 750 ms WPE control and both original 200 ms
controls, replay only the four-channel samples on CUDA. Keep CPU scoring
outside live timing. Use the same GPU reservation for this command.

```bash
PYTHONPATH="$PWD/src:$PWD/$B/deps:$PWD" "$LAB_PY" - "$run" <<'PY'
import json, sys
from pathlib import Path
import numpy as np
from tools.validation.indoor_runtime_quality import LAB_POSITIONS
from tools.validation.indoor_weighting import make_perception, replay

run = Path(sys.argv[1])
pcm = np.load(run / "received-pcm.npz")["samples"]
for name in ("off", "hard", "wpe"):
    rows = replay(make_perception(LAB_POSITIONS, name), pcm)
    with (run / f"{name}.json").open("x") as output:
        json.dump(rows, output, allow_nan=False)
PY
for name in off hard wpe; do
  PYTHONPATH="$PWD/src:$PWD" "$py" tools/validation/motion_response.py \
    --run "$run" --transients --predictions "$run/$name.json" > "$run.$name.motion.json"
done
```

Use `LAB_POSITIONS` here to match the float32 offsets in the live entity
binding. The scalar archive retains nominal coordinates. Compare hard
replay bearings, activity and availability with live observations
before interpreting profile differences. `common` drops the first seven
endpoints for comparison. `tracking`, turn recovery and onsets retain startup.
A direction within 20° answers an onset. Extra peaks still fail set accuracy.
A stale candidate misses the current bearing but matches a bearing more
than 20° away in the preceding four consecutive direct reads. A past-direction
fit is descriptive only. All quality scores use original endpoint times.

The additional 10 ms power traces locate the nine bursts and their stops.
A response must occur in a read whose bin overlaps that burst. An active
detector carried into the next burst has no fresh onset at that read.
A gap with no whole quiet bin provides no quiet-output test. Report
reverberation-only reads separately. Null recovery with zero eligible reads
means there was no direct reference. Null recovery with eligible reads means
the response was missing through the end of that segment.

## Independent listeners

Start at the matching checkout root. Use the [Lab staging commands](../../knowledge/wiki/topics/getting-started.md#isaac-runtime-and-development)
to set `audio` to the SDK and audio dependencies. For the installed
[robot bundle](robot_audio.md), set `audio="$deps"` and return to the checkout.
The runner imports both `tools` and `examples` from that root. A wheel alone
does not supply them. For native trials, export the two library paths from
[the current build](../../knowledge/wiki/topics/geometry-acoustics.md#build-the-qualified-providers).
The historical release comparison above is optional.

Run one job at a time on an idle GPU. Choose a new output directory inside the checkout.
The following development checks generate continuous band-limited noise and
scripted entity poses. They use the public reader and adaptive observations at
60 Hz, one shared 640 × 480 RGB-D view at 30 Hz and 64 moving bodies in total.
The acoustic rooms are independent of the visual workload. The shared
physics scene uses Lab's default ground plane even with cameras off.
Provide access to Isaac assets. On Sim 6.2 the launcher loaded
`default_ground_plane_checker_v1/default_ground_plane.usda` and its albedo
and roughness textures. The asset service may check cached files against
the server. Allow for first-use downloads and shader compilation.

```bash
export PYTHONPATH="${audio:?Set the staged SDK path}:$PWD"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
runner=tools/validation/listener_scaling.py
isaaclab -p "$runner" --help
isaaclab -p "$runner" --envs 16 --out build/free16 --isolate --seconds 30 --unpaced 3
isaaclab -p "$runner" --envs 2 --native --out build/room2 --isolate --seconds 60 --paced 1
isaaclab -p "$runner" --native --envs 4 --workers 4 --out build/room4 --isolate --seconds 60 --paced 1
```

Set `IAS_STEAM_LIBRARY` and `IAS_PRA_LIBRARY` to the verified libraries for
`--native`. Use `--camera each` for separate RGB-D products looking at the same
physics scene or `--camera tiled` to batch the same viewpoints into one Lab
camera. Both modes check each 640 × 480 view separately. In headless Kit,
`--disable-viewport` suspends the unused viewport while keeping sensor cameras
active. Use `--camera off` for physics only, `--camera-hz 15` to halve
the view rate and `--record` for one synchronous float WAV per array with
exact readback. Compare `--sources 2` and `--mics 2` separately. Stereo reports
coverage by the ambiguous pair. Only the planar quad uses receiver yaw.
`--hz 10` changes the observation rate while acquisition remains at 60 Hz.
On Linux, `--cpus` accepts a space-separated set for the calling thread.
Use `--kit-threads 4` to pass `limit_cpu_threads=4` to the Lab launcher.
This limits Kit's thread pools independently of `--workers`. Without the
option Kit uses its own default. Measure several placements on your host.

For two moving broadband sources, start with four independent rooms.
Keep at least two output slots. The adaptive planar quad estimates
the pair from the mixture without a source count. The two-source
argument configures the simulated emitters and reference scorer.
Use the [matched trials](../../knowledge/wiki/experiments/sdk-paper-dual.md)
for measured limits and CPU placement. Overlapping speech remains harder.

```bash
isaaclab -p "$runner" --native --envs 4 --workers 4 --sources 2 --seconds 60 --paced 1 --record --isolate --disable-viewport --kit-threads 4 --out build/pairs4
```

For longer runs, `--probe varied` loops a seeded 24-second sequence of
three noise bands, amplitude modulation, a chirp over noise and a harmonic
mixture. The source stays active. This exercises changes in spectrum and
level while retaining the same onset, gap and complete-set checks.

Use `--workers N` for persistent CPU propagation workers with CUDA perception.
Omit it to run the same configuration serially. One room always runs in the
Lab process. The Linux option `--worker-cpus` sets a common affinity mask for
the worker main threads. Add `--pin-workers` to assign one logical CPU
to each worker in the order supplied. For example, `--cpus 2 --workers 4
--worker-cpus 4 6 8 10 --pin-workers` keeps the calling thread on a separate
core on the study host. Check the topology on your machine.

`cpu_cores` and `peak_mib` describe the Lab process.
Add `worker_cpu_cores` for total average core use. `worker_peak_mib` sums
worker high-water marks, including shared pages and peaks at different times.

Run isolation for each new sensor configuration before increasing the load.
Inspect `isolation.json` and each trial's `result.json`, `ticks.csv` (milliseconds)
and `trace.npz`. Trace PCM has one padded block per physics tick. Use
`valid_samples` to remove padding. Check actual render generations against the expected camera count.
For paced runs, `timing_pass` requires valid data, clean monitoring and
delivery within the existing limits. It is null for unpaced runs.
`quality.all_pass` checks each room and `realtime` requires both tests.
Truncated detections and additional unresolved events fail the quad
complete-set check even when the selected rays alone look correct.
The observation fence includes due cameras.
The full tick includes public PCM reads, host copies and optional writing.
Unpaced throughput includes these consumers. Finalization, verification and
trace export are separate. Budget about 350 KiB per simulated second per
listener for the four-channel trace, plus 250 KiB for WAV. Use short probes
before longer runs because the launcher retains the trace in host memory.

### Compare listener signals offline

Use corresponding trials from two launches with the same stimuli, room,
trajectory and reset order. Run from the checkout with NumPy and, for
recordings, SoundFile. Pass the trial directories under each output root.

```bash
python -m tools.validation.listener_parity build/host1/paced0 build/host2/paced0
```

The comparator checks sample and observation clocks, decodes recorded WAVs,
and compares every trace field. Masks, PCM, reference angles, episode IDs
and padded values must agree exactly. Only selected or candidate bearings
(0.1° circular) and present confidence values (0.00001 absolute) have
tolerances. An empty differences map means exact numerical equality.
Comparing different repetitions in the same launch can correctly flag
a different episode ID. Exit status covers signal agreement alone. Check
`isolation.json`, camera validity, GPU activity, delivery and quality on
each host separately. Identical estimates can be wrong or late.
