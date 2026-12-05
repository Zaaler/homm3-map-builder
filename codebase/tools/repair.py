"""Repair pass CLI (task Phase 2): check maps against the validity rules, or repair them.

    python tools/repair.py --check <maps or folders> [--json out.json]
    python tools/repair.py --fix <maps> --out <folder>

Rules: mapgen/repair.py (C1 terrain, C2 footprint/terrain, C3 entrances, C4 pairs, C5 players,
C6 starts connected, C7 reachability, C8 fairness report). `--check` on classic maps is the sanity
baseline: hand-made maps break some rules on purpose (e.g. starts joined only by boats).
`--fix` writes the repaired map (HotA 1.8.0) plus `<name>.repair.txt` with the repair log.
"""
import argparse
import collections
import gzip
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from h3m import read_map, encode  # noqa: E402
from mapgen.repair import Spec, Item, check, repair  # noqa: E402
from mapgen.dataset import guard_value  # noqa: E402
from mapgen.pipeline import spec_to_h3m  # noqa: E402


def spec_from_h3m(m):
    from h3m.upgrade import upgrade
    if m["version"] != 32 or m.get("hota_sub") != 9:
        m, _ = upgrade(m)
    h = m["header"]
    S, L = h["size"], 2 if h["underground"] else 1
    t = np.frombuffer(bytes(m["terrain"]["tiles"]), np.uint8)[: L * S * S * 7].reshape(L, S, S, 7)
    items = []
    for o in m["objects"]:
        tp = m["templates"][o["template"]]
        if tp["id"] in (34, 70, 214):     # heroes are a separate list
            continue
        x, y, z = o["pos"]
        ow = o.get("owner", 255)
        items.append(Item(x, y, z, dict(tp), ow if isinstance(ow, int) and 0 <= ow < 8 else 255,
                          guard_value(tp["id"], tp["subid"], o.get("count", 0))))
    return Spec(t[..., 0].copy(), t[..., 4].copy(), t[..., 2].copy(), items), m


def files_of(paths):
    out = []
    for p in paths:
        p = Path(p)
        out += sorted(p.rglob("*.h3m")) if p.is_dir() else [p]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", nargs="*")
    ap.add_argument("--fix", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.check:
        rows, tally = {}, collections.Counter()
        fs = files_of(a.check)
        for f in fs:
            try:
                spec, _ = spec_from_h3m(read_map(f))
                r = check(spec)
            except Exception as e:  # noqa: BLE001
                r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            rows[f.name] = r
            tally["ok"] += bool(r.get("ok"))
            for k, v in r.items():
                if isinstance(v, dict) and k != "C8" and not v.get("ok"):
                    tally[k] += 1
        print(f"pass {tally['ok']}/{len(fs)}; failures by rule: " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items()) if k != "ok"))
        if a.json:
            Path(a.json).write_text(json.dumps({"pass": tally["ok"], "maps": len(fs), "by_rule": dict(tally), "rows": rows},
                                               indent=1, default=str), encoding="utf-8")
    if a.fix:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        for f in files_of(a.fix):
            spec, m = spec_from_h3m(read_map(f))
            spec2, log = repair(spec)
            r = check(spec2)
            m2, wlog = spec_to_h3m(spec2, name=m["header"]["name"])
            dst = out / f.name
            dst.write_bytes(gzip.compress(encode(m2), compresslevel=9))
            (out / (f.stem + ".repair.txt")).write_text("\n".join(log + wlog + [json.dumps(r, default=str)]), encoding="utf-8")
            print(f.name, "OK" if r["ok"] else "FAIL", "; ".join(log)[:200])


if __name__ == "__main__":
    main()
