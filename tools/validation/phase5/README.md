# Reproduction and integration checks

For the [selected runner repeat](repeat.md) on both hosts and the eLab3
20/15 comparison, use the newer instructions. This page covers the first
pilot, the earlier phase analyses and the separate SDK checks.

All commands below use **development** inputs. The ZIP is a local review copy.
It includes lab paths and must be reviewed before redistribution.
Never add a reserved directory to these searches. Run one full comparison queue per host.
Start new queues only on a scheduled development GPU. Regenerating figures
or rescoring archived traces needs no GPU.

## Redraw from the review bundle

From the extracted bundle root with Python 3.12, NumPy 2.4.6 and Matplotlib
3.10.8, use the included scripts and CSV files. No installed SDK, remote
connection or source recordings are needed for the figures. Plots show
accepted measurements including timing failures. Read both attempt
ledgers before interpreting them.

```bash
export MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -m tools.validation.phase5.deadline_figures phase5e
python3 -m tools.validation.phase5.figures phase5abcd
```

- `deadlines` uses all scheduled row-endpoints after the first second. The
  last stage is absent in recording-off panels. Points are staggered within
  each categorical load for visibility.
- `read-rule` aligns the strict and latest policies on the same next-tick
  queries and target poses. Delays use the original scheduled times.
- `writer` plots paired on-minus-off changes, including zeros. The loop
  finish comparison charges append only in the enabled arm.
- For the room speech sensitivity check, filter `phase5abcd/motion.csv`
  to `room=native`, `condition=weak` and one adaptive arm. Average
  `pair_rate` and `second_recall` by `cluster`, then average those two
  cluster means equally. Episode means weight the reused voices twice.
- In `phase5e/runs.csv` filter `scope=fixed` for the primary result.
  `scope=all` is a diagnostic, including duplicate scope at four rooms.
  Never combine them. `ready`, `copied`, `done` are on-time batch counts.
  `correct_*` columns count joint successes among `sets`. `done` always
  means loop completion. Only `correct_appended` requires a WAV. Times are
  ms except fields explicitly marked seconds. Age and streaks are in ticks.
  `read_sets` uses one fewer tick per listener. `older` and `absent` count
  row-queries. `sweep.csv` separates budgets and camera phases. Camera-due
  flags follow the runner's even-tick branch, corroborated by frame checks.
  `schedule.csv` contains ideal yaw and local source bearings before entity
  float32 rounding for the eight-slot superset, including the initial pose.
- `ticks.csv` is sufficient to recompute the joint counts. Use ticks above
  60 and sum `complete_fixed` only where the selected elapsed time is at
  most 1000/60 ms. Divide by 4 × 420 for the pilot. `paired.csv` contains
  each difference, with load minus four or recording on minus off.
- For A–D, select `a838` and `d838` for the earlier installed candidate.
  `scale` and `live` are separate checkout batches. `fixture` is synthetic.
  `legacy` is illustrative. Shared voices are grouped in the derived tables.
  `attempts.csv` preserves original labels. No private WAV is in the bundle.

## Locate the closed evidence

These lab-only steps are optional for redrawing the figures. On eLab1 use
the storage service for the old A–D tree and the new eLab1 batch. The
original eLab3 pilot and candidate endpoint tree already reside at the
project home. Use an empty location on a checked filesystem. Allow space
for both hosts and keep the storage reserve. The following example points
to local staging copies. Start in the assigned Git checkout.

```bash
R="$HOME/.codex/worktrees/ias-phase5/isaac-audio-sensors"
V="$HOME/outputs/ias-phase5e-dev-20261218"
A="$HOME/outputs/ias-phase5-dev-20261218/pilot"
P1="$V/pilot"
P3="$R/build/phase5-e3-check"
C1="$V/candidate/endpoint"
C3="$R/build/phase5-e3-candidate"
WHEEL="$V/dist/isaac_audio_sensors-3.0.0-py3-none-any.whl"
```

