# Live audio-guided image selection

December 19, 2026 · eLab1 development study · [Run the example](../../../examples/isaac_lab/look_at_sound.md)

**Audio helped choose which visible objects to inspect when delivery kept up.**
On 1,239 active camera views it selected exactly the active set 755 times
(60.9%), compared with 525 (42.4%) for the better fixed single-object
choice. Under deliberate producer overload the latest reader fell to
417 (33.7%). An application that can always afford two perfect object
crops gets greater coverage by taking both. Audio reduced unnecessary
crops at the cost of missed targets.

## What was measured

Two scripted rigid robot heads each carried a level 16 kHz square quad
and a co-located 480 × 270 RTX camera. The camera and array shared a
measured pose on every exposure. Two visible boxes emitted independent
300–5,000 Hz broadband bursts, with pauses, overlaps and switches. Their
appearance did not signal activity. The heads translated laterally by up
to 10 cm and turned through ±16°. Only row 0 restarted its audio episode
after four seconds during sound. Both kept moving. This is a free-field
consumer experiment, separate from the reflective-room
[Phase 5 benchmark](sdk-paper-phase5.md). No physical inputs, trained
controller, speech, independent tracking of moving speakers or reserved
evaluation data were used.

The SDK ran its adaptive, yaw-assisted 200 ms profile on CUDA with a
−60 dBFS energy gate, dynamic localization, peak contrast and no WPE.
Every 60 Hz tick contributed 266 or 267 samples. Every second tick an
independent process issued crop coordinates for that exposure. It
received only live observed bearings, validity through the packet state,
tick, episode and sample endpoint. It knew the scheduled receiver reset.
At the host handoff each packet replaced its predecessor, including
empty and unresolved outcomes. The [reader](../../../examples/isaac_lab/gaze.py)
rejected ambiguous, incomplete or truncated sets. Fresh, latest and
50 ms readers shared one delivery and decision batch. Sync ran separately,
waiting for the immediately preceding endpoint. The simulator actually
extracted the selected regions from the corresponding image. All
commands, including abstentions, were retained.

The [scorer](../../../tools/validation/phase5/gaze.py) projected each
emitter center at the **current exposure**. A hit required that center
inside a 64 × 64 crop. Centers stayed more than a crop width apart.
Each center counted once. Missing active centers, duplicate or extra
regions made the decision inexact. An empty command during silence
was correct. Activity used the emission schedule, including transitions
and startup, without a propagation grace period. A missed cue had no
covering crop on any exposure in its half-open emission interval. This
allows coincidental coverage. A stricter count below requires a selected
sample endpoint after onset and application before offset.

Ideal replay offered the **same estimated set** from k−1 on time at each
query k. It retained estimation mistakes. Offline no-audio controls always
chose left, right, both or neither with perfect visible center locations
and no activity labels. These controls measure selection and crop count.
They have no measured inference latency and do not bound a learned visual
policy. The actors and motions were fixed across reader modes, so this
demonstrates image selection without steering the robot.

## Matched outcomes

Three eight-second input blocks used development seeds 518000–518002 and
three head-motion phases. Each block ran wall and synchronous delivery
under normal and stressed service in one process after 180 warmup ticks.
The middle block reversed the order of the other two. Stress added 120 ms
of blocking before acquisition on ticks 27, 57, …, 357, followed by a
20 ms minimum tick duration for the last 120 ticks. No clock rebasing or
skipping was allowed. This tests sensitivity to known stalls. It gives
no room-count or GPU capacity limit.

Each row below spans 1,440 camera views including 201 silent views, 1,524
active emitter centers and 285 views with both active. There were 114 cue
instances including 36 lasting 100 ms. Row and tick counts share clocks
and repeat inputs. Only three blocks vary. Counts are descriptive.

| Reader | Exact active / 1,239 | Centers hit / 1,524 | Both hit / 285 | Extra crops | Silent false looks / 201 | Missed cues / 114 | Missed short / 36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed left | 525 | 810 | 0 | 630 | 201 | 57 | 21 |
| Fixed right | 429 | 714 | 0 | 726 | 201 | 57 | 15 |
| Both visible | 285 | 1,524 | 285 | 1,356 | 201 | 0 | 0 |
| Neither | 0 | 0 | 0 | 0 | 0 | 114 | 36 |
| Normal, each live reader | 755 | 1,257 | 183 | 556 | 66 | 1 | 1 |
| Stress, fresh only | 66 | 113 | 6 | 70 | 14 | 63 | 28 |
| Stress, age ≤50 ms | 162 | 301 | 32 | 193 | 31 | 46 | 19 |
| Stress, latest | 417 | 873 | 103 | 915 | 96 | 23 | 15 |
| Stress, synchronous | 755 | 1,257 | 183 | 556 | 66 | 1 | 1 |
| Ideal replay, either load | 755 | 1,257 | 183 | 556 | 66 | 1 | 1 |

With normal service, audio used 1,813 crops against 2,880 for always
taking both and 1,440 for fixed left. It saved 800 unnecessary crops
relative to taking both and missed 267 active centers. All four readers
agreed with ideal replay on every normal view. Fresh estimates alone
still produced 66 silent false looks. There were three reset-boundary
abstentions in normal operation. The live runs provide little evidence
about ambiguous estimates beyond the mask tests.

