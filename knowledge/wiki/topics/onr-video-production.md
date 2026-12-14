# ONR Video Production

The series shows what the microphone array receives, what the SDK estimates and
how a downstream controller can point a camera. A target entering the camera
field of view shows pointing only. None of the films establishes recognition,
navigation, a learned policy, a calibrated physical mount or field readiness.

## Deliveries and review

The original nine-film catalog remains in `evidence/onr_demo/`. The table lists
the separate revised deliveries under `evidence/`. These local directories
contain the media, methods, credits and validation records. Review decisions
apply to the versions or components named below.

| Film | Duration | Current directory | Review |
| --- | ---: | --- | --- |
| 1 · Office events | 40 s | `onr_video1_final/` | Original edit approved |
| 2 · Door and camera pointing | 32 s | `onr_video2/` | Original edit approved |
| 3 · Moving truck | 23 s | `onr_video3/` | Original edit approved |
| 4 · Hospital door | 30 s | `onr_video4/` | Technical checks passed, review pending |
| 5 · Competing machines | 30 s | `onr_video5/revision2/` | Initial soundtrack approved, revised pointing and presentation technically checked |
| 6 · Garage materials | 40 s | `onr_video6/revision2/` | Full-wall audio comparison approved, presentation revision preserves that audio |

Videos 1–3 also have 1440p `master_fov_direct_path_1440p.mp4` copies.
These add scene references while preserving the original edits, durations and
AAC streams. Videos 5 and 6 retain their original versions beside revision 2.

## What the demonstrations show

### 1 · Office events

A fixed-base Alex V2 turns toward three successive sounds in a furnished office.
The model uses a direct free-field path. Furniture is visual only. Each error
below is conditional on a resolved direction. The compass can hold a measured
direction for three seconds, so visible time differs from the detection count.

| Event | Emitting windows | Resolved direction windows | Median error when resolved | First target in camera FOV |
| --- | --- | --- | --- | --- |
| Door, onset 4 s | 84 | 16 | 0.74° | 5.70 s |
| Telephone, onset 15 s | 140 | 38 | 0.29° | 15.05 s |
| Radio, onset 27 s | 160 | 123 | 0.93° | 28.95 s |

The telephone was already close to the camera field of view. The first visible instant alone cannot establish a pointing response or recognition.

### 2 · Door and camera pointing

A 16-second comparison is replayed from the robot cameras. Both views use the
same opening at 3 s. Audio gives its first cue at 3.10 s and brings the target
into view at 5.15 s. The scripted visual comparison arrives at 8.00 s.
The 2.85 s difference applies to this sequence only. Keep the trimmed
`DoorCreaking.mp3`, fixed −70 dBFS threshold and local 50 ms direct-path
pre-roll together. The adapter holds pose within each window. All 320 windows
replay sample-identically.

### 3 · Moving truck

After two silent seconds the truck travels at 8 m/s through the City scene.
All 460 direct-path windows replay identically. Direction availability was
89.3% over the film and 97.9% after onset. In the scored portion there were no
missing directions. The 95th-percentile current-world bearing errors were
3.13° approaching, 4.22° passing and 2.07° receding. This outdoor speed has
no corresponding indoor Geometry qualification.

### 4 · Hospital door

A constant-level monitor plays behind a moving door. The controller points
while the door is open and holds the pose for the comparison. The leaf and
its acoustic proxy move together through the prepared 106-surface scene.
Direct transmission, first-order reflections, selected-route diffraction
and diffuse pressure contribute to all four channels.

The same emitted phase at 10–12, 19–21 and 28–30 s gives the following comparison.

| Channel | Closed loss | Reopened minus open |
| --- | ---: | ---: |
| Front | 14.32 dB | +0.00001 dB |
| Right | 12.26 dB | −0.00002 dB |
| Rear | 12.30 dB | +0.00002 dB |
| Left | 11.03 dB | +0.00005 dB |

All 600 windows replay identically. Attenuation briefly reverses during motion.
The 50 ms scene updates support this sequence only. The separate motion tests
used 2.5 ms updates. Door losses are model parameters.

### 5 · Competing machines