To work from new copies instead, use the following commands from eLab1.
The restored folder includes the exact wheels, logs, launchers, raw eLab1
traces, replay decisions and derived results. Reuse the fresh root variable
for assembly. The eLab3 transfer commands create separate host directories.

```bash
set -euo pipefail
T=$(mktemp -d "$R/build/readback-XXXXXXXX")
cd "$HOME/Desktop/research-storage"
python3 -B restore.py audio-phase5e-dev-20261218-elab1 "$V" --to "$T"
python3 -B restore.py audio-phase5-dev-20261218-elab1 "$A" --to "$T/early"
V="$T/ias-phase5e-dev-20261218"
A="$T/early/pilot"
P1="$V/pilot"
C1="$V/candidate/endpoint"
P3="$T/elab3-control"
C3="$T/elab3-candidate"
rsync -a --checksum elab3:projects/research-storage/audio/phase5e-dev-20261218/pilot/ "$P3/"
rsync -a --checksum elab3:projects/research-storage/audio/phase5e-candidate-20261218/endpoint/ "$C3/"
WHEEL="$V/dist/isaac_audio_sensors-3.0.0-py3-none-any.whl"
cd "$R"
```

## Assemble the exact control

Run in the assigned Phase 5 Git checkout. Set `WHEEL` to the absolute path
of the wheel archived with the control. Use D's runner explicitly. The
benchmark branch alone predates several shared checks. Do not merge a
moving branch or run with an editable checkout on the import path.

```bash
set -euo pipefail
D=d71ee53f511d1d89f57c30b493c0268c56b39330
E=c405eda93564adfe1edc6b5d627112ebaea139e8
mkdir -p "$PWD/build"
S=$(mktemp -d "$PWD/build/review-XXXXXXXX")
git archive "$D" tools examples tests pyproject.toml | tar xf - -C "$S"
git archive "$E" tools/validation/phase5 tests/unit/test_phase5.py tests/unit/test_paced.py | tar xf - -C "$S"
printf '%s\n' "$D" > "$S/REVISION"
sha=03c4628d3ef02809bab0f0aef8a56288b132017b97573599600c7b448f45fa4d
echo "$sha  ${WHEEL:?}" | sha256sum -c -
export LAB_PY=/opt/isaac/current/.venv/bin/python
"$LAB_PY" -m zipfile -e "$WHEEL" "$S/installed"
```

The primary pilots launched from the same D snapshot with the scheduler at
`1311d2d`. The final overlay adds the analysis, technical repeat support
and a writer order reversal starting with the fifth block. The three
pilot blocks and probe generation are unchanged. To run on eLab3 stage the
same exported files, unpacked wheel and revision in a fresh local directory
there, then set `S` to its absolute path. No eLab3 Git change is required.
Preserve the original eLab3 checkout. Use this environment in each stage. The remote host needs its existing
Isaac Sim license acceptance configured. Set `S` to its local staging path.

```bash
cd "$S"
export LAB_PY=/opt/isaac/current/.venv/bin/python
export CUDA_VISIBLE_DEVICES=0 PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONUNBUFFERED=1
case "$(hostname)" in
  elab1)
    VALIDATION="$HOME/Desktop/isaac-audio-sensors/build/validation"
    N="$VALIDATION/sdk-install-20261215/native/accepted"
    W="$VALIDATION/sdk-install-work-20261215"
    export IAS_STEAM_LIBRARY="$N/libphonon.so" IAS_PRA_LIBRARY="$N/libias_specular.so"
    export IAS_PATHING_LIBRARY="$N/libias_pathing.so"
    export PYTHONPATH="$S/installed:$W/test-deps:$S:$W/final-deps"
    export XDG_CACHE_HOME="$S/../cache"
    ;;
  elab3)
    W="$HOME/projects/isaac-audio-4h-2b642e1-s2dfNMYb/isaac-audio-sensors/build/validation/4h"
    N="$W/clean/run"
    export IAS_STEAM_LIBRARY="$N/steam/release/src/core/libphonon.so"
    export IAS_PRA_LIBRARY="$N/libias_specular.so" IAS_PATHING_LIBRARY="$N/steam/libias_pathing.so"
    export PYTHONPATH="$S/installed:$W/testing:$S:$W/current-test/run/deps"
    test "${OMNI_KIT_ACCEPT_EULA:-}" = YES
    ;;
  *) exit 2 ;;
esac
hostname
df -h .
findmnt -T .
nvidia-smi
test -f "$IAS_STEAM_LIBRARY" && test -f "$IAS_PRA_LIBRARY"
"$LAB_PY" -P -c 'import isaac_audio_sensors as a, tools.validation.listener_scaling as r; print(a.__file__,r.__file__)'
"$LAB_PY" -P -m tools.validation.phase5.paced pilot --plan
```

