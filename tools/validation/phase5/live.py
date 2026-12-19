"""Paced single-array and unpaced listener pilots. Launch from the repo root."""

import argparse
import fcntl
import os
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from examples.isaac_lab.indoor_probe import write_probe
from tools.validation.phase5.common import attempt, check_attempts, read, save

HARNESS = Path(os.environ.get("IAS_HARNESS", "."))
RUNNERS = HARNESS / "tools/validation"
PROFILES = ("adaptive", "adaptive-yaw")


def plan(study, repeats, seconds, endurance=False, explore=False):
    if study == "A":
        for i in range(repeats):
            for hz in (15, 30):
                order = ["release", "filtered"]
                if (i + (hz == 30)) % 2:
                    order.reverse()
                for arm in order:
                    yield dict(arm=arm, camera=hz, rep=i, seconds=seconds)
            yield dict(arm="unfiltered", camera=15, rep=i, seconds=seconds)
            for arm in PROFILES[:: 1 if i % 2 == 0 else -1]:
                yield dict(arm=arm, camera=15, rep=i, seconds=seconds)
        if endurance:
            yield dict(arm="endurance", camera=15, rep=0, seconds=600)
    else:
        for room, sizes in (("free", [1, 4, 16]), ("native", [1, 2])):
            if explore:
                sizes += [32, 64] if room == "free" else [4]
            for size in sizes:
                for i in range(repeats):
                    for arm in PROFILES[:: 1 if i % 2 == 0 else -1]:
                        yield dict(
                            arm=arm,
                            camera=30,
                            rep=i,
                            seconds=seconds,
                            room=room,
                            envs=size,
                        )


@contextmanager
def reserve(scaling):
    # Existing paced runner acquires the project lock itself.
    prefix = (
        "codex-elab3-gpu0" if os.uname().nodename == "elab3" else "codex-local-gpu0"
    )
    names = [prefix + suffix for suffix in (".reservation", "", "-slot0", "-slot1")]
    if scaling:
        names.append("isaac-audio-sensors-gpu")
    with ExitStack() as stack:
        for name in names:
            handle = stack.enter_context(open(f"/tmp/{name}.lock", "a+"))
            fcntl.flock(handle, fcntl.LOCK_EX)
        reservation = Path(f"/tmp/{prefix}.reservation.json")
        if reservation.exists() and reservation.stat().st_size:
            raise RuntimeError("Active GPU reservation")
        if subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"]
        ).strip():
            raise RuntimeError("GPU busy before launch")
        yield


def command(case, out, sdk, asset):
    arm = case["arm"]
    base = ["--out", out, "--seconds", case["seconds"], "--camera-hz", case["camera"]]
    if "envs" in case:
        args = [
            "listener_scaling.py",
            *base,
            "--envs",
            case["envs"],
            "--isolate",
            "--unpaced",
            1,
            "--hz",
            60,
            "--camera",
            "shared",
        ]
        if case["room"] == "native":
            args.extend(["--native", "--workers", case["envs"]])
        if arm == "adaptive":
            args.append("--audio-only")
    else:
        args = [
            "audio_runtime_performance.py",
            *base,
            "--sdk-root",
            sdk,
            "--asset",
            asset,
            "--reset-seconds",
            3,
            "--paced",
            "--camera-depth",
            "--trace-poses",
            "--camera-eye",
            0,
            -2.2,
            1.8,
            "--camera-target",
            0.3,
            0.6,
            1.3,
            "--camera-aperture-mm",
            32,
            "--motion",
            "joint",
            "--distance-m",
            2.25,
            "--head-speed-deg-s",
            90,
            "--source-speed-m-s",
            1,
            "--geometry-library",
            os.environ["IAS_STEAM_LIBRARY"],
            "--specular-library",
            os.environ["IAS_PRA_LIBRARY"],
            "--acoustic-stage",
            "examples/isaac_lab/indoor_single_voice_room.usda",
            "--pcm-access",
            "disabled",
            "--context-s",
            0.2,
            "--noise-dbfs",
            -65,
            "--diagnostic-updates",
            0,
        ]
        if arm != "unfiltered":
            args.extend(["--spatial-coherence", 0.98])
        if arm in PROFILES:
            args.extend(
                ["--peak-contrast", "--dynamic-localization", "--adaptive-localization"]
            )
        if arm == "adaptive-yaw":
            args.append("--yaw-compensation")
    return list(map(str, ["isaaclab", "-p", RUNNERS / args[0], *args[1:]]))


