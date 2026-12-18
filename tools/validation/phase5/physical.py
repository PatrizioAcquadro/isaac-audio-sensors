"""Prepare a placement sheet or compare existing development WAVs offline."""

import argparse
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from tools.validation.capture_check import inspect_capture, marker
from tools.validation.lab_perception import FS, direction
from tools.validation.paired_audio import mix_ambient, replay, signal_summary, summarize
from tools.validation.phase5.common import attempt, check_attempts, read, save
from tools.validation.phase5.external import geometric
from tools.validation.phase5.signals import POSITIONS, render

LEVELS = (0, -3, -6, -12)


def sheet(rooms):
    sessions = []
    for room in rooms:
        takes = []
        for angle in (-60, -45, -30, 30, 45, 60):
            for radius in (1, 2):
                for rep in (1, 2):
                    name = f"{room}-{angle:+}-{radius}m-{rep}"
                    takes.append(
                        dict(
                            placement=name,
                            wav=name + ".wav",
                            azimuth_deg=angle,
                            distance_m=radius,
                            height_delta_m=None,
                            angle_uncertainty_deg=None,
                            distance_uncertainty_m=None,
                            center_m=None,
                            yaw_deg=None,
                            speaker_facing_deg=None,
                        )
                    )
        sessions.append(
            dict(
                room=room,
                dimensions_m=None,
                before=room + "-before.wav",
                after=room + "-after.wav",
                takes=takes,
            )
        )
    return dict(reference="reference.wav", gain_db=0.0, sessions=sessions)


def capture(path, reference=None, angle=None):
    audit = inspect_capture(path, int(sf.info(path).duration), reference, angle)
    if audit["repeat"]:
        raise ValueError(f"{path.name}: {audit['repeat']}")
    return sf.read(path, dtype="float32")[0][:, 2:6], audit


def metrics(x, origin, angle, uncertainty):
    rows = replay(x)
    result = []
    for level, second in zip(LEVELS, (3, 6, 9, 12), strict=True):
        start = second + origin / FS
        active = summarize(rows, start, start + 2, angle)
        quiet = summarize(rows, start + 2, start + 3)
        signal = signal_summary(x, start, start + 2)

        def fraction(target, start=start):
            m = summarize(rows, start, start + 2, target)
            return 1 - m["misses"] / m["valid"]

        result.append(
            dict(
                level_db=level,
                activity=active["coverage"],
                correct=fraction(angle),
                blocks=active["valid"],
                correct_minus=fraction(angle - uncertainty),
                correct_plus=fraction(angle + uncertainty),
                silent_activity=quiet["coverage"],
                silent_extras=quiet["extras"],
                silent_blocks=quiet["valid"],
                **signal,
            )
        )
    for r in result:
        r["relative_db"] = float(
            np.mean(np.subtract(r["channel_dbfs"], result[0]["channel_dbfs"]))
        )
    return result


def geometry(take):
    angle, radius = take["azimuth_deg"], take["distance_m"]
    da, dr = take["angle_uncertainty_deg"], take["distance_uncertainty_m"]
    if (
        not np.isfinite(
            [
                angle,
                radius,
                da,
                dr,
                take["height_delta_m"],
                take["yaw_deg"],
                take["speaker_facing_deg"],
            ]
        ).all()
        or radius <= dr
        or min(da, dr) < 0
    ):
        raise ValueError("Supply finite poses and measured placement uncertainty")

    def offset(deg, r):
        return direction(deg) * r + [0, 0, take["height_delta_m"]]

    def reference(deg, r):
        return geometric(offset(deg, r))

    return dict(
        position=offset(angle + take["yaw_deg"], radius),
        nominal=reference(angle, radius),
        sensitivity=[
            reference(angle + a, radius + d)
            for a, d in [(-da, 0), (da, 0), (0, -dr), (0, dr)]
        ],
    )