Run the following command **once on each prepared host** to repeat the pilot.
The scheduler obtains four reservation locks then the project flock once per
launch. Do not wrap it in another GPU flock. An idle, cleanly stopped queue
can continue with the same plan and `--resume`. Preserve partial attempts.
Investigate broken isolation, resource errors or incomplete launches first.

```bash
"$LAB_PY" -P -m tools.validation.phase5.paced pilot --blocks 3 --seconds 8 > queue.log 2>&1
```

An externally contaminated original causes a nonzero queue exit. After
reviewing the monitor and confirming a closed queue, a matching plan and
no other failure, use the same parameters with `--retry-contaminated`
once. It creates a separate `NNN-repeat` directory. This was done for
eLab1 attempt 015 after the original queue. Never repeat a missed quality
or latency target. Keep both logs. The audit refuses an unexplained repeat.

## Audit raw data on eLab1

Run in the isolated stage. Set `A` to a copy of the archived A–D `pilot`
parent, and `P1` and `P3` to the two closed E directories containing
`plan.json`. Use fresh output paths. Keep the two E plans separate. The
following commands use the previous lab dependency targets on eLab1.
For the candidate use the separate commands below. Do not run E
acquisition to redraw a figure.

```bash
R="$HOME/.codex/worktrees/ias-phase5/isaac-audio-sensors"
export PYTHONPATH="$S/installed:$S:$R/build/deps:$R/build/external"
export MPLCONFIGDIR="$S/mpl"
cd "$S"
taskset -c 21-31 "$LAB_PY" -P -m pytest -q -o pythonpath= tests/unit/test_{phase5,paced}.py tests/integration/test_{audio_runtime_performance,indoor_comparison,indoor_runtime_quality,lab_isolation,lab_perception_scoring,motion_response}.py
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.analysis "${A:?}" phase5abcd
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.recheck "$A" --sensitivity phase5abcd/sensitivity.csv
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.figures phase5abcd
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.deadlines "${P1:?}" "${P3:?}" phase5e
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.deadline_figures phase5e
```

The reader checks generated input and motion, launch status, full clocks,
view checks, isolation, finite fields, WAV samples, all common trace fields,
independent one-to-one assignment and raw timestamp joins. Nonzero exit
means review the attempt ledger before interpretation. For an additional
estimator pass run `recheck "$A" --rerun-motion` via the same Python module.
For a successor build repeat the assembly against its own revision and wheel,
verify imports, and repeat matched development cases. Do not reuse the
control timing as evidence for the successor.

## Check the separate candidate

From the checkout root repeat assembly in a **new** stage with the same
E revision, substituting all three values below before the respective
export, verification and extraction steps. Then apply the same host
environment and confirm both import paths.

```bash
D=e0779f3cff158516d9fcca1bbac613b71ab14aa8
WHEEL="$V/candidate/dist/isaac_audio_sensors-3.0.0-py3-none-any.whl"
sha=40f4dc33093410e135167604659671037736ea21677d60feb708170d7b1aafd2
```

For new development measurements only, use the following in each candidate
stage, with `CONTROL` set to the absolute same-host closed control pilot.
This launches only the two recorded endpoints of block 0. The command
checks the plan before launch and uses the same locks. The analysis below
uses the archived endpoints instead.

```bash
"$LAB_PY" -P -m tools.validation.phase5.candidate "${CONTROL:?}" endpoint
```

