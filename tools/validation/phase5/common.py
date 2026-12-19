"""One directory per attempt. Leave interrupted work visible to the analysis."""

import json
import time
import traceback
from contextlib import contextmanager


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text())


@contextmanager
def attempt(directory, **metadata):
    directory.mkdir(parents=True)
    path = directory / "attempt.json"
    result = dict(**metadata, status="started")
    save(path, result)
    start = time.monotonic()
    try:
        yield result
        if result["status"] == "started":
            result["status"] = "measured"
    except Exception as exc:
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        (directory / "failure.txt").write_text(traceback.format_exc())
    finally:
        result["wall_s"] = time.monotonic() - start
        save(path, result)
        print(directory, result["status"], result.get("error", ""), flush=True)


def check_attempts(root):
    """Finish independent cases first, then signal incomplete data to callers."""
    failures = []
    for path in root.rglob("attempt.json"):
        status = read(path)["status"]
        if status in ("failed", "invalid", "contaminated", "skipped"):
            failures.append(path)
    if failures:
        raise SystemExit(f"{len(failures)} unusable attempts. First: {failures[0]}")


SENTENCES = [
    ("slt", "The blue train left the station as the first light reached the river"),
    ("awb", "Four apple trees stand behind the old school building across the park"),
    ("rms", "Heavy rain is likely this evening so please bring your umbrella"),
    ("kal", "There is a yellow bicycle near the wooden bridge on the northern trail"),
    ("awb", "Every morning the birds start singing before the sun has risen"),
    ("slt", "Bring your favorite book to the library when you return from the market"),
]


def voice_group(index):
    """The first and third synthetic pairs use the same voices in reverse order."""
    voices = sorted(voice for voice, _ in SENTENCES[2 * index : 2 * index + 2])
    return "flite-" + "-".join(voices)
