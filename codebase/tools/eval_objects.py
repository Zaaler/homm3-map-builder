"""Evaluate Phase 2 object models: grid vs set comparison, per-class accuracy, frequency calibration.

    python tools/eval_objects.py --ckpt A.pt [--ckpt B.pt ...] --out report.json [--crops 128] [--full]

Comparison on the same classic val crops (32x32, the set model's native crop; layout given,
conditions: classic label, features/sketch dropped), for every checkpoint:
  bits_per_object  NLL bound of the crop's objects (16-point quadrature over the mask rate, 1/t
                   weighting, all items incl. empty tiles / slots), / ln 2, / number of objects.
                   The grid's empty logit gets the same log(1/EMPTY_WEIGHT) correction as its
                   sampler, so both are proper likelihoods of the same object configuration.
  samples          objects sampled per crop vs real (count ratio), class-distribution
                   Jensen-Shannon divergence vs the real crops, and pre-repair local validity:
                   C2 (terrain not allowed) and C3 (blocked entrances / overlaps) per 100 objects.
--full (grid checkpoints): whole classic val levels:
  per_class        accuracy of the predicted template class at hidden anchor tiles holding an object
                   (t = 0.5), per object class, with its share of real objects
  calibration      sampled vs real object counts per class (ratio); rare = < 1% of real objects
"""
import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from mapgen.learned import objmodel as OM  # noqa: E402
from mapgen.learned.model import drop_conditions  # noqa: E402
from mapgen.learned.objdata import ObjectSet, from_set, grid_to_objects, load_vocab, to_set  # noqa: E402
from mapgen.repair import Item, Spec, check  # noqa: E402

DATA = Path.home() / "homm3-data"
N_T = 16
DROP = ("features", "sketch")


def class_names():
    d = json.loads((HERE.parents[1] / "mapgen" / "data" / "object_vocab.json").read_text(encoding="utf-8"))
    out = {}
    for t in d["tokens"]:
        if t.get("h3m"):
            out.setdefault(int(t["h3m"][0]), t["type"])
    return out


def load(path, device):
    ck = torch.load(path, map_location=device, weights_only=False)
    m = OM.from_config(ck["config"]).to(device)
    if ck.get("lora"):
        from mapgen.learned.model import add_lora, merge_lora
        add_lora(m, ck["lora"])
        m.to(device)
        m.load_state_dict(ck["ema"])
        merge_lora(m)
    else:
        m.load_state_dict(ck["ema"])
    return m.eval(), ck


def to_dev(b, device):
    keys = [k for k in ("tiles", "objs", "slots", "valid", "coords", "sketch") if k in b]
    out = {k: torch.as_tensor(np.asarray(b[k])).to(device) for k in keys}
    out["cond"] = {k: torch.as_tensor(np.asarray(v)).to(device) for k, v in b["cond"].items()}
    return out


def alldrop(B, device):
    return {k: torch.ones(B, dtype=torch.bool, device=device) for k in DROP}


@torch.no_grad()
def grid_nll(model, b, device):
    """Sum over crops of the NLL bound (nats) of the object items."""
    objs, valid = b["objs"], b["valid"]
    B = objs.shape[0]
    cond, sketch = drop_conditions(b, 0.0, alldrop(B, device))
    tot = 0.0
    for t in (np.arange(N_T) + 0.5) / N_T:
        tt = torch.full((B,), float(t), device=device)
        tok, hide = OM.grid_mask(objs, valid, tt, model.classes)
        with torch.autocast("cuda", dtype=torch.float16):
            logits = model(b["tiles"], tok, b["coords"], valid, sketch, cond, tt)
        exists = objs[:, 0] > 0
        for c in range(4):
            lg = logits[c].float()
            if c < 2:
                lg[:, 0] += math.log(1.0 / OM.EMPTY_WEIGHT)
            m = hide[:, c] & (exists if c >= 2 else torch.ones_like(exists))
            if m.any():
                tot += float(F.cross_entropy(lg.permute(0, 2, 3, 1)[m], objs[:, c][m], reduction="sum")) / t / N_T
    return tot