def launch(case, directory, sdk, asset, result):
    out = directory / "run"
    cmd = command(case, out, sdk, asset)
    save(directory / "command.json", cmd)
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(sdk),
            str(Path("build/deps").resolve()),
            str(HARNESS.resolve()),
            os.getcwd(),
        ]
    )
    scale = "envs" in case
    with reserve(scale), (directory / "launch.log").open("w") as log:
        start = time.monotonic()
        try:
            proc = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
            result["exit"] = proc.returncode
        finally:
            result["gpu_s"] = time.monotonic() - start
            save(directory / "attempt.json", result)
    proc.check_returncode()
    if scale:
        cfg = read(out / "config.json")
        if Path(cfg["sdk"]).resolve().parents[1] != sdk:
            raise RuntimeError("Unexpected scaling SDK")
        if not read(out / "isolation.json")["passed"]:
            raise RuntimeError("Isolation failed")
        stats = read(out / "free0/result.json")
        if not stats["gpu"]["clean"]:
            result["status"] = "contaminated"
        elif not stats["valid"]:
            result["status"] = "invalid"
    else:
        report = read(out / "report.json")
        if report["status"] != "measured":
            raise RuntimeError(report.get("error", report["status"]))
        with (directory / "score.log").open("w") as log:
            subprocess.run(
                [sys.executable, RUNNERS / "indoor_runtime_quality.py", "--run", out],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        if not report["measurement"]["gpu_load"]["clean"]:
            result["status"] = "contaminated"
        elif not read(out / "quality.json")["combined_pass"]:
            result["status"] = "gate_failed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=["A", "D"])
    parser.add_argument("out", type=Path)
    parser.add_argument("--seconds", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--endurance", action="store_true")
    parser.add_argument("--explore", action="store_true")
    parser.add_argument("--candidate", type=Path, default=Path("src"))
    parser.add_argument("--release", type=Path, default=Path("build/v3"))
    parser.add_argument("--arm", action="append")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume an idle plan and keep prior attempts.",
    )
    parser.add_argument("--envs", type=int, nargs="+", help="Subset of scaling sizes")
    args = parser.parse_args()
    if args.seconds < 3 or args.repeats < 1:
        parser.error("Need at least 3 seconds and one repetition")
    cases = [
        c
        for c in plan(
            args.study, args.repeats, args.seconds, args.endurance, args.explore
        )
        if (not args.arm or c["arm"] in args.arm)
        and (not args.envs or c.get("envs") in args.envs)
    ]
    if not cases:
        parser.error("No matching arms")
    if args.plan:
        for case in cases:
            print(case)
        return
    asset = args.out / "probe.wav"
    if args.resume:
        if read(args.out / "plan.json") != cases:
            parser.error("Resume requires the same plan")
    else:
        args.out.mkdir(parents=True)
        save(args.out / "plan.json", cases)
        if args.study == "A":
            write_probe(asset)
    stopped = set()
    for i, case in enumerate(cases):
        sdk = (args.release if case["arm"] == "release" else args.candidate).resolve()
        directory = args.out / f"{i:02}-{case['arm']}"
        if args.resume and directory.exists():
            original = directory
            retry = 0
            while directory.exists():
                previous = read(directory / "attempt.json")
                if previous["sdk"] != str(sdk) or previous.get("harness", ".") != str(
                    HARNESS
                ):
                    parser.error("Resume requires the same SDK and tools")
                if previous["status"] != "started":
                    break
                retry += 1
                directory = args.out / f"{original.name}-retry{retry}"
            if directory.exists():
                if args.study == "D" and previous["status"] in ("failed", "invalid"):
                    stopped.add(case["room"])
                continue
        with attempt(
            directory, study=args.study, sdk=str(sdk), harness=str(HARNESS), **case
        ) as result:
            if case.get("room") in stopped:
                result.update(status="skipped", error="Prior scaling failure")
                continue
            launch(case, directory, sdk, asset, result)
        if args.study == "D" and result["status"] in ("failed", "invalid"):
            stopped.add(case["room"])
    check_attempts(args.out)


if __name__ == "__main__":
    main()
