"""Matched 10 Hz speech and cue comparisons on development mixtures."""

import argparse
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from examples.isaac_lab.indoor_probe import write_transients
from isaac_audio_sensors.core.plugins.auditok import AuditokActivityDetector
from isaac_audio_sensors.core.plugins.multisource import MaintainedEventLocalizer
from isaac_audio_sensors.core.plugins.pyroomacoustics import PyroomacousticsSrpEstimator
from tools.validation import lab_perception as scoring
from tools.validation.indoor_runtime_quality import channel_power
from tools.validation.lab_perception import FS, HOP, direction
from tools.validation.motion_response import cue_responses
from tools.validation.phase5.common import attempt, check_attempts, read, save
from tools.validation.phase5.signals import CENTER, POSITIONS, render

ARMS = ("unfiltered", "filtered", "wpe", "adaptive", "adaptive-yaw")
MOTIONS = ("static", "source", "rotation", "joint")
SENTENCES = [
    ("slt", "The blue train left the station as the first light reached the river"),
    ("awb", "Four apple trees stand behind the old school building across the park"),
    ("rms", "Heavy rain is likely this evening so please bring your umbrella"),
    ("kal", "There is a yellow bicycle near the wooden bridge on the northern trail"),
    ("awb", "Every morning the birds start singing before the sun has risen"),
    ("slt", "Bring your favorite book to the library when you return from the market"),
]


def speech(path, index, clip=None):
    if clip is None:
        voice, words = SENTENCES[index]
        audio = subprocess.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"flite=voice={voice}:text={words}",
                "-ar",
                str(FS),
                "-f",
                "f32le",
                "-",
            ]
        )
        raw = np.frombuffer(audio, dtype=np.float32)
    else:
        raw, rate = sf.read(clip)
        if rate != FS or raw.ndim != 1:
            raise ValueError("Use 16 kHz mono development clips")
    if len(raw) < 2 * FS or not np.isfinite(raw).all() or not raw.std():
        raise ValueError("Need two seconds of finite, nonconstant speech")
    x = np.zeros(4 * FS)
    # Fixed leading, internal and trailing silence. Offset the second talker.
    start = int((0.6 + 0.3 * (index % 2)) * FS)
    x[start : start + FS] = raw[:FS]
    x[2 * FS : 3 * FS] = raw[FS : 2 * FS]
    x *= 0.045 / np.sqrt(np.mean(raw[: 2 * FS] ** 2))
    if np.max(np.abs(x)) >= 1:
        raise ValueError("Normalized source clips")
    sf.write(path, x, FS, subtype="PCM_16")


def pose(motion, example, speaker):
    base = (-48, 56)[speaker] + example * 13

    def trajectory(t):
        phase = 1.4 * t + example * 0.5 + speaker
        moves = motion in ("source", "joint")
        angle = base + (28 * np.sin(phase) if moves else 0.0)
        velocity = 1.7 * np.radians(28 * 1.4 * np.cos(phase)) if moves else 0.0
        yaw = 85 * np.sin(1.6 * t) if motion in ("rotation", "joint") else 0.0
        return CENTER + 1.7 * direction(angle), velocity * direction(angle + 90), yaw

    return trajectory


def component(path, seconds, trajectory, room):
    direct = render(path, seconds, trajectory, 0 if room == "native" else None)
    wet = render(path, seconds, trajectory, 3) if room == "native" else direct
    truth = []
    for t in np.arange(1, seconds * 10 + 1) / 10:
        position, _, yaw = trajectory(t)
        angle = np.degrees(np.arctan2(*(position - CENTER)[1::-1]))
        truth.append(direction(angle - yaw))
    return direct, wet, np.array(truth)


