"""Final evaluation of generated maps (task: Evaluation): statistics vs baselines, classifier test,
memorization.

    python tools/evaluate.py --gen <dir>[=label] [--gen ...] --ref val|test --out reports/eval_x.json

--ref val is for development. --ref test reads the 34 classic test maps from the game folder (the
only code path that does) and is used once for the final reported numbers, never for tuning.

For every set (each --gen folder of .h3m maps; the classic reference set; classic train; the 4 HotA
random maps) the map feature vector (`mapgen.features`) is computed per map.
  statistics   per set: mean terrain mix, water share, road density, object density, town count,
               guard strength; distance to the reference set. Baselines: HotA random maps (floor)
               and classic train (ceiling) against the same reference.
  classifier   5-fold cross-validated accuracy of logistic regression and a random forest that
               separate a set from the reference maps on the feature vector (0.5 = indistinguishable).
               Baseline: classic train vs reference.
  memorization per generated map, the nearest classic training map by a shift-tolerant tile
               similarity: terrain of all levels, best over the 8 symmetries and shifts up to +-SHIFT
               tiles, agreement measured over the overlap; distance = 1 - agreement. Only maps of the
               same size and level count are compared. Near-copy threshold: the 1st percentile of the
               same distance from each reference map to classic train (with --ref test this is the
               task's definition). If a folder has `sources.json` ({file: source map path}), the
               distance of each map to its own source is reported on its own (remix/inpainting).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from h3m import read_map  # noqa: E402
from mapgen import dataset as DS  # noqa: E402
from mapgen.features import NAMES, features  # noqa: E402

ROOT = HERE.parents[2]
CLASSIC_DIR = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete" / "Maps"
DATA = Path.home() / "homm3-data"
SPLITS = HERE.parents[1] / "splits"
SHIFT = 3
STAT_KEYS = ["t_water", "road", "objects", "towns", "guard"]
T_KEYS = [n for n in NAMES if n.startswith("t_")]


def rec_from_npz(p):
    z = np.load(p, allow_pickle=True)
    return {k: z[k] for k in ("terrain", "road", "river", "objects")} | {"name": Path(p).stem}


def rec_from_h3m(p):
    r = DS.from_h3m(read_map(str(p)))
    return {k: r[k] for k in ("terrain", "road", "river", "objects")} | {"name": Path(p).name}


def split_names(name):
    return [ln.strip() for ln in (SPLITS / f"classic_{name}.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]


def load_classic(split):
    names = split_names(split)
    if split == "test":
        return [rec_from_h3m(CLASSIC_DIR / n) for n in names]
    return [rec_from_npz(DATA / "ds" / "classic" / (Path(n).stem + ".npz")) for n in names]


def feats(recs):
    return np.stack([features(r["terrain"], r["road"], r["river"], r["objects"]) for r in recs])


def summary(F):
    m = F.mean(0)
    d = {k: round(float(m[NAMES.index(k)]), 4) for k in STAT_KEYS}
    d["terrain"] = {k[2:]: round(float(m[NAMES.index(k)]), 4) for k in T_KEYS}
    d["maps"] = int(len(F))
    return d


def distance(Fa, Fb):
    a, b = Fa.mean(0), Fb.mean(0)
    ti = [NAMES.index(k) for k in T_KEYS]
    out = {"terrain_l1": round(float(np.abs(a[ti] - b[ti]).sum()), 4)}
    for k in STAT_KEYS:
        i = NAMES.index(k)
        out[k] = round(float(abs(a[i] - b[i])), 4)
    return out


def classifier(Fa, Fb, seed=0):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold, cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(seed)
    n = min(len(Fa), len(Fb))       # balance the classes so 0.5 is chance
    if n < 5:
        return None
    A = Fa[rng.choice(len(Fa), n, replace=False)]
    B = Fb[rng.choice(len(Fb), n, replace=False)]
    X, y = np.concatenate([A, B]), np.r_[np.zeros(n), np.ones(n)]
    cv = StratifiedKFold(5, shuffle=True, random_state=seed)
    lr = cross_val_score(make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)), X, y, cv=cv).mean()
    rf = cross_val_score(RandomForestClassifier(300, random_state=seed), X, y, cv=cv).mean()
    return {"logreg": round(float(lr), 3), "forest": round(float(rf), 3), "per_class": n}


def sym(t, k):
    t = np.rot90(t, k % 4, axes=(-2, -1))
    return t[..., ::-1] if k >= 4 else t


def agreement(a, b, shift=SHIFT):
    """Best tile agreement of terrain stacks a, b [L,S,S] over 8 symmetries and shifts (overlap only)."""
    S = a.shape[-1]
    best = 0.0
    for k in range(8):
        s = np.ascontiguousarray(sym(a, k))
        for dy in range(-shift, shift + 1):
            for dx in range(-shift, shift + 1):
                ya, yb = max(dy, 0), max(-dy, 0)
                xa, xb = max(dx, 0), max(-dx, 0)
                h, w = S - abs(dy), S - abs(dx)
                v = float((s[:, ya:ya + h, xa:xa + w] == b[:, yb:yb + h, xb:xb + w]).mean())
                if v > best:
                    best = v
    return best


def nearest(rec, train):
    t = rec["terrain"]
    cands = [r for r in train if r["terrain"].shape == t.shape]
    if not cands:
        return None, None
    ag = [agreement(t, r["terrain"]) for r in cands]
    i = int(np.argmax(ag))
    return round(1 - ag[i], 4), cands[i]["name"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--gen", action="append", default=[], help="folder of .h3m maps, optionally =label")
    ap.add_argument("--ref", choices=("val", "test"), default="val")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-memo", action="store_true")
    a = ap.parse_args()
    ref = load_classic(a.ref)
    train = load_classic("train")
    hota = [rec_from_npz(p) for p in sorted((DATA / "ds" / "hota").glob("*.npz"))]
    F_ref, F_tr, F_h = feats(ref), feats(train), feats(hota)
    res = {"ref": f"classic_{a.ref}", "note": "pretraining used VCMI random maps",
           "sets": {f"classic_{a.ref}": summary(F_ref), "classic_train": summary(F_tr), "hota_random": summary(F_h)},
           "distance_to_ref": {"classic_train (ceiling)": distance(F_tr, F_ref), "hota_random (floor)": distance(F_h, F_ref)},
           "classifier_vs_ref": {"classic_train (ceiling)": classifier(F_tr, F_ref)}}
    if not a.no_memo:
        rd = [nearest(r, train)[0] for r in ref]
        rd = [d for d in rd if d is not None]
        thr = float(np.percentile(rd, 1)) if rd else None
        res["memorization"] = {"threshold": round(thr, 4) if thr is not None else None,
                               "ref_to_train": {"n": len(rd), "min": round(min(rd), 4), "median": round(float(np.median(rd)), 4)},
                               "sets": {}}
    for g in a.gen:
        d, _, label = g.partition("=")
        d = Path(d)
        label = label or d.name
        files = sorted(list(d.glob("*.h3m")))
        recs = [rec_from_h3m(p) for p in files]
        if not recs:
            continue
        F = feats(recs)
        res["sets"][label] = summary(F)
        res["distance_to_ref"][label] = distance(F, F_ref)
        res["classifier_vs_ref"][label] = classifier(F, F_ref)
        if not a.no_memo:
            srcs = json.loads((d / "sources.json").read_text(encoding="utf-8")) if (d / "sources.json").exists() else {}
            rows = []
            for p, r in zip(files, recs):
                dist, nn = nearest(r, train)
                row = {"map": p.name, "nn_distance": dist, "nn": nn,
                       "near_copy": bool(dist is not None and thr is not None and dist < thr)}
                if p.name in srcs:
                    s = rec_from_h3m(srcs[p.name])
                    row["source_distance"] = round(1 - agreement(r["terrain"], s["terrain"]), 4) \
                        if s["terrain"].shape == r["terrain"].shape else None
                rows.append(row)
            res["memorization"]["sets"][label] = {"maps": rows, "near_copies": sum(x["near_copy"] for x in rows)}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    short = {k: v for k, v in res.items() if k != "memorization"}
    if "memorization" in res:
        short["memorization"] = {k: v for k, v in res["memorization"].items() if k != "sets"}
        short["memorization"]["near_copies"] = {k: v["near_copies"] for k, v in res["memorization"]["sets"].items()}
    print(json.dumps(short, indent=1))


if __name__ == "__main__":
    main()
