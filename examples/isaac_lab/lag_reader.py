"""A portable single-source replacement. Run on a 60 Hz Lab row session."""

import argparse
import math
from collections import Counter, deque

import numpy as np

from isaac_audio_sensors.recording import SessionDataset


def yaw_deg(pose):
    """Level mount, positive from +X toward +Y."""
    x, y, z, w = pose.orientation_xyzw
    if x * x + y * y > 1e-10:
        raise ValueError("This example requires a level array")
    return math.degrees(2 * math.atan2(z, w))


def lag(negative, positive):
    """Positive if the microphone on the positive axis received sound first."""
    # A 16 cm baseline at 16 kHz spans 7.46 samples at 343 m/s.
    cross = np.correlate(negative, positive, "full")
    center = len(positive) - 1
    window = cross[center - 8 : center + 9]
    peaks = np.flatnonzero(window == window.max())
    return int(peaks[0]) - 8 if len(peaks) == 1 else None


class LagReader:
    """One per row. Smooth four consecutive ticks in a common heading."""

    def __init__(self, positions, rate):
        self.stereo = len(positions) == 2
        pair = ((0, -0.08, 0), (0, 0.08, 0))
        quad = ((0.08, 0, 0), pair[1], (-0.08, 0, 0), pair[0])
        if rate != 16000 or not np.array_equal(
            positions, pair if self.stereo else quad
        ):
            raise ValueError("Expected stereo_y or quad_cross at 16 kHz")
        self.history = deque(maxlen=4)

    def push(self, pcm, valid, *, boundary=False, yaw=0.0):
        """One valid prefix per physics tick. Omit yaw for audio alone."""
        if boundary or not all(valid) or not pcm.shape[1]:
            self.history.clear()
        if not pcm.shape[1] or not all(valid):
            return "unavailable", []
        if pcm.shape[0] != len(valid) or len(valid) != (2 if self.stereo else 4):
            raise ValueError("Channel count must match the declared layout")
        if pcm.shape[1] not in (266, 267):
            raise ValueError("Pass one 60 Hz tick, without padding")
        active = np.square(pcm).mean(axis=1).max() >= 1e-6
        rays = []
        if active:
            if self.stereo:
                delay = lag(*pcm)
                if delay is not None:
                    sine = delay * 343 / (0.16 * 16000)
                    angle = math.degrees(math.asin(np.clip(sine, -1, 1)))
                    rays = [angle, 180 - angle]
            else:
                dx, dy = lag(pcm[2], pcm[0]), lag(pcm[3], pcm[1])
                if None not in (dx, dy) and (dx or dy):
                    rays = [math.degrees(math.atan2(dy, dx))]
        self.history.append([a + yaw for a in rays])
        if not active:
            return "silent", []
        if not rays or len(self.history) < self.history.maxlen:
            return "abstain", []
        angles = np.radians([r for r in self.history if r])
        mean = np.angle(np.exp(1j * angles).mean(0), deg=True)
        return ("alternatives" if self.stereo else "bearing"), (
            (mean - yaw) % 360
        ).tolist()


def replay(path, *, use_yaw):
    """Only measured signal, reset markers and optional acquisition yaw enter."""
    dataset = SessionDataset.open(path)
    for episode, records in dataset.iter_episodes():
        resets = {r.frame_index for r in episode.reset_markers}
        previous = None
        for item in records:
            block = dataset.read_signal_block(item)
            if item.episode_sample_range is None:
                raise ValueError("Use a 60 Hz variable-interval Lab session")
            start, end = item.episode_sample_range
            if (
                previous != start
                or block.discontinuity
                or item.dataset_frame_index in resets
            ):
                reader = LagReader(block.microphone_positions_m, block.sample_rate_hz)
            previous = end
            yield reader.push(
                block.samples,
                block.channel_validity,
                yaw=yaw_deg(item.frame.array_pose) if use_yaw else 0.0,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    parser.add_argument("--yaw", action="store_true")
    args = parser.parse_args()
    print(Counter(status for status, _ in replay(args.session, use_yaw=args.yaw)))