def mixture(parts, gain, noise, yaw):
    def power(x, size=HOP):
        return channel_power(x, size).max(0)

    scale = [1.0, 10 ** (gain / 20)]
    direct = [d * scale[i] for i, (d, _, _) in enumerate(parts)]
    received = [x * scale[i] for i, (_, x, _) in enumerate(parts)]
    pcm = (sum(received) + noise).astype(np.float32)
    if np.abs(pcm).max() >= 1:
        raise ValueError("Clipped development mixture")
    data = dict(
        samples=pcm,
        positions=POSITIONS,
        sample_rate_hz=FS,
        array_yaw_rad=yaw,
        azimuth_only=True,
        noise_power=power(noise),
        direct_power=np.stack(list(map(power, direct)), axis=1),
        received_power=np.stack(list(map(power, received)), axis=1),
        directions=np.stack([t for _, _, t in parts], axis=1),
        scheduled_count=np.full(pcm.shape[1] // HOP, len(parts)),
    )
    if len(parts) == 1:
        data.update(
            noise_power_10ms=power(noise, 160),
            direct_power_10ms=power(direct[0], 160),
            received_power_10ms=power(received[0], 160),
        )
    return data


def predict(pcm, positions, arm, yaw=None):
    """No references or source count. One detector and one causal history per arm."""
    if arm not in (*ARMS, "srp") or ((yaw is not None) != (arm == "adaptive-yaw")):
        raise ValueError("Only the assisted arm takes receiver yaw")
    if yaw is not None and (yaw.shape != (pcm.shape[1],) or not np.isfinite(yaw).all()):
        raise ValueError("Expected one finite level-array yaw per sample")
    adaptive = arm.startswith("adaptive")
    required = 12000 if arm == "wpe" else 3200
    detector = AuditokActivityDetector(energy_threshold_dbfs=-60)
    if arm == "srp":
        srp = PyroomacousticsSrpEstimator()
        limit = required
    else:
        estimator = MaintainedEventLocalizer(
            context_duration_s=required / FS,
            dereverberation_enabled=arm == "wpe",
            spatial_coherence_threshold=0.98 if arm == "filtered" or adaptive else None,
            peak_contrast=adaptive,
            dynamic=adaptive,
            adaptive=adaptive,
        )
        limit = max(required, estimator.consumer_history_samples(FS))
    for end in range(HOP, pcm.shape[1] + 1, HOP):
        active = detector.detect(pcm[:, end - HOP : end], FS).active
        begin = max(0, end - limit)
        x = pcm[:, begin:end]
        events = ()
        if end < required:
            diag = {"status": "unavailable", "reason": "insufficient_context"}
        elif not active:
            diag = {"status": "no_events"}
        elif arm == "srp":
            event, _ = srp.estimate(x, positions, FS)
            events = (event,)
            diag = {"status": "events", "reason": event.ambiguity_class}
        else:
            kwargs = {} if yaw is None else {"array_yaw_rad": yaw[begin:end]}
            events, diag = estimator.localize(x, positions, FS, **kwargs)
        bearings = [
            e.estimated_bearing_deg
            for e in events
            if e.estimated_bearing_deg is not None
        ]
        yield dict(
            time_s=end / FS,
            activity=bool(active),
            bearings=bearings,
            ambiguity_count=sum(e.ambiguity_class is not None for e in events),
            unresolved_observation_count=len(events) - len(bearings),
            diagnostic={
                k: diag[k] for k in ("status", "reason", "count_status") if k in diag
            },
        )


def evaluate(data, arm, cues):
    yaw = data["array_yaw_rad"] if arm == "adaptive-yaw" else None
    rows = []
    for i, result in enumerate(predict(data["samples"], data["positions"], arm, yaw)):
        found = [direction(b) for b in result.pop("bearings")]
        if result["unresolved_observation_count"]:
            result["diagnostic"]["count_status"] = "uncertain"
        result.update(scoring.assess(found, result["diagnostic"], data, i))
        rows.append(result)
    return dict(
        rows=rows,
        onsets=scoring.onset_responses(rows, localization=True),
        cues=cue_responses(rows, data) if cues else [],
    )


def generate(root, example, room, motion, sources, cluster, cues=False):
    seconds = 8 if cues else 4
    base = root / f"{example}-{room}-{motion}{'-cues' if cues else ''}"
    meta = dict(room=room, motion=motion, example=example, cluster=cluster)
    with attempt(base, study="synthesis", arm="cues" if cues else "speech", **meta):
        paths = [pose(motion, example, i) for i in range(len(sources))]
        parts = [
            component(p, seconds, t, room) for p, t in zip(sources, paths, strict=True)
        ]
        noise = (
            np.random.default_rng(5720 + example)
            .normal(0, 10 ** (-65 / 20), size=parts[0][0].shape)
            .astype(np.float32)
        )
        ticks = np.arange(seconds * 60 + 1)
        yaw = np.repeat(
            np.radians([paths[0](t / 60)[2] for t in ticks[:-1]]),
            np.diff(ticks * FS // 60),
        )
        conditions = (
            [("cues", 1, 0)]
            if cues
            else [("one", 1, 0), ("equal", 2, 0), ("weak", 2, -9)]
        )
        for condition, n, gain in conditions:
            archive = base / f"{condition}.npz"
            np.savez(archive, **mixture(parts[:n], gain, noise, yaw))
            data = scoring.load_input(archive)
            for arm in (*ARMS, "srp") if n == 1 and not cues else ARMS:
                directory = base / condition / arm
                with attempt(
                    directory, study="B", condition=condition, arm=arm, **meta
                ):
                    save(directory / "result.json", evaluate(data, arm, cues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--examples", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument(
        "--clips", type=Path, help="JSON array of development clip pairs"
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    examples = (
        read(args.clips)
        if args.clips
        else [
            dict(cluster=f"flite-{i}", clips=[None, None]) for i in range(args.examples)
        ]
    )
    if args.clips:
        seen = {}
        for example in examples:
            clips = example["clips"]
            if len(clips) != 2 or not example["cluster"] or clips[0] == clips[1]:
                raise ValueError("Provide two different clips and their cluster")
            for clip in clips:
                if (
                    seen.setdefault(Path(clip).resolve(), example["cluster"])
                    != example["cluster"]
                ):
                    raise ValueError("Reuse a clip only within one cluster")
    save(args.out / "examples.json", examples)
    cue = args.out / "cues.wav"
    write_transients(cue)
    for i, example in enumerate(examples):
        sources = []
        with attempt(
            args.out / f"inputs-{i}", study="inputs", arm="speech", example=i
        ) as result:
            for j, clip in enumerate(example["clips"]):
                path = args.out / f"voice-{i}-{j}.wav"
                speech(path, 2 * i + j, clip)
                sources.append(path)
        if result["status"] != "measured":
            continue
        for room in ("free", "native"):
            for motion in MOTIONS:
                generate(args.out, i, room, motion, sources, example["cluster"])
            if i == 0:
                generate(args.out, i, room, "joint", [cue], "transients", True)
    check_attempts(args.out)


if __name__ == "__main__":
    main()