Under stress, latest used 1,221 older-than-one-tick sets. Of those,
846 decisions were inexact. Relative to ideal replay, 380 turned an
exact decision into an error and 12 did the reverse. The 50 ms cap
accepted 234 older sets, with 126 errors and 19 losses versus ideal.
It left 998 queries without an eligible packet. All three wall policies
rejected the same 11 row-0 pre-reset offers. No selected packet crossed
an episode. Row 1 continued with its original episode and sample clock.

At seed 518000, row 0, tick 34, an eight-tick-old estimate still covered
the single active left box. At tick 66 another eight-tick-old estimate
selected both boxes when only the right was active. At tick 410 the
15-tick-old result requested two crops in silence. All three cases
are in `block0/wall-stress/commands.json`.

As an exploratory split, during turns of at least 60°/s (two degrees
per camera period), normal exact selection was 91/225 versus 664/1,014
on slower views. Stressed latest achieved 40/225 and 377/1,014.
During the final sustained load, fresh and bounded each scored 0/312
active views and latest scored 41/312. Differences in cue timing and
motion prevent causal attribution to turning alone.

## Delivery and application

Delays start at scheduled exposure time. Command time ends when the
reader finishes the decision before sending it back. Application includes
the return trip, waiting for the scheduled simulator frame, render,
RGB transfer and crop work. It is shared by all wall policies. Counting
exact active results within one more camera period (33.3 ms) is an
exploratory application budget. Percentile ranges are across blocks.

| Live condition | Command p95 ms | Applied p95 ms | Exact active within budget, command / applied | Cues covered after onset and applied before offset / 114 |
| --- | ---: | ---: | ---: | ---: |
| Normal, all | 0.13–0.21 | 6.88–7.16 | 755 / 755 | 113 |
| Stress, fresh | 1.01–1.07 | 441–448 | 66 / 66 | 43 |
| Stress, age ≤50 ms | 1.01–1.07 | 441–448 | 162 / 139 | 60 |
| Stress, latest | 1.01–1.07 | 441–448 | 417 / 150 | 66 |
| Stress, synchronous | 424–427 | 440–443 | 186 / 160 | 78 |

Normal first coverage took a median 50 ms of simulation time in each
block. Among cues covered using a post-onset endpoint, median wall time
to first such crop was 56–57 ms normally. Under stress it was 356–389 ms
fresh, 170–173 ms bounded, 170–204 ms latest and 141–149 ms synchronous.
These conditional latencies omit misses and use different subsets.
An endpoint after onset alone cannot show the estimate responded to it.

The p95 host copy took 0.61–0.64 ms and the producer-to-reader handoff
0.10–0.17 ms. Eight simulated seconds took 8.015–8.016 s normally and
8.538–8.546 s under stress (about 6.7–6.8% extra versus simulated time).
Synchronous waiting preserved selections but delayed their issue.
Both policies still needed the same late images, with little difference
in overall slowdown. The measured loop includes acquisition, rendering,
evidence copies and injected waits. Startup, file export and close are
outside it. There is no audio-off throughput comparison.

| Seed | Normal exact active | Stressed fresh | Stressed bounded | Stressed latest | Stressed sync | Stressed latest missed cues | Stressed wall / sync elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 518000 | 254 | 20 | 51 | 136 | 254 | 6 | 8.541 / 8.542 |
| 518001 | 242 | 24 | 56 | 135 | 242 | 10 | 8.546 / 8.538 |
| 518002 | 259 | 22 | 55 | 146 | 259 | 7 | 8.538 / 8.538 |

## Evidence and checks

All 12 runs passed the existing GPU monitor on the RTX 4090. The main
thread used CPU 2, reader CPU 4 and Kit four threads. The SDK source,
runner and scorer are identified in the [reproduction guide](../../../examples/isaac_lab/look_at_sound.md).
The 81-file verified archive on eLab3 is
`~/projects/research-storage/audio/audio-live-roi-82280f7-dev-20261219-elab1`.
It includes the initial camera integration attempt `smoke01`, excluded from
the paired study. The eLab1 worktree retains `build/live-dev` and the
derived `build/roi-review`. To restore from eLab1 into a fresh folder
and recheck without launching Isaac, use the following from the checkout.

```bash
mkdir -p build
root=$(mktemp -d "$PWD/build/gaze-XXXXXXXX")
batch=live-roi-82280f7-dev-20261219
python3 -B "$HOME/Desktop/research-storage/restore.py" "audio-$batch-elab1" \
  "$HOME/outputs/ias-$batch" --to "$root"
PYTHONPATH="$PWD/src:$PWD" python3 -m tools.validation.phase5.gaze \
  "$root/review" "$root/ias-$batch"/block{0,1,2}
```

The audit matched every stored microphone sample, observation field,
source and head pose across the four arms within each block, normalizing
only initial episode numbers. RGB values may differ across renders.
All 5,760 camera views passed frame, projection and crop checks. The
largest projected versus rendered center discrepancy was 1.66 px or less.
Every issued box and its pixel sum matched readback. The scorer also
checks clocks, receiver boundaries and the newest eligible arrival after
deserialization. A reset, loss or clock mismatch would invalidate the
comparison. These development results support a limited claim about
timely selection on visible broadband emitters. Test disjoint inputs,
realistic propagation and actual downstream costs before expanding it.