For read-only comparison, repeat the eLab1 audit environment and test
command in the candidate stage. Write results in a fresh directory. The
replay compares all measured B arms against their saved decisions, allows
reported changes, and requires exact external control outputs. The
`recheck` command independently rescores saved decisions without invoking
the new estimator. The two checks answer different questions.

```bash
cd "$S"
export PYTHONPATH="$S/installed:$S:$R/build/deps:$R/build/external"
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.candidate "$P1" "$C1" --audit candidate-elab1.csv
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.candidate "$P3" "$C3" --audit candidate-elab3.csv
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.recheck "$A" --sensitivity checked.csv
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.replay "$A" replay
```

Run this additional cross-host check from the same environment to compare
every common trace field within the new build. It checks the four shared
rows at four rooms and all eight at eight rooms.

```bash
"$LAB_PY" -P - "$C1" "$C3" <<'PYTHON'
import sys
from pathlib import Path
from tools.validation.phase5.common import read
from tools.validation.phase5.deadlines import same_fields
from tools.validation.listener_parity import read_trial
def load(root, name):
    p = Path(root) / name / "run"
    return read_trial(p / "paced0", read(p / "config.json"))
a, b = sys.argv[1:]
ref = load(a, "004")
for root, name in [(a, "001"), (b, "003"), (b, "006")]:
    other = load(root, name)
    assert not same_fields(ref, other, other["pcm"].shape[1])
PYTHON
```

## Check the later host buffer change

For the offline integration check only, assemble the same candidate with
runner `b6a51ede330d994ff9c35f02a856d97f55d50956`, the same `e0779f3`
wheel and the same E overlay. Rerun the targeted tests and both candidate
audit commands in the fresh stage. Compare the two CSVs against the
earlier outputs. Also check the changed CPU allocation path on captured
values. This does not time CUDA transfers or a new simulation.

```bash
taskset -c 21-31 "$LAB_PY" -P - "$C1" <<'PYTHON'
import sys
from pathlib import Path
import numpy as np
import torch
from tools.validation.listener_scaling import _store_fields
for name in ("001", "004"):
    with np.load(Path(sys.argv[1]) / name / "run/paced0/trace.npz") as data:
        fields = {k: torch.from_numpy(data[k]) for k in data.files if k != "truth"}
    trace = {}
    for i in range(480):
        _store_fields(trace, {k: v[i] for k, v in fields.items()}, i, 480)
    assert trace.keys() == fields.keys()
    for k, v in fields.items():
        assert trace[k].dtype == v.numpy().dtype
        np.testing.assert_array_equal(trace[k], v.numpy())
PYTHON
```

## Regenerate supporting development controls

In the isolated stage use the installed room and audio extras, USD bindings,
FFmpeg with Flite, and DynamicSound 1.1.0. For live A/D runs also prepare
`build/deps` and a separate unpacked 3.0.0 release in `build/v3`. Plan
commands print the proposed designs only. Live A and D use their own
reservation handling. No real capture or held-out inputs are needed.

```bash
export IAS_STEAM_LIBRARY="$R/build/libphonon.so" IAS_PRA_LIBRARY="$R/build/libias_specular.so"
mkdir -p fresh
"$LAB_PY" -P -m tools.validation.phase5.live A fresh/live --candidate installed --seconds 60 --repeats 3 --endurance --plan
"$LAB_PY" -P -m tools.validation.phase5.live D fresh/scale --candidate installed --seconds 30 --repeats 3 --plan
"$LAB_PY" -P -m tools.validation.phase5.motion fresh/speech --examples 3
"$LAB_PY" -P -m tools.validation.phase5.physical active --fixture
"$LAB_PY" -P -m tools.validation.phase5.physical fresh/fixture --session active/fixture.json
"$LAB_PY" -P -m tools.validation.phase5.external fresh/matched
```

These supporting commands generate new development measurements. The two
commands ending in `--plan` only print schedules. Use a fresh fixture directory. In the old worktree `build/fixture` contains
the earlier quiet control. The active generation is in `build/active`. The
two outputs are retained separately. Neither represents a physical trial.
