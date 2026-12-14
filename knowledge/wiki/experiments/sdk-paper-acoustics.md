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
