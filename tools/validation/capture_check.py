"""Offline six-channel PCM16 check and development playback preparation."""

import argparse
import json
from itertools import combinations
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

RATE = 16000
XY = np.array([[-1, -1], [-1, 1], [1, 1], [1, -1]]) * 0.033


def playback(prefix, output):
    """Keep the original 15 s sequence, then add repeats and an end marker."""
    rate = 48000
    x, fs = sf.read(prefix, dtype="int16")
    if fs != rate or x.shape != (15 * rate,) or sf.info(prefix).subtype != "PCM_16":
        raise ValueError("Expected 15 s mono PCM16 at 48 kHz")
    y = np.zeros(23 * rate, dtype="int16")
    y[: len(x)] = x
    t = np.arange(2 * rate) / rate
    chirp = signal.chirp(t, 200, 2, 6500, method="logarithmic")
    burst = np.rint(4500 * chirp * signal.windows.tukey(len(t), 0.02))
    for start in (15, 18):
        y[start * rate : (start + 2) * rate] = burst
    y[21 * rate : 22 * rate] = x[rate : 2 * rate][::-1]
    with output.open("xb") as dest:
        sf.write(dest, y, rate, format="WAV", subtype="PCM_16")


def marker(x, template, at):
    """Estimate one received origin. Never shift individual channels."""
    start = at * RATE
    ref = template[start : start + RATE]
    if not np.any(ref):
        raise ValueError("Empty reference marker")
    offsets, scores = [], []
    for channel in x.T:
        corr = signal.correlate(channel, ref, mode="valid", method="fft")
        i = int(np.argmax(abs(corr)))
        energy = np.linalg.norm(channel[i : i + len(ref)]) * np.linalg.norm(ref)
        offsets.append(i - start)
        scores.append(float(corr[i] / energy) if energy else 0.0)
    return dict(origin=int(np.median(offsets)), offsets=offsets, correlation=scores)


def levels(x):
    return 10 * np.log10(np.maximum(np.mean(x**2, axis=0), 1e-16))


def pair_delays(x, limit=6):
    """Signed lag of j relative to i in samples, with local peak interpolation."""
    pairs = []
    for i, j in combinations(range(x.shape[1]), 2):
        mid = len(x) - 1
        c = signal.correlate(x[:, j], x[:, i], method="fft")
        c = c[mid - limit - 1 : mid + limit + 2]
        k = 1 + int(np.argmax(abs(c[1:-1])))
        a, b, d = abs(c[k - 1 : k + 2])
        frac = 0.5 * (a - d) / (a - 2 * b + d) if b > max(a, d) else 0
        pairs.append((k - limit - 1 + frac, np.sign(c[k])))
    return np.array(pairs)


def inspect_capture(path, seconds, reference=None, angle=None):
    with sf.SoundFile(path) as file:
        fs, subtype = file.samplerate, file.subtype
        native = file.read(dtype="int16", always_2d=True)
    if fs != RATE or native.shape != (seconds * RATE, 6) or subtype != "PCM_16":
        raise ValueError("Expected exact duration, six channels, 16 kHz PCM16")
    raw = native[:, 2:6]
    x = raw.astype(float) / 32768
    failures, review = [], []
    report = dict(repeat=failures, review=review, dbfs=levels(x).tolist())
    if np.any((raw == -32768) | (raw == 32767)):
        failures.append("digital endpoint")
    blocks = raw.reshape(-1, 800, 4)
    if np.any(np.ptp(blocks.astype(int), axis=1) == 0):
        failures.append("flat channel or gap")
    if np.any(np.all(blocks[1:] == blocks[:-1], axis=(1, 2))):
        failures.append("repeated block")
    if any(np.array_equal(a, b) for a, b in combinations(raw.T, 2)):
        failures.append("duplicate channels")
    if reference is None:
        if angle is not None:
            raise ValueError("An angle requires playback")
        spread = np.ptp([levels(b) for b in np.split(x, seconds)], axis=0)
        report["range_db"] = spread.tolist()
        if np.max(spread) > 3:
            review.append("ambient changed")
        return report
    template, fs = sf.read(reference)
    if (
        fs != 48000
        or template.shape not in ((15 * fs,), (23 * fs,))
        or angle is None
        or not np.isfinite(angle)
    ):
        raise ValueError("Supply an angle and a 15 or 23 s mono 48 kHz probe")
    template = signal.resample_poly(template, 1, 3)
    marks = [marker(x, template, 1)]
    extended = len(template) == 23 * RATE
    if extended:
        marks.append(marker(x, template, 21))
    report["markers"] = marks
    start = marks[0]["origin"]
    if start < 0 or start + len(template) > len(x):
        failures.append("incomplete playback")
        return report
    for mark in marks:
        if min(map(abs, mark["correlation"])) < 0.05 or np.ptp(mark["offsets"]) > 80:
            failures.append("unreliable marker")
    if abs(marks[-1]["origin"] - start) > 80:
        review.append("marker spacing changed by over 5 ms")
    y = x[start : start + len(template)]
    nominal = y[3 * RATE : 5 * RATE]
    if extended:
        a, b = (y[i * RATE : (i + 2) * RATE] for i in (15, 18))
    else:
        a, b = np.split(nominal, 2)
    delta = levels(b) - levels(a)
    report["repeat_delta_db"] = delta.tolist()
    if np.max(abs(delta)) > 3:
        review.append("unstable level")
    delays = pair_delays(nominal)
    unit = np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
    expected = np.array([(a - b) @ unit for a, b in combinations(XY, 2)]) * RATE / 343
    report["pair_samples"] = delays[:, 0].tolist()
    if np.any(delays[:, 1] <= 0):
        review.append("relative polarity or multipath")
    if np.max(abs(expected - delays[:, 0])) > 1.5:
        review.append("check channel order, angle and reflections")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--append-probes", type=Path, metavar="NEW_WAV")
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--angle", type=float)
    args = parser.parse_args()
    if args.append_probes:
        playback(args.path, args.append_probes)
        return
    if not args.seconds or args.seconds < 1:
        parser.error("Supply the intended recording length with --seconds")
    try:
        result = inspect_capture(args.path, args.seconds, args.reference, args.angle)
    except (ValueError, sf.LibsndfileError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    if result["repeat"] or result["review"]:
        raise SystemExit(2 if result["repeat"] else 1)


if __name__ == "__main__":
    main()
