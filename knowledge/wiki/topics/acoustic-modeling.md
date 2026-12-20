# Acoustic modeling

A microphone array receives a mixture. Propagation produces one waveform
per microphone for a requested time window. [Perception](direction-estimation.md)
then estimates activity and direction from those channels. Use the
[signal contract](public-contracts-and-recording.md) for masks, units and
separate supervision.

## Microphone geometry

Choose `mono`, `stereo_y` (alias `two_mic_y`), `quad_front` (alias
`quad_cross`) or `tetrahedral` with a positive spacing. Custom arrays supply
ordered microphone IDs and local XYZ positions in meters. The array pose
maps these offsets into world space using its XYZW quaternion. Check
[estimator requirements](direction-estimation.md#choose-an-estimator)
before choosing spacing, geometry and sample rate. Stereo can leave two
mirror bearings. Elevation requires rank-three geometry.

## Choose a propagation model

Set the scene's `AcousticEnvironmentSpec` or the TOML `[environment]` table.
The analytic backend chooses its solver from the topology. Set solver
options in `[audio.analytic_acoustics]` or the backend constructor.

| Environment | Solver | Controls and limits |
| --- | --- | --- |
| `free_field` | `free_field_direct` | Direct propagation in Core. Order 0. |
| `half_space` | `half_space_image_source` | A floor at local z = 0. Order 0 for direct sound, 1 for one material-dependent reflection. |
| `shoebox` | `pyroom_shoebox` | Optional `room` extra. Six surfaces with individual absorption. |
| `polygon_prism` | `pyroom_polygon_prism` | Optional `room` extra. Simple horizontal footprint, one wall per edge and a matching ceiling. |
| `surface_set` or a prepared USD scene | [Geometry Acoustics](geometry-acoustics.md) | Analytic rejects this topology. Prepare a scene and configure the native providers separately. |

Core reports `analytic_acoustics` at L2. The optional L3 Geometry backend
requires configuration. Run `isaac-audio-sensors capabilities` in the target
runtime to check dependencies. The frame reports the selected solver,
provider and environment. For USD discovery and anchor resolution, see
[Isaac Sim and Kit](isaac-sim-and-kit.md).

Only closed analytic rooms accept air absorption and ray tracing. The
supported PyRoomAcoustics provider computes impulse responses at the
configured speed of sound. The SDK checks containment in local coordinates
and verifies the room's sound speed. Invalid settings fail without silently
dropping solver options. If a topology and its solver settings conflict,
the stream retains its previous arrival history for a valid retry.
A stream can reuse up to four responses for
unchanged geometry and solver settings. Source samples stay on the SDK
clock, so reusing a response never replays an earlier emission.

## Motion and Doppler

The backend retains emission history across windows. A source can still
be audible after it stops. Moving paths use the emission time implied by
the changing travel distance. That delay produces Doppler. The separate
`doppler_factor` helper estimates the frequency ratio at a pose.

For moving closed rooms, a bracketed pose history can divide a capture
into segments. Each segment refreshes geometry at the midpoint and uses
the same response and direct-path calculation as an ordinary window.
Free field and half space use one window with continuous motion. See
[the clock decision](../decisions/continuous-acoustic-clock.md) for
teleports, stale poses, interpolation, reset and late-field limits.
[Lab entity acquisition](isaac-lab-integration.md) has its own motion
approximation.

## Gain and asset amplitude

The acoustic signal path for each microphone is

```text
source samples × source gain
        ↓
propagation and signed directivity
        ↓
direct sound × transmission + reflected sound
        ↓
microphone gain and channel response
        ↓
sum sources → noise and electronics → received samples
```

Generated and file-backed samples retain their original scale. Amplitude
gain is `10 ** (gain_db / 20)`, so about +6.02 dB doubles amplitude.
Core direct propagation uses pressure proportional to `1 / (4πr)`.
Closed rooms already include distance loss in their responses. Digital
amplitude alone cannot establish sound pressure level.

## Entity directivity

Set `AudioSourceSpec.directivity` and `MicrophoneSpec.directivity` separately.
The first-order patterns use these coefficients in `a + (1 − a) cos θ`.

| Pattern | a |
| --- | ---: |
| `omni` | 1 |
| `cardioid` | 0.5 |
| `supercardioid` | 0.37 |
| `figure_eight` | 0 |

A directional entity needs an orientation. Negative lobes invert polarity.
For a stationary analytic pair, the direct-path angle weights the entire
response. Moving image paths can evaluate direction at emission and reception.
[Native geometry](geometry-acoustics.md) computes separate departure and
arrival angles for specular paths. Author frequency-dependent microphone
response under `audio.effects.channel_response.<mic>.frequency_response`.

## Effects and electronics

Effects default to identity. Channel response supports gain corrections,
fractional delay, polarity and frequency response. The mixture stage
supports seeded noise, ambient coherence, clock jitter and drift,
saturation, clipping, quantization, TPDF dither and automatic gain control.
Configuration parsing rejects unknown keys and nonfinite values. Each
active stage checks its range and backend support. A saved calibration
profile has no automatic effect on the signal.

## Occlusion and materials

For analytic sensors in Isaac Sim, PhysX queries the direct segment from
each source to each microphone. Authored losses, nominal presets or
`unknown_material_loss_db` supply broadband or banded attenuation. Use
`ias:acoustic_partition_id` to group fragments of one partition. Otherwise
each prim path counts separately. One curve applies per partition and
sequential losses add in dB. Conflicting curves and incomplete queries
fail capture. The [live correction](../implementation_phases/r8-analytic-acoustics-backend.md#pre-072-follow-up--live-occlusion-correctness)
covers solid-collider traversal and duplicate hits.

`SourceOcclusion` carries per-microphone blocked state and losses. Material
evidence belongs in `acoustics_state`. Apply the loss only to direct sound.
A change between windows can produce an abrupt level transition. Reflected
obstruction, diffraction and thickness-dependent transmission fall outside
this model. The CUDA free-field entity path excludes occlusion. Geometry
owns its own transmission and rejects precomputed analytic losses.

See [materials and scene preparation](geometry-acoustics.md#scene-and-materials)
for source bands, scattering and proxy geometry. Measured absorption does
not imply measured transmission. Use the [fidelity criteria](../decisions/robot-audition-fidelity.md)
and [physical comparisons](../experiments/physical-signal-comparison.md)
when interpreting simulations.