def compare(base, root, session, take, source, ambient, gain, meta):
    reference = root / source
    x, audit = capture(root / take["wav"], reference, take["azimuth_deg"])
    center = np.asarray(take["center_m"], float)
    dimensions = np.asarray(session["dimensions_m"], float)
    checks = geometry(take)
    position = center + checks.pop("position")
    if (
        dimensions.shape != (3,)
        or center.shape != (3,)
        or not np.isfinite([dimensions, center]).all()
    ):
        raise ValueError("Supply room dimensions and array center in meters")
    for p in [position, center]:
        if not (
            (np.abs(p[:2]) < dimensions[:2] / 2).all() and 0 < p[2] < dimensions[2]
        ):
            raise ValueError("Pose outside the room")
    signal, rate = sf.read(reference)
    template = resample_poly(signal, 1, rate // FS)
    origin = audit["markers"][0]["origin"]
    start = origin - round(FS * np.linalg.norm(position - center) / 343)
    if start < 0:
        raise ValueError("Missing pre-roll")
    path = base / "emitted.wav"
    sf.write(
        path, np.pad(template * 10 ** (gain / 20), (start, 0)), FS, subtype="FLOAT"
    )
    save(base / "checks.json", dict(capture=audit, geometry=checks, pose=take))

    def trajectory(t):
        return position, (0.0, 0.0, 0.0), take["yaw_deg"]

    for arm, order in [
        ("recorded", None),
        ("analytic", None),
        ("direct", 0),
        ("third", 3),
    ]:
        folder = base / arm
        with attempt(folder, study="C", arm=arm, **meta):
            data = x
            if arm != "recorded":
                data = render(
                    path,
                    len(x) / FS,
                    trajectory,
                    order,
                    center=center,
                    dimensions=dimensions,
                    ticks_per_s=10,
                ).T
                data = mix_ambient(data, ambient)
                if np.abs(data).max() >= 1:
                    raise ValueError("Simulated signal clips")
                np.save(folder / "pcm.npy", data)
            mark = marker(data, template, 1)
            if min(map(abs, mark["correlation"])) < 0.05:
                raise ValueError("Unreliable common alignment")
            segments = metrics(
                data, mark["origin"], take["azimuth_deg"], take["angle_uncertainty_deg"]
            )
            save(folder / "result.json", dict(marker=mark, segments=segments))


def run(spec, out):
    config = read(spec)
    out.mkdir(parents=True)
    save(out / "sessions.json", config)
    for i, session in enumerate(config["sessions"]):
        room = session["room"]
        beds = {}
        for key in ("before", "after"):
            folder = out / f"{i}-{key}"
            with attempt(folder, study="ambient", arm=key, room=room):
                x, check = capture(spec.parent / session[key])
                stats = summarize(replay(x), 0, len(x) / FS)
                save(folder / "result.json", dict(capture=check, stats=stats))
                beds[key] = x
        for j, take in enumerate(session["takes"]):
            base = out / f"{i}-take-{j}"
            meta = dict(
                room=room,
                cluster=take["placement"],
                angle=take["azimuth_deg"],
                distance=take["distance_m"],
                take=f"{i}-{j}",
            )
            with attempt(base, study="placement", arm="alignment", **meta):
                if not meta["cluster"] or len(beds) != 2:
                    raise ValueError("Missing placement ID or ambient controls")
                compare(
                    base,
                    spec.parent,
                    session,
                    take,
                    config["reference"],
                    beds["before"],
                    config["gain_db"],
                    meta,
                )


def fixture(root):
    """A synthetic six-channel input for an offline reader check only."""
    root.mkdir(parents=True)
    rng = np.random.default_rng(542)
    spec = sheet(["synthetic"])
    room = spec["sessions"][0]
    room.update(dimensions_m=[6, 5, 3], takes=room["takes"][:2])
    signal = np.zeros(15 * 48000)
    signal[48000:96000] = rng.normal(0, 0.09, 48000)
    # Generate at the receiver rate and band-limit before 48 kHz playback.
    burst = resample_poly(rng.uniform(-0.29, 0.29, 2 * FS), 3, 1)
    for i, level in enumerate(LEVELS):
        start = 48000 * (3 + i * 3)
        signal[start : start + len(burst)] = burst * 10 ** (level / 20)
    sf.write(root / spec["reference"], signal, 48000, subtype="PCM_16")
    signal = resample_poly(signal, 1, 3)
    for key in ("before", "after"):
        sf.write(
            root / room[key], rng.normal(0, 0.0005, (2 * FS, 6)), FS, subtype="PCM_16"
        )
    for i, take in enumerate(room["takes"]):
        take.update(
            center_m=[0, 0, 1.2],
            height_delta_m=0,
            angle_uncertainty_deg=3,
            distance_uncertainty_m=0.02,
            yaw_deg=0,
            speaker_facing_deg=120,
        )
        x = rng.normal(0, 0.0005, (17 * FS, 6))
        distance = np.linalg.norm(geometry(take)["position"] - POSITIONS, axis=1)
        for j, d in enumerate(distance):
            t = np.arange(len(x)) - FS * (0.5 + d / 343)
            x[:, j + 2] += (
                np.interp(t, np.arange(len(signal)), signal)
                * (0.95 + 0.05 * i)
                / (4 * np.pi * d)
            )
        sf.write(root / take["wav"], x, FS, subtype="PCM_16")
    save(root / "fixture.json", spec)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rooms", nargs="+")
    mode.add_argument("--session", type=Path)
    mode.add_argument("--fixture", action="store_true")
    args = p.parse_args()
    if args.fixture:
        fixture(args.out)
    elif args.rooms:
        if args.out.exists() or len(set(args.rooms)) != len(args.rooms):
            p.error("Use a new sheet and unique room names")
        save(args.out, sheet(args.rooms))
    else:
        run(args.session, args.out)
        check_attempts(args.out)


if __name__ == "__main__":
    main()
