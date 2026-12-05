"""Object template vocabulary for Phase 2 (task 0.3): one id per template seen in the training maps.

    python tools/build_vocab.py [--min-uses 20] [--jobs 8]

A record's template key is (def, block, visit, class, subclass, allowed terrains)
(mapgen.dataset.tkey); the vocabulary token is (def, class, subclass): 6,663 full keys collapse to
~2,500 tokens (variants differ mostly in the allowed-terrain mask). `token_of_key` maps every full
key to its token id. Reads every record of classic train+val, HotA random and VCMI
(`<D>/ds/*`; classic test maps are never read). Templates with fewer than `--min-uses` uses in
total and none in classic train+val map to the most used template of the same (class, subclass)
("fallback"); the table keeps class, subclass, footprint (block), entrance (visit), allowed
terrains, uses per source and the fallback target. Also measures, per source, the share of
object instances covered by the kept vocabulary and the anchor-collision rate (objects sharing
an anchor; heroes are in their own list and not counted).
Writes `codebase/mapgen/data/template_vocab.json`.
"""
import argparse
import collections
import glob
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
DATA = Path.home() / "homm3-data"
OUT = HERE.parents[1] / "mapgen" / "data" / "template_vocab.json"
SPLITS = HERE.parents[1] / "splits"


def _scan(p):
    d = np.load(p)
    tp = [str(t) for t in d["templates"]]
    o = d["objects"]
    c = collections.Counter(tp[r[5]] for r in o)
    anchors = collections.Counter((int(r[0]), int(r[1]), int(r[2])) for r in o)
    return dict(c), len(o), sum(v for v in anchors.values() if v > 1), max(anchors.values()) if anchors else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--min-uses", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    test = {Path(x).stem for x in (SPLITS / "classic_test.txt").read_text(encoding="utf-8").split("\n") if x}
    srcs = {"classic": [p for p in glob.glob(str(DATA / "ds" / "classic" / "*.npz")) if Path(p).stem not in test],
            "hota": glob.glob(str(DATA / "ds" / "hota" / "*.npz")),
            "vcmi": glob.glob(str(DATA / "ds" / "vcmi" / "*.npz"))}
    uses = collections.defaultdict(collections.Counter)
    coll = {}
    with Pool(a.jobs) as pool:
        for s, ps in srcs.items():
            n_obj = n_coll = mx = 0
            for c, n, k, m in pool.imap_unordered(_scan, ps, chunksize=32):
                for t, v in c.items():
                    uses[t][s] += v
                n_obj += n
                n_coll += k
                mx = max(mx, m)
            coll[s] = {"maps": len(ps), "objects": n_obj, "colliding": n_coll,
                       "rate": round(n_coll / max(n_obj, 1), 4), "max_per_anchor": mx}
            print(s, coll[s], flush=True)
    # token = (def, class, subclass); its written template = the most used full template key
    tok_uses = collections.defaultdict(collections.Counter)
    tok_full = collections.defaultdict(collections.Counter)
    for t, c in uses.items():
        d, b, v, cl, sb, ta = t.split("|")
        k = f"{d}|{cl}|{sb}"
        tok_uses[k].update(c)
        tok_full[k][t] += sum(c.values())
    keep = [k for k, c in tok_uses.items() if c["classic"] > 0 or sum(c.values()) >= a.min_uses]
    keep.sort(key=lambda k: -(tok_uses[k]["classic"] / max(coll["classic"]["objects"], 1)
                              + tok_uses[k]["vcmi"] / max(coll["vcmi"]["objects"], 1)))
    kid = {k: i + 1 for i, k in enumerate(keep)}   # 0 = no object
    by_cls = {}
    for k in keep:
        _, cl, sb = k.split("|")
        by_cls.setdefault((int(cl), int(sb)), k)
    table = []
    for k in keep:
        full = tok_full[k].most_common(1)[0][0]
        d, b, v, cl, sb, ta = full.split("|")
        table.append({"id": kid[k], "token": k, "key": full, "def": d, "cls": int(cl), "sub": int(sb), "block": b,
                      "visit": v, "terrain_allowed": int(ta), "uses": dict(tok_uses[k]), "variants": len(tok_full[k])})
    fallback, dropped = {}, collections.Counter()
    for t in uses:
        d, b, v, cl, sb, ta = t.split("|")
        k = f"{d}|{cl}|{sb}"
        if k in kid:
            fallback[t] = kid[k]
            continue
        tgt = by_cls.get((int(cl), int(sb)))
        fallback[t] = kid[tgt] if tgt else 0
        for src, n in uses[t].items():
            dropped[src] += n
    cover = {s: round(1 - dropped[s] / max(coll[s]["objects"], 1), 6) for s in srcs}
    out = {"min_uses": a.min_uses, "size": len(keep) + 1, "templates": table, "token_of_key": fallback,
           "coverage_exact": cover, "collisions": coll,
           "classes": len({(r["cls"], r["sub"]) for r in table})}
    OUT.write_text(json.dumps(out), encoding="utf-8")
    print(f"vocab {len(keep)} templates ({out['classes']} object types); seen {len(uses)}; exact coverage {cover}")


if __name__ == "__main__":
    main()
