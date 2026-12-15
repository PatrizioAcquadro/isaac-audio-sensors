# SDK paper | Profiling, isolation and synchronization

December 14, 2026. Development checks on the [[experiments/sdk-paper-baseline|Phase 0]]
probe. The baseline used the unchanged SDK at `d6d5b73`. The [benchmark guide](../../../examples/isaac_lab/indoor_benchmark.md)
gives the commands and timing boundaries. The local evidence is under
`build/validation/sdk-3a-4a-4c-20261214/`. See `WORKLOG.md` for the advance
criteria, `COMMANDS.md` for reproduction and `REPORT.md` for the handoff.

## 3A | Matched cost

Each launch used the same RTX 4090, 64 rigid cubes, scripted poses, shared
640 × 480 RGB-D camera and one moving voice in the public room. The qualified
Steam Audio library and Phase 0 specular bridge rendered third-order reflections.
The workload used four channels at 16 kHz, 60 Hz physics, a 200 ms context,
coherence 0.98 and 10 Hz reads. The no-audio control retained pose updates.
The acquisition control stopped at the CUDA mixture. The recording control
added the SDK's synchronous float WAV writer after each tick's consumer work.
All audio modes kept the same in-memory waveform capture.

Four seconds per launch cover the probe once. The first second contributes
to wall rate and startup, leaving 30 steady six-tick intervals per launch.
The second block reversed both camera and mode order. The 1 s reset
prefix is separate. These measurements reuse one signal. Sparse tails
describe the observed launches only.

Two further pairs at 30 Hz reversed full and record order to investigate
the tail. The table gives ranges across launches. Work is mean time spent in
six ticks, including all checks and copies, excluding pacing. The last block
starts immediately before acquisition on the sixth tick. Scheduled delay
starts at the intended endpoint. Both end at CUDA readiness.

| Camera | Mode | Runs | Work, ms | Last block p95, ms | Scheduled p95, ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 15 Hz | Off | 2 | 23.4–26.3 | n/a | n/a |
| 15 Hz | Acquire | 2 | 41.3–48.0 | n/a | n/a |
| 15 Hz | Full | 2 | 49.2–55.5 | 11.4–12.8 | 21.5–24.1 |
| 15 Hz | Record | 2 | 49.1–54.3 | 11.6–11.9 | 21.3–23.2 |
| 30 Hz | Off | 2 | 34.4–38.9 | n/a | n/a |
| 30 Hz | Acquire | 2 | 52.5–57.5 | n/a | n/a |
| 30 Hz | Full | 4 | 61.5–70.4 | 12.4–19.0 | 24.7–33.1 |
| 30 Hz | Record | 4 | 60.9–70.2 | 11.8–15.0 | 22.8–25.8 |

All 20 paced launches passed the sampled load check. All 12 perception
launches passed both original short gates. Across them, 480/480 observations
arrived at 9.95–9.96 Hz. No windows were lost and none of the 360 steady
deliveries exceeded 100 ms late. Of 3,600 steady physics ticks, 358 finished over one tick late.
Backlog peaked at two ticks. The worst steady delivery took 34.8 ms.
That tick started 0.06 ms late, spent 14.1 ms in simulation and camera work,
6.4 ms acquiring and 14.2 ms between acquisition and readiness. The other
repeats did not isolate a cause for simultaneous slow stages.

**Attribution.** At 15 Hz, acquisition dominated full-mode work (19–22 ms
per interval), followed by the camera (12–13 ms), the simulation step (10–11 ms)
and work after acquisition (6–7 ms). At 30 Hz the camera cost 23–27 ms,
ahead of acquisition at 20–23 ms. Two separate synchronized diagnostic
passes measured four active windows each. Per window the native producer
took 14.6–14.9 ms, pose preparation and readback 2.3–2.4 ms, host-to-CUDA
mixture transfer about 0.37 ms, history insertion 1.4–1.5 ms, localization
5.3–5.4 ms and detection about 2.5 ms. Physics took 10.4–10.9 ms. Lab
did most rendering work when fetching camera data. The camera capture took
12.6/24.9 ms at 15/30 Hz. Nested costs overlap. A CUPTI subscriber conflict
prevented kernel-level timing.