Two fixed emitters in the Warehouse are about 3 m away and 90° apart.
The 16 kHz, 750 ms WPE localizer receives the microphone mixture without a
source count. Stable intervals met the scene criterion in 201/201 windows.

| Stable interval | Correct sets | 95th-percentile maximum matched error |
| --- | ---: | ---: |
| Quiet, 0–3 s | 30/30 | No observations |
| Fan, 5–7 s | 20/20 | 0.78° |
| Both sources, 9–20 s | 110/110 | 3.92° |
| Compressor, 23.9–25 s (held pose) | 11/11 | 0.38° |
| Quiet, 27–30 s | 30/30 | No observations |

The compressor interval begins **after** the final turn. Including the rotation
from 22–25 s, just 76.7% of sets were within 15°, below the earlier 85% criterion.
Maximum error reached 21.01°. The revision retains all 300 windows and all
900 display states, including the transition errors.

### 6 · Garage materials

The Garage by IU Indianapolis University Library (CC BY 4.0) uses 112 acoustic
rectangles with an open top. Two fixed-pose captures replay identical impacts
and scrapes. Only the exposed wall treatment changes from `pra.brickwork`
to `pra.ceiling_fibre_absorber`. Geometry, scattering, emission, cameras and
gain stay matched. Direct sound, second-order reflections and statistical
diffuse pressure are enabled. NLOS is disabled.

| Fall in front-microphone residual energy | 16,384 rays, 4 s | 65,536 rays, 8 s control |
| --- | ---: | ---: |
| Impact, 1.35–4.8 s | 49.26 dB | 51.16 dB |
| Scrape stop, 8.1–11.8 s | 30.23 dB | 31.68 dB |

All 480 production and control windows replay identically. These are declared
material models. The original catalog used a shoebox and a +3.2 dB change
in received mixture level. It did not measure the visible furniture.

## Remaining ONR deliveries

- **7 · Audio and vision.** Demonstrate hearing, orientation, sight and association
  through the actual consumer. Show unconfirmed cases and identify authored visuals.
- **8 · Dataset.** Verify the chosen recording and replay path. Show the
  [separation of observations and supervision](public-contracts-and-recording.md#dataset-supervision).
- **9 · Real and simulated microphones.** Align the quantities in the
  [25-take bench comparison](../experiments/physical-signal-comparison.md).
  The original film overlays 5,440 windows on a separate simulation with a
  simulated soundtrack. Preserve the −3 dB activity mismatch of 230/234 physical
  versus 0/234 simulated windows. A revised comparison is still open.

Each revision needs an agreed brief, a scenario check, excerpt review and
full technical and media verification. SDK tests alone cannot approve a film.

## Production and verification

`local/onr/README.md` describes the
runtime, asset setup and commands for `local/onr/run.py`. The generator, licensed
inputs, original recordings and renders stay outside the distributed SDK.
Use fresh `--work` and `--out` directories for new captures. Preserve original
assets, license terms, credits, recordings, reports and approved outputs.

1. Use the approved Alex V2 assembly and nominal four-channel, 35 mm radius
   array. Check materials, scale, furnishing, camera transforms and lighting.
   Capture articulation and render on RTX. Keep acquisition and pose replay separate.
2. Use licensed natural sound and the recorded microphone mixture with a
   documented constant presentation gain. Preserve silence and decay. Use the
   SDK compass and RMS views, synchronized to completed observations. Show
   ambiguity and unavailable measurements. Document any causal display filtering.
3. Use US English, Nimbus Sans and restrained labels. In external views show
   the actual 65° camera field in cyan. Green marks the direct path. Use
   orange for blockage only where geometry checks support it. Identify overlays
   as scene references. They reveal neither estimated range nor source identity.
   Omit them from camera POV and omit audio paths from visual-only panels.
4. Verify sample replay, direction expiry, unchanged poses across comparisons,
   full decoding at 30 fps, synchronization and clipping. Review the excerpt
   before the full render and check the complete encodes before delivery.

The retained 12 sessions and standalone traces migrated 8,780 records to frame
v4 with integrity references updated. Original scores, observations, poses,
clocks, microphone samples and delivered films were preserved.
