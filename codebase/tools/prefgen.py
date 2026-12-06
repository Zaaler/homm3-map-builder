"""Phase 3: generate maps from reference maps (preference input).

    python tools/prefgen.py REF.h3m [REF2.h3m ...] --out DIR [--n 4] [--mode feature|remix|inpaint]
        [--size S] [--underground 0|1] [--players N] [--factions 9,10,11] [--noise 0.5]
        [--per-map] [--no-sketch] [--radius 12] [--guidance 1.0] [--seed 0] [--steps 256]
        [--temperature 0.8,1.0,1.0]
        [--layout-ckpt PATH] [--object-ckpt PATH]

Modes (all generate with the "classic" source label):
  feature  (default) the feature vector of each reference (terrain mix, water, roads, objects, towns,
           guards, ...) is averaged over the references, or with --per-map one reference is drawn
           per output map. The 1/8 terrain sketch of a drawn reference is given too (resized when
           its size differs; --no-sketch drops it). Size, underground and players default to the
           first reference's values (with --per-map, the drawn reference's). Zone-graph statistics of the references and the outputs are
           written to the log for comparison; the models take no zone input.
  remix    one reference; partial noising: a random fraction --noise (default 0.5) of its tiles is
           re-generated (layers and objects), the rest is kept. Size and levels follow the reference.
  inpaint  one reference; everything within --radius tiles (Chebyshev) of each player's town is kept
           (layers and objects), the rest of the map is generated.
Each map goes through faction reassignment (--factions, ids 0 Castle ... 9 Cove, 10 Factory,
11 Bulwark), the repair pass and the writer. Writes DIR/<name>.h3m, DIR/<name>.log.json (repair log,
checks, references) and DIR/sources.json (remix / inpaint: map -> reference, for tools/evaluate.py).
"""
import argparse
import gzip
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from h3m import encode, read_map  # noqa: E402
from mapgen import dataset as DS  # noqa: E402
from mapgen.features import features, sketch as level_sketch  # noqa: E402
from mapgen.learned.objdata import rasterize  # noqa: E402

DATA = Path.home() / "homm3-data"
DEFAULTS = Path(__file__).resolve().parents[1] / "mapgen" / "data" / "default_models.json"


def default_ckpts():
    if DEFAULTS.exists():
        d = json.loads(DEFAULTS.read_text(encoding="utf-8"))
        return tuple(str(Path(d[k]).expanduser()) if d.get(k) else None for k in ("layout", "objects"))
    return None, None


def load_ref(p):
    rec = DS.from_h3m(read_map(str(p)))
    meta = json.loads(str(rec["meta"])) if not isinstance(rec["meta"], dict) else rec["meta"]
    return {"path": str(p), "name": Path(p).name, "terrain": rec["terrain"], "road": rec["road"],
            "river": rec["river"], "objects": rec["objects"], "templates": rec["templates"],
            "zone_graph": rec.get("zone_graph"), "players": int(meta.get("players", 0)),
            "S": rec["terrain"].shape[-1], "L": rec["terrain"].shape[0]}


def zone_stats(zg):
    if zg is None:
        return None
    g = json.loads(str(zg)) if not isinstance(zg, dict) else zg
    nodes, edges = g.get("nodes", []), g.get("edges", [])
    n = len(nodes)
    return {"zones": n, "edges": len(edges), "mean_degree": round(2 * len(edges) / n, 2) if n else 0,
            "start_zones": sum(1 for v in nodes if v.get("start") is not None),
            "guarded_edges": sum(1 for e in edges if e.get("kind") == "guard")}


def all_ok(rep):
    return all(v.get("ok", True) for v in rep.values() if isinstance(v, dict))