@torch.no_grad()
def set_nll(model, b, device):
    slots = b["slots"]
    B = slots.shape[0]
    cond, sketch = drop_conditions(b, 0.0, alldrop(B, device))
    tot = 0.0
    for t in (np.arange(N_T) + 0.5) / N_T:
        tt = torch.full((B,), float(t), device=device)
        hide = torch.rand(slots.shape, device=device) < t
        tok = slots.clone()
        for i, n in enumerate(model.fields):
            tok[..., i][hide[..., i]] = n
        with torch.autocast("cuda", dtype=torch.float16):
            logits = model(b["tiles"], tok, b["coords"], b["valid"], sketch, cond, tt)
        exists = slots[..., 0] > 0
        for i in range(5):
            m = hide[..., i] & (exists if i else torch.ones_like(exists))
            if m.any():
                tot += float(F.cross_entropy(logits[i].float()[m], slots[..., i][m], reduction="sum")) / t / N_T
    return tot


@torch.no_grad()
def sample_crops(model, kind, b, device, seed):
    B = b["tiles"].shape[0]
    cond, sketch = drop_conditions(b, 0.0, alldrop(B, device))
    if kind == "grid":
        o = OM.grid_sample(model, b["tiles"], b["valid"], b["coords"], sketch, cond, steps=48, seed=seed)
        return o.cpu().numpy()
    K = model.config["slots"]
    s = OM.set_sample(model, b["tiles"], b["coords"], b["valid"], sketch, cond, K, steps=48, seed=seed).cpu().numpy()
    C = b["tiles"].shape[-1]
    return np.stack([from_set(x, C) for x in s])


def crop_objects(objs, vocab):
    return grid_to_objects(objs, 0, vocab)


def local_validity(lay, objs, vocab):
    items = [Item(x, y, 0, vocab.template(tok), ow, gv, tok) for x, y, _, tok, ow, gv in crop_objects(objs, vocab)]
    if not items:
        return 0, 0, 0
    spec = Spec(lay[0][None].copy(), lay[1][None].copy(), lay[2][None].copy(), items)
    rep = check(spec)
    return len(items), rep["C2"]["bad"], rep["C3"]["blocked_entrances"]


def js(p, q):
    keys = sorted(set(p) | set(q))
    a = np.array([p.get(k, 0) for k in keys], float)
    b = np.array([q.get(k, 0) for k in keys], float)
    a, b = a / max(a.sum(), 1), b / max(b.sum(), 1)
    m = (a + b) / 2

    def kl(x, y):
        nz = x > 0
        return float((x[nz] * np.log2(x[nz] / y[nz])).sum())
    return round(0.5 * kl(a, m) + 0.5 * kl(b, m), 4)