**Recording.** Live writing added 0.65–0.80 ms of measured work per six
ticks including device readback, block construction and append. This cost
is smaller than run-to-run variation. The six main WAV closes took
0.82–14.74 ms outside the loop, with the two longest in 30 Hz runs.
Full and record archive export took 2.5–2.8 ms separately. Library close
does not measure durable storage. These measurements cover the continuous
waveform writer only. No speed advantage follows from the lower recorded
tail in some pairs.

**Quality.** Each run repeated the same 22/22 complete active sets after
startup (24/24 overall), one quiet extra, one unresolved tail, one unavailable
first read and no misses. Both onsets took one 100 ms bin on the scoring grid.
The separate 10 ms energy diagnostic gave 90 and 80 ms to the corresponding
audio endpoints, with scheduled wall responses of 100–124 ms. All matching
PCM and Lab tensors were identical to the original four-second prefix. Scalar
counts and activity agreed throughout, with direction differences below
0.00006°. This supports regression comparisons on the same fixture. It
establishes neither speech accuracy nor sustained delivery.

## 4A | Independent environments

The [isolation probe](../../../tools/validation/lab_isolation.py) exercised
analytic CUDA, third-order native Geometry with the original seeded self-noise,
and the same native room without noise. These are three treatments of the
same development inputs. Each used three distinct source positions. After
49 ticks in mid-burst B moved and C reset. A used its uninterrupted
solo trajectory as a reference. B used the same pose change in isolation.
C used a fresh prefix. Each native row owns its own acoustic session.

Two issues affected the first comparison (`iso-before/`).

- Native B and C differed from a naive solo reference at channel 0, sample 0,
  during leading silence. Reversing rows exchanged the noise. The effects
  stream includes the stage key `geometry-env-{slot}`. A one-row run normally
  gets slot zero. Matching only the seed failed to reproduce slots one and
  two. The corrected solo reference uses the target slot's stage ID. No
  production random stream changed. The independent no-noise control also
  checks exact reordering without any slot substitution.
- When C restarted, the number of rows ready for localization changed.
  Exact comparison first detected a bearing difference in analytic A at
  step 102 and native A/B at steps 54/66. The largest change was 0.000016°.
  The cross-shape replay criterion is 0.1° on valid bearings only. Samples,
  clocks, flags, unavailable values and counts still require exact agreement.
  The 20° quality gate is unrelated.

With matched inputs (`iso-matched/`), all isolation comparisons passed.
Saved blocks replayed in isolation preserved all 18 observation fields within
those criteria. Source-ID changes at fixed slots left both PCM and policy
outputs unchanged. Separately reversing scoring directions and removing
direct-path power each changed 24 reference windows in a 40-window replay.
Zeroing the scheduled count changed the annotation on every row. None changed
observations. The live square had no ambiguous or truncated directions.
Separate projection and capacity tests cover nonzero ambiguity and truncation.

## 4C | Acquisition and delivery

All 1,920 main RGB-D reads had advancing frame and render counters, valid
color and depth, and no adjacent identical RGB frames. Their timestamps are
the Lab readout steps. Exposure time remains unknown. In 16 audio launches
the 240 ticks per launch produced 64,000 samples per channel in the repeating
266, 267, 267 pattern. Every 10 Hz endpoint consumed another 1,600 samples.
The loaded runs exercised 4 s of drift per launch, with a separate 1 s reset.
Checks for damaged archives cover duplicate frame indices, omitted data,
incorrect timing, invalid masks and one-sample shifts.

In the separate 108-tick isolation probe, A and B each accumulated 28,800
samples and 18 fresh reads. C had 28,799 and 17. Its two episode clocks
floor the 49- and 59-tick intervals separately. A deferred read at tick 60
returned the current window after skipping delivery at ticks 48 and 54.
Its entire PCM stream matched normal polling. Repeated reads consumed nothing.

**Confirmed defects.** The auxiliary 10 ms onset diagnostic could count the
previous window's exclusive end as a response to its next sample. A constructed
case reported 0 ms and a negative wall bracket. The corrected check starts at
the tick containing that first sample, returning 100 ms in the example.
Recomputing all 78 retained onset entries from the original and Phase 0
captures changed none. The 100 ms scorer and predictions stayed unchanged.

A 1,601-sample pose gap cleared context on both paths. Geometry also marked
the first returning block discontinuous, counting the same gap twice.
Both native controls reproduced this at cursor 15,467. With one earlier
explicit reset the counter rose from 1 to 2 to 3. The [component regression](../../../tests/isaac/test_geometry_entity_effects.py)
reproduced it on one row with the neighbor at zero. See
[[topics/isaac-lab-integration|Lab integration]] for counter semantics.

