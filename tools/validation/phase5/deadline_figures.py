"""Render the fixed-listener comparison from the audited Phase 5E CSV files."""

import argparse
import csv
from pathlib import Path

import matplotlib
import numpy as np

from tools.validation.phase5.paced import HOSTS, LOADS

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

INK = "#142C41"
BLUE = "#0072B2"
TEAL = "#008369"
RED = "#BA4A17"
PURPLE = "#81579B"
X = np.arange(len(LOADS))
TITLES = ["eLab1  ·  RTX 4090", "eLab3  ·  RTX 3090"]


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def rate(r, field):
    denom = "read_sets" if field.endswith("read_correct") else "sets"
    return 100 * float(r[field]) / int(r[denom])


def panel(ax, data, styles, measurement=rate):
    """Separate the symbols horizontally so coincident zeros remain visible."""
    offsets = np.linspace(-0.23, 0.23, len(styles))
    for offset, (field, _, color, marker) in zip(offsets, styles, strict=True):
        groups = [
            [measurement(r, field) for r in data if int(r["rooms"]) == n] for n in LOADS
        ]
        for x, values in zip(X + offset, groups, strict=True):
            ax.vlines(x, min(values), max(values), lw=1, color=color)
            ax.scatter(
                [x] * len(values),
                values,
                s=12,
                lw=0.85,
                facecolors="white",
                edgecolors=color,
                zorder=3,
            )
        ax.plot(
            X + offset,
            np.mean(groups, axis=1),
            marker=marker,
            color=color,
            ms=5,
            lw=1.15,
            zorder=4,
        )
    ax.set(xticks=X, xticklabels=LOADS, xlim=(-0.53, 3.53))
    if measurement is rate:
        ax.set(ylim=(-5, 105), yticks=[0, 25, 50, 75, 100])


def layout(title, subtitle, styles):
    fig, axes = plt.subplots(2, 2, figsize=(10.3, 7.0))
    fig.subplots_adjust(
        left=0.09, right=0.98, top=0.765, bottom=0.17, hspace=0.4, wspace=0.18
    )
    fig.text(0.045, 0.948, title, fontsize=15, weight="bold", color=INK)
    fig.text(0.045, 0.906, subtitle, color=INK, fontsize=9.5)
    if styles:
        fig.legend(
            handles=[
                Line2D([], [], color=c, marker=m, label=label, ms=5, lw=1.2)
                for _, label, c, m in styles
            ],
            ncol=len(styles),
            loc="upper left",
            bbox_to_anchor=(0.035, 0.885),
            frameon=False,
            fontsize=9,
        )
    for ax in axes[1]:
        ax.set_xlabel("Active reflective rooms")
    return fig, axes


def write(fig, out, name):
    for ext in ("pdf", "png"):
        metadata = {"Creator": "Phase 5E"}
        if ext == "pdf":
            metadata["CreationDate"] = None
        fig.savefig(out / f"{name}.{ext}", dpi=180, metadata=metadata)
    plt.close(fig)


STAGES = [
    ("complete", "Correct at any time", INK, "o"),
    ("correct_ready", "Correct and ready", BLUE, "s"),
    ("correct_copied", "Through host copy", TEAL, "^"),
    ("correct_appended", "Through WAV append", RED, "D"),
]


def deadlines(rows, out):
    stages = STAGES
    fig, axes = layout(
        "How many correct direction pairs meet one 60 Hz deadline?",
        "Same four listeners at every load   /   synchronized batch   /   shared "
        "30 Hz RGB-D   /   first second excluded",
        stages,
    )
    for col, host in enumerate(HOSTS):
        for j, mode in enumerate(("True", "False")):
            ax = axes[j, col]
            group = [r for r in rows if r["host"] == host and r["record"] == mode]
            panel(ax, group, stages if mode == "True" else stages[:-1])
            ax.set_title(
                TITLES[col]
                + ("   /   recording on" if not j else "   /   recording off"),
                loc="left",
                color=INK,
                weight="bold",
            )
            if not col:
                ax.set_ylabel("Scheduled sets (%)")
    fig.text(
        0.046,
        0.04,
        "Filled symbols show block means. Open dots and lines show runs and "
        "ranges. Deadline includes backlog. Append excludes file close and disk flush.",
        fontsize=8,
    )
    write(fig, out, "deadlines")


