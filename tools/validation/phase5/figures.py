"""Make independent vector and raster figures from the development CSV files."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

COLORS = {
    "filtered": "#156494",
    "release": "#455467",
    "adaptive": "#008276",
    "adaptive-yaw": "#be4f13",
    "unfiltered": "#a74267",
    "wpe": "#7355ac",
    "srp": "#7b7122",
    "recorded": "#172941",
    "analytic": "#007c73",
    "direct": "#5943a5",
    "third": "#b74c0e",
    "dynamic-sound": "#b74c0e",
    "endurance": "#242424",
}
NAME = {
    "release": "Release",
    "filtered": "Filtered",
    "unfiltered": "Unfiltered",
    "adaptive": "Adaptive audio",
    "adaptive-yaw": "Adaptive + yaw",
    "wpe": "WPE",
    "srp": "SRP-PHAT",
    "recorded": "Input",
    "analytic": "Analytic",
    "direct": "Direct",
    "third": "Order 3",
    "dynamic-sound": "DynamicSound",
    "endurance": "Endurance",
}
MOTIONS = ["static", "source", "rotation", "joint"]
PROFILES = ["unfiltered", "filtered", "wpe", "adaptive", "adaptive-yaw", "srp"]


def legend(fig, arms):
    handles = [
        Line2D([], [], marker="o", ms=6, ls="", color=COLORS[a], label=NAME[a])
        for a in arms
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(arms),
        frameon=False,
        handletextpad=0.15,
        columnspacing=1.3,
    )


def live(rows):
    fig, (ax, table) = plt.subplots(
        1,
        2,
        figsize=(11, max(3.4, len(rows) * 0.27 + 1)),
        gridspec_kw={"width_ratios": [1, 1.65]},
    )
    table.axis("off")
    ax.set(
        xlabel="Scheduled delivery p95 (ms)",
        ylabel="Complete active sets (%)",
        ylim=(0, 106),
    )
    ax.axhline(90, ls="--", c="#8595a0", lw=0.9)
    values = [float(r["scheduled_p95_ms"]) for r in rows]
    if min(values) > 0 and max(values) / min(values) > 3:
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(matplotlib.ticker.LogLocator(subs=(1, 2, 3, 5)))
        ax.minorticks_off()
    else:
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(6))
    ax.xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:g}"))
    table.set(xlim=(0, 1), ylim=(-0.6, len(rows) + 0.7))

    def line(y, values, color):
        for i, (x, v) in enumerate(
            zip([0, 0.30, 0.42, 0.55, 0.69, 0.80, 0.91, 1], values, strict=True)
        ):
            table.text(
                x,
                y,
                v,
                va="center",
                ha="left" if not i else "right",
                color=color,
                fontsize=8.5,
            )

    line(
        len(rows),
        ["Method", "RGB-D", "Hz", "p95", "Sets", "Miss", "Extra", "Late"],
        "#293740",
    )
    for i, r in enumerate(rows):
        arm = r["arm"]
        x = float(r["scheduled_p95_ms"])
        color = COLORS[arm]
        if r["status"] == "contaminated":
            color = "#949494"
        marker = "o" if r["camera"] == "15" else "s"
        if r["rate"]:
            ax.scatter(
                x,
                float(r["rate"]) * 100,
                marker=marker,
                edgecolors=color,
                facecolors=color if r["passed"] == "True" else "none",
                s=50,
                lw=1.5,
            )
        line(
            len(rows) - 1 - i,
            [
                NAME[arm],
                r["camera"],
                f"{float(r['hz']):.2f}",
                f"{x:.1f}",
                f"{r['complete']}/{r['active']}",
                r["misses"],
                r["extras"],
                r["late"],
            ],
            color,
        )
    ax.margins(x=0.15)
    fig.subplots_adjust(left=0.08, right=0.97, bottom=0.25, top=0.84, wspace=0.18)
    fig.text(
        0.08,
        0.93,
        "Indoor Geometry   /   accuracy and delivery in the same run",
        weight="bold",
    )
    fig.text(
        0.08,
        0.035,
        "RGB-D at 15 Hz (circle) or 30 Hz (square). Open marks fail. "
        "Late counts steady deliveries over 100 ms. Gray marks contention.",
        fontsize=8,
    )
    return fig


def motion(rows):
    fig, axes = plt.subplots(2, 3, figsize=(10.4, 5.7), sharex=True, sharey=True)
    for i, room in enumerate(["free", "native"]):
        for j, (condition, label, field) in enumerate(
            [
                ("one", "One voice · complete sets", "rate"),
                ("equal", "Equal · complete pairs", "pair_rate"),
                ("weak", "−9 dB · second voice recall", "second_recall"),
            ]
        ):
            ax = axes[i, j]
            if not i:
                ax.set_title(label)
            for k, arm in enumerate(PROFILES):
                for m, motion_id in enumerate(MOTIONS):
                    values = [
                        100 * float(r[field])
                        for r in rows
                        if r["arm"] == arm
                        and r["motion"] == motion_id
                        and r["condition"] == condition
                        and r["room"] == room
                        and r[field]
                    ]
                    if values:
                        x = m + (k - 2.5) * 0.13
                        ax.vlines(
                            x,
                            min(values),
                            max(values),
                            color=COLORS[arm],
                            lw=1,
                            alpha=0.7,
                        )
                        ax.scatter(x, np.mean(values), s=18, color=COLORS[arm])
            ax.set(
                xticks=range(4),
                xticklabels=["Static", "Source", "Turn", "Joint"],
                ylim=(-5, 105),
                xlim=(-0.5, 3.5),
            )
            if not j:
                ax.set_ylabel(("Free field" if i == 0 else "Reflective room") + " (%)")
    legend(fig, PROFILES)
    fig.subplots_adjust(
        left=0.07, right=0.985, bottom=0.14, top=0.85, hspace=0.13, wspace=0.10
    )
    fig.text(
        0.07, 0.95, "Speech under motion   /   episode means and ranges", weight="bold"
    )
    fig.text(
        0.07,
        0.91,
        "Each stroke spans examples. Pair columns require two resolvable voices. "
        "SRP-PHAT is single-direction only.",
        fontsize=9,
    )
    return fig


def curves(rows, fields, xkey, arms, by, labels):
    fig, axes = plt.subplots(
        len(labels),
        len(fields),
        figsize=(4 * len(fields), 2.6 * len(labels) + 0.8),
        squeeze=False,
    )
    for i, (key, label) in enumerate(labels):
        for ax, (field, title) in zip(axes[i], fields, strict=True):
            ax.set_title(f"{label}  /  {title}")
            part = [r for r in rows if r[by] == key]
            xs = sorted({int(r[xkey]) for r in part})
            ax.set_xticks(xs)
            for arm in arms:
                means = []
                for x in xs:
                    values = [
                        float(r[field])
                        for r in part
                        if int(r[xkey]) == x and r["arm"] == arm and r[field]
                    ]
                    means.append(np.mean(values) if values else np.nan)
                    if values:
                        ax.vlines(x, min(values), max(values), lw=1, color=COLORS[arm])
                ax.plot(xs, means, color=COLORS[arm], lw=1.4, marker="o", ms=4)
            if xkey == "envs":
                ax.set_xlabel("Active environments")
                ax.set_ylim(bottom=0, top=ax.get_ylim()[1] * 1.09)
                ax.set_xscale("log", base=2)
                ax.set_xticks(xs, labels=xs)
            else:
                ax.set_xlabel("Playback level (dB)")
                if field in ("activity", "correct"):
                    ax.set_ylim(-0.04, 1.05)
    legend(fig, arms)
    fig.subplots_adjust(
        left=0.07,
        right=0.98,
        bottom=0.19 if len(labels) > 1 else 0.29,
        top=0.88,
        hspace=0.55,
        wspace=0.26,
    )
    return fig


def scaling(rows):
    return curves(
        [r for r in rows if r["status"] == "measured"],
        [("aggregate", "simulated s per wall s"), ("hz", "updates/s per listener")],
        "envs",
        ["adaptive", "adaptive-yaw"],
        "room",
        [
            (k, v)
            for k, v in [("free", "Free field"), ("native", "Native")]
            if any(r["room"] == k for r in rows)
        ],
    )


def physical(rows):
    labels = [(k, k) for k in sorted({r["room"] for r in rows})]
    return curves(
        rows,
        [
            ("relative_db", "relative dB"),
            ("activity", "activity"),
            ("correct", "correct bearing"),
        ],
        "level_db",
        ["recorded", "analytic", "direct", "third"],
        "room",
        labels,
    )


def external(rows):
    fig, axes = plt.subplots(1, 3, figsize=(9, 3))
    arms = ["analytic", "dynamic-sound"]
    for ax, (key, label) in zip(
        axes,
        [
            ("delay_mae", "Delay MAE (samples)"),
            ("level_mae", "Channel level MAE (dB)"),
            ("correct", "Correct fraction"),
        ],
        strict=True,
    ):
        for i, arm in enumerate(arms):
            for r in rows:
                if r["arm"] == arm:
                    ax.bar(
                        int(r["motion"] == "source") + (i - 0.5) * 0.32,
                        float(r[key]),
                        0.31,
                        color=COLORS[arm],
                    )
        ax.set(xticks=[0, 1], xticklabels=["Static", "Moving"], title=label)
    fig.subplots_adjust(left=0.07, right=0.98, bottom=0.24, top=0.83, wspace=0.38)
    legend(fig, arms)
    return fig


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.titlesize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#e2e7ec",
            "axes.axisbelow": True,
            "axes.edgecolor": "#9ba6af",
            "pdf.fonttype": 42,
        }
    )
    for draw in [live, motion, physical, external, scaling]:
        source = args.folder / f"{draw.__name__}.csv"
        if not source.exists():
            continue
        groups = defaultdict(list)
        with source.open() as f:
            for r in csv.DictReader(f):
                groups[r["batch"]].append(r)
        for batch, rows in groups.items():
            fig = draw(rows)
            for ext in ("pdf", "png"):
                fig.savefig(
                    args.folder / f"{draw.__name__}-{batch}.{ext}",
                    dpi=160,
                    bbox_inches="tight",
                    metadata={"Creator": "Phase 5"},
                )
            plt.close(fig)


if __name__ == "__main__":
    main()
