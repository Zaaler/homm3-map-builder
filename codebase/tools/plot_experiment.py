"""Plot an experiment's classic val loss against data count (Experiments 1 and 2).

    python tools/plot_experiment.py --scores <D>/eval/e2 --pattern "e2_c(\\d+)_s(\\d+)" --xlabel "classic maps" \
        --out reports/fig/e2.png [--title "..."] [--log-x] [--labels 2k=2000,...]

Reads every <run>.json written by tools/loss_eval.py in --scores, takes the data count and seed from the
file name with --pattern (two groups: count, seed; a count may be given as 2k / all, mapped with --labels),
and plots each seed as a dot and the mean over seeds as a line (bits per tile, lower is better). Prints
the table of mean, min and max per count.
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, TEXT, TEXT2, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scores", required=True)
    ap.add_argument("--pattern", required=True)
    ap.add_argument("--xlabel", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--labels", default="")
    ap.add_argument("--log-x", action="store_true")
    a = ap.parse_args()
    lab = dict(kv.split("=") for kv in a.labels.split(",") if kv)
    pts = defaultdict(list)
    for p in sorted(Path(a.scores).glob("*.json")):
        m = re.search(a.pattern, p.stem)
        if not m:
            continue
        x = float(lab.get(m.group(1), m.group(1)))
        pts[x].append(json.loads(p.read_text(encoding="utf-8"))["bits_per_tile"])
    xs = sorted(pts)
    means = [sum(pts[x]) / len(pts[x]) for x in xs]
    fig, ax = plt.subplots(figsize=(6.4, 4.0), dpi=150)
    for x in xs:
        ax.plot([x] * len(pts[x]), pts[x], "o", color=BLUE, alpha=0.45, ms=6, mec="white", mew=1)
    ax.plot(xs, means, color=BLUE, lw=2, solid_capstyle="round")
    for x, y in zip(xs, means):
        ax.annotate(f"{y:.3f}", (x, y), xytext=(6, 6), textcoords="offset points", fontsize=8, color=TEXT)
    if a.log_x:
        ax.set_xscale("log")
        ax.minorticks_off()
    ax.set_xticks(xs)
    ax.set_xticklabels([next((k for k, v in lab.items() if float(v) == x), f"{x:g}") for x in xs])
    ax.set_xlabel(a.xlabel, color=TEXT2, fontsize=9)
    ax.set_ylabel("classic val loss (bits per tile, lower is better)", color=TEXT2, fontsize=9)
    if a.title:
        ax.set_title(a.title, color=TEXT, fontsize=10, loc="left")
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=8)
    ax.margins(x=0.1)
    fig.tight_layout()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out)
    for x, y in zip(xs, means):
        print(f"{x:g}\tn={len(pts[x])}\tmean={y:.4f}\tmin={min(pts[x]):.4f}\tmax={max(pts[x]):.4f}")
    print(a.out)


if __name__ == "__main__":
    main()