def utilization(rows, out):
    styles = [
        ("strict_read_correct", "Ready · strict", BLUE, "s"),
        ("read_correct", "Ready · latest", TEAL, "^"),
        ("strict_copy_read_correct", "Copied · strict", PURPLE, "D"),
        ("copy_read_correct", "Copied · latest", RED, "o"),
    ]
    fig, axes = layout(
        "Can retaining an earlier estimate recover missed reads?",
        "Recording on   /   first four listeners   /   both rules score the same "
        "next scheduled pose, without yaw updates",
        styles,
    )
    for col, host in enumerate(HOSTS):
        group = [r for r in rows if r["host"] == host and r["record"] == "True"]
        panel(axes[0, col], group, styles)
        axes[0, col].set_title(TITLES[col], loc="left", color=INK, weight="bold")
        ax = axes[1, col]
        panel(
            ax,
            group,
            [("ready_p95", "Ready", BLUE, "s"), ("done_p95", "Appended", RED, "D")],
            lambda r, k: float(r[k]),
        )
        ax.set_yscale("log")
        upper = max(float(r["done_p95"]) for r in rows)
        top = max(2, int(np.ceil(np.log10(upper * 1.1))))
        ticks = [10**i for i in range(1, top + 1)]
        ax.set_yticks(ticks, [f"{t:,}" for t in ticks])
        ax.set_ylim(min(10, min(float(r["ready_p95"]) for r in rows) * 0.9), ticks[-1])
        ax.axhline(1000 / 60, color=INK, lw=0.9, ls="--")
        ax.set_title(
            "Scheduled p95   /   ready (blue) and appended (orange)",
            loc="left",
            fontsize=9,
        )
    axes[0, 0].set_ylabel("Correct sets (%)")
    axes[1, 0].set_ylabel("Delay (ms, log scale)")
    fig.text(
        0.045,
        0.048,
        "Strict requires the preceding tick. Latest permits older batches. Both "
        "assume independent scheduled reads and storage. Dashed line marks one tick.",
        fontsize=8,
    )
    fig.text(
        0.045,
        0.026,
        "Filled symbols show means of block rates or run p95 values. Dots and "
        "lines show individual runs and ranges.",
        fontsize=8,
    )
    write(fig, out, "read-rule")


def writer(pairs, out):
    fig, axes = plt.subplots(1, 2, figsize=(10.3, 4.55), sharey=True)
    fig.subplots_adjust(left=0.085, right=0.98, top=0.70, bottom=0.23, wspace=0.10)
    fig.text(
        0.045,
        0.90,
        "What changes when WAV writing is enabled?",
        fontsize=15,
        weight="bold",
        color=INK,
    )
    fig.text(
        0.045,
        0.825,
        "Within each block, subtract recording off from recording on. Both modes "
        "capture the full trace.",
        fontsize=10,
    )
    styles = [
        ("correct_ready_pp", "Ready", BLUE, "s"),
        ("correct_copied_pp", "Copied", TEAL, "^"),
        ("correct_done_pp", "Loop finished", RED, "D"),
    ]
    for ax, host, label in zip(axes, HOSTS, TITLES, strict=True):
        data = [r for r in pairs if r["contrast"] == "writer" and r["host"] == host]
        ax.axhline(0, lw=0.8, color=INK)
        panel(ax, data, styles, lambda r, k: float(r[k]))
        ax.set_title(label, loc="left", color=INK, weight="bold")
        ax.set_xlabel("Active reflective rooms")
    axes[0].set_ylabel("Change in correct, on-time sets (pp)")
    fig.legend(
        handles=[
            Line2D([], [], label=label, color=c, marker=m, ms=5)
            for _, label, c, m in styles
        ],
        ncol=3,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.062),
        frameon=False,
    )
    fig.text(
        0.045,
        0.033,
        "Dots show paired runs. Filled markers show their mean. Loop finish "
        "includes WAV append when enabled. Positive values favor recording on.",
        fontsize=8,
    )
    write(fig, out, "writer")