## Checks after the corrections

After `7d000fc` the two native counters stayed at 2 across recovery.
Both acquisition flags remained. Neither path reused a stale direction.
The first valid return came at 18,401 samples, one full context after the
gap. Each of three configurations passed its 23 checks. These comparisons
share traces. All nine saved streams matched their pre-fix captures exactly.
Only the native counts changed in the boundary sequences.

The six separate audio reruns preserved clocks, PCM and outputs, including
the reset prefixes. The four perception runs passed with 160/160 updates.
Scheduled p95 rose to 27.5–36.1 ms. The 15 Hz acquisition-only control
briefly accumulated ten ticks of backlog. Its camera, physics and native
acquisition all slowed. It ended at one tick with no sample loss.

Eight further launches reversed the perception pairs and placed two
15 Hz acquisition repeats next to audio-off controls. The two acquisition
runs took 44.7 and 44.8 ms per six ticks and ended with no backlog. The
four perception runs passed with 160/160 updates and scheduled p95 between
22.5 and 23.5 ms. The ten-tick excursion did not repeat. Its cause remains
unknown. Neither the paced runs nor the controls crossed a pose gap in steady
operation. These timings cannot establish a speed change.

Use the saved inputs, original masks and per-step traces for matched
development comparisons. Phase 1C reference settings remain unchanged.
The [roadmap](../decisions/publication-roadmap.md) separates the remaining
perception, endurance and independent installation work.

## December 15 follow-up with public readers

The [isolation probe](../../../tools/validation/lab_isolation.py) now acquires
through public readers and checks returned channel geometry and history.
The private slot override is confined to the matched solo noise reference.
Replay feeds saved samples into the isolated CUDA pipeline. In three rows,
A continued, B changed position and C restarted after 49 physics ticks.
The second workload added another moving signal at −9 dB with distinct
trajectories. Each workload covered free field and independent native rooms
with and without seeded noise.

All 26 checks per configuration passed, including an additional channel
reversal with matching geometry. PCM, integer outputs and masks agreed
exactly. Valid bearings differed by at most 0.000031° across solver batch
sizes and channel orders. Swapping the primary source ID preserved all
outputs. On a separate 40-window public capture, reversing directions and
zeroing direct power each changed 24 reference windows. Changing the
scheduled count also left every prediction unchanged.

See `build/validation/sdk-public-20261215/` for the development controls.
The floating-point tolerance remains 0.1° for compared bearings. These
comparisons assess interference between environments. They leave absolute accuracy open.

### Public access cost under load

At `619c6ec`, only the benchmark's intercept at perception ingest could
recover every tick. Two fresh baseline runs used it. The three access modes
below ran on the same eLab1 RTX 4090 with 64 rigid bodies, moving scripted
poses, 60 Hz physics and one shared 640 × 480 RGB-D camera at 15 or 30 Hz.
Native Geometry used third-order reflections and −65 dBFS self-noise.
The 10 Hz detector used the four-second development probe, a 200 ms
localizer, WPE off and coherence 0.98. Each run added a separate one-second
reset segment. Each camera rate had two passes in opposite mode order.

