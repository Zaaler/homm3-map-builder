"""Map sizes above 144 (task 0.5): write, re-read and load-check maps at every large HotA size.

    python tools/sizes_check.py

HotA offers 36, 72, 108, 144, 180, 216 and 252. The classic maps stop at 144. For each large
size, with and without underground, this builds a map from a 144 VCMI record by tiling: its
terrain/road/river layers are repeated (tile (x, y) takes source tile (x mod 144, y mod 144)),
and its objects are copied into each repeat where the footprint fits (copies beyond the first
are neutral). The map then goes through the same path as generated maps: autotiler, writer,
zone segmentation, strict re-parse (L1) and VCMI headless load (L2). This tests only the
pipeline: the content is not meant to look like a real map. Writes `<D>/sizes/*.h3m` and
`reports/phase0_sizes.json`.
"""
import gzip
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from h3m import encode, read_map  # noqa: E402
from mapgen.dataset import parse_tkey  # noqa: E402
from mapgen.writer import Obj, autotile, build_h3m, make_template  # noqa: E402
from mapgen import zones as Z  # noqa: E402
import load_check  # noqa: E402

ROOT = HERE.parents[2]
DATA = Path.home() / "homm3-data"
SIZES = (180, 216, 252)


def source(levels):
    man = [json.loads(l) for l in (DATA / "ds" / "vcmi" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    for r in man:
        if r.get("ok") and r["size"] == 144 and r["levels"] == levels and r["players"] >= 4:
            return r["id"]
    raise SystemExit(f"no 144 VCMI record with {levels} levels")


def tiled(rid, N):
    d = np.load(DATA / "ds" / "vcmi" / f"{rid}.npz")
    S = d["terrain"].shape[1]
    idx = np.arange(N) % S
    lay = {k: d[k][:, idx][:, :, idx] for k in ("terrain", "road", "river")}
    tpls = [parse_tkey(str(k)) for k in d["templates"]]
    objs = []
    for oy in range(0, N, S):
        for ox in range(0, N, S):
            first = ox == 0 and oy == 0
            for z, x, y, cls, sub, tpl, owner, gv in d["objects"]:
                t = tpls[tpl]
                fp = list(Z.footprint(t))
                xx, yy = x + ox, y + oy
                if xx >= N or yy >= N or any(xx - dx < 0 or yy - dy < 0 for dx, dy, _, _ in fp):
                    continue
                objs.append(Obj(pos=(int(xx), int(yy), int(z)),
                                template=make_template(t["def"], t["block"], t["visit"], int(cls), int(sub),
                                                       terrain_allowed=t["terrain_allowed"]),
                                owner=int(owner) if first else 255))
    return lay, objs


def main():
    out = DATA / "sizes"
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    for levels in (1, 2):
        rid = source(levels)
        for N in SIZES:
            lay, objs = tiled(rid, N)
            tiles = autotile(lay["terrain"], lay["road"], lay["river"], random.Random(N))
            m, log = build_h3m(N, levels, tiles, objs, name=f"Size check {N}x{N}{' +U' if levels == 2 else ''}")
            p = out / f"size_{N}_{levels}.h3m"
            p.write_bytes(gzip.compress(encode(m), compresslevel=9))
            b = read_map(p)
            same = b["header"]["size"] == N and len(b["objects"]) == len(objs)
            t = np.frombuffer(bytes(b["terrain"]["tiles"]), np.uint8).reshape(levels, N, N, 7)
            same = same and bool((t[..., 0] == lay["terrain"]).all())
            zone, graph = Z.segment(t[..., 0], np.zeros((0, 8), int), [])
            rows[str(p.resolve())] = {"size": N, "levels": levels, "source": rid, "objects": len(objs),
                                      "reread_same": same, "zones_terrain_only": len(graph["nodes"]),
                                      "writer_log": log[:3]}
    lc = load_check.check(list(rows), 3)
    for p, r in rows.items():
        r["load_level"] = lc[p]["level"]
        r["load_error"] = lc[p]["L1_error"] or lc[p]["L2_error"]
        r["pass"] = r["reread_same"] and r["load_level"] >= 2
    (ROOT / "reports" / "phase0_sizes.json").write_text(json.dumps({"rows": list(rows.values())}, indent=1),
                                                        encoding="utf-8")
    for r in rows.values():
        print(r["size"], r["levels"], r["objects"], r["reread_same"], r["load_level"], r["load_error"])


if __name__ == "__main__":
    main()
