# Reproduce the candidate repeat

This is a development workflow. It uses only the three previously used
noise pairs and motion phases, with seeds 518000 through 518002. Leave
reserved inputs out of the paths below. Run live commands only in fresh
stages on the assigned, scheduled GPUs.

## Redraw the local review figures

From the extracted ZIP root use Python 3.12, NumPy 2.4.6 and Matplotlib
3.10.8. The following two commands need only the included source subset
and tables. They do not read microphone recordings or launch Isaac.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg
python3 -m tools.validation.phase5.deadline_figures high
python3 -m tools.validation.phase5.deadline_figures low --matched matched/rates.csv
```

Run `python3 tables.py .` to regenerate the five Markdown tables in the
extracted review folder.

The high folder covers 60 Hz observations and 30 Hz RGB-D on both hosts.
The low folder covers 20 Hz observations and 15 Hz RGB-D on eLab3.
The nominal microphone rate is always 16 kHz and acquisition runs at 60 Hz.
Filter `runs.csv` by `scope=fixed` to see the same four listeners at all
loads. Keep the all-listener diagnostics separate.

- `attempts.csv` includes technical failures. Timing and quality failures
  stay in the estimate. There is one clock per batch shared across rows.
- `ticks.csv` includes every physics tick. At 20 Hz only every third row
  is an observation. The other rows have blank completeness fields. They
  still have waveform acquisition, host capture and loop finish times.
- `runs.csv` uses ticks after tick 60. Divide the sum of `complete_fixed`
  when `ready_ms` meets the selected budget by 1,680 at 60 Hz or 560 at
  20 Hz. Repeat with `copied_ms` and `done_ms`. WAV append occurs only
  in the enabled arm. All elapsed times include backlog. The file close
  and any later disk flush are outside the deadline. In the lower-rate
  table `finished_1tick` uses all 420 physics ticks and 1000/60 ms.
- `quality.csv` retains the runner's listener checks after 0.75 s,
  including maximum gap in observation periods and the two onset indices
  measured from start. `sweep.csv` splits the 1, 2 and 3 observation-period
  budgets by camera phase. A due camera coincides with every fourth
  20 Hz observation and every second 60 Hz observation.
- `paired.csv` records differences within each input block. A load
  contrast subtracts four rooms. A writer contrast subtracts recording
  off. The strict and latest readers compare the same next-observation
  pose with no hindsight. Convert sample age from observation periods
  to ms using the nominal observation rate. Each run has 1,676 or 556
  next-pose row queries at 60 or 20 Hz, respectively.
- `matched/rates.csv` checks the nine shared acquisition and geometric
  fields and 22 aligned observation fields for every listener. Each
  observation starts at its own validated window boundary. The comparison
  scores the first four listeners at common
  physics ticks 63, 66, …, 480. Here `fast` means 60/30 and `slow`
  means 20/15. The two cutoffs are one and three **physics** ticks
  (1000/60 and 50 ms) for both settings. Gained and lost count changes
  in complete sets independent of lateness. `matched/builds.csv` compares
  the two 60/30 grids with the earlier integrated control. The changed
  field and set checks cover all listeners and include startup. Joint
  counts use the fixed four after the first second.

## Identify the inputs

The benchmark worktree is on eLab1. The SDK wheel is from `e0779f3`.
The shared runner revision is `b6a51ed`. The eLab1 launcher was the
previous overlay `ca3aad9`. The eLab3 overlay `01f23f9` adds rate
interleaving with unchanged 60/30 launch commands. Neither assembly uses
an editable SDK. Both stages are separate from the original lab checkouts.

```bash
set -euo pipefail
R="$HOME/.codex/worktrees/ias-phase5/isaac-audio-sensors"
V="$HOME/outputs/ias-phase5e-b6a51ed-dev-20261218"
B=phase5e-b6a51ed-dev-20261218
P1="$R/build/$B/pilot"
P3="$R/build/$B-e3-closed/pilot"
L3="$R/build/$B-e3-closed/lower"
OLD1="$R/build/phase5e-restored/pilot"
OLD3="$R/build/phase5-e3-check"
cd "$R"
```

For a new restore instead of these local copies, use a fresh destination.
Check the mount and storage reserves first. The old comparison and new
repeat have distinct batch identifiers. The eLab3 data was created at
its project home.

```bash
df -h "$R"
findmnt -T "$R"
T=$(mktemp -d "$R/build/repeat-readback-XXXXXXXX")
cd "$HOME/Desktop/research-storage"
python3 -B restore.py audio-phase5e-b6a51ed-dev-20261218-elab1 "$V" --to "$T"
python3 -B restore.py audio-phase5e-dev-20261218-elab1 "$HOME/outputs/ias-phase5e-dev-20261218/pilot" --to "$T/old"
V="$T/ias-phase5e-b6a51ed-dev-20261218"
P1="$V/pilot"
OLD1="$T/old/pilot"
OLD3="$T/old-elab3"
P3="$T/fast-elab3"
L3="$T/slow-elab3"
A=elab3:projects/research-storage/audio
rsync -a --checksum "$A/$B/pilot/" "$P3/"
rsync -a --checksum "$A/$B/lower/" "$L3/"
rsync -a --checksum "$A/phase5e-dev-20261218/pilot/" "$OLD3/"
cd "$R"
```

## Assemble the isolated stage

Use the two revisions below for the installed candidate and analysis.
To reproduce the original timed launches exactly, substitute the
corresponding launcher overlay above for `E` before exporting the tools.
The later analysis revisions do not change the runner or trial stimuli.

```bash
D=b6a51ede330d994ff9c35f02a856d97f55d50956
E=cb3e2a763a4960598912cfe47411631cf2b7822c
S=$(mktemp -d "$R/build/e-study-XXXXXXXX")
git archive "$D" tools examples tests pyproject.toml | tar xf - -C "$S"
git archive "$E" tools/validation/phase5 tests/unit/test_phase5.py tests/unit/test_paced.py | tar xf - -C "$S"
cp "$V/env.sh" "$S/"
WHEEL="$V/dist/isaac_audio_sensors-3.0.0-py3-none-any.whl"
sha=40f4dc33093410e135167604659671037736ea21677d60feb708170d7b1aafd2
echo "$sha  $WHEEL" | sha256sum -c -
/opt/isaac/current/.venv/bin/python -m zipfile -e "$WHEEL" "$S/installed"
cd "$S"
source env.sh
"$LAB_PY" -P -c 'import isaac_audio_sensors as a, tools.validation.listener_scaling as r; print(a.__file__,r.__file__)'
```

The archived `env.sh` uses each lab host's configured native libraries
and packages. Confirm both printed imports are inside the stage. The
reproduction repository alone predates D's integrated runner.

## Recompute the results from the raw traces

Run on eLab1 in the assembled analysis stage. The reader checks the plans,
clocks, all saved fields on common listeners, raw audio, reopened WAVs,
yaw, camera frames, render generations, copy summaries and per-tick writes.
A validation failure must be investigated before interpreting plots.

```bash
export PYTHONPATH="$S/installed:$S:$R/build/deps:$R/build/external"
export MPLCONFIGDIR="$S/mpl"
taskset -c 21-31 "$LAB_PY" -P -m pytest -q -o pythonpath= tests/unit/test_{phase5,paced}.py tests/integration/test_{audio_runtime_performance,indoor_comparison,indoor_runtime_quality,lab_isolation,lab_perception_scoring,motion_response}.py
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.deadlines "$P1" "$P3" high --sidecars
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.deadlines "$L3" low --lower-rate
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.matched "$P1" "$P3" "$L3" matched --prior "$OLD1" "$OLD3"
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.deadline_figures high
taskset -c 21-31 "$LAB_PY" -P -m tools.validation.phase5.deadline_figures low --matched matched/rates.csv
```

## Rerun live development trials only

Use separate fresh launch stages with the corresponding overlay and
installed wheel. For eLab3, copy the prepared eLab3 launch stage from
eLab1 to a new directory under `~/projects/research-storage/audio`.
On each host enter its stage and source `env.sh` again. Use the local
configured Isaac installation and existing license acceptance. Verify
the mount, GPU, SDK import and plan. Schedule around other jobs. The
launcher acquires the host reservation locks and project GPU lock once
per launch. No additional GPU lock is needed.

```bash
source env.sh
df -h .
findmnt -T .
nvidia-smi
"$LAB_PY" -P -c 'import isaac_audio_sensors as a, tools.validation.listener_scaling as r; print(a.__file__,r.__file__)'
args=(pilot --blocks 3 --seconds 8)
case "$(hostname)" in
  elab1) ;;
  elab3) args+=(--also-20hz lower) ;;
  *) exit 2 ;;
esac
"$LAB_PY" -P -m tools.validation.phase5.paced "${args[@]}" --plan
"$LAB_PY" -P -m tools.validation.phase5.paced "${args[@]}" >queue.log 2>&1
```

Keep every attempt. Use `--resume` only for an unchanged, idle queue.
After a documented external GPU contamination and a closed queue, review
the monitor and use the same arguments with `--retry-contaminated` once.
Keep both logs and attempt folders. Never retry a poor timing or quality
outcome. No command here opens or creates a held-out input set.
