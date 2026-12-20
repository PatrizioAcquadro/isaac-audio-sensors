"""Causal bearing-to-crop reader. No simulator, scene, color or cue inputs."""

import math
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from multiprocessing import Pipe
from multiprocessing.connection import Connection
from pathlib import Path

WIDTH, HEIGHT, HFOV = 480, 270, 110
FOCAL = WIDTH / (2 * math.tan(math.radians(HFOV / 2)))
HALF = 32
HZ = 60
LIMITS = {"fresh": 1, "latest": None, "bounded": 3}
now = time.perf_counter


def regions(bearings):
    """Level, co-located pinhole and array, +X forward and +Y image-left."""
    boxes = []
    for value in bearings:
        angle = (value + 180) % 360 - 180
        if not math.isfinite(angle) or abs(angle) >= HFOV / 2:
            continue
        u = round(WIDTH / 2 - FOCAL * math.tan(math.radians(angle)))
        left = max(0, min(WIDTH - 2 * HALF, u - HALF))
        boxes.append((left, HEIGHT // 2 - HALF, left + 2 * HALF, HEIGHT // 2 + HALF))
    return boxes


def observation(data, row):
    """Consume an owned public observation row. Never resolve an ambiguous set."""
    selected = data["observation_mask"][row]
    valid = data["bearing_deg_mask"][row] & data["doa_mask"][row]
    if (
        data["observations_truncated"][row]
        or (selected & (~valid | data["ambiguity_mask"][row])).any()
        or data["candidate_bearings_truncated"][row].any()
        or selected.sum() > 2
    ):
        return None
    return data["bearing_deg"][row][selected].tolist()


def decide(tick, episode, packet, limit):
    """Apply an inclusive sample-age cap to the latest whole row, even if empty."""
    if packet is None:
        return dict(reason="missing", boxes=[])
    source, actual, end, bearings = packet
    age = tick - source
    if age < 1:
        raise ValueError("Future audio")
    if episode != actual:
        return dict(reason="reset", boxes=[])
    if limit is not None and age > limit:
        return dict(reason="expired", boxes=[])
    if bearings is None:
        reason, boxes = "unresolved", []
    else:
        boxes = regions(bearings)
        reason = "look" if boxes else "outside" if bearings else "empty"
    return dict(source=source, episode=actual, end=end, reason=reason, boxes=boxes)


def serve(channel, cpu):
    """An independent clock keeps making decisions while the simulator is late."""
    if cpu is not None:
        os.sched_setaffinity(0, [cpu])
    channel.send(sorted(os.sched_getaffinity(0)))
    start, ticks, episodes, resets, synchronous = channel.recv()
    modes = {"sync": 1} if synchronous else LIMITS
    latest = pending = None
    received = []

    def receive():
        packet = channel.recv()
        received.append(now() - start)
        if packet[0][0] != len(received):
            raise ValueError("Out-of-order transport")
        return packet

    for tick in range(2, ticks + 1, 2):
        deadline = tick / HZ
        # Timestamp AFTER deserialization. A late wake must not admit a late packet.
        while pending is not None or len(received) < tick - 1:
            if pending is None:
                if not synchronous and not channel.poll(
                    max(0, start + deadline - now())
                ):
                    break
                pending = receive()
            if not synchronous and received[-1] > deadline:
                break
            latest, pending = pending, None
        if (delay := start + deadline - now()) > 0:
            time.sleep(delay)
        read = now() - start
        choices = {}
        for mode, limit in modes.items():
            choices[mode] = [
                decide(
                    tick,
                    initial + int(reset is not None and tick >= reset),
                    None if latest is None else latest[i],
                    limit,
                )
                for i, (initial, reset) in enumerate(zip(episodes, resets, strict=True))
            ]
        channel.send(
            dict(
                tick=tick,
                read=read,
                issued=now() - start,
                latest=latest[0][0] if latest else None,
                choices=choices,
            )
        )

    # Drain the producer even when its final samples miss every query.
    while len(received) < ticks:
        receive()
    channel.send(received)


@contextmanager
def reader(cpu=None):
    """Start before pacing. Hand only the child socket to a clean Python process."""
    parent, child = Pipe()
    with parent, child:
        cmd = [sys.executable, str(Path(__file__).resolve()), str(child.fileno())]
        if cpu is not None:
            cmd.append(str(cpu))
        with subprocess.Popen(cmd, pass_fds=(child.fileno(),)) as process:
            child.close()
            try:
                yield parent
            finally:
                parent.close()
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, cmd)


if __name__ == "__main__":
    with Connection(int(sys.argv[1])) as channel:
        serve(channel, int(sys.argv[2]) if len(sys.argv) > 2 else None)