def cls_counts(grids, vocab):
    c = Counter()
    for g in grids:
        for _, _, _, tok, _, _ in crop_objects(g, vocab):
            c[vocab.template(tok)["id"]] += 1
    return c


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ckpt", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--crops", type=int, default=128)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    device = "cuda"
    vocab = load_vocab()
    names = class_names()
    vs = ObjectSet(str(DATA / "pack" / "v2"), "val", sources=["classic"])
    rng = np.random.default_rng(a.seed)
    crops = vs.batch_items(rng.choice(len(vs), a.crops, p=vs.weights()), 32, rng)
    real = crops["objs"]
    n_real = sum(len(crop_objects(g, vocab)) for g in real)
    real_cls = cls_counts(real, vocab)
    res = {"crops": a.crops, "real_objects": n_real, "models": {}}
    for path in a.ckpt:
        torch.manual_seed(a.seed)
        model, ck = load(path, device)
        kind = ck["config"]["kind"]
        nll, gen = 0.0, []
        for i in range(0, a.crops, 16):
            sub = {k: (v[i:i + 16] if k != "cond" else {kk: vv[i:i + 16] for kk, vv in v.items()}) for k, v in crops.items()}
            if kind == "set":
                K = model.config["slots"]
                sub = dict(sub)
                sub["slots"] = np.stack([to_set(o, v, K)[0] for o, v in zip(sub["objs"], sub["valid"])])
            b = to_dev(sub, device)
            nll += grid_nll(model, b, device) if kind == "grid" else set_nll(model, b, device)
            gen += list(sample_crops(model, kind, b, device, a.seed + i))
        n_gen, c2, c3 = 0, 0, 0
        for lay, g in zip(crops["tiles"], gen):
            n, x2, x3 = local_validity(lay, g, vocab)
            n_gen, c2, c3 = n_gen + n, c2 + x2, c3 + x3
        res["models"][path] = {
            "kind": kind, "step": ck["step"], "bits_per_object": round(nll / math.log(2) / max(n_real, 1), 4),
            "count_ratio": round(n_gen / max(n_real, 1), 3), "class_js": js(cls_counts(gen, vocab), real_cls),
            "C2_per_100": round(100 * c2 / max(n_gen, 1), 2), "C3_per_100": round(100 * c3 / max(n_gen, 1), 2)}
        print(path, res["models"][path], flush=True)
        if a.full and kind == "grid":
            res["models"][path].update(full_eval(model, vs, vocab, names, device, a.seed))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")


@torch.no_grad()
def full_eval(model, vs, vocab, names, device, seed):
    rng = np.random.default_rng(seed)
    hit, tot, real_c, gen_c = Counter(), Counter(), Counter(), Counter()
    for S, idx in sorted(vs.by_size.items()):
        C = -(-S // 8) * 8
        for i in range(0, len(idx), 4):
            b = to_dev(vs.batch_items(idx[i:i + 4], C, rng, whole=True), device)
            B = b["objs"].shape[0]
            cond, sketch = drop_conditions(b, 0.0, alldrop(B, device))
            tt = torch.full((B,), 0.5, device=device)
            torch.manual_seed(seed + i)
            tok, hide = OM.grid_mask(b["objs"], b["valid"], tt, model.classes)
            with torch.autocast("cuda", dtype=torch.float16):
                lg = model(b["tiles"], tok, b["coords"], b["valid"], sketch, cond, tt)[0].float()
            lg[:, 0] += math.log(1.0 / OM.EMPTY_WEIGHT)
            pred = lg.argmax(1)
            m = hide[:, 0] & (b["objs"][:, 0] > 0)
            for tr, pr in zip(b["objs"][:, 0][m].tolist(), pred[m].tolist()):
                ct = vocab.template(tr)["id"]
                tot[ct] += 1
                hit[ct] += int(pr > 0 and vocab.template(pr)["id"] == ct)
            o = OM.grid_sample(model, b["tiles"], b["valid"], b["coords"], sketch, cond, steps=48, seed=seed + i).cpu().numpy()
            for g, r in zip(o, b["objs"].cpu().numpy()):
                gen_c.update(cls_counts([g], vocab))
                real_c.update(cls_counts([r], vocab))
    n_real = sum(real_c.values())
    rows = []
    for c, n in real_c.most_common():
        rows.append({"class": c, "name": names.get(c, "?"), "real_share": round(n / n_real, 4),
                     "accuracy": round(hit[c] / tot[c], 3) if tot[c] else None,
                     "gen_over_real": round(gen_c[c] / n, 3), "rare": n / n_real < 0.01})
    rare = [r for r in rows if r["rare"]]
    return {"per_class": rows, "objects_real": n_real, "objects_generated": sum(gen_c.values()),
            "rare_classes": len(rare),
            "rare_calibration_median_ratio": float(np.median([r["gen_over_real"] for r in rare])) if rare else None,
            "accuracy_overall": round(sum(hit.values()) / max(sum(tot.values()), 1), 3)}


if __name__ == "__main__":
    main()