def cadence(rows, matched, out):
    def identity(r):
        return tuple(
            r[k] for k in ("host", "block", "rooms", "record", "seed", "seconds")
        )

    lookup = {identity(r): r for r in matched}
    if len(lookup) != len(rows) or len(rows) != len(matched):
        raise ValueError("Expected one matched comparison per lower-rate run")
    for r in rows:
        m = lookup[identity(r)]
        if (r["sets"], r["complete"], r["correct_ready"]) != (
            m["sets"],
            m["slow_complete"],
            m["slow_ready_3ticks"],
        ):
            raise ValueError("Disagreement on the common pose grid")
    fig, axes = layout(
        "Can eLab3 deliver correct direction pairs at 20 Hz?",
        "RTX 3090   /   same four listeners   /   recording on and off   /   "
        "60 Hz physics and waveform capture",
        STAGES,
    )
    comparisons = [
        ("fast_ready_3ticks", "60/30 Hz at 50 ms", INK, "o"),
        ("slow_ready_1tick", "20/15 Hz at 16.67 ms", PURPLE, "^"),
        ("slow_ready_3ticks", "20/15 Hz at 50 ms", BLUE, "s"),
    ]
    for col, mode in enumerate(("True", "False")):
        label = "WAV on" if mode == "True" else "WAV off"
        panel(
            axes[0, col],
            [r for r in rows if r["record"] == mode],
            STAGES if not col else STAGES[:-1],
        )
        panel(axes[1, col], [r for r in matched if r["record"] == mode], comparisons)
        axes[0, col].set_title(
            f"20 Hz audio · 15 Hz RGB-D · 50 ms   /   {label}",
            loc="left",
            color=INK,
            weight="bold",
        )
        axes[1, col].set_title(
            f"Ready by budget, same scheduled poses   /   {label}",
            loc="left",
            color=INK,
            weight="bold",
        )
    axes[0, 0].set_ylabel("Scheduled sets (%)")
    axes[1, 0].set_ylabel("Correct and ready (%)")
    fig.legend(
        handles=[
            Line2D([], [], color=c, marker=m, label=label, ms=5, lw=1.2)
            for _, label, c, m in comparisons
        ],
        ncol=3,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.056),
        frameon=False,
        fontsize=9,
    )
    fig.text(
        0.045,
        0.03,
        "Filled symbols show block means. Open dots and lines show runs and ranges. "
        "Both rows use every third physics tick after the first second.",
        fontsize=8,
    )
    write(fig, out, "cadence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--matched", type=Path, help="For 20/15 use the matching rates.csv"
    )
    args = parser.parse_args()
    out = args.folder
    attempts = [a for a in read(out / "attempts.csv") if a.get("excluded") != "True"]
    rows = [r for r in read(out / "runs.csv") if r["scope"] == "fixed"]
    if len(attempts) != len(rows) or any(
        r["status"] not in ("gate_failed", "measured") for r in attempts
    ):
        parser.error("Incomplete design. Inspect attempts.csv before plotting.")
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.titlesize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": "#DBE3EB",
            "axes.axisbelow": True,
            "axes.edgecolor": "#9BA6AF",
            "pdf.fonttype": 42,
        }
    )
    if args.matched:
        if not rows or any(r.get("observation_hz") != "20" for r in rows):
            parser.error("Use --matched only on the 20/15 tables")
        cadence(rows, read(args.matched), out)
        return
    if {r["host"] for r in rows} != set(HOSTS):
        parser.error(
            "Both 60/30 hosts required. Use --matched for the eLab3 20/15 grid."
        )
    deadlines(rows, out)
    utilization(rows, out)
    writer(read(out / "paired.csv"), out)


if __name__ == "__main__":
    main()
