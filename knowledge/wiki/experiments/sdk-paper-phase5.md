# Phase 5 development benchmark

These pilots exercise the [matched comparison plan](../decisions/publication-roadmap.md#phase-5-run-matched-comparisons-on-dec-2528).
All inputs are development inputs. No physical acquisition or formal evaluation
is part of this workflow. Keep each attempt in a new directory.

## Offline physical checks

Use Python 3.12 with the SDK room extra, USD Python bindings and the qualified
native libraries from the [indoor benchmark](../../../examples/isaac_lab/indoor_benchmark.md).
Export `IAS_STEAM_LIBRARY` and `IAS_PRA_LIBRARY` as absolute paths to
`libphonon.so` and `libias_specular.so`. Run from the checkout root, place
outputs under the checkout and use a fresh destination for each run.

```bash
export PYTHONPATH="$PWD/src:$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p build/pilot
python -m tools.validation.phase5.physical build/placements.json --rooms first second
python -m tools.validation.phase5.physical build/fixture --fixture
python -m tools.validation.phase5.physical build/pilot/synthetic --session build/fixture/fixture.json
python -m tools.validation.phase5.external build/pilot/direct
```

The [placement generator](../../../tools/validation/phase5/physical.py) writes 24 takes
per room. Use one or two room names. Each session brackets two independent placements
per signed angle and distance with simultaneous ambient recordings. Keep the same
placement identifier for any repeats without repositioning. Record measured
dimensions, center and height relative to the floor at the room's horizontal center,
array yaw and speaker facing in world degrees, horizontal distance, source height
relative to the array, array-local azimuth (+X toward +Y), and angular and radial
uncertainty. WAV paths resolve relative to the sheet. A missing take stays in the sheet.
Use the same session command with a populated development sheet.

Use six-channel 16 kHz PCM16 with raw channels 2–5 (zero based), ordered
(−,−), (−,+), (+,+), (+,−) at ±33 mm. Supply a 48 kHz mono reference with
the [Phase 1 sequence](sdk-paper-acoustics.md), including a marker at 1–2 s
and two-second bursts at 3, 6, 9 and 12 s at 0, −3, −6 and −12 dB. The
[checker](../../../tools/validation/capture_check.py) screens for clipping,
gaps, repeated blocks, alignment and polarity. Retain review flags. Infer
one received origin per multichannel stream from the median marker offset.
This does not establish absolute propagation latency.

Compare recordings, analytic free field, Geometry direct and Geometry order
three. Scale the six active room faces to the supplied dimensions. Assume
omnidirectional elements, uniform absorption 0.4 and zero scattering.
Apply one declared source gain in dB to all simulation arms and repeat the
before ambient block synchronously at recorded gain. Score both ambient
controls independently. Keep one [50 ms detector](../../../tools/validation/paired_audio.py)
at −40.5 dBFS with its state intact across levels. Count active blocks and
correct bearings within 20° over all valid blocks fully contained in each
burst, including misses. Score each subsequent second as scheduled silence,
including tails. Repeat bearing scoring at the angular uncertainty endpoints.
Compare each segment's channel levels relative to its own nominal burst,
averaged in dB. Estimate the six signed interchannel delays by interpolated
correlation peaks. Independently compute spherical distances, delays at
343 m/s and 1/r pressure ratios. Perturb angle and radius separately. These
are sensitivity checks, with no adjustment to the matching threshold.

The fixture uses geometric delays and generated noise. It checks the reader
without hardware. The [external control](../../../tools/validation/phase5/external.py)
requires the optional [DynamicSound](https://github.com/vlsi-nanocomputing/dynamic-sound)
1.1.0 package. Run its simulator and the analytic SDK on identical two-second
16 kHz PCM16 noise with the same array and unity gain at one meter. Hold the
source at (1.5, 0.75, 0) m relative to the array or move it at −1 m/s along Y.
Multiply the analytic pressure by 4π to convert its 1/(4πr) convention
to 1/r before scoring. Set temperature for 343 m/s. DynamicSound retains a 33-tap air filter and
int32 output. The analytic path uses floating point without this filter.
Use midpoint geometry for 50 ms delay and channel-level comparisons and
endpoint azimuth for the same detector on both. No speed comparison applies.
