# Development comparisons

Use these tools on development inputs only. The [study](../../../knowledge/wiki/experiments/sdk-paper-phase5.md)
defines the conditions, scoring and results. The [evaluation proposal](../../../knowledge/wiki/decisions/phase5-protocol.md)
covers reserved inputs. Keep them outside the development directories.

## Set up

Run from a checkout or an isolated stage with the same directory layout.
Use fresh output directories under that root. The live launcher needs
Isaac Lab on PATH and an available, scheduled GPU. Follow the
[indoor benchmark](../../../examples/isaac_lab/indoor_benchmark.md#acquire-a-new-run)
for the Lab interpreter, room dependencies and native libraries. For
comparisons, install the candidate wheel into `installed/` and the released
wheel into `build/v3/`. Verify import paths because both can report 3.0.0.

```bash
export PYTHONPATH="$PWD/installed:$PWD/build/deps:$PWD"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg
"$LAB_PY" -c 'import isaac_audio_sensors as sdk; print(sdk.__file__)'
```

## Plan live workloads

The following commands print designs without launching the simulator.
A compares single-array profiles. D measures scaling. E pairs the same
broadband inputs across loads and recorder settings.

```bash
"$LAB_PY" -m tools.validation.phase5.live A build/pilot/live --candidate installed --seconds 60 --repeats 3 --endurance --plan
"$LAB_PY" -m tools.validation.phase5.live D build/pilot/scale --candidate installed --seconds 30 --repeats 3 --plan
"$LAB_PY" -m tools.validation.phase5.paced build/high --host elab1 --blocks 3 --seconds 8 --plan
"$LAB_PY" -m tools.validation.phase5.paced build/high --host elab3 --blocks 3 --seconds 8 --also-20hz build/low --plan
```

On the assigned host, remove `--plan` for that host's design. Check space
and GPU isolation first. Keep every attempt, including missed deadlines.
Use `--resume` only on an idle, unchanged queue. E permits one
`--retry-contaminated` after review of documented external GPU activity
on a closed queue. Retain both attempts.

## Replay or generate controls offline

Motion uses FFmpeg with Flite or a [list of voice pairs](../../../knowledge/wiki/experiments/sdk-paper-phase5.md#motion-speech-and-brief-cues).
The physical tool creates a blank sheet. Fill in the [measurements and WAV paths](../../../knowledge/wiki/experiments/sdk-paper-phase5.md#offline-physical-checks)
before running the session command. The external comparison requires DynamicSound 1.1.0.

```bash
mkdir -p build/pilot
"$LAB_PY" -m tools.validation.phase5.motion build/pilot/speech --examples 3
"$LAB_PY" -m tools.validation.phase5.physical build/placements.json --rooms first second
"$LAB_PY" -m tools.validation.phase5.physical build/pilot/recorded --session build/placements.json
"$LAB_PY" -m tools.validation.phase5.external build/pilot/external
```

## Recompute tables and figures

Use the raw A–D parent folder and a new destination. Check the attempt
ledger and [replay criteria](../../../knowledge/wiki/experiments/sdk-paper-phase5.md#rebuild-the-comparisons)
before interpreting results. Add `--rerun-motion` to recompute estimates.

```bash
"$LAB_PY" -m tools.validation.phase5.analysis build/pilot build/figures
"$LAB_PY" -m tools.validation.phase5.recheck build/pilot --sensitivity build/figures/sensitivity.csv
"$LAB_PY" -m tools.validation.phase5.figures build/figures
```

For E set `P1` and `P3` to the two 60/30 run roots and `L3` to the 20/15
root. For a build comparison, append `--prior OLD1 OLD3` to `matched`
with the corresponding control roots. The two figure commands can also
run from a review bundle containing the tables and plotting modules.

```bash
"$LAB_PY" -m tools.validation.phase5.deadlines "$P1" "$P3" high --sidecars
"$LAB_PY" -m tools.validation.phase5.deadlines "$L3" low --lower-rate
"$LAB_PY" -m tools.validation.phase5.matched "$P1" "$P3" "$L3" matched
"$LAB_PY" -m tools.validation.phase5.deadline_figures high
"$LAB_PY" -m tools.validation.phase5.deadline_figures low --matched matched/rates.csv
```

Use `scope=fixed` in `runs.csv` for the first four listeners. Keep
`scope=all` separate. After one second, the eight-second designs have
1,680 fixed listener observations at 60 Hz and 560 at 20 Hz. Compare
ready, copied and loop finish times against the original schedule. WAV
append contributes only when enabled. Final file close falls outside the
deadline. Use `matched/rates.csv` for common physics ticks and equal
wall-time budgets.

## Reproduce archived studies

Use the archived environment and pinned revisions for old scores. Retrieve
the exact assembly, restore locations and original two-endpoint pilot from
Git. The repeat used SDK `e0779f3` with runner `b6a51ed`.

```bash
git show 26c90c2:tools/validation/phase5/README.md
git show 26c90c2:tools/validation/phase5/repeat.md
git show 26c90c2:knowledge/wiki/experiments/sdk-paper-phase5.md
```
