"""Phase 0 round-trip test (task 0.1): read A -> write B (HotA 1.8.0) -> read B -> compare, + load check.

    python tools/roundtrip_check.py --classic --random 1000 [--jobs 6]

Classic maps (all 334; a format test, no learning): A = read_map; B = upgrade(A) written as HotA
1.8.0 sub 9; pass when every field of A is preserved in B after canonicalisation (h3m.canon,
h3m.upgrade.canonical) and B passes the load check (L1 strict re-parse, L2 VCMI headless).
Random sample: the 4 genuine HotA random maps (same path as classic) plus VCMI random maps
(`.vmap`, the pretraining source) drawn from random_train with a fixed seed: A = read_vmap; B =
mapgen.writer.build_h3m of A's tiles and objects (VCMI names -> h3m class/subclass via the shared
vocabulary, templates from the library when the sprite is known); pass when tiles and every
object's (position, sprite, footprint, class, subclass, owner, monster count) are equal in A and B,
and B passes the load check.
New-content check: among passing maps, at least one each with a Cove, Factory and Bulwark town and
Highlands and Wasteland terrain. Writes `<D>/roundtrip/` (B files) and `reports/phase0_roundtrip.json`.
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
from h3m import read_map, decode, encode, load_bytes  # noqa: E402
from h3m.canon import compare  # noqa: E402
from h3m.upgrade import upgrade, canonical  # noqa: E402
from h3m.vmap import read_vmap  # noqa: E402
from h3m import layers as LY  # noqa: E402
from mapgen.writer import Obj, build_h3m, make_template, classes_for_def  # noqa: E402
import load_check  # noqa: E402

ROOT = HERE.parents[2]
GAME = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete"
DATA = Path.home() / "homm3-data"
OUT = DATA / "roundtrip"
REPORTS = ROOT / "reports"
SPLITS = HERE.parents[1] / "splits"
TOWN, MONSTER = 98, 54
NEW_FACTIONS = {9: "Cove", 10: "Factory", 11: "Bulwark"}
NEW_TERRAINS = {10: "Highlands", 11: "Wasteland"}


def content(m):
    S = m["header"]["size"]
    Lv = 2 if m["header"]["underground"] else 1
    ter = set(np.frombuffer(m["terrain"]["tiles"], np.uint8).reshape(Lv * S * S, 7)[:, 0].tolist())
    towns = {m["templates"][o["template"]]["subid"] for o in m["objects"] if m["templates"][o["template"]]["id"] == TOWN}
    return sorted(NEW_FACTIONS[f] for f in towns if f in NEW_FACTIONS) + sorted(NEW_TERRAINS[t] for t in ter if t in NEW_TERRAINS)


def write(m, path):
    raw = gzip.compress(encode(m), compresslevel=9)
    path.write_bytes(raw)
    return raw


# ------------------------------------------------------------------ h3m sources
def roundtrip_h3m(src_path, out_path):
    a = read_map(src_path)
    u, rep = upgrade(a)
    raw = write(u, out_path)
    b = decode(gzip.decompress(raw))
    diffs = compare(canonical(a), b)
    return {"ok": not diffs, "diffs": diffs[:5], "from": rep["from"], "filled": len(rep["filled"]),
            "content": content(b)}


# ------------------------------------------------------------------ vmap sources
def vmap_objects(m, vocab):
    """VCMI map dict -> (list of Obj, unknown names)."""
    objs, unknown = [], collections.Counter()
    for o in m["objects"]:
        tok = vocab.from_vcmi(o["type"], o["subtype"])
        h3m = vocab.tokens[tok]["h3m"] if tok > LY.UNKNOWN else None
        t = m["templates"][o["template"]]
        if not h3m:  # VCMI-only name: the class h3m maps use for this sprite, if unambiguous
            cls = classes_for_def(t["def"])
            h3m = next(iter(cls)) if len(cls) == 1 else None
        if not h3m:
            unknown[f"{o['type']}/{o['subtype']}"] += 1
            continue
        tid, sub = h3m
        tpl = make_template(t["def"], t["block"], t["visit"], tid, sub, t.get("group", 1))
        count = 0
        if o["type"] == "monster":
            count = (o["vcmi"].get("options") or {}).get("amount", 0) or 0
        objs.append(Obj(pos=tuple(o["pos"]), template=tpl, owner=o["owner"], count=count))
    return objs, unknown


def canon_objects(objs):
    return sorted((tuple(o.pos), o.template["def"].lower(), bytes(o.template["block"]), bytes(o.template["visit"]),
                   o.template["id"], o.template["subid"], o.owner if o.template["id"] == TOWN or o.owner != 255 else 255,
                   o.count) for o in objs)


def canon_written(b):
    out = []
    for o in b["objects"]:
        t = b["templates"][o["template"]]
        owner = o.get("owner", 255)
        out.append((tuple(o["pos"]), t["def"].lower(), bytes(t["block"]), bytes(t["visit"]), t["id"], t["subid"],
                    owner if owner != 0xFFFFFFFF else 255, o.get("count", 0) if t["id"] == MONSTER else 0))
    return sorted(out)


def roundtrip_vmap(src_path, out_path, vocab):
    a = read_vmap(src_path)
    S = a["header"]["size"]
    Lv = 2 if a["header"]["has_underground"] else 1
    objs, unknown = vmap_objects(a, vocab)
    want = canon_objects(objs)
    m, log = build_h3m(S, Lv, a["terrain"]["tiles"], objs, name=Path(src_path).stem,
                       description="Converted from a VCMI random map")
    raw = write(m, out_path)
    b = decode(gzip.decompress(raw))
    diffs = []
    if bytes(b["terrain"]["tiles"]) != bytes(a["terrain"]["tiles"]):
        diffs.append("tiles differ")
    got = canon_written(b)
    if got != want:
        bad = [x for x, y in zip(want, got) if x != y][:3]
        diffs.append(f"objects differ ({len(want)} vs {len(got)}): {bad}")
    if unknown:
        diffs.append(f"unconvertible objects: {dict(unknown.most_common(5))}")
    return {"ok": not diffs, "diffs": diffs[:5], "from": "vmap", "log": log[:5], "content": content(b)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--classic", action="store_true")
    ap.add_argument("--random", type=int, default=0, help="random sample size (4 HotA + rest VCMI)")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--no-vcmi", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    rows = {}
    if a.classic:
        (OUT / "classic").mkdir(exist_ok=True)
        for f in sorted((GAME / "Maps").glob("*.h3m")):
            dst = OUT / "classic" / f.name
            try:
                r = roundtrip_h3m(f, dst)
            except Exception as e:  # noqa: BLE001 - report every map
                r = {"ok": False, "diffs": [f"{type(e).__name__}: {e}"], "content": []}
            rows[f"classic/{f.name}"] = dict(r, set="classic", out=str(dst))
        print("classic written:", sum(1 for k in rows if k.startswith("classic/")), flush=True)
    if a.random:
        (OUT / "random").mkdir(exist_ok=True)
        hota = sorted((GAME / "random_maps").glob("*.h3m"))
        for f in hota:
            dst = OUT / "random" / ("hota_" + f.name.replace(",", "_").replace(";", "-"))
            try:
                r = roundtrip_h3m(f, dst)
            except Exception as e:  # noqa: BLE001
                r = {"ok": False, "diffs": [f"{type(e).__name__}: {e}"], "content": []}
            rows[f"hota/{f.name}"] = dict(r, set="hota", out=str(dst))
        vocab = LY.load_vocab()
        ids = [x for x in (SPLITS / "random_train.txt").read_text(encoding="utf-8").split("\n") if x]
        pick = sorted(random.Random(0).sample(ids, a.random - len(hota)))
        for i, rid in enumerate(pick, 1):
            dst = OUT / "random" / f"{rid}.h3m"
            try:
                r = roundtrip_vmap(DATA / "rmg_pretrain" / "v1" / "vmap" / f"{rid}.vmap", dst, vocab)
            except Exception as e:  # noqa: BLE001
                r = {"ok": False, "diffs": [f"{type(e).__name__}: {e}"], "content": []}
            rows[f"vcmi/{rid}"] = dict(r, set="vcmi", out=str(dst))
            if i % 200 == 0:
                print("vcmi written:", i, flush=True)
    outs = [r["out"] for r in rows.values() if Path(r["out"]).exists()]
    lc = load_check.check(outs, a.jobs, vcmi=not a.no_vcmi)
    for r in rows.values():
        v = lc.get(str(Path(r["out"]).resolve()), {"level": 0, "L1_error": "not written"})
        r["load_level"] = v["level"]
        r["load_error"] = v.get("L1_error") or v.get("L2_error")
        r["pass"] = r["ok"] and v["level"] >= (1 if a.no_vcmi else 2)
    summary = {}
    for s in ("classic", "hota", "vcmi"):
        rs = [r for r in rows.values() if r["set"] == s]
        if rs:
            summary[s] = {"maps": len(rs), "equal": sum(r["ok"] for r in rs),
                          "L1": sum(r["load_level"] >= 1 for r in rs), "L2": sum(r["load_level"] >= 2 for r in rs),
                          "pass": sum(r["pass"] for r in rs), "pass_share": round(sum(r["pass"] for r in rs) / len(rs), 4)}
    newc = collections.Counter(c for r in rows.values() if r["pass"] for c in r["content"])
    summary["new_content_maps"] = {k: newc.get(k, 0) for k in list(NEW_FACTIONS.values()) + list(NEW_TERRAINS.values())}
    random_rows = [r for r in rows.values() if r["set"] in ("hota", "vcmi")]
    if random_rows:
        summary["random_pass_share"] = round(sum(r["pass"] for r in random_rows) / len(random_rows), 4)
    fails = collections.Counter((r["set"], (r["diffs"][0] if r["diffs"] else r["load_error"] or "")[:100])
                                for r in rows.values() if not r["pass"])
    summary["failure_reasons"] = [[k[0], k[1], v] for k, v in fails.most_common(20)]
    rep = REPORTS / "phase0_roundtrip.json"
    old = json.loads(rep.read_text(encoding="utf-8")) if rep.exists() else {"rows": {}}
    old["rows"].update(rows)
    old["summary_last_run"] = summary
    rep.write_text(json.dumps(old, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