| Access and capture | Work per six ticks (ms) | Updates/s | SDK p95 (ms) | Scheduled p95 (ms) | Peak PyTorch increase (MB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Disabled, independent tap | 58.34 | 9.957 | 15.20 | 26.81 | 0 |
| Enabled, idle, same tap | 57.34 | 9.958 | 12.85 | 23.55 | 0.014 |
| Public reads each tick | 60.00 | 9.958 | 14.19 | 25.54 | 0.132 |
| Public reads plus float WAV | 59.23 | 9.951 | 13.20 | 24.30 | 0.132 |

Entries average four trials per mode, including the individual steady p95s.
Work excludes pacing waits. SDK time starts at the fenced scene update and
ends at device readiness. Scheduled delay starts at the target physics tick.
Camera and render counters measure readout cadence. They do not date optical
exposure. See [benchmark timing](../../../examples/isaac_lab/indoor_benchmark.md).

All 16 runs passed, giving 640/640 main observations, 1,024,000 samples
per channel and 1,440 camera frames. Each matched all 22 resolvable active
windows after startup. Main and reset PCM and every policy field matched
the corresponding baseline exactly. The native first block after reset
reported one expected boundary. No steady windows or samples were lost.

Public capture added 1.66 ms per six steps on average relative to disabled
(range −0.06 to +5.07). Submission added 0.26 ms per tick, including range
and mask checks. The separate WAV append averaged 0.71 ms per six ticks
after readiness. Short runs and timing variation preclude a speedup claim
for either idle access or writing. The benchmark retains the captured blocks.

A two-row free-field control removed capture instrumentation and stepped
only the initialized sensors. With one second of history and 10 Hz
observation polling, mean time per tick was 1.895 ms disabled, 1.940 ms
idle and 2.034 ms consuming 267-wide blocks. Seven 300-step checkpoints
including warm-up each showed 2,650,112 live PyTorch bytes across all
three sensors and the latest result. This checks bounded allocation over
35 simulated seconds, leaving endurance and other memory pools open.

### Clock and quality checks

Before the fix a deferred 30 or 60 Hz read could include the previous
interval's last sample and trigger false activity. An initial correction
still missed odd physics steps at 30 Hz. With episode-anchored boundaries,
two live rows passed 240 steps at each of 10, 20, 30 and 60 Hz, skipping
six policy polls and resetting one row after tick 49. A consumer every
seven steps reproduced the 60 Hz reader's valid samples exactly. Repeated
reads returned no new samples. The overflow fixture lost exactly the first
800 of 1,600 samples with capacity 800. A retained snapshot survived later
updates, caller mutations of other batches and reset.

The [adaptive controls](sdk-adaptive-localization.md#delivery-on-each-physics-step)
used four repeats of the same 11-cue sequence over 32 seconds plus three
seconds after reset. The generic turn path holds after eight seconds.
The original scoring code correctly rejected the resulting trajectory
at tick 552. For matched comparisons we restored the eight-second turn
cycle in the measurement harness and kept the original scoring rules.
These are repeated development cues with shared content.

| Backend · observation / RGB-D Hz | Complete / resolvable active | Correct by sample offset | Ready by offset | Updates/s | SDK / scheduled p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Free field · 10 / 15 | 191/191 | 28/44 | 20/44 | 10.00 | 9.42 / 19.86 |
| Native · 10 / 15 | 183/187 | 24/44 | 20/44 | 10.00 | 10.67 / 21.99 |
| Native · 30 / 30 | 458/486 | 44/44 | 36/44 | 29.99 | 11.02 / 23.16 |
| Native · 60 / 15 | 897/941 | 44/44 | 44/44 | 59.98 | 9.65 / 18.05 |

All four main captures had exact CUDA replay at every update (3,520 total),
no skipped updates or gaps, and scalar agreement within 0.000043° on
paired directions. The fastest run still missed 32 active directions,
produced 44 extras on active windows and exceeded 16.7 ms of work on
265/1,860 steady ticks. The two high-rate controls before the fault
changes gave identical quality counts. Different camera loads, quiet
windows, unavailable directions and scheduling affect these comparisons.
A passing interactive gate gives no guarantee of one-tick delivery.

### Faults and recording

Six initial fault tests exposed batch failure on bad poses, ignored stale
and invalid channel blocks, and absent native clipping diagnostics.
The [recovery rules](../topics/isaac-lab-integration.md#acquisition-faults-and-recovery)
isolate affected rows and invalidate stale results. A 10 s clock jump
beside a healthy 50 ms step reported 160,000 lost positions and allocated
only the healthy 800-sample input width. The following good step resumed
at sample 160,000 with a single gap count. Clipping, channel transitions,
silence, warm-up, ambiguity and truncation have separate regression checks.

Two [recorded sessions](../topics/public-contracts-and-recording.md#recording-from-isaac-lab)
each contained two 20-frame episodes with reversed channels. Standalone
readers checked exact PCM, sample ranges, masks, times, observations,
separate annotations and split identities. A child exited during physical
WAV write at frame index 14. Its original partial session had no complete
manifest. On a copy, resume started at index 10. Replaying known input from
there reproduced every control file byte for byte. Cancellation left ten
committed frames and required explicit incomplete mode. Recovering an
unpublished interval requires access to the original input.

Four more camera-loaded trials added synchronous session writes after
the WAV append. All 200 frames including reset matched their source PCM
and observations. Median steady conversion plus append took 1.30–1.33 ms.
With ten-frame shards, 25.8–30.1 ms spikes occurred on frames 11, 21 and 31
(one-based). With twenty-frame shards the only spikes moved to frame 21
(29.9–30.9 ms). Larger shards reduce how often promotion interrupts the
loop and increase the unpublished interval. Finalization was timed separately.
These runs ended one tick behind with no missed observations. Applications
with a hard per-step budget must account for rollover independently of SDK
readiness.

The local evidence directory contains `PLAN.md`, `REPORT.md`, `COMMANDS.md`,
`cost.csv`, clock traces, isolation comparisons, scored captures and the
preserved interrupted session. These runs used the prepared installation. The follow-up below covers
clean installs. Independent reproduction, longer runs and held-out quality
remain open.

The eLab3 archive batch `audio-sdk-public-20261215-elab1` verified 844
files by SHA-256. Restoring the recovered session to a fresh directory on
eLab1 passed deep validation. Both episodes, 40 frames and 64,000 samples
per channel matched the independent control. The original evidence remains
on eLab1.

## Clean installation on December 15

Phase 4D used eLab1 and the previous reader session as a control. The source
archive, wheel built from that archive and Kit ZIP came from clean commit
`82f00b4`. The [release checks](../topics/validation-and-release.md#build-and-audit)
verified all three. The public package, existing release outbox and checkout
all say 3.0.0. Identify the candidate by revision, artifact SHA-256 and
observed import paths. Subsequent validation fixes `9c991f9` and `bf446c3`
changed only checkout clients, tests and guides.

| Route | Verified result |
| --- | --- |
| [Python](../topics/getting-started.md) | On 3.10.12, 3.11.18 and 3.12.3, base, adding the room extra and a fresh room install all passed. Checks included installed origins, schemas, free-field audio, session replay and learning samples. The optional routes added two closed-room solvers, WPE and FLAC. |
| [Isaac](../topics/getting-started.md#isaac-runtime-and-development) | The original launcher lacked four audio modules. Staging them next to the wheel kept Isaac's Torch, NumPy and SciPy. Sim exercised motion and native PCM. Lab produced complete direction sets in 16/16 nominal environments with selective reset. All 304 installed Isaac tests passed. |
| [Packaged extension](../topics/validation-and-release.md#offline-kit-archive) | A fresh manager loaded and disabled the ZIP with no prior SDK import. The separate 39-step UI test verified bundled dependency paths, configuration, attachment, active room audio, FLAC and native operation. A silent file from the previous smoke came from a removed source. The corrected probe measured four nonzero channels at 48 kHz. |
| [Geometry](../topics/geometry-acoustics.md#build-the-qualified-providers) | Four separate build trees produced matching Steam and pathing identities. The specular bridge matched the original Phase 0 control. Original and new providers matched exactly on direct and first-order four-channel impulse waveforms and reset. |

The base install, including environment creation and the first CLI frame,
took 4.83 s with an empty pip cache and 3.27 s with a warm cache on Python
3.12. Each is a single trial with the wheel already available. The initial
Sim process took 229 s before failing on missing Auditok. A warm process
with the installed package and native checks completed in 10.3 s. The
complete public native recipe took 4 min 42 s with the system toolchain
already present.

The installed wheel ran under Sim 6.2.0, Lab revision `67fe128`, Kit
110.4.0 and an RTX 4090. A separate base environment read 40 consecutive
frames at 16 kHz. The four channels, masks, observations and all 64,000
samples per channel matched the prior control. Fourteen fully silent frames
remained valid. The declared ZIP target is Kit 110.1, which was unavailable
for this retest. Registry installation remains unverified.

The combined screen control had one source per environment. Both providers
produced two estimates per environment, **0/2 complete sets** and a nearest
direction p95 of 20.17°. Scalar and CUDA counts agreed on all four compared
observations. Parity cannot establish accuracy. Keep this failure separate
from the nominal result.

Local evidence under `build/validation/sdk-install-20261215/` includes
`REPORT.md`, `COMMANDS.md`, `artifacts/`, `unit-final.log`,
`verified-isaac.log`, `verified-kit/report.json` and `final-session/`.
The eLab3 batch `audio-sdk-install-20261215-elab1` verified 487 files.
Restoring the session to a new eLab1 directory passed dataset validation
with zero warnings or errors. Standalone replay and the control comparison
passed again. This transfer tested storage. Phase 4H still requires an
independent build and live execution on another machine.
