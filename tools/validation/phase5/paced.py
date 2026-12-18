"""Paced matched broadband development blocks. Run in a staged candidate root."""

import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from tools.validation.phase5.common import attempt, check_attempts, read, save
from tools.validation.phase5.live import reserve

LOADS = (4, 6, 7, 8)
HOSTS = ("elab1", "elab3")
WORKERS = (4, 6, 8, 10, 12, 14, 0, 16)


def design(host, blocks=3, seconds=8):
    """Four balanced load orders. Reverse at the other host, flip writer first."""
    reverse = HOSTS.index(host)
    for block in range(blocks):
        order = [LOADS[(block + j) % 4] for j in (0, 1, 3, 2)]
        if reverse:
            order.reverse()
        for rooms in order:
            first = bool((block + block // 4 + LOADS.index(rooms) + reverse) % 2)
            for record in (first, not first):
                yield dict(
                    host=host,
                    block=block,
                    rooms=rooms,
                    record=record,
                    seconds=seconds,
                    seed=518000 + block,
                )


def lower_rate(cases):
    """Same input and recording order, with three physics ticks per observation."""
    return [dict(c, observation_hz=20, camera_hz=15) for c in cases]


def interleave(plans):
    """Keep WAV pairs adjacent and vary which rate goes first by position and block."""
    for i in range(0, len(plans[0][1]), 2):
        reverse = (i // 2 + i // 8) % 2
        for root, cases in reversed(plans) if reverse else plans:
            for j in (i, i + 1):
                yield root / f"{j:03}", cases[j]


def probe(seed, source, seconds):
    """Independent nonlooping 300–5000 Hz waveforms at the runner's RMS."""
    rng = np.random.default_rng([seed, source])
    x = rng.standard_normal(seconds * 16000)
    hz = np.fft.rfftfreq(len(x), 1 / 16000)
    y = np.fft.irfft(np.fft.rfft(x) * ((hz >= 300) & (hz <= 5000)))
    return 0.08 * y / y.std()


def trial():
    # Change only inputs in this dedicated Isaac process. Keep the shared
    # isolation exercise (including the perturbation of slot 0) unmodified.
    from examples.isaac_lab.indoor_probe import _write
    from tools.validation import listener_scaling as runner

    seed = int(sys.argv.pop(1))
    seconds = int(sys.argv[sys.argv.index("--seconds") + 1])
    shift = np.random.default_rng([seed, 2]).uniform(0, 2 * np.pi) / 0.3
    original = runner.trajectory

    def trajectory(slots, ticks, sources, perturb=False):
        # The runner maps slot j to phase 0.3*j.
        return original(
            slots if perturb else np.asarray(slots) + shift, ticks, sources, perturb
        )

    def stimuli(directory, count, kind):
        paths = []
        for i in range(count):
            path = directory / f"probe{i}.wav"
            _write(path, probe(seed, i, seconds))
            paths.append(str(path.resolve().relative_to(Path.cwd())))
        return paths

    print("Runner", runner.__file__, "seed", seed, "phase", shift * 0.3, flush=True)
    runner.stimuli = stimuli
    runner.trajectory = trajectory
    return runner.main()


def command(case, out):
    n = case["rooms"]
    args = [
        "isaaclab",
        "-p",
        "tools/validation/phase5/paced.py",
        "--trial",
        case["seed"],
        "--out",
        out,
        "--native",
        "--isolate",
        "--paced",
        1,
        "--envs",
        n,
        "--workers",
        n,
        "--cpus",
        2,
        "--pin-workers",
        "--worker-cpus",
        *WORKERS[:n],
        "--disable-viewport",
        "--kit-threads",
        4,
        "--hz",
        case.get("observation_hz", 60),
        "--camera",
        "shared",
        "--camera-hz",
        case.get("camera_hz", 30),
        "--sources",
        2,
        "--seconds",
        case["seconds"],
    ]
    if case["record"]:
        args.append("--record")
    return list(map(str, args))


def launch(directory, case, row):
    out = directory / "run"
    cmd = command(case, out)
    save(directory / "command.json", cmd)
    with reserve(True), (directory / "launch.log").open("w") as log:
        subprocess.run(["nvidia-smi"], stdout=log, check=True)
        row["start"] = time.time()
        start = time.monotonic()
        proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
        row.update(exit=proc.returncode, gpu_s=time.monotonic() - start)
    proc.check_returncode()
    cfg = read(out / "config.json")
    if Path(cfg["sdk"]).resolve().parents[1] != Path("installed").resolve():
        raise RuntimeError("Unexpected SDK import")
    if not read(out / "isolation.json")["passed"]:
        raise RuntimeError("Isolation failed")
    result = read(out / "paced0/result.json")
    if not result["gpu"]["clean"]:
        row["status"] = "contaminated"
    elif not result["valid"]:
        row["status"] = "invalid"
    elif not result["realtime"]:
        row["status"] = "gate_failed"


def contaminated(root, cases):
    """Only replace an externally contaminated measurement after a closed queue."""
    retries = []
    for i, case in enumerate(cases):
        folder = root / f"{i:03}"
        row = read(folder / "attempt.json")
        if row["status"] in ("measured", "gate_failed"):
            continue
        if row["status"] != "contaminated" or any(row[k] != v for k, v in case.items()):
            raise ValueError(f"Investigate {folder} before another launch")
        result = read(folder / "run/paced0/result.json")
        if result["gpu"]["clean"] or result["clock_errors"] or result["missed"]:
            raise ValueError(f"Not an isolated contamination in {folder}")
        replacement = root / f"{i:03}-repeat"
        if replacement.exists():
            raise FileExistsError(replacement)
        retries.append((replacement, case))
    return retries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--blocks", type=int, default=3)
    parser.add_argument("--seconds", type=int, default=8)
    parser.add_argument("--host", choices=HOSTS, default=socket.gethostname())
    parser.add_argument(
        "--also-20hz",
        type=Path,
        metavar="OUT",
        help="Interleave a separate 20 Hz audio / 15 Hz camera comparison on eLab3",
    )
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Continue an idle queue")
    parser.add_argument("--retry-contaminated", action="store_true")
    args = parser.parse_args()
    if args.blocks < 1 or args.seconds < 3:
        parser.error("Need a positive block count and at least three seconds")
    cases = list(design(args.host, args.blocks, args.seconds))
    plans = [(args.out, cases)]
    if args.also_20hz:
        if args.host != "elab3":
            parser.error("The 20/15 sensitivity comparison is assigned to elab3")
        if args.out.resolve() == args.also_20hz.resolve() or any(
            a.resolve() in b.resolve().parents
            for a, b in ((args.out, args.also_20hz), (args.also_20hz, args.out))
        ):
            parser.error("Use disjoint output directories")
        plans.append((args.also_20hz, lower_rate(cases)))
    if args.plan:
        for _, case in interleave(plans):
            print(case)
        return
    if socket.gethostname() != args.host or not Path("installed").is_dir():
        parser.error("Check host and staged installation")
    for root, cases in plans:
        plan = root / "plan.json"
        if args.resume or args.retry_contaminated:
            if read(plan) != cases:
                parser.error("Use the same plan")
        else:
            root.mkdir(parents=True)
            save(plan, cases)
    if args.retry_contaminated:
        retries = [job for root, cases in plans for job in contaminated(root, cases)]
        for folder, case in retries:
            with attempt(folder, study="E", **case) as row:
                launch(folder, case, row)
            check_attempts(folder)
        return
    for folder, case in interleave(plans):
        if args.resume and folder.exists():
            if read(folder / "attempt.json")["status"] in (
                "started",
                "failed",
                "invalid",
            ):
                parser.error(f"Investigate {folder} before further launches")
            continue
        with attempt(folder, study="E", **case) as row:
            launch(folder, case, row)
        if row["status"] in ("failed", "invalid"):
            break
    for root, _ in plans:
        check_attempts(root)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--trial"]:
        sys.argv.pop(1)
        raise SystemExit(trial())
    main()
