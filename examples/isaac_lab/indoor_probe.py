"""Make a repeatable four-second acoustic probe without external audio assets.

The two band-limited noise bursts exercise onset, silence, motion and level
changes. This is a measurement signal, not a substitute for speech evaluation.
"""

import argparse
import wave
from pathlib import Path

import numpy as np

RATE = 16000
# Half-open emission intervals in milliseconds. The 100 ms pause deliberately
# straddles endpoints, so two signals can share one continuous activity label.
TRANSIENTS_MS = (
    (30, 190),
    (800, 2550),
    (2850, 3150),
    (3700, 3740),
    (4150, 4250),
    (4700, 5650),
    (5750, 6050),
    (6600, 6800),
    (7150, 7550),
)


def write_probe(path: Path) -> None:
    rng = np.random.default_rng(11700)
    samples = np.zeros(4 * RATE)
    for start, level in ((0.5, 1.0), (2.3, 0.35)):
        count = int(1.2 * RATE)
        spectrum = np.fft.rfft(rng.standard_normal(count))
        freq = np.fft.rfftfreq(count, 1 / RATE)
        spectrum[(freq < 300) | (freq > 5000)] = 0
        signal = np.fft.irfft(spectrum)
        ramp = np.sin(np.linspace(0, np.pi / 2, RATE // 50)) ** 2
        signal[: len(ramp)] *= ramp
        signal[-len(ramp) :] *= ramp[::-1]
        i = round(start * RATE)
        samples[i : i + count] = level * 0.1 * signal / np.sqrt(np.mean(signal**2))
    _write(path, samples)


def write_transients(path: Path) -> None:
    """Independent broadband bursts and stops on a continuous eight-second clock."""
    rng = np.random.default_rng(11701)
    samples = np.zeros(8 * RATE)
    ramp = np.sin(np.linspace(0, np.pi / 2, RATE // 500)) ** 2
    for start, end in TRANSIENTS_MS:
        segment = samples[start * RATE // 1000 : end * RATE // 1000]
        freq = np.fft.rfftfreq(len(segment), 1 / RATE)
        spectrum = np.fft.rfft(rng.standard_normal(len(segment)))
        spectrum[(freq < 300) | (freq > 5000)] = 0
        segment[:] = np.fft.irfft(spectrum, n=len(segment))
        segment *= 0.08 / np.sqrt(np.mean(segment**2))
        segment[: len(ramp)] *= ramp
        segment[-len(ramp) :] *= ramp[::-1]
    _write(path, samples)


def _write(path, samples):
    pcm = np.rint(samples * 32768)
    if np.max(np.abs(pcm)) > 32767:
        raise ValueError("Probe exceeds int16 range")
    with path.open("xb") as stream, wave.open(stream, "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(pcm.astype("<i2").tobytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="New mono WAV file")
    parser.add_argument("--transients", action="store_true")
    args = parser.parse_args()
    if args.transients:
        write_transients(args.wav)
    else:
        write_probe(args.wav)
