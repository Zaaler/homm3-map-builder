"""Evaluate a Phase 1 layout model: samples -> .h3m -> load check, statistics vs classic val, near-copies.

    python tools/eval_layout.py --ckpt <run>/best.pt --out <D>/eval/<name> [--n 8] [--sizes 36,72,108,144]
        [--source 1] [--guidance 1.0] [--steps 256] [--temperature 0.8,1.0,1.0]

For each size, n surface levels (+ n underground levels for half of them) are sampled with the
given source label (default classic; other conditions dropped). Each map goes through the
autotiler and the writer (no objects) and the load check (L1 strict re-parse, L2 VCMI headless).
Statistics compare samples with classic val levels of the same sizes (never test maps):
  terrain_l1   L1 distance between mean terrain-share vectors (non-rock tiles)
  water, road, river   mean shares (samples vs val)
  pair_kl      KL(val || samples) of horizontal+vertical neighbour terrain pairs (local structure)
  regions      mean count of 4-connected land regions >= 20 tiles per level (samples vs val)
Near-copy check: per sample, the highest tile agreement with any classic train level of the same
size and level (over the 8 symmetries). The threshold is the 99th percentile of the
same score for val levels against train (val maps are real maps, not copies), floor 0.75.
Writes `<out>/metrics.json`, `<out>/maps/*.h3m`, `<out>/sheet_<S>.png`.
"""
import argparse
import gzip
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch
from scipy import ndimage

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from h3m import encode  # noqa: E402
from mapgen.learned import model as M  # noqa: E402
from mapgen.learned.data import LayoutSet, dihedral, unpack  # noqa: E402
from mapgen.writer import autotile, build_h3m  # noqa: E402
import load_check  # noqa: E402
from train_layout import draw_layout, sheet  # noqa: E402

DATA = Path.home() / "homm3-data"


def load_model(path, device="cuda"):
    ck = torch.load(path, map_location=device, weights_only=False)
    m = M.from_config(ck["config"]).to(device)
    if ck.get("lora"):
        M.add_lora(m, ck["lora"])
        m.to(device)
        m.load_state_dict(ck["ema"])
        M.merge_lora(m)
    else:
        m.load_state_dict(ck["ema"])
    m.eval()
    return m, ck


def stats(levels):
    """levels: list of [3,S,S] arrays -> dict of summary statistics."""
    sh, wa, ro, ri, rg = [], [], [], [], []
    pairs = np.zeros((12, 12))
    for lv in levels:
        t = lv[0]
        nr = t != 9
        n = max(nr.sum(), 1)
        sh.append(np.bincount(t[nr].ravel(), minlength=12)[:12] / n)
        wa.append((t == 8).sum() / n)
        ro.append(((lv[1] > 0) & nr).sum() / n)
        ri.append(((lv[2] > 0) & nr).sum() / n)
        for a, b in ((t[:, :-1], t[:, 1:]), (t[:-1], t[1:])):
            np.add.at(pairs, (np.minimum(a, 11).ravel(), np.minimum(b, 11).ravel()), 1)
        land = (t != 8) & (t != 9)
        lab, k = ndimage.label(land)
        sz = np.bincount(lab.ravel())[1:] if k else np.zeros(0)
        rg.append(int((sz >= 20).sum()))
    return {"share": np.mean(sh, 0), "water": float(np.mean(wa)), "road": float(np.mean(ro)),
            "river": float(np.mean(ri)), "pairs": pairs / max(pairs.sum(), 1), "regions": float(np.mean(rg))}


