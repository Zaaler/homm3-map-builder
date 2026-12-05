"""Make the fixed data splits (task 0.7). Refuses to overwrite: splits are never regenerated.

    python tools/make_splits.py            # writes codebase/splits/
    python tools/make_splits.py --check    # verifies the saved splits

Classic maps (the 334 .h3m of the game's Maps/ folder):
  * exact duplicates (same decompressed bytes) and near-duplicates (same size and >= 0.75 of
    terrain tiles equal under one of the 8 rotations/mirrors) form groups (union-find); a group
    never spans two splits. Threshold from the measured gap (H6): derivatives score >= 0.90,
    likely relatives 0.75-0.81, unrelated maps <= 0.71.
  * test 34 / val 30 / train the rest, stratified by size and player count (number of player
    slots a human or the AI can play), allocated per stratum by largest remainder, groups drawn in
    a fixed seeded order.
Random maps (VCMI RMG, `<D>/rmg_pretrain/v1`): 2,000 held out, chosen by a hash of the seed.
The 4 HotA random maps (`random_maps/`) are kept for format and load checks only.
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import load_bytes, decode  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLASSIC_DIR = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete" / "Maps"
DATA = Path.home() / "homm3-data"
OUT = Path(__file__).resolve().parents[1] / "splits"
NEAR = 0.75
N_TEST, N_VAL, N_RANDOM_HOLDOUT = 34, 30, 2000


def players_of(m):
    return sum(1 for p in m["header"]["players"] if p["can_human"] or p["can_ai"])


def dihedral_match(a, b):
    return max(((np.rot90(a, k % 4, (1, 2)) if k < 4 else np.rot90(a, k % 4, (1, 2))[:, :, ::-1]) == b).mean()
               for k in range(8))


def classic_groups(files):
    parent = list(range(len(files)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    raw = [load_bytes(f) for f in files]
    meta, terr = [], []
    for f, r in zip(files, raw):
        m = decode(r)
        S, L = m["header"]["size"], 2 if m["header"]["underground"] else 1
        t = np.frombuffer(m["terrain"]["tiles"], np.uint8).reshape(L, S, S, 7)[..., 0]
        terr.append(t)
        meta.append({"file": f.name, "size": S, "levels": L, "players": players_of(m),
                     "md5": hashlib.md5(r).hexdigest()})
    links = []
    for i in range(len(files)):
        for j in range(i + 1, len(files)):
            if meta[i]["md5"] == meta[j]["md5"]:
                s = 1.0
            elif terr[i].shape != terr[j].shape:
                continue
            else:
                s = dihedral_match(terr[i], terr[j])
            if s >= NEAR:
                parent[find(i)] = find(j)
                links.append((meta[i]["file"], meta[j]["file"], round(float(s), 3)))
    groups = collections.defaultdict(list)
    for i in range(len(files)):
        groups[find(i)].append(i)
    return meta, [sorted(g) for g in groups.values()], links


def stratum(m):
    s = {36: "S", 72: "M", 108: "L", 144: "XL"}.get(m["size"], "H+")
    p = "2" if m["players"] <= 2 else ("3-4" if m["players"] <= 4 else "5-8")
    return f"{s}/{p}"


def split_classic(meta, groups, seed=0):
    by = collections.defaultdict(list)
    for g in groups:
        by[stratum(meta[g[0]])].append(g)
    total = len(meta)
    rng = random.Random(seed)
    out = {"test": [], "val": [], "train": []}
    # largest-remainder quotas per stratum for test and val
    quotas = {}
    for name, n in (("test", N_TEST), ("val", N_VAL)):
        raw = {k: n * sum(len(g) for g in v) / total for k, v in by.items()}
        q = {k: int(x) for k, x in raw.items()}
        for k in sorted(raw, key=lambda k: raw[k] - q[k], reverse=True)[: n - sum(q.values())]:
            q[k] += 1
        quotas[name] = q
    for k in sorted(by):
        gs = by[k][:]
        rng.shuffle(gs)
        for name in ("test", "val"):
            got = 0
            while gs and got < quotas[name][k]:
                g = gs.pop()
                out[name] += g
                got += len(g)
        for g in gs:
            out["train"] += g
    return {k: sorted(meta[i]["file"] for i in v) for k, v in out.items()}


def split_random():
    recs = {}
    for line in (DATA / "rmg_pretrain" / "v1" / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("ok"):
            recs[r["id"]] = r
    ids = sorted(recs, key=lambda i: hashlib.md5(i.encode()).hexdigest())
    return sorted(ids[:N_RANDOM_HOLDOUT]), sorted(ids[N_RANDOM_HOLDOUT:])


def check():
    sets = {p.stem: set(p.read_text(encoding="utf-8").split("\n")) - {""} for p in OUT.glob("*.txt")}
    c = [sets[f"classic_{k}"] for k in ("train", "val", "test")]
    assert not (c[0] & c[1] or c[0] & c[2] or c[1] & c[2]), "classic splits overlap"
    groups = json.loads((OUT / "classic_groups.json").read_text(encoding="utf-8"))["groups"]
    for g in groups:
        where = {k for k in ("train", "val", "test") if set(g) & sets[f"classic_{k}"]}
        assert len(where) == 1, f"group split across {where}: {g}"
    r = [sets["random_train"], sets["random_holdout"]]
    assert not r[0] & r[1], "random splits overlap"
    print({k: len(v) for k, v in sorted(sets.items())}, "groups:", len(groups), "OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        return check()
    if (OUT / "classic_test.txt").exists():
        sys.exit(f"{OUT} already has splits; they are never regenerated (use --check)")
    files = sorted(CLASSIC_DIR.glob("*.h3m"))
    meta, groups, links = classic_groups(files)
    cs = split_classic(meta, groups)
    rh, rt = split_random()
    OUT.mkdir(exist_ok=True)
    for k, v in cs.items():
        (OUT / f"classic_{k}.txt").write_text("\n".join(v) + "\n", encoding="utf-8")
    (OUT / "random_holdout.txt").write_text("\n".join(rh) + "\n", encoding="utf-8")
    (OUT / "random_train.txt").write_text("\n".join(rt) + "\n", encoding="utf-8")
    (OUT / "classic_groups.json").write_text(json.dumps(
        {"near_threshold": NEAR, "groups": [[meta[i]["file"] for i in g] for g in groups if len(g) > 1],
         "links": links, "meta": meta}, indent=1), encoding="utf-8")
    strata = collections.Counter((stratum(m), k) for k, v in cs.items() for m in meta if m["file"] in v)
    print({k: len(v) for k, v in cs.items()}, "random holdout", len(rh), "train", len(rt))
    print("multi-map groups:", sum(1 for g in groups if len(g) > 1), "maps in them:", sum(len(g) for g in groups if len(g) > 1))
    for s in sorted({s for s, _ in strata}):
        print(" ", s, {k: strata[(s, k)] for k in ("train", "val", "test")})
    check()


if __name__ == "__main__":
    main()
