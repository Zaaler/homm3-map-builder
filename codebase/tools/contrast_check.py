"""Phase 3 check: do maps generated from a reference group move toward that group?

    python tools/contrast_check.py --out <D>/eval/contrast [--k 8] [--n 8] [--split test]
        [--layout-ckpt ...] [--object-ckpt ...] [--guidance 1.0]

Two contrasting groups are taken from the classic test maps (the task's check): the K maps with the
highest water share ("water-heavy") and the K with the lowest ("landlocked"). For each group,
tools/prefgen.py (feature mode, one reference drawn per output map) writes N maps. Every
generated set is then measured on terrain mix (L1 of the terrain shares), water share, object
density, town count and guard strength, and compared with the means of both groups. Each
statistic "passes" for a group when its generated maps are closer to their own group than to the
other. Distances are in the feature units of `mapgen.features`. Writes <out>/contrast.json.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from evaluate import CLASSIC_DIR, feats, load_classic, rec_from_h3m, split_names  # noqa: E402
from mapgen.features import NAMES  # noqa: E402

T_KEYS = [n for n in NAMES if n.startswith("t_")]
STATS = {"terrain_mix": T_KEYS, "water": ["t_water"], "objects": ["objects"], "towns": ["towns"], "guard": ["guard"]}


def stat_dist(Fa, Fb):
    a, b = Fa.mean(0), Fb.mean(0)
    return {k: float(np.abs(a[[NAMES.index(c) for c in cols]] - b[[NAMES.index(c) for c in cols]]).sum())
            for k, cols in STATS.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--split", default="test")
    ap.add_argument("--layout-ckpt")
    ap.add_argument("--object-ckpt")
    ap.add_argument("--guidance", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    names = split_names(a.split)
    recs = load_classic(a.split)
    F = feats(recs)
    order = np.argsort(F[:, NAMES.index("t_water")])
    groups = {"landlocked": order[: a.k], "water_heavy": order[::-1][: a.k]}
    res = {"split": a.split, "note": "pretraining used VCMI random maps", "groups": {}}
    gen = {}
    for g, idx in groups.items():
        refs = [str(CLASSIC_DIR / names[i]) for i in idx]
        res["groups"][g] = {"maps": [names[i] for i in idx],
                            "water": [round(float(F[i, NAMES.index("t_water")]), 3) for i in idx]}
        d = out / g
        cmd = [sys.executable, str(HERE.parent / "prefgen.py"), *refs, "--out", str(d), "--n", str(a.n),
               "--mode", "feature", "--per-map", "--seed", str(a.seed), "--guidance", str(a.guidance), "--prefix", f"{g}_"]
        if a.layout_ckpt:
            cmd += ["--layout-ckpt", a.layout_ckpt]
        if a.object_ckpt is not None:
            cmd += ["--object-ckpt", a.object_ckpt]
        subprocess.run(cmd, check=True)
        gen[g] = feats([rec_from_h3m(p) for p in sorted(d.glob("*.h3m"))])
    other = {"landlocked": "water_heavy", "water_heavy": "landlocked"}
    res["result"] = {}
    for g in groups:
        own = stat_dist(gen[g], F[groups[g]])
        oth = stat_dist(gen[g], F[groups[other[g]]])
        res["result"][g] = {k: {"to_own": round(own[k], 4), "to_other": round(oth[k], 4), "pass": own[k] < oth[k]}
                            for k in STATS}
    res["passed"] = sum(v["pass"] for r in res["result"].values() for v in r.values())
    res["total"] = len(STATS) * len(groups)
    (out / "contrast.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res["result"], indent=1), f"\npassed {res['passed']}/{res['total']}")


if __name__ == "__main__":
    main()