def nn_agreement(t, refs):
    best = 0.0
    for r in refs:
        for k in range(8):
            best = max(best, float((dihedral(t, k) == r).mean()))
    return best


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default=str(DATA / "pack" / "v2"))
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--sizes", default="36,72,108,144")
    ap.add_argument("--source", type=int, default=1)
    ap.add_argument("--guidance", type=float, default=1.0)
    ap.add_argument("--steps", type=int, default=256)
    ap.add_argument("--temperature", default="0.8,1.0,1.0", help="one value, or terrain,road,river (default: H22)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-load", action="store_true")
    ap.add_argument("--surface-only", action="store_true")
    ap.add_argument("--fix-none", default="", help="channels held at 'none' via inpainting, e.g. river (P1a)")
    a = ap.parse_args()
    a.temperature = [float(x) for x in a.temperature.split(",")]
    a.temperature = a.temperature[0] if len(a.temperature) == 1 else a.temperature
    out = Path(a.out)
    (out / "maps").mkdir(parents=True, exist_ok=True)
    model, ck = load_model(a.ckpt)
    side = 8
    sizes = [int(s) for s in a.sizes.split(",")]
    val = LayoutSet(a.data, "val", sources=["classic"])
    tr = LayoutSet(a.data, "train", sources=["classic"])
    res = {"ckpt": a.ckpt, "step": ck["step"], "source": a.source, "guidance": a.guidance, "steps": a.steps,
           "temperature": a.temperature, "sizes": {}}
    files, all_s, all_v = {}, [], []
    near = []
    vnn = []
    for S in sizes:
        samples = []
        for ug in ((0,) if a.surface_only else (0, 1)):
            n = a.n if ug == 0 else a.n // 2
            if n == 0:
                continue
            known = None
            if a.fix_none:
                known = np.full((3, S, S), -1, np.int64)
                for ch in a.fix_none.split(","):
                    known[("terrain", "road", "river").index(ch)] = 0
            o = M.sample(model, S, source=a.source, underground=ug, steps=a.steps, guidance=a.guidance,
                         temperature=a.temperature, batch=n, seed=a.seed + S * 10 + ug, side_mult=side, known=known)
            samples.append(o.cpu().numpy())
        surf, under = samples[0], (samples[1] if len(samples) > 1 else np.zeros((0,) + samples[0].shape[1:], np.int64))
        vlev = [unpack(val.level(i)[0]) for i in val.by_size.get(S, []) if val.entries[i]["level"] == 0]
        trl = {lv: [unpack(tr.level(i)[0])[0] for i in tr.by_size.get(S, []) if tr.entries[i]["level"] == lv] for lv in (0, 1)}
        ss = stats(list(surf))

        def pairwise(levels):
            ag = [float((levels[i][0] == levels[j][0]).mean()) for i in range(len(levels)) for j in range(i + 1, len(levels))]
            return round(float(np.mean(ag)), 4) if ag else None
        # diversity: mean pairwise terrain agreement (same orientation); real maps give the baseline
        row = {"samples": len(surf) + len(under), "pairwise_agreement": [pairwise(list(surf)), pairwise(vlev)]}
        if vlev:
            vs = stats(vlev)
            eps = 1e-6
            row.update({"terrain_l1": round(float(np.abs(ss["share"] - vs["share"]).sum()), 4),
                        "water": [round(ss["water"], 4), round(vs["water"], 4)],
                        "road": [round(ss["road"], 4), round(vs["road"], 4)],
                        "river": [round(ss["river"], 4), round(vs["river"], 4)],
                        "regions": [round(ss["regions"], 2), round(vs["regions"], 2)],
                        "pair_kl": round(float((vs["pairs"] * np.log((vs["pairs"] + eps) / (ss["pairs"] + eps))).sum()), 4),
                        "val_levels": len(vlev)})
            all_s += list(surf)
            all_v += vlev
            for v in vlev:
                vnn.append(nn_agreement(v[0], trl[0]))
        for i, s in enumerate(surf):
            near.append({"size": S, "i": i, "nn": nn_agreement(s[0], trl[0]) if trl[0] else None})
        # write maps: surface i (+ underground i when present)
        for i in range(len(surf)):
            L = 2 if i < len(under) else 1
            lay = np.stack([surf[i]] + ([under[i]] if L == 2 else []))
            tiles = autotile(lay[:, 0], lay[:, 1], lay[:, 2], random.Random(i))
            m, _ = build_h3m(S, L, tiles, [], name=f"Phase 1 sample {S} #{i}")
            p = out / "maps" / f"s{S}_{i:02d}{'_u' if L == 2 else ''}.h3m"
            p.write_bytes(gzip.compress(encode(m), compresslevel=9))
            files[str(p.resolve())] = S
        sheet([draw_layout(s, 2 if S > 72 else 3) for s in surf] + [draw_layout(s, 2 if S > 72 else 3) for s in under],
              4, out / f"sheet_{S}.png")
        res["sizes"][S] = row
    if all_v:
        a_s, a_v = stats(all_s), stats(all_v)
        eps = 1e-6
        res["overall"] = {"terrain_l1": round(float(np.abs(a_s["share"] - a_v["share"]).sum()), 4),
                          "pair_kl": round(float((a_v["pairs"] * np.log((a_v["pairs"] + eps) / (a_s["pairs"] + eps))).sum()), 4),
                          "water": [round(a_s["water"], 4), round(a_v["water"], 4)],
                          "road": [round(a_s["road"], 4), round(a_v["road"], 4)],
                          "river": [round(a_s["river"], 4), round(a_v["river"], 4)],
                          "regions": [round(a_s["regions"], 2), round(a_v["regions"], 2)]}
    thr = max(0.75, float(np.percentile(vnn, 99))) if vnn else 0.75
    nn = [r["nn"] for r in near if r["nn"] is not None]
    res["near_copy"] = {"threshold": round(thr, 4), "val_nn_mean": round(float(np.mean(vnn)), 4) if vnn else None,
                        "sample_nn_mean": round(float(np.mean(nn)), 4) if nn else None,
                        "sample_nn_max": round(float(np.max(nn)), 4) if nn else None,
                        "copies": sum(1 for x in nn if x >= thr), "checked": len(nn)}
    if not a.no_load:
        lc = load_check.check(list(files), 4)
        res["load"] = {"maps": len(lc), "L1": sum(v["L1"] for v in lc.values()),
                       "L2": sum(v["level"] >= 2 for v in lc.values()),
                       "errors": sorted({(v["L1_error"] or v["L2_error"] or "")[:80] for v in lc.values() if v["level"] < 2})[:5]}
    (out / "metrics.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "sizes"}, indent=1, default=float))


if __name__ == "__main__":
    main()
