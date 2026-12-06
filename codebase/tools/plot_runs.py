"""Loss curves of training runs for the reports (static PNG).

    python tools/plot_runs.py --run <D>/runs/a=label --run <D>/runs/b=label --metric classic_val \
        --out reports/fig.png [--title "..."] [--x step|hours] [--bits]

Reads each run's log.jsonl and plots the chosen validation metric (classic_val, random_val, or a
key inside the val dict such as classic/full144) against steps or hours, one line per run, on a
single axis. --bits divides by ln 2 (the logged validation numbers are nats per tile summed over
channels). Colours follow the run order (fixed categorical order), lines are labelled directly
at their ends and in a legend.
"""
import argparse
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def read(run, metric, x):
    xs, ys, last_x = [], [], 0
    for ln in (Path(run) / "log.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(ln)
        last_x = r.get(x, last_x)   # the final record has no "hours": keep the previous one
        v = r.get("val")
        if not v:
            continue
        y = v.get(metric, r.get(metric))
        if y is None:
            continue
        xs.append(last_x)
        ys.append(y)
    return xs, ys


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--metric", default="classic_val")
    ap.add_argument("--x", default="step", choices=("step", "hours"))
    ap.add_argument("--bits", action="store_true")
    ap.add_argument("--title", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if len(a.run) > len(SERIES):
        raise SystemExit("at most 8 runs per chart; use small multiples")
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=150)
    for i, spec in enumerate(a.run):
        run, _, label = spec.partition("=")
        label = label or Path(run).name
        xs, ys = read(run, a.metric, a.x)
        if not xs:
            continue
        if a.bits:
            ys = [y / math.log(2) for y in ys]
        c = SERIES[i]
        ax.plot(xs, ys, color=c, lw=2, label=label, solid_capstyle="round")
        ax.plot(xs[-1:], ys[-1:], "o", color=c, ms=6, mec="white", mew=2)
        if len(a.run) <= 4:
            ax.annotate(f"{label} {ys[-1]:.3f}", (xs[-1], ys[-1]), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=8, color=TEXT)
    unit = "bits per tile" if a.bits else "nats per tile"
    ax.set_xlabel("training hours" if a.x == "hours" else "training step", color=TEXT2, fontsize=9)
    ax.set_ylabel(f"{a.metric} ({unit}, lower is better)", color=TEXT2, fontsize=9)
    if a.title:
        ax.set_title(a.title, color=TEXT, fontsize=10, loc="left")
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=8)
    if len(a.run) >= 2:
        ax.legend(frameon=False, fontsize=8, labelcolor=TEXT)
    ax.margins(x=0.12)
    fig.tight_layout()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out)
    print(a.out)


if __name__ == "__main__":
    main()
