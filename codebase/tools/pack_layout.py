"""Pack the Phase 1 layers of the encoded records into one memory-mappable file for training.

    python tools/pack_layout.py [--out C:/Users/ZackA/homm3-data/pack/v2]

Reads the records of tools/build_dataset.py (`<D>/ds/{vcmi,classic,hota}/*.npz`) and writes
`<out>/layout.u16` + `<out>/index.json`. Each map level is stored row-major as S*S uint16 tiles
(mapgen.learned.data.pack: terrain 4 bits, road 2, river 3). The index holds, per level: map id,
offset (tiles), size, level, levels, source (vcmi / classic / hota), split, players, the map's
feature vector (mapgen.features) and, for VCMI maps, the RMG template.

Splits come from `codebase/splits/` (tools/make_splits.py), never recomputed here:
classic_train -> train, classic_val -> val, random_train -> train, random_holdout -> val; the 4 HotA
random maps -> train. Classic test maps are never packed.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from mapgen.features import features  # noqa: E402
from mapgen.learned.data import pack  # noqa: E402

DATA = Path.home() / "homm3-data"
SPLITS = HERE.parents[1] / "splits"


def split(name):
    return [x for x in (SPLITS / f"{name}.txt").read_text(encoding="utf-8").split("\n") if x]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(DATA / "pack" / "v2"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmpl = {}
    for l in (DATA / "rmg_pretrain" / "v1" / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        tmpl[r["id"]] = r.get("template")
    test = {Path(n).stem for n in split("classic_test")}
    jobs = [("classic", Path(n).stem, "train") for n in split("classic_train")]
    jobs += [("classic", Path(n).stem, "val") for n in split("classic_val")]
    jobs += [("hota", p.stem, "train") for p in sorted((DATA / "ds" / "hota").glob("*.npz"))]
    jobs += [("vcmi", r, "train") for r in split("random_train")]
    jobs += [("vcmi", r, "val") for r in split("random_holdout")]
    assert not any(s == "classic" and i in test for s, i, _ in jobs)
    index, off, missing, t0 = [], 0, [], time.time()
    with open(out / "layout.u16", "wb") as f:
        for i, (src, rid, sp) in enumerate(jobs, 1):
            p = DATA / "ds" / src / f"{rid}.npz"
            if not p.exists():
                missing.append(f"{src}/{rid}")
                continue
            d = np.load(p)
            ter, road, riv = d["terrain"], d["road"], d["river"]
            tiles = pack(ter, road, riv)
            L, S, _ = tiles.shape
            f.write(np.ascontiguousarray(tiles).tobytes())
            meta = json.loads(str(d["meta"]))
            fv = features(ter, road, riv, d["objects"]).round(4).tolist()
            for lv in range(L):
                index.append({"id": rid, "offset": off, "size": S, "level": lv, "levels": L, "source": src,
                              "split": sp, "players": int(meta.get("players", 0)), "features": fv,
                              "template": tmpl.get(rid) if src == "vcmi" else None})
                off += S * S
            if i % 5000 == 0:
                print(f"[{i}/{len(jobs)}] {time.time() - t0:.0f}s", flush=True)
    (out / "index.json").write_text(json.dumps({"tiles": off, "levels": index, "missing": missing}), encoding="utf-8")
    from collections import Counter
    c = Counter((e["source"], e["split"]) for e in index if e["level"] == 0)
    print(f"{dict(c)} maps; {len(index)} levels; {off * 2 / 1e9:.2f} GB; missing {len(missing)} -> {out}")


if __name__ == "__main__":
    main()
