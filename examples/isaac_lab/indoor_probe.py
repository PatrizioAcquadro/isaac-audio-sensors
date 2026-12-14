"""Make a repeatable four-second acoustic probe without external audio assets.

The two band-limited noise bursts exercise onset, silence, motion and level
changes. This is a measurement signal, not a substitute for speech evaluation.
"""

import argparse
import wave
from pathlib import Path

import numpy as np

RATE = 16000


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
    pcm = np.rint(samples * 32768)
    if np.max(np.abs(pcm)) > 32767:
        raise ValueError("Probe exceeds int16 range")
    with path.open("xb") as stream, wave.open(stream, "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(pcm.astype("<i2").tobytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="New mono WAV file")
    write_probe(parser.parse_args().wav)
