# Installed audio candidate under speech, recording and sustained load

**Development comparison · December 18, 2026**

See the [December 19 follow-up](sdk-paper-endurance.md) for the later
SDK, the first missed bearings and the clean two-host preflight trials.

The installed candidate recovered more overlapping voices. It still missed
pairs, invented occasional second directions and could not sustain 60 Hz on
the RTX 3090. Keep the formal inputs sealed. This is an operating study
of a scripted array with a shared render load. It does not measure robot
steering, human localization in a physical room or closed-loop response.

The recommended artifact is the **e0779f3 wheel with the b6a51ed runner**.
On the RTX 4090, correct broadband pairs delivered through WAV append
within 16.67 ms improved from 12,622 to 12,719 of 14,160. The ten-minute
trials did not qualify any setting for both accuracy and timing.

## What changed

| Revision | Role |
| --- | --- |
| `d71ee53` | Control on main. Merged exactly `96bacd1` into `da653f9`. Preserved both experiment histories. |
| `55cb268` | Fuse two per-frequency products in the [planar CUDA solver](../../../src/isaac_audio_sensors/lab/_planar_solver.py). Retain the residual on chip and keep the existing iteration and convergence rules. |
| `e1887cc` | Let [strong recent support in both directions](../topics/direction-estimation.md#adaptive-localization) corroborate two overlapping rises when the longer history favors one talker. |
| `e0779f3` | Candidate wheel and first recording runner. Group host transfers by type, allocate trace arrays once, skip sleeps on overdue ticks and retain replay orientations, actual render ticks and separate timing summaries. |
| `b6a51ed` | Same wheel. Back each host array with a CPU tensor to avoid NumPy's large-page request on the tested Linux system. |

Use the revision and wheel digest. Both packages identify as 3.0.0.
The candidate SHA-256 is
`40f4dc33093410e135167604659671037736ea21677d60feb708170d7b1aafd2`.
The control is
`03c4628d3ef02809bab0f0aef8a56288b132017b97573599600c7b448f45fa4d`.
The shared SDK source and runner are distinct. Reusing a wheel never
establishes that two runners have equivalent timing.

The 4090 captured-graph comparison used 25 warmups and 101 calls per
configuration with the same inputs. At 1, 4, 8 and 32 listeners, median
milliseconds went from 3.83 to 3.62, 4.74 to 4.49, 5.90 to 5.65 and
13.80 to 11.43 respectively. These are component measurements. They
exclude rendering, propagation, transfer and writing.

## How to read the measurements

Both [workstations](sdk-paper-operating-limits.md) used prepared native
dependencies, real CUDA perception, 60 Hz acquisition and four independent
third-order reflective sessions. Each had a moving, level 16 kHz quad,
two sources and a separate worker. They shared one 640 × 480 RGB-D
camera, with the viewport disabled. The 200 ms adaptive profile uses
coherence 0.98, dynamic localization, peak contrast, no WPE and receiver
yaw. The [orientation record](../topics/isaac-lab-integration.md#compensating-for-array-rotation)
is an input. No source labels enter perception.

Score unordered complete sets within 20° with no extra, unselected or
truncated direction. Exclude the first 750 ms for quality. For joint
timing exclude the first second from both numerator and denominator.
Start each deadline at the scheduled physics tick. Measure CUDA and
camera readiness, the owned host copy and the last synchronous WAV
append separately. One late batch affects all four listeners. WAV append
runs every physics tick when enabled, even at 20 Hz observation rates. Close and
readback are separate. Append does not imply durable storage. No
background writer queue or robot-side reader is timed.

The original gates apply. Each continuous listener needs at least 90%
complete sets, both initial directions by 400 ms and no incorrect streak
of 0.5 s or more. Scheduled p95 must fit one observation period, SDK p95
must fit 50 ms, no delay may exceed 100 ms, final drift must stay within
the runner's 100 ms upper limit, backlog at most five ticks, and the
achieved rate at least 98% of nominal. A pass permits individual misses.
See the [scorer and exact checks](../../../tools/validation/listener_scaling.py).

## Speech

Both hosts reproduced these 60 s live results at 60/30 with recording.
The order was control first on eLab1 and candidate first on eLab3. These
are two executions on the same signals. Correlated endpoints, repeated
voices and replays do not increase the independent sample size. Use the
[development speech reference](sdk-paper-motion-echo.md) with isolated
received, direct and noise renders in the scorer. Ignore the continuous
probe label and always-active summary in the wrapper's raw output.

| Resolved windows | Control | Candidate | Gains / losses |
| --- | ---: | ---: | ---: |
| Overlap | 1,764 / 2,587 | 1,797 / 2,587 | 33 / 0 |
| Equal gain | 1,469 / 2,063 | 1,483 / 2,063 | 14 / 0 |
| −9 dB | 295 / 524 | 314 / 524 | 19 / 0 |
| Only one audible | 4,570 / 5,457 | 4,569 / 5,457 | 0 / 1 |
| All active | 6,334 / 8,044 | 6,366 / 8,044 | 33 / 1 |

Weaker received directions matched 1,921 → 1,944 times. The designated
attenuated direction matched 349 → 361 times at −9 dB. No −18 dB pair
cleared the nominal floor. The missed-onset count fell from 20 to 19
of 528. The longest active error stayed at 17 ticks. The 1,859
unresolved windows remain separate. Reconstructed mixture error was
at most 3.73 × 10⁻⁹.

False partners increased from 235 to 236 of 5,457. Recent stops stayed
at 59 of 441, and 54 of 4,317 quiet windows gave an output in each
build. At a −3 dB scoring offset the overlap counts were 2,014 → 2,047
of 3,270. At +3 dB they were 1,394 → 1,409 of 1,816, but the partial
false-partner count grew from 401 to 408 of 5,346. A more permissive
prototype recovered 36 pairs but added false partners even on the solo
control. The selected rule requires more than one coherent vote and
four times the ordinary recent power support on each side.

The combined active gain was 32 of 8,044. Looking only at overlap,
recovery improved from 68.2% to 69.5%. At −9 dB it rose from 56.3% to
59.9%. These are diagnostic changes on the same live development clips.

## What a researcher can replay

A new process read the four WAVs and the receiver w,z series with the fixed
geometry, profile and cadence, then compared the results to the saved
outputs. All 18 policy fields matched exactly on 3,840 nominal and
14,400 speech updates. This uses the same CUDA estimator through a
validation adapter. It needs neither the original scene nor the sources.
It does need the reset, channel and gap history for discontinuous trials.
Do not use a policy mask, an episode ID or a single endpoint pose to
reconstruct missing input.

The delayed-reader test held one 1,600-sample block and read after three
blocks. Each delayed cursor reported 3,200 samples lost. The earlier owned
batch remained unchanged. An invalid source pose then lost 1,600 samples
on row zero alone. After independently resetting the last row, valid
bearing counts were 0, 1, 1, 0. Live policy tensors share buffers and
must be copied before reuse. At headings +X and +Y an independently placed
left/right source read 90°/270°. The [mount conversion](../topics/isaac-lab-integration.md#array-axes-in-lab)
matters for control. The historical clockwise label remains unresolved.

## Timing and recording

The control and the two runners retain the full trace even with WAV off.
At 60/30 on the 4090, the control recorded first and the initial candidate
recorded second within their respective on/off pairs. The revised runner
recorded first. Each observation shares a deadline across four listeners.
A difference between ready and append within one run includes copying.
The recording-on versus recording-off contrast includes normal variation
and any carryover from earlier appends. There is one run per configuration
in this comparison.

The first candidate speech trial on the 4090 had host-copy delays of 115, 187
and 26 ms at ticks 1,391, 2,251 and 3,232. The two largest led to 36
readiness delays above 100 ms on later ticks. Those appends took less
than 0.3 ms each. A 17,088-byte padded PCM row crossed the same offset
modulo 2 MiB in all three cases. On this machine large NumPy allocations
requested huge pages. A CPU tensor of the same size did not. Suspecting
first-touch memory compaction, we changed just the trace allocation. No
host settings changed. The replayed allocation probe retained every
element across all three types. The revised 4090 speech run's maximum copy
was 1.08 ms. This result does not prove the kernel cause or eliminate
tail risk.

The initial speech run had 1,668/2,564 correct and ready pairs and 1,627
through WAV. The revision recovered 1,751 and 1,738, versus 1,745 and
1,736 for the control. Both builds scored zero timely speech rows on
the 3090. Treat speech as an accuracy stress test. A two-row advantage
through append on the faster host is inconclusive.

### Matched short runs

Read each arrow as control → final runner. Rates give audio observations
and shared RGB-D frames per second. Correct-and-timely counts use the same
post-startup rows as the denominator in the second column. Delays are
scheduled p95 in milliseconds.

| Host, rates, duration and workload | Rows | Ready p95 | Correct and ready | Correct and copied | Correct through append |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4090, 60/30, 60 s broadband, WAV off | 14,160 | 15.71 → 15.10 | 12,890 → 12,949 | 12,719 → 12,897 | Off |
| 4090, 60/30, 60 s broadband | 14,160 | 15.38 → 15.35 | 12,793 → 12,858 | 12,707 → 12,773 | 12,622 → 12,719 |
| 4090, 60/30, 60 s speech overlap | 2,564 | 14.93 → 14.88 | 1,745 → 1,751 | 1,737 → 1,740 | 1,736 → 1,738 |
| 4090, 20/15, 48 s broadband | 3,760 | 15.60 → 14.58 | 3,520 → 3,523 | 3,520 → 3,523 | 3,520 → 3,523 |
| 3090, 20/15, 48 s broadband | 3,760 | 23.96 → 23.37 | 3,516 → 3,515 | 3,514 → 3,515 | 3,514 → 3,515 |
| 3090, 60/30, 16 s broadband | 3,600 | 5,432 → 4,814 | 0 → 0 | 0 → 0 | 0 → 0 |
| 3090, 60/30, 60 s speech overlap | 2,564 | 11,390 → 9,915 | 0 → 0 | 0 → 0 | 0 → 0 |

For the recorded 4090 broadband pair at 60/30, average host copy fell
from 0.613 to 0.556 ms. Mean append rose from 0.254 to 0.269 ms. Full
p95 changed from 16.32 to 16.29 ms and late batches from 142 to 118 of
3,540. The initial runner gave 90 late and 12,819 correct through append.
The revision was slower on this measure. The 4090 speech run also had
more late appends than control, 108 versus 34. Avoid attributing the joint
result to faster disk writes. The synchronous writer still showed
occasional 14 ms stalls. With the final recorded broadband run, full
p95 on camera ticks was 16.66 ms versus 13.55 ms between renders.

Every recording toggle preserved all 32 trace arrays. The final 4090
broadband comparison gained ten complete sets and lost none after 750 ms,
13,208 → 13,218 of 14,220. At 20/15 both hosts gained three,
3,540 → 3,543 of 3,780. The 3090 stress case gained seven,
3,355 → 3,362 of 3,660. It still ran at only 45.60 Hz and its weakest
listener was below 90%. The separate 16 s 4090 scheduling prototypes
kept the same short quality failure. Delaying rendering alone or copying
fields individually with asynchronous transfers missed p95. Grouping by
dtype retained the original render order and reduced transfer work.

### Seven ten-minute recordings

Every run advanced 36,000 physics ticks and recorded 9.6 million valid
samples per channel across 16 channels. Each WAV reopened at 16 kHz
and matched the retained PCM. There were no missing samples, clock
errors or skipped observations. Each launch passed the 78-tick isolation
check with a changed first listener and selective reset of the last.
Recorded camera generations, frame increments, resolution, color and
depth checks passed on 9,000 renders at 15 Hz or 18,000 at 30 Hz.
The rendered view supplies a GPU workload. Image registration to the
sound sources was outside the test.

| Host and rates | Trials | Complete after 750 ms | Longest error per listener, ticks | Timing decision |
| --- | ---: | ---: | --- | --- |
| 3090, 20/15 | 2 | 44,662 / 47,940 | 14, 11, 12, 13 | Both passed timing. Both failed quality. |
| 4090, 20/15 | 3 | 44,662 / 47,940 | 14, 11, 12, 13 | All timing excluded. All failed quality. |
| 4090, 60/30 | 2 | 133,966 / 143,820 | 23, 23, 16, 21 | Both met the signal criteria. Both timings excluded. |

At 20/15 on the 3090, final p50/p95/p99 readiness was 18.18/23.02/24.10 ms
and through-append delay 19.47/24.47/25.96 ms. Eight of 11,980 observation
batches were late. Of 47,920 listener opportunities, 44,642 were correct
and 44,612 also met the append deadline. The earlier runner gave 44,611.
Final drift was 5.62 ms and backlog one physics tick at shutdown. The
maximum observed ready delay was 84.82 ms. The rate was 19.999 Hz per
environment, about four simulated room-seconds per wall second.
On the stricter 60 Hz acquisition grid 19,221 of 35,940 appends missed
16.67 ms. Do not promise a file update every physics period.

On the 4090 the initial 20/15 run flagged two Codex graphics samples,
the revision three RustDesk compute samples and its technical repeat one
Xorg sample. At 60/30 the first trial flagged ten Codex samples,
the repeat eight Codex and two Xorg samples. No thresholds changed.
These are signal checks only. None supports a sustained 4090 timing
claim. The short-run timing results remain separate.

On the 3090 the final process grew about 714 MiB across the sampled
interval, including 365 MiB over the second half. The harness retains
the entire trace. On the 4090 the corresponding increases ranged from
704 to 893 MiB. This does not establish a constant memory footprint.
There is no asynchronous write queue here. All files closed, with
final 3090 close taking 21.6 ms. Each process exited after verification.

### Why the continuous quality gate failed

The 20 Hz runs had one excessive gap in each row. Across those 50 missed
endpoints, 46 had a single reported direction. True separation at the
start of each gap exceeded 100°. The 300–2,200 Hz section scored
6,712/8,000 (83.9%) versus 7,687/7,940 (96.8%) in the 300–5,000 Hz
section. The other long failures occurred in the high band and chirp
sections. These are different portions of the scripted motion. They
motivate a matched bandwidth and motion experiment. They do not isolate
a causal effect of bandwidth.

## Transfer and regression results

- On the previously used 10 Hz speech corpus the complete overlap count
  rose from 1,184 to 1,192 of 2,646 with yaw and from 1,146 to 1,154
  without yaw. The additional earlier speech sets went from 700 to 711
  of 1,055 and 727 to 733 of 1,403. For all 52 changed detection counts
  checked across the three yaw sets, scalar and CUDA counts agreed.
  The largest assigned bearing difference was below 0.000031°.
- After selecting the rule we generated 12 synthetic layouts with new
  phrases, two rooms, three motion modes and separations from 45° to
  160°. Pair recovery changed from 326 to 328 of 774 with yaw and
  stayed at 292 without yaw. At −9 dB it stayed at 104/298 with yaw.
  Partial false partners rose from 75 to 76 of 2,110. The gain on
  familiar human recordings did not transfer at the same scale.
- In the earlier moving image-source challenge, complete overlaps rose
  from 1,833 to 1,845 of 2,742, but solo multi-direction errors rose
  from 183 to 186 of 1,276. Mixed delayed pairs improved by 12 of 2,806.
  Single-source delay controls at 0/16/32 ms and 73–222 ms retained the
  same correct counts and false-partner counts. Strong reflections can
  still resemble a second source.
- An independent one-source CUDA beam scan over owned audio on the 3090
  recovered the left/right fixture before and after cursor overflow.
  It withheld the invalid row and reported no fresh blocks after a
  same-tick reread, with a new episode only for the reset listener.
  This tests data consumption. No live robot policy was measured.
- On eLab1, 693 default, 466 integration and 56 release tests passed.
  Both hosts passed 317 installed Isaac tests each. The runner-only allocation
  change passed 31 targeted tests and the live comparisons above.
  In an isolated copy the later E tools at `c405eda` passed 15 direct
  tests and the recheck of 420 earlier attempts with 62 quiet-abstention
  corrections. E separately reported 62 combined checks and a new extra
  on one unresolved weak tail. E's three-block load sweep used the
  control. Its times cannot be reassigned to the final runner.

## Freeze decision

Keep this build for development. It supports reproducible recorded input,
separate delivery measurements and useful short operating points.
There is no ten-minute condition here that passes both quality and
uncontaminated delivery. Before freeze, obtain exclusive display-free
4090 timing, test a viable 3090 profile, separate weak returns from
reflections and stops on fresh development signals, and resolve the
serialized axis wording and deployed reader semantics. Review E's later
benchmark and protocol changes independently before integration.
The [roadmap](../decisions/publication-roadmap.md) also leaves physical
calibration, the Kit target, sample design and formal approval open.
No new physical acquisition, reserved-input evaluation or release occurred.

## Evidence and reproduction

The full record is `build/validation/sdk-d-20261218` on eLab1 and
`~/projects/research-storage/audio/audio-sdk-d-20261218-elab1` on eLab3.
The separate eLab3 runs remain under
`~/projects/research-storage/audio/sdk-d-20261218`. The verified batch
`audio-sdk-d-20261218-elab1` contains 4,736 files. A fresh 21-file restore
of the revised nominal run passed the recording, clock, render and
orientation checks. Eight cross-host comparisons matched all 32 arrays
exactly (nominal and speech on three versions, 20/15 endurance on two).
That establishes signal agreement even where a timing sample was excluded.

Use `COMMANDS.md`, `REPORT.md`, `runner/REVISION`, `runner/wheel.sha256`
and `measurements.csv` in the collection. The 28 rows are 21 matched
short runs and seven endurance attempts. The four scheduling prototypes
are separate. The earlier speech reference requires the sibling
`audio-sdk-speech-20261217-elab1` collection. In `measurements.csv`,
`control` is d71ee53, `candidate` is e0779f3 and `runner` is b6a51ed.
The build column identifies the runner revision. Exclude all rows with
`timing_eligible=False` from performance claims. The raw values remain
for diagnosis. Late batches count shared deadlines. The columns ending
in `correct_timely` count eligible listener rows meeting both criteria.
Speech rows use resolved overlap. The timing percentiles span every
scheduled observation after one second, including silence in speech runs.