def resize_sketch(sk, n):
    m = sk.shape[0]
    idx = np.minimum((np.arange(n) * m) // n, m - 1)
    return sk[np.ix_(idx, idx)]


def ref_grids(ref, vocab):
    obj, attr, _ = rasterize(ref["objects"], ref["templates"], ref["L"], ref["S"], vocab)
    return np.stack([obj[..., 0], obj[..., 1], attr[..., 0], attr[..., 1]], 1).astype(np.int64)   # [L,4,S,S]


def known_from(ref, vocab, keep):
    """keep: bool [L,S,S] tiles held fixed -> (known_layout [L,3,S,S], known_objs [L,4,S,S]), -1 = free."""
    lay = np.stack([ref["terrain"], ref["road"], ref["river"]], 1).astype(np.int64)
    objs = ref_grids(ref, vocab)
    kl = np.where(keep[:, None], lay, -1)
    ko = np.where(keep[:, None], objs, -1)
    return kl, ko


def start_mask(ref, radius):
    L, S = ref["L"], ref["S"]
    keep = np.zeros((L, S, S), bool)
    o = np.asarray(ref["objects"]).reshape(-1, 8)
    towns = o[np.isin(o[:, 3], [98, 77]) & (o[:, 6] < 8)]
    for z, x, y in towns[:, :3]:
        keep[z, max(0, y - radius): y + radius + 1, max(0, x - radius): x + radius + 1] = True
    return keep, len(towns)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("refs", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--mode", choices=("feature", "remix", "inpaint"), default="feature")
    ap.add_argument("--size", type=int)
    ap.add_argument("--underground", type=int, choices=(0, 1))
    ap.add_argument("--players", type=int)
    ap.add_argument("--factions", default="", help="comma-separated faction ids for the players' towns")
    ap.add_argument("--noise", type=float, default=0.5)
    ap.add_argument("--radius", type=int, default=12)
    ap.add_argument("--per-map", action="store_true")
    ap.add_argument("--no-sketch", action="store_true")
    ap.add_argument("--guidance", type=float, default=1.0)
    ap.add_argument("--steps", type=int, default=256)
    ap.add_argument("--temperature", default="0.8,1.0,1.0", help="layout temperature: terrain,road,river")
    ap.add_argument("--obj-steps", type=int, default=48)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--prefix", default="")
    ap.add_argument("--layout-ckpt")
    ap.add_argument("--object-ckpt")
    ap.add_argument("--device", default="cuda")
    a = ap.parse_args()
    from mapgen.pipeline import Generator
    lc, oc = default_ckpts()
    g = Generator(a.layout_ckpt or lc, a.object_ckpt or oc, device=a.device)
    refs = [load_ref(p) for p in a.refs]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    factions = [int(f) for f in a.factions.split(",") if f.strip()] or None
    fv = [features(r["terrain"], r["road"], r["river"], r["objects"]) for r in refs]
    rng = random.Random(a.seed)
    sources = {}
    summary = []
    for i in range(a.n):
        seed = a.seed * 1000 + i
        ref = refs[rng.randrange(len(refs))] if (a.per_map or a.mode != "feature") else refs[i % len(refs)]
        kw = {}
        if a.mode == "feature":
            base = ref if a.per_map else refs[0]
            S = a.size or base["S"]
            ug = bool(base["L"] == 2) if a.underground is None else bool(a.underground)
            players = a.players if a.players is not None else base["players"]
            f = fv[refs.index(ref)] if a.per_map else np.mean(fv, 0)
            sk = None
            if not a.no_sketch:
                n = -(-S // 8)
                lv = [level_sketch(ref["terrain"][min(z, ref["L"] - 1)]) for z in range(2 if ug else 1)]
                sk = [resize_sketch(s, n) for s in lv]
            kw = dict(features=f, sketch=sk)
            used = [r["name"] for r in refs] if not a.per_map else [ref["name"]]
        else:
            ref = refs[0] if len(refs) == 1 else ref
            S, ug = ref["S"], ref["L"] == 2
            players = a.players if a.players is not None else ref["players"]
            if a.mode == "remix":
                keep = np.random.default_rng(seed).random((ref["L"], S, S)) >= a.noise
            else:
                keep, _ = start_mask(ref, a.radius)
            kl, ko = known_from(ref, g.vocab, keep)
            kw = dict(known_layout=kl, known_objs=ko, features=fv[refs.index(ref)])
            used = [ref["name"]]
        name = f"{a.prefix}{a.mode}_{S}_{i:02d}"
        res = g.generate(size=S, underground=ug, players=players, source=1, factions=factions, seed=seed,
                         steps=a.steps, obj_steps=a.obj_steps, temperature=[float(x) for x in a.temperature.split(",")], guidance=a.guidance, name=f"{a.mode} {S} #{i}", **kw)
        p = out / f"{name}.h3m"
        p.write_bytes(gzip.compress(encode(res["map"]), compresslevel=9))
        if a.mode != "feature":
            sources[p.name] = ref["path"]
        spec = res["spec"]
        zs = None
        try:
            r2 = DS.from_h3m(read_map(str(p)))
            zs = zone_stats(r2.get("zone_graph"))
        except Exception as e:  # noqa: BLE001
            zs = {"error": str(e)[:80]}
        info = {"map": p.name, "mode": a.mode, "references": used, "seed": seed, "size": S, "underground": ug,
                "players": players, "factions": factions, "noise": a.noise if a.mode == "remix" else None,
                "valid_before_repair": all_ok(res["check_before"]), "valid": all_ok(res["check"]),
                "check": res["check"], "log": res["log"], "zone_stats": zs,
                "reference_zone_stats": [zone_stats(r["zone_graph"]) for r in refs if r["name"] in used]}
        (out / f"{name}.log.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
        summary.append({"map": p.name, "objects": len(spec.items)})
        print(p.name, len(spec.items), "objects", flush=True)
    if sources:
        old = json.loads((out / "sources.json").read_text(encoding="utf-8")) if (out / "sources.json").exists() else {}
        (out / "sources.json").write_text(json.dumps(old | sources, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
