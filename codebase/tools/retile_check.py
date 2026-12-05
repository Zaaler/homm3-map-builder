"""Autotiler test (task 0.2): re-tile real maps from their categorical layers and check them.

    python tools/retile_check.py [--vcmi 40] [--jobs 6]

For each map: keep terrain/road/river *types*, throw away every sprite view and flip, recompute
them with the autotiler (mapgen.writer.autotile -> mapgen.tiles, neighbour-pattern tables learned
from the classic train/val maps), write the map (HotA 1.8.0, objects unchanged) and load-check it.
Reports: types unchanged (must be 100%), load level, the share of tiles whose recomputed sprite
equals the original's (terrain view+flip, road, river), and the share of terrain tiles whose
8-neighbour pattern was unseen in the tables (coarse fallback). Maps: classic val (30), the 4 HotA
random maps, and `--vcmi` converted VCMI maps from the round-trip output (out of sample for the
tables). Writes `reports/phase0_retile.json`.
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
sys.path.insert(0, str(HERE.parent))
from h3m import read_map, decode, encode  # noqa: E402
from h3m.upgrade import upgrade  # noqa: E402
from mapgen import tiles as TL  # noqa: E402
from mapgen.writer import autotile  # noqa: E402
import load_check  # noqa: E402

ROOT = HERE.parents[2]
GAME = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete"
DATA = Path.home() / "homm3-data"
OUT = DATA / "retile"


def layers(m):
    S = m["header"]["size"]
    Lv = 2 if m["header"]["underground"] else 1
    t = np.frombuffer(bytes(m["terrain"]["tiles"]), np.uint8).reshape(Lv, S, S, 7)
    return t


def misses(ter):
    T = TL.table()
    Lv, S, _ = ter.shape
    n = 0
    for z in range(Lv):
        g = ter[z].tolist()
        for y in range(S):
            for x in range(S):
                t, k = TL.terrain_key(g, x, y, S)
                n += f"{t}:{''.join(map(str, k))}" not in T["fine"]
    return n / (Lv * S * S)


def in_support(t):
    """Share of terrain tiles whose original sprite (view, flip) is one the tables allow for the
    tile's neighbour pattern: sprites are sampled per pattern, so exact agreement is low by design."""
    T = TL.table()
    Lv, S, _, _ = t.shape
    ok = n = 0
    for z in range(Lv):
        g = t[z, ..., 0].tolist()
        for y in range(S):
            for x in range(S):
                ty, k = TL.terrain_key(g, x, y, S)
                d = T["fine"].get(f"{ty}:{''.join(map(str, k))}")
                if d is not None:
                    n += 1
                    ok += f"{t[z, y, x, 1]}:{t[z, y, x, 6] & 0x03}" in d
    return ok / max(n, 1)


def retile(m, rng):
    t = layers(m)
    new = autotile(t[..., 0], t[..., 4], t[..., 2], rng)
    n = np.frombuffer(new, np.uint8).reshape(t.shape)
    r = {"types_same": bool((n[..., [0, 2, 4]] == t[..., [0, 2, 4]]).all()),
         "terrain_sprite_same": float(((n[..., 1] == t[..., 1]) & ((n[..., 6] & 0x03) == (t[..., 6] & 0x03))).mean())}
    rd = t[..., 4] > 0
    rv = t[..., 2] > 0
    r["road_sprite_same"] = float(((n[..., 5] == t[..., 5]) & ((n[..., 6] & 0x30) == (t[..., 6] & 0x30)))[rd].mean()) if rd.any() else None
    r["river_sprite_same"] = float(((n[..., 3] == t[..., 3]) & ((n[..., 6] & 0x0C) == (t[..., 6] & 0x0C)))[rv].mean()) if rv.any() else None
    r["unseen_patterns"] = misses(t[..., 0])
    r["terrain_orig_in_support"] = in_support(t)
    m = dict(m)
    m["terrain"] = {"tiles": new}
    return m, r


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--vcmi", type=int, default=40)
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(0)
    srcs = [("classic-val", GAME / "Maps" / n) for n in
            (HERE.parents[1] / "splits" / "classic_val.txt").read_text(encoding="utf-8").split("\n") if n]
    srcs += [("hota", f) for f in sorted((GAME / "random_maps").glob("*.h3m"))]
    vc = sorted((DATA / "roundtrip" / "random").glob("rmg_*.h3m"))
    srcs += [("vcmi", f) for f in vc[: a.vcmi]]
    rows = {}
    for kind, f in srcs:
        m = read_map(f)
        if m["version"] != 32 or m.get("hota_sub") != 9:
            m, _ = upgrade(m)
        m2, r = retile(m, rng)
        m2["trailer"] = bytes(124)
        dst = OUT / f"{kind}_{f.stem.replace(',', '_').replace(';', '-')}.h3m"
        dst.write_bytes(gzip.compress(encode(m2), compresslevel=9))
        rows[str(dst.resolve())] = dict(r, kind=kind, src=f.name)
    lc = load_check.check(list(rows), a.jobs)
    for p, r in rows.items():
        r["load_level"] = lc[p]["level"]
        r["load_error"] = lc[p]["L1_error"] or lc[p]["L2_error"]
    summ = {}
    for kind in ("classic-val", "hota", "vcmi"):
        rs = [r for r in rows.values() if r["kind"] == kind]
        if not rs:
            continue
        mean = lambda k: round(float(np.mean([r[k] for r in rs if r[k] is not None])), 4)  # noqa: E731
        summ[kind] = {"maps": len(rs), "types_same": sum(r["types_same"] for r in rs),
                      "L2": sum(r["load_level"] >= 2 for r in rs), "terrain_sprite_same": mean("terrain_sprite_same"),
                      "road_sprite_same": mean("road_sprite_same"), "river_sprite_same": mean("river_sprite_same"),
                      "unseen_patterns": mean("unseen_patterns"),
                      "terrain_orig_in_support": mean("terrain_orig_in_support")}
    allr = list(rows.values())
    summ["pass"] = sum(r["types_same"] and r["load_level"] >= 2 for r in allr)
    summ["maps"] = len(allr)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "phase0_retile.json").write_text(json.dumps({"summary": summ, "rows": rows}, indent=1),
                                                         encoding="utf-8")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
