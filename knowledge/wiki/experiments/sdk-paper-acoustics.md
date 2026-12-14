# SDK paper | Acoustic validation

December 14, 2026. Phases 1A and 1B use previously inspected development
inputs. [[experiments/sdk-paper-baseline|Phase 0]] owns the live operating
point. [[experiments/physical-signal-comparison|September campaign]] owns
the original captures. Keep future evaluation stimuli and placements separate.

## Lab handoff

[Offline checker](../../../tools/validation/capture_check.py) uses the room
dependencies. Append two identical logarithmic sweeps and a distinct closing
marker to a 15 s mono 48 kHz PCM16 level sequence. The local development file
preserves every original sample. Check each six-channel 16 kHz PCM16 WAV
before moving the setup. Zero-based inputs 2–5 follow the nominal square
in the September campaign. The tool performs no acquisition.

```bash
python tools/validation/capture_check.py reference.wav --append-probes development.wav
python tools/validation/capture_check.py A.wav --seconds 28 --reference development.wav --angle 0
python tools/validation/capture_check.py quiet1.wav --seconds 30
```

- Exit 2 covers invalid format, wrong length, repeated or flat 50 ms blocks,
  duplicate channels, digital endpoints or unreliable alignment. Verify inputs
  before repeating. The marker screen retains the historical minimum absolute
  correlation 0.05 and maximum channel spread 5 ms.
- Exit 1 requests review. A 3 dB change flags a doubling of power, a 5 ms
  bookend shift exceeds the alignment screen and 1.5 samples is about half
  a side's maximum path delay. These are inspection cues, not acceptance
  limits. The checker compares chirp levels, or nominal burst halves for
  the older probe. Pair signs and delays use the nominal noise burst.
- Exit 0 still requires checking overruns, orientation on two axes, gain,
  playback settings, interference and analog distortion. A WAV alone cannot
  prove continuous capture or separate device clocks. The sweeps include
  the loudspeaker, surroundings and receiver together.

The local handoff in `build/validation/sdk-phase1-20261214/lab/` contains
`CHECKLIST.md` and `development.wav`. No capture took place. Six existing
level takes and two ambient controls were clear. Eight corrupted copies
triggered repeat or review, including a swap, inversion, level step and
bad marker. A synthetic round trip checks both bookends. The extended
sequence remains untested on the device.

## Reusable paired replay

Run at the checkout root with the SDK `room` extra. See the
[indoor installation](../../../examples/isaac_lab/indoor_benchmark.md)
for pinned dependencies. Use a fresh folder. Both WAVs in this example
are synthetic. The pair exercises a three-sample interchannel delay, a
change in level and a quiet tail.

```bash
export PYTHONPATH="$PWD/src:$PWD" OPENBLAS_NUM_THREADS=1
python -m tools.validation.paired_audio --fixture build/demo-pair
python -m tools.validation.paired_audio build/demo-pair/pair.json > build/demo-pair.json
```

[The scorer](../../../tools/validation/paired_audio.py) accepts relative
`recorded` and `simulated` WAV paths and a list of `segments` in the JSON.
Each row gives start and end in seconds and a clockwise bearing in degrees.
Use null only for scheduled quiet. Set `timed_bursts` only for isolated
bursts with known edges and a second of subsequent quiet or the end of the
file. Optional `ambient` adds a third replay at recorded level, repeating
all channels together. Input WAVs require matching channel order at 16 kHz.
Optional `positions_m` gives XYZ rows in that order. Default geometry is the
nominal four-channel square.

Set `recorded_origin_s` and `simulated_origin_s` to each stream's single
received reference origin. This adds an offset to scoring intervals only.
For a nonzero sample clock include `recorded_timestamps_ms` or
`simulated_timestamps_ms` with integer block starts. Supply channel masks
as Boolean rows under `recorded_validity` or `simulated_validity`.
Defaults are zero-based clocks and all channels valid. The tool rejects gaps
and partial blocks. Start a new replay for each uninterrupted take.

- Per-block output keeps the timestamp, masks, margin, decision, azimuth
  and ambiguity. The unchanged detector uses −40.5 dBFS on any channel,
  50 ms blocks, a 100 ms minimum and 100 ms allowed silence. Maintained DOA
  uses 250 ms of causal history. An invalid block without a decision is
  excluded from coverage. A missing bearing on a valid source block costs
  a miss. A bearing outside 20° costs both a miss and an extra.
- Per-segment summaries count only contained blocks. Response times use the
  first active contained endpoint and first inactive endpoint after the stop
  within one second, when detected. Signal statistics use the sample interval.
  These include channel RMS in dBFS, Welch power below 300, 300–1000, 1000–3000,
  3000–6000 and 6000–8000 Hz, and interpolated correlation lags in samples for
  lexicographic pairs, second channel relative to first. Null marks unavailable
  values including digital silence. Invalid channels suppress signal summaries.
- The fixture yields 20 crossings and 19 active blocks versus zero and zero
  during the burst. Two quiet extras persist on the louder side. The clean
  wheel and checkout agreed on every block. See the local `synthetic-pair.zip`
  for portable inputs, expected output, commands and source.
