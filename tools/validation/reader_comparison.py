"""Matched live public readers on the two robot example mounts. Run as a module."""

import argparse
import json
import math
import os
import time
from collections import defaultdict, deque
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from examples.isaac_lab.indoor_probe import write_transients
from examples.isaac_lab.lag_reader import LagReader, yaw_deg
from examples.isaac_lab.recording_session import open_session

TICKS = 162
RESET = 113
GAP = 91
PARTIAL = (69, 70)
BUDGETS = (800, 2400)


def due(tick, rate):
    return rate == 60 or tick % 18 in (6, 10, 0)


def endpoint(tick):
    return tick * 16000 // 60


@dataclass
class Packet:
    episode: int
    start: int
    stream: int
    mask: list
    pcm: np.ndarray
    boundary: bool

    @property
    def stop(self):
        return self.stream + self.pcm.shape[1]

    def since(self, position):
        skip = max(0, position - self.stream)
        assert skip <= self.pcm.shape[1]
        return Packet(
            self.episode,
            self.start + skip,
            self.stream + skip,
            self.mask,
            self.pcm[:, skip:],
            self.boundary and not skip,
        )

    def check(self, other):
        assert (self.episode, self.start, self.stream, self.mask) == (
            other.episode,
            other.start,
            other.stream,
            other.mask,
        )
        np.testing.assert_array_equal(self.pcm, other.pcm)


def host(b):
    """Copy valid prefixes and timestamps. Padding never enters the estimator."""
    pcm = b.samples.cpu().numpy()
    lengths = b.valid_samples.tolist()
    return [
        Packet(ep, start, stream, mask, x[:, :n], boundary)
        for ep, start, stream, mask, x, n, boundary in zip(
            b.episode_id.tolist(),
            b.start_sample.tolist(),
            b.stream_start_sample.tolist(),
            b.channel_validity.tolist(),
            pcm,
            lengths,
            b.discontinuity.tolist(),
            strict=True,
        )
    ]


class Join:
    """Independent timestamp join. Retain one contiguous suffix per row."""

    def __init__(self, capacity):
        self.capacity = capacity
        self.packet = None
        self.segment = 0

    def append(self, new):
        old = self.packet
        if (
            old is None
            or new.boundary
            or new.episode != old.episode
            or old.stop != new.stream
        ):
            self.segment = new.stream
            self.packet = replace(new, pcm=new.pcm.copy())
        else:
            assert old.mask == new.mask or not old.pcm.size
            keep = min(old.pcm.shape[1], self.capacity - new.pcm.shape[1])
            prefix = old.since(old.stop - keep)
            self.packet = replace(
                prefix, mask=new.mask, pcm=np.concatenate([prefix.pcm, new.pcm], axis=1)
            )
        return self.packet


def consume(models, packet, clocks, broken):
    """Split a drained prefix at the original 60 Hz edges, preserving each yaw."""
    for start, end, yaw in clocks:
        if start < packet.stream or (start == end and packet.pcm.size):
            continue
        pcm = packet.pcm[:, start - packet.stream : end - packet.stream]
        assert pcm.shape[1] == end - start
        result = [
            model.push(pcm, packet.mask, boundary=broken, yaw=heading)
            for model, heading in zip(models, (0.0, yaw), strict=True)
        ]
        broken = False
    return result


