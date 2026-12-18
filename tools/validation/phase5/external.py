"""Static and moving direct-path controls against geometry and DynamicSound."""

import argparse
import contextlib
from itertools import combinations
from pathlib import Path

import numpy as np
import soundfile as sf

from tools.validation.capture_check import pair_delays
from tools.validation.lab_perception import FS
from tools.validation.paired_audio import replay
from tools.validation.phase5.common import attempt, check_attempts, save
from tools.validation.phase5.signals import CENTER, POSITIONS, render


def dynamic(path, signal, trajectory, seconds):
    import dynamic_sound as ds
    from dynamic_sound.acoustics.standards.ISO_9613_1_1993 import (
        REFERENCE_TEMPERATURE,
        SOUND_SPEED,
    )

    def line(start, end):
        return ds.Path([[0, *start, 1, 0, 0, 0], [seconds, *end, 1, 0, 0, 0]])

    temperature = REFERENCE_TEMPERATURE * (343 / SOUND_SPEED) ** 2 - 273.15
    sim = ds.Simulation(temperature=temperature, pressure=1, relative_humidity=50)
    sim.add_microphone(
        line(CENTER, CENTER),
        ds.microphones.MicrophoneArray(str(path), POSITIONS.tolist(), sample_rate=FS),
    )
    sim.add_source(
        line(trajectory(0)[0], trajectory(seconds)[0]),
        ds.sources.AudioSignal(signal, sample_rate=FS, loop=False),
    )
    with path.with_suffix(".log").open("w") as log, contextlib.redirect_stderr(log):
        sim.run()
    x, rate = sf.read(path)
    if rate != FS or x.shape != (len(signal), 4) or not np.isfinite(x).all():
        raise ValueError("DynamicSound format mismatch")
    return x.T


def geometric(position, offsets=POSITIONS):
    distances = np.linalg.norm(position - offsets, axis=1)
    return dict(
        delay=[
            float((distances[j] - distances[i]) * FS / 343)
            for i, j in combinations(range(len(offsets)), 2)
        ],
        level=(-20 * np.log10(distances / distances[0])).tolist(),
    )


def compare(x, trajectory):
    rows = replay(x.T)
    for i, row in enumerate(rows):
        pos = trajectory((i + 0.5) / 20)[0] - CENTER
        expected = geometric(pos)
        block = x[:, i * 800 : (i + 1) * 800]
        rms = np.mean(block.astype(float) ** 2, axis=1) ** 0.5
        level = 20 * np.log10(rms / rms[0])
        lag = [float(v) if sign else None for v, sign in pair_delays(block.T)]
        truth = trajectory((i + 1) / 20)[0] - CENTER
        bearing = float(np.degrees(np.arctan2(truth[1], truth[0])))
        estimate = row["bearing_deg"]
        row.update(
            geometry=expected,
            level=level.tolist(),
            delay=lag,
            truth_deg=bearing,
            error_deg=None
            if estimate is None
            else abs((estimate - bearing + 180) % 360 - 180),
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    seconds = 2
    path = args.out / "probe.wav"
    noise = np.random.default_rng(11733).standard_normal(FS * seconds)
    sf.write(path, noise * 0.06, FS, subtype="PCM_16")
    signal, _ = sf.read(path)
    for motion, speed in [("static", 0.0), ("source", 1.0)]:

        def trajectory(t, speed=speed):
            return CENTER + [1.5, 0.75 - speed * t, 0], (0.0, -speed, 0.0), 0.0

        for arm in ["analytic", "dynamic-sound"]:
            directory = args.out / f"{motion}-{arm}"
            with attempt(directory, study="external", motion=motion, arm=arm):
                if arm == "analytic":
                    # SDK analytic pressure is 1/(4 pi r). Use the same
                    # 1/r convention as DynamicSound, without fitting levels.
                    x = render(path, seconds, trajectory) * (4 * np.pi)
                else:
                    x = dynamic(directory / "output.wav", signal, trajectory, seconds)
                if np.abs(x).max() >= 1:
                    raise ValueError("Direct control would clip")
                np.save(directory / "pcm.npy", x)
                save(directory / "rows.json", compare(x, trajectory))
    check_attempts(args.out)


if __name__ == "__main__":
    main()
