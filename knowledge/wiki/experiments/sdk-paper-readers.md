# Independent waveform readers on two robot mounts

**December 19, 2026 · Development on eLab1.** At 16 kHz, 800 samples hold
three 60 Hz ticks. A reader that waited six ticks received exactly
`[800, 1600)` and reported 800 lost. A 2,400-sample buffer covered the
longest interval in the irregular schedule. It could not carry unread audio
across a change of microphones, a missing block or a reset. For a stream
that has to be recoverable, record before those boundaries.

## Read an interval once

See [the public reader contract](../topics/isaac-lab-integration.md#received-audio-on-cuda)
and [the minimal example](../../../examples/isaac_lab/streaming_session.py).
The example starts two cursors after initialization, runs a 60 Hz
[replacement](../../../examples/isaac_lab/lag_reader.py) and a 20 Hz
level reader, and records row 1 through a selective reset. Its 120 records
yielded 60 silent intervals and 60 bearings both live and in standalone replay.

The [comparison](../../../tools/validation/reader_comparison.py) used
the [rover and turret](../../../examples/isaac_lab/robot_audio.md),
three live rows, a separate single-row acoustic control driven by row 0's
poses and a generated transient probe. Each mount ran 162 unpaced Newton
ticks with 60 Hz acquisition and observations, direct native Geometry, CUDA
perception and no camera. There was one run per mount. All reader calls
were ordered on the simulation thread. This tests independent cursors and
simulated cadences, without concurrent calls or a wall-clock deadline.

Both budgets ran on the same poses. A manual reference took
`read_audio(267)` every tick, removed any overlap by timestamp and retained
the last contiguous suffix up to the budget. A cursor drained `read()` at
each poll. A latest reader took `read_audio()` and removed positions before
its own previous endpoint. All three retained the same maximum PCM span per
row. The two poll schedules were every tick and repeating waits of 6, 4 and
8 ticks (10 Hz on average). The latter consumed 1,600, 1,066 and 2,134
positions in the first cycle before losses. The longest wait needs at most
2,134 samples. Only 800 and 2,400 were tested.

For each mount the three implementations agreed on the received prefixes,
channel masks, episode and sample ranges and replacement outputs at all
**1,134 row polls**. The independent replay also checked loss, overflow,
snapshot overlap and boundaries. No duplicated or cross-episode samples
entered the estimators. Snapshot overlap below counts repeated positions
**before** trimming. A reader that appends the entire snapshot would repeat them.

## What was lost

Each line covers three rows of **one** mount. Counts were identical across
mounts. One position is one time index across the array. Each unreset row
had 43,200 positions. Row 1 had 29,866 + 13,333 because each episode floors
its own sample clock. Received plus lost is always 129,599.

| History | Polls per row | Received once | Lost | Of which overflow | Repeated in raw snapshots | Lost positions with recorded PCM |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 800 | 162 | 129,333 | 266 | 0 | 253,065 | 0 |
| 2,400 | 162 | 129,333 | 266 | 0 | 973,061 | 0 |
| 800 | 27 | 64,267 | 65,332 | 62,400 | 0 | 65,066 |
| 2,400 | 27 | 126,667 | 2,932 | 0 | 59,468 | 2,666 |

Only row 1 experienced the following faults. The stress harness altered the
native producer's output before SDK ingestion. No reader touched a private
sensor buffer.

| Intervention | Fast reader | Irregular reader with 2,400 samples |
| --- | --- | --- |
| First microphone unavailable at ticks 69–70 during sound | 533 time positions retained. The missing channel was zero-filled and masked. Other channels carried sound. The layout restarted again at 71. | Tick 72 reported 1,600 unread positions discarded across the two layout transitions. |
| Missing block at 91 | Empty prefix, 266 lost and no cached observation. The next recorded signal declared a boundary at 92. The cursor had already reported the outage. | Tick 96 reported the same 266 missing positions. |
| Reset just before 113 | Immediately empty history and observation for that row. Episode 1 began at local sample 0 and stream position 29,866. | Tick 114 reported 1,066 unread positions discarded from episode 0. |

Full-rate sessions preserve the two partial blocks and all acquired valid
samples discarded by slower readers. **No replay recovers the 266 absent
positions or the 533 samples of the missing microphone.** Of the slow
reader's recoverable positions, 533 are therefore only partial. A recorder
started after the loss would not recover earlier audio either.

At tick 61 the speaker in row 2 moved 0.8 m along negative Y. On the rover
its reference changed from 354.1° to 311.9°. On the head it changed from
322.8° to 287.3°. Row 0's PCM and all 18 built-in observation fields matched
the independent one-row control exactly on every tick, including the
neighboring faults. The control shared the first row's pose inputs. This
does not test an independent robot physics trajectory.

## Defects reproduced and corrected

- An item from a second session with identical shard names and sample
  offsets could silently select the wrong PCM. The loader now rejects
  [cross-session joins](../topics/public-contracts-and-recording.md#reusing-a-recording-for-perception).
  Opening the same session twice still works.
- A zero-filled missing microphone suppressed a short arrival in the CUDA
  adaptive detector. The 10 ms common crossing now uses valid channels.
  At −60 dBFS the regression detected a 0.0015-amplitude pulse with the
  other channel missing, rejected the same short pulse when the other
  channel was valid and silent, and detected it on two healthy channels.
  A partial array still cannot provide a fixed-layout direction.
- The replacement originally took the first lag of a flat correlation.
  It now abstains when the maximum is tied. The signed-delay test checks
  both sides of the array and retains both stereo alternatives.

## Replacement and recovery

The portable example estimates signed integer delays on opposing microphones
and averages directions over four contiguous ticks. The current tick must
pass the −60 dBFS energy gate. The audio-only arm receives no orientation.
The other rotates each tick's rays using its measured level-array yaw before
averaging and returns them in the current local frame. The head keeps two
alternatives for one event. No ground-truth direction selects a ray.

At 60 Hz, each mount had 305 direction outputs, 168 silent intervals, 10
abstentions and 3 unavailable intervals across 486 row polls. At 10 Hz with
2,400 samples all 81 polls matched the fast reader at common endpoints
(53 outputs, 27 silent, one abstention). With 800 samples every slow poll
broke continuity before the four-tick estimator could warm up. There were
54 abstentions, 27 silent intervals and **zero** direction outputs. No
slow poll called a nonsilent fast endpoint silent. This measures
reader-induced silence relative to the same detector. It cannot establish
the detector's sensitivity to physical sounds.

| First usable PCM tick on row 1 | Replacement every tick | Replacement irregular, 2,400 | Built-in rover | Built-in head |
| --- | ---: | ---: | ---: | ---: |
| 71 after partial channels | 74 | 78 | 82 | 85 |
| 92 after gap | 95 | 96 | 103 | 106 |
| 113 after reset | 116 | 118 | 124 | 161 |

Cells give the first tick with a direction or alternatives. Each tick spans
16.67 ms of simulation. For the replacement, four complete good ticks take
66.7 ms. The head's long post-reset wait includes a quiet interval. Context,
activity and ambiguity differ between solvers. These are observed responses
on this probe, with no general recovery guarantee.

Conditional on emitting, the 60 Hz nearest-ray angular p95 for audio alone
and with yaw was 3.77° and 3.37° on the rover, 4.92° and 4.84° on the head.
At the irregular 2,400-sample setting it was 3.36° and 2.82° on the rover
and 4.98° and 4.90° on the head. These are descriptive single-source errors. The
nearest stereo ray is a scoring convenience and cannot resolve ambiguity.

## Cost and scope

One full-width float32 PCM result for three rows occupies 38,400 or
115,200 bytes on the quad and 19,200 or 57,600 bytes on the pair.
The manual reader holds a host suffix of the same capacity plus temporary
join copies. SDK cursors share the pre-existing perception history and
carry three int64 vectors (72 payload bytes for three rows) apiece.
These are payload sizes, excluding allocator overhead, transfer buffers,
pose history and estimator state. No equality of peak process memory is
implied.

Measured median / p95 in microseconds per three-row call, including host
copies. The join column is paid **every tick** even for a slow consumer.
It includes the rolling update, excluding final slicing at a poll. The latest
columns include trimming. Cursor columns include freshness and loss transfer.

| Mount, history | Join | Cursor 60 | Latest 60 | Cursor irregular | Latest irregular |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rover 800 | 631 / 1,447 | 584 / 602 | 507 / 519 | 601 / 610 | 514 / 542 |
| Rover 2,400 | 573 / 592 | 593 / 605 | 518 / 531 | 610 / 639 | 538 / 562 |
| Head 800 | 736 / 1,518 | 575 / 595 | 500 / 514 | 588 / 612 | 509 / 534 |
| Head 2,400 | 563 / 580 | 579 / 595 | 505 / 519 | 598 / 616 | 526 / 554 |

These instrumented calls ran serially alongside background recording.
They exclude acquisition, inference, scoring and writes. The three-reader,
two-arm NumPy estimator loop had per-row medians of 454–501 µs at 60 Hz
and 870–1,903 µs at irregular polls. The 800-sample budget ran first.
A peer scheduled storage work during these trials. GPU reservations
and start/end process checks do not exclude transient contention.
Use these costs for sizing only. No throughput ranking, real-time,
multi-source, camera, closed-loop or physical claim follows.

## Reproduction

Use the development checkout at `8ea771c` or its supplied workflow with the
matching wheel. Prepare [Lab and both native libraries](../../../examples/isaac_lab/robot_audio.md#capture-a-moving-array-on-cuda)
and set `IAS_STEAM_LIBRARY` and `IAS_PRA_LIBRARY`. Run with a free GPU, a
fresh output directory per mount and one host reservation per launch.
On eLab1 the archived `gpu.sh` takes all locks itself. These are the
commands inside the reservation, from the checkout root.

```bash
for mount in rover turret; do
  PYTHONPATH="src:.:$AUDIO_DEPS" isaaclab -p -m tools.validation.reader_comparison "$mount" "build/$mount"
  PYTHONPATH=src python -m tools.validation.reader_replay "build/$mount" --score
done
```

Require `COMPLETE` with 162, 161 and 162 records. The first rover attempt
failed before acquisition when Lab cloned the control path. The successful
control uses a separate global prim. Both successful runs used eLab1
RTX 4090, driver 580.196.07, Lab 67fe128, Sim 6.2, affinity 18–23, SDK
`121012c` and example `9b2343f`. A later tie guard in `30c9be7` rejects a
flat correlation from a valid silent channel. All recorded predictions
remained identical in replay. Its live processing cost was not remeasured.

The [fresh-process replay](../../../tools/validation/reader_replay.py)
derives intervals and breaks from the three row sessions and known poll
schedule. It checks the packed WAVs byte for byte against the captured
float32 prefixes. The six sessions reconstructed all 2,268 polls with both
arms exactly. Rotating all 970 scoring labels by 90° changed the scores
and left every result unchanged. Removing all files outside the row
sessions also preserved reconstruction. Replaying a policy from an endpoint
pose alone at a lower recording rate remains unvalidated.

The closed collection `audio-readers-dev-20261219-elab1` on eLab3 includes
the failed launch, wheel, workflow, recordings, label control and logs.
All 141 files were restored and the two comparison reports matched.
On eLab1 the originals are in `build/validation/sdk-h-20261219` in H.
The new reader checks supplement the [earlier portability work](sdk-paper-portability.md).
Reserved inputs stayed sealed.
