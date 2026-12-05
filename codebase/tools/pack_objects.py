"""Pack Phase 2 object layers, aligned tile-for-tile with the Phase 1 pack (`<D>/pack/v2`).

    python tools/pack_objects.py [--layout <D>/pack/v2] [--jobs 8]

For every level in `<layout>/index.json` (same order and offsets) this rasterizes the record's
object list (mapgen.dataset; heroes are a separate list and not packed) at anchor tiles:
  obj.u16   [tiles, 2]  vocabulary token (tools/build_vocab.py; 0 = none) of anchor layers A and B.
                        A holds the interactive object when one shares the anchor with an obstacle
                        or decoration; B the second object; a third or later object at the same
                        anchor is dropped and counted.
  attr.u8   [tiles, 2]  owner of A (0-7, 8 none) and guard bucket of A (mapgen.learned.objdata.guard_bucket)
Writes `<layout>/obj.u16`, `<layout>/attr.u8`, `<layout>/obj_stats.json`.
"""
import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from mapgen.learned.objdata import rasterize, load_vocab  # noqa: E402

DATA = Path.home() / "homm3-data"
_V = {}


def _job(args):
    src, rid = args
    if "v" not in _V:
        _V["v"] = load_vocab()
    d = np.load(DATA / "ds" / src / f"{rid}.npz")
    S = d["terrain"].shape[1]
    L = d["terrain"].shape[0]
    obj, attr, st = rasterize(d["objects"], [str(t) for t in d["templates"]], L, S, _V["v"])
    return rid, obj, attr, st


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--layout", default=str(DATA / "pack" / "v2"))
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    d = Path(a.layout)
    idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
    maps, seen = [], set()
    for e in idx["levels"]:
        if e["id"] not in seen:
            seen.add(e["id"])
            maps.append((e["source"], e["id"], e["offset"], e["size"], e["levels"]))
    obj = np.lib.format.open_memmap(d / "obj.npy", "w+", np.uint16, (idx["tiles"], 2))
    attr = np.lib.format.open_memmap(d / "attr.npy", "w+", np.uint8, (idx["tiles"], 2))
    tot = {"objects": 0, "layer_b": 0, "dropped": 0, "unknown": 0}
    off = {m[1]: (m[2], m[3], m[4]) for m in maps}
    with Pool(a.jobs) as pool:
        for i, (rid, o, at, st) in enumerate(pool.imap_unordered(_job, [(m[0], m[1]) for m in maps], chunksize=16), 1):
            o0, S, L = off[rid]
            n = L * S * S
            obj[o0: o0 + n] = o.reshape(n, 2)
            attr[o0: o0 + n] = at.reshape(n, 2)
            for k in tot:
                tot[k] += st[k]
            if i % 5000 == 0:
                print(f"[{i}/{len(maps)}]", flush=True)
    obj.flush()
    attr.flush()
    tot["dropped_share"] = round(tot["dropped"] / max(tot["objects"], 1), 5)
    tot["layer_b_share"] = round(tot["layer_b"] / max(tot["objects"], 1), 5)
    (d / "obj_stats.json").write_text(json.dumps(tot, indent=1), encoding="utf-8")
    print(tot)


if __name__ == "__main__":
    main()
