# Look at sound with a moving robot head

Use the public Lab sensor to choose up to two 64 × 64 crops on each real
rendered RGB frame. The rigid head translates and turns on a script. The
action changes which pixels are extracted. It does not steer the head.
A second row keeps moving and listening when the first restarts.

## Run one example

Use the repository root, a Linux CUDA machine with an available GPU,
Isaac Lab 3 with Kit, Newton and RTX cameras, and the audio dependencies
[staged for Lab](robot_audio.md#capture-a-moving-array-on-cuda). This example
uses analytic free field. It needs no native room libraries or remote assets.
Keep the checkout ahead of any released SDK on the import path.

On an independently scheduled machine, with `deps` pointing to the staged
Python modules, run the following. Each destination must be new and below
the checkout because the SDK resolves audio assets relative to it.

```bash
export PYTHONPATH="$PWD/src:$PWD:$deps"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONUNBUFFERED=1
isaaclab -p examples/isaac_lab/look_at_sound.py build/look
python3 - <<'PY'
import json
from pathlib import Path
import numpy as np

run = Path("build/look/wall-normal")
images = np.load(run / "rgb.npy", mmap_mode="r")
for i, event in enumerate(json.loads((run / "commands.json").read_text())):
    action = event["choices"]["latest"][0]
    if action["boxes"]:
        x, y, right, bottom = action["boxes"][0]
        crop = images[i, 0, y:bottom, x:right]
        print(event["tick"], action["episode"], action["end"], crop.shape)
        assert int(crop.sum()) == action["sums"][0]
        break
else:
    print("No row-0 crops. Inspect delivery and observation masks.")
PY
```

Expect 240 queries with two 480 × 270 RGB images each. The crop above has
shape (64, 64, 3). Check the DEVICE line for CUDA and the intended import.
The example is a checkout application and uses the repository GPU monitor.
The output contains privileged scoring poses. Keep it out of policy inputs.

## Adapt the consumer

- [Scene and binding](look_scene.py) define two rigid heads, a 66 mm square
  microphone layout and independent WAV schedules. Replace the scripted
  motion in `drive` or bind a robot link. Keep the camera and array on
  the same parent and at the same pose. The projection assumes a level
  head, emitters at array height and a centered pinhole with 110° horizontal
  field of view. +X is forward and +Y projects to the left.
- [Acquisition](look_at_sound.py) advances the sensor at every 60 Hz
  physics tick. Read the borrowed observation, waveform cursor and status
  before another tick or reset. Copy only observed directions and the
  acquisition identifiers into the reader message. The larger host trace
  is for checking the run. Replace the crop sums in `expose` with the
  downstream operation to perform on the selected pixels.
- [Decision process](gaze.py) uses only those messages, camera calibration
  and the receiver reset schedule. For each 30 Hz query at tick k, the
  newest eligible endpoint is k−1. The wall reader accepts only packets
  fully received by the scheduled query, even if the process wakes late.
  Fresh requires age 1, bounded accepts ages 1–3 inclusive (50 ms), and
  latest accepts any age in the current episode. All use the newest
  complete message, even for silence or unresolved estimates. There is
  no last-good cache, pose correction or search for a better answer.
  Sync waits for k−1. Both paths dispatch before rendering that frame.
- The reader needs the episode boundary **at query time**. This example
  preannounces the scheduled row-0 reset at tick 241. Supply an equivalent
  control signal for unplanned resets. An invalid acquisition or break
  suppresses a decision. The fixed 60 Hz mapping of ticks to the 16 kHz
  sample clock is checked by the scorer.

## Reproduce the development comparison

The recorded blocks used eLab1, Sim 6.2.0, Lab revision `67fe128`, Python
3.12, Newton, RTX 4090 and the checkout SDK at `bfca984` with the
application at `82280f7`. Use a checkout including scorer `292cfac`.
The SDK source did not change. On eLab1 the existing Phase 5 environment
can supply the staged dependencies as follows.

```bash
export SDK="$PWD/src"
source "$HOME/outputs/ias-phase5e-b6a51ed-dev-20261218/env.sh"
unset XDG_CACHE_HOME
"$LAB_PY" -P -c 'import isaac_audio_sensors as a; print(a.__file__)'
```

On a shared lab host, coordinate the GPU window, inspect `nvidia-smi`,
the CPU topology and space first. Use the following launcher **instead of**
the single-example command. It acquires the host reservations and project
lock once per process. Use the assigned CPUs on other systems. Allow about
0.8 GB per block. Pass the same `--compare` argument on an independently
scheduled machine to run the four arms without the lab-specific wrapper.

```bash
"$LAB_PY" -P - <<'PY'
from pathlib import Path
import subprocess
from tools.validation.phase5.live import reserve

root = Path("build/new-gaze")
root.mkdir(parents=True)
for i in range(3):
    out = root / f"block{i}"
    cmd = ["isaaclab", "-p", "examples/isaac_lab/look_at_sound.py", str(out),
           "--cpu", "2", "--reader-cpu", "4", "--compare", "--seed", str(518000+i)]
    with out.with_suffix(".log").open("x") as log, reserve(True):
        subprocess.run(["nvidia-smi"], stdout=log, check=True)
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        assert (out / "wall-stress/run.json").is_file()
        assert len(list(out.glob("*/run.json"))) == 4
PY
"$LAB_PY" -P -m tools.validation.phase5.gaze build/new-review build/new-gaze/block{0,1,2}
```

The last command also works with plain Python and NumPy on closed runs.
It writes per-run latencies, per-reader summaries, decisions and cue tables.
A block must contain all four arms. A contaminated block is marked
`clean_block=False`. Retain all failures and omit contaminated blocks from
paired timing. See the [measurements and archive](../../knowledge/wiki/experiments/sdk-paper-gaze.md)
for the actual development runs and limits.