class Comparison:
    def __init__(self, sensor, capacity):
        layout = sensor.read_audio(1)
        self.sensor = sensor
        self.capacity = capacity
        self.rows = range(len(layout.samples))
        self.joins = [Join(capacity) for _ in self.rows]
        self.readers = {hz: sensor.audio_reader() for hz in (60, 10)}
        self.last = {hz: [0] * len(self.rows) for hz in self.readers}
        self.models = defaultdict(
            lambda: [
                LagReader(layout.microphone_positions_m, layout.sample_rate_hz)
                for _ in range(2)
            ]
        )
        self.times = defaultdict(list)

    def step(self, tick, expected, clocks, log):
        # The manual reader needs a callback on every acquisition, even at 10 Hz.
        before = time.perf_counter_ns()
        tap = host(self.sensor.read_audio(267))
        reference = []
        for join, block in zip(self.joins, tap, strict=True):
            new = block.since(join.packet.stop if join.packet else 0)
            reference.append(join.append(new))
        self.times["join"].append(time.perf_counter_ns() - before)
        for full, truth in zip(reference, expected, strict=True):
            full.since(truth.stream).check(truth)

        for hz, reader in self.readers.items():
            if not due(tick, hz):
                continue
            # Alternate call order. Both operations include device-to-host copies.
            calls = dict(cursor=reader.read, latest=self.sensor.read_audio)
            for name in calls if (tick // (60 // hz)) % 2 else reversed(calls):
                before = time.perf_counter_ns()
                batch = calls[name]()
                rows = host(batch)
                if name == "cursor":
                    cursor = rows
                    lost = batch.lost_samples.tolist()
                    overflow = batch.overflow_samples.tolist()
                    fresh = batch.fresh.tolist()
                else:
                    latest = rows
                    rows = [
                        b.since(s) for b, s in zip(rows, self.last[hz], strict=True)
                    ]
                    trimmed = rows
                self.times[f"{name}-{hz}"].append(time.perf_counter_ns() - before)

            for i in self.rows:
                previous = self.last[hz][i]
                ref = reference[i].since(previous)
                got = cursor[i]
                got.check(ref)
                latest[i].check(reference[i])
                trimmed[i].check(ref)
                assert got.stream - previous == lost[i]
                assert fresh[i] == bool(got.pcm.size)
                assert overflow[i] == max(
                    0, got.stop - self.capacity - max(previous, self.joins[i].segment)
                )
                if tick == 6 and hz == 10 and self.capacity == 800:
                    assert (got.stream, got.stop, lost[i], overflow[i]) == (
                        800,
                        1600,
                        800,
                        800,
                    )
                if lost[i] or (i == 1 and tick in (PARTIAL[0], PARTIAL[-1] + 1, RESET)):
                    assert got.boundary
                before = time.perf_counter_ns()
                results = [
                    consume(
                        self.models[hz, i, name],
                        block,
                        clocks[i],
                        block.boundary or block.stream > previous,
                    )
                    for name, block in enumerate((ref, got, trimmed[i]))
                ]
                self.times[f"estimators-{hz}"].append(time.perf_counter_ns() - before)
                assert results[0] == results[1] == results[2]
                self.last[hz][i] = got.stop
                print(
                    json.dumps(
                        dict(
                            tick=tick,
                            hz=hz,
                            capacity=self.capacity,
                            row=i,
                            episode=got.episode,
                            start=got.start,
                            stream=got.stream,
                            stop=got.stop,
                            lost=lost[i],
                            overflow=overflow[i],
                            overlap=got.stream - latest[i].stream,
                            mask=got.mask,
                            boundary=got.boundary,
                            estimates=results[1],
                        )
                    ),
                    file=log,
                )


class Solo(dict):
    """Own receiver and acoustic session, supplied the same first-row poses."""

    num_envs = 1
    env_regex_ns = "/World/Control"

    def __init__(self, link):
        import torch

        super().__init__()
        for name in ("robot", "speaker"):
            pose = torch.zeros((1, 7), device="cuda:0")
            pose[:, 6] = 1
            self[name] = SimpleNamespace(
                root_link_pose_w=pose, body_link_pose_w=pose[:, None], body_names=[link]
            )
        self["speaker"].root_link_pose_w[:, 0] = 1.25

    def update(self, scene):
        for name, entity in self.items():
            entity.root_link_pose_w.copy_(scene[name].data.root_link_pose_w.torch[:1])


def capture(world, mount, output, asset):
    import torch

    import isaac_audio_sensors
    from examples.isaac_lab.robot_scene import MOUNTS, bind, create_scene, drive
    from isaac_audio_sensors.isaac.acoustic_scene import GeometryAcoustics
    from isaac_audio_sensors.lab import AcquisitionFault

    print(
        "DEVICE",
        torch.cuda.get_device_name(),
        isaac_audio_sensors.__file__,
        sorted(os.sched_getaffinity(0)),
    )
    scene, _ = create_scene(mount, camera_enabled=False)
    world.register_interactive_scene(scene)
    from isaaclab.sim import create_prim

    create_prim(f"/World/Control/{MOUNTS[mount][0]}", "Xform")
    solo = Solo(MOUNTS[mount][0])
    sensors = [
        bind(scene, mount, "native", asset, rate=60, capacity=b) for b in BUDGETS
    ]
    control = bind(solo, mount, "native", asset, rate=60, capacity=BUDGETS[-1])
    world.reset()
    scene.reset()
    sensor = sensors[-1]
    assert sensor.read_audio(1).samples.is_cuda
    runs = [Comparison(s, b) for s, b in zip(sensors, BUDGETS, strict=True)]
    clocks = [deque(maxlen=9) for _ in range(3)]
    frames = [0] * 3
    original = GeometryAcoustics.propagate

    def inject(producer, snapshot, array, window):
        # The only intervention is at producer output. All readers use public APIs.
        block = original(producer, snapshot, array, window)
        if snapshot.stage_id == "geometry-env-1":
            if tick == GAP:
                return None
            if tick in PARTIAL:
                return replace(
                    block, channel_validity=(False, *block.channel_validity[1:])
                )
        return block

    with ExitStack() as stack:
        stack.enter_context(patch.object(GeometryAcoustics, "propagate", inject))
        reads, labels, status = [
            stack.enter_context((output / name).open("x"))
            for name in ("reads.jsonl", "scoring.jsonl", "ticks.jsonl")
        ]
        writers = [
            stack.enter_context(
                open_session(
                    output / f"row-{i}",
                    sensor,
                    background=True,
                    shard_frames=60,
                    tool_name="reader_comparison",
                )
            )
            for i in range(3)
        ]
        pcm_files = [
            stack.enter_context((output / f"row-{i}.f32").open("xb")) for i in range(3)
        ]
        for tick in range(1, TICKS + 1):
            if tick == RESET:
                writers[1].end_episode()
                for s in sensors:
                    s.reset([1])
                    assert not s.data.observation_mask[1].any()
                    assert not s.read_audio(1).valid_samples[1]
                frames[1] = 0
            drive(scene, mount, tick)
            world.step(render=False)
            scene.update(1 / 60)
            solo.update(scene)
            for s in (*sensors, control):
                s.update(1 / 60)
            data, alone = sensor.data, control.data
            for key in data.__dataclass_fields__:
                torch.testing.assert_close(
                    getattr(data, key)[0], getattr(alone, key)[0], atol=0, rtol=0
                )
            solo_pcm = host(control.read_audio(267))[0]
            solo_pcm.check(host(sensor.read_audio(267))[0])
            health = sensor.processing_status
            expected = []
            for i, writer in enumerate(writers):
                local = tick - (RESET - 1 if i == 1 and tick >= RESET else 0)
                epoch = int(local != tick)
                base = endpoint(tick - local)
                a, b = endpoint(local - 1), endpoint(local)
                assert int(health["acquired_samples"][i]) == b
                fault = int(health["acquisition_fault"][i])
                partial = i == 1 and tick in PARTIAL
                missing = i == 1 and tick == GAP
                assert fault == (
                    AcquisitionFault.INVALID_BLOCK
                    if missing
                    else AcquisitionFault.PARTIAL_CHANNELS
                    if partial
                    else 0
                )
                assert bool(health["observation_valid"][i]) == (not missing)
                direction = bool(
                    data.bearing_deg_mask[i].any()
                    or data.candidate_bearing_deg_mask[i].any()
                )
                if missing or partial:
                    assert not direction
                if missing:
                    assert not data.observation_mask[i].any()
                    width = len(solo_pcm.mask)
                    packet = Packet(
                        epoch,
                        b,
                        base + b,
                        [False] * width,
                        np.empty((width, 0), "f"),
                        True,
                    )
                    yaw = None
                else:
                    if not frames[i]:
                        writer.begin_episode(mount, f"row-{i}", mount)
                    frame, signal = sensor.recording_frame(
                        i, frame_index=frames[i], expected_start_sample=a
                    )
                    assert frame.diagnostics["lab"]["episode_id"] == epoch
                    writer.submit(frame, signal, is_reset=not frames[i])
                    frames[i] += 1
                    yaw = yaw_deg(frame.array_pose)
                    packet = Packet(
                        epoch,
                        a,
                        base + a,
                        list(signal.channel_validity),
                        signal.samples,
                        signal.discontinuity,
                    )
                    if partial:
                        assert not packet.pcm[0].any() and packet.pcm[1:].any()
                    x, y, _ = frame.array_pose.position_m
                    sx, sy = (
                        scene["speaker"].data.root_link_pose_w.torch[i, :2].tolist()
                    )
                    print(
                        json.dumps(
                            [
                                tick,
                                i,
                                (math.degrees(math.atan2(sy - y, sx - x)) - yaw) % 360,
                            ]
                        ),
                        file=labels,
                    )
                clocks[i].append((packet.stream, packet.stop, yaw))
                expected.append(packet)
                pcm_files[i].write(packet.pcm.tobytes())
                print(
                    json.dumps(
                        dict(
                            tick=tick,
                            row=i,
                            episode=epoch,
                            start=packet.start,
                            stream=packet.stream,
                            stop=packet.stop,
                            mask=packet.mask,
                            yaw=yaw,
                            fault=fault,
                            direction=direction,
                            boundary=packet.boundary,
                        )
                    ),
                    file=status,
                )
            torch.cuda.synchronize()
            for comparison in runs:
                comparison.step(tick, expected, clocks, reads)

    for writer in writers:
        assert writer.stats.committed in (TICKS, TICKS - 1)
    (output / "cost_ns.json").write_text(
        json.dumps({c.capacity: c.times for c in runs})
    )
    print("COMPLETE", mount, [w.stats.committed for w in writers])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mount", choices=("rover", "turret"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext
    from isaaclab_newton.physics import NewtonCfg

    cfg = SimulationCfg(
        device="cuda:0", dt=1 / 60, gravity=(0.0, 0.0, 0.0), physics=NewtonCfg()
    )
    root = os.getenv("ISAAC_SHARED_KIT_ROOT")
    options = dict(
        headless=True,
        require_kit=True,
        kit_args=f"--portable-root {root}" if root else "",
    )
    with launch_simulation(cfg, options), TemporaryDirectory(dir=".") as folder:
        path = Path(folder) / "probe.wav"
        write_transients(path)
        world = SimulationContext(cfg)
        capture(world, args.mount, args.output, path.resolve().relative_to(Path.cwd()))
        world.stop()


if __name__ == "__main__":
    main()
