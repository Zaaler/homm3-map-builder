"""Object library harvested from HotA subrev-9 reference maps (S9).

    python -m mapgen.library --build ../reference/maps [--zip <hota maps content.zip> ...]
    python -m mapgen.library --show 53          # templates known for object id 53

For every object type (id, subid) seen in a subrev >= 9 map the library keeps:
  * every distinct template (def name, block/visit masks, terrain masks, ...) with a use count
    and the terrains it was placed on;
  * one sample object body exactly as HotA 1.8 wrote it (so the generator only edits
    fields it understands and the encoder reproduces everything else).
Stored in mapgen/data/library.json (bytes as {"$b": hex}).
"""
import argparse
import copy
import io
import json
import sys
import zipfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from h3m import decode, load_bytes
from h3m.features import HOTA

DATA = Path(__file__).parent / "data"
LIB_PATH = DATA / "library.json"
DEFAULTS_PATH = DATA / "header_defaults.json"


def _enc(o):
    if isinstance(o, (bytes, bytearray)):
        return {"$b": bytes(o).hex()}
    if isinstance(o, dict):
        return {str(k): _enc(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_enc(v) for v in o]
    return o


def _dec(o):
    if isinstance(o, dict):
        if set(o) == {"$b"}:
            return bytes.fromhex(o["$b"])
        return {k: _dec(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_dec(v) for v in o]
    return o


def _tkey(t):
    return (t["def"].lower(), bytes(t["block"]), bytes(t["visit"]))


DEFAULT_FIELDS = (("header", "allowed_heroes"), ("allowed", "allowed_artifacts"), ("allowed", "allowed_spells"),
                  ("allowed", "allowed_skills"), ("options", "combined_arts_disabled"))


def harvest(maps, defaults_out=None):
    """maps: iterable of (name, decoded dict) for HotA subrev >= 9 maps.

    defaults_out (dict) receives the most common value of each DEFAULT_FIELDS entry
    (the editor defaults, since most maps keep them) and a default player record.
    """
    types = defaultdict(lambda: {"templates": {}, "sample": None, "uses": 0, "sample_from": None})
    counts = defaultdict(lambda: defaultdict(int))
    for name, m in maps:
        for sec, k in DEFAULT_FIELDS:
            v = m[sec][k]
            counts[f"{sec}.{k}"][(bytes(v), m[sec].get(k + "#"))] += 1
        size = m["header"]["size"]
        tiles = m["terrain"]["tiles"]
        for o in m["objects"]:
            t = m["templates"][o["template"]]
            key = f'{t["id"]}:{t["subid"]}'
            e = types[key]
            e["uses"] += 1
            tk = _tkey(t)
            rec = e["templates"].setdefault(repr(tk), {"template": copy.deepcopy(t), "uses": 0, "terrains": {}})
            rec["uses"] += 1
            x, y, z = o["pos"]
            if 0 <= x < size and 0 <= y < size:
                ter = tiles[((z * size + y) * size + x) * 7]
                rec["terrains"][str(ter)] = rec["terrains"].get(str(ter), 0) + 1
            if e["sample"] is None:
                body = {k: copy.deepcopy(v) for k, v in o.items() if k not in ("pos", "template")}
                e["sample"] = body
                e["sample_from"] = name
    if defaults_out is not None:
        for k, c in counts.items():
            (v, n), _ = max(c.items(), key=lambda kv: kv[1])
            defaults_out[k] = {"value": v, "count": n}
    out = {}
    for key, e in types.items():
        out[key] = {"uses": e["uses"], "sample": e["sample"], "sample_from": e["sample_from"],
                    "templates": sorted(e["templates"].values(), key=lambda r: -r["uses"])}
    return out


def iter_maps(paths, zips):
    for p in paths:
        p = Path(p)
        for f in (sorted(p.rglob("*.h3m")) if p.is_dir() else [p]):
            m = decode(load_bytes(f))
            if m["version"] == HOTA and m.get("hota_sub", 0) >= 9:
                yield f.name, m
    for zp in zips:
        z = zipfile.ZipFile(zp)
        for n in z.namelist():
            if n.lower().endswith(".h3m"):
                import gzip
                raw = z.read(n)
                raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
                try:
                    m = decode(raw)
                except Exception:  # noqa: BLE001
                    continue
                if m["version"] == HOTA and m.get("hota_sub", 0) >= 9:
                    yield n, m


@lru_cache(None)
def load():
    raw = json.loads(LIB_PATH.read_text())
    return {tuple(int(x) for x in k.split(":")): _dec(v) for k, v in raw.items()}


@lru_cache(None)
def header_defaults():
    return _dec(json.loads(DEFAULTS_PATH.read_text()))


def templates_for(tid, sub=None):
    """[(template dict, uses, terrains)] for object id (and subid if given)."""
    out = []
    for (i, s), e in load().items():
        if i == tid and (sub is None or s == sub):
            for r in e["templates"]:
                out.append((r["template"], r["uses"], {int(k): v for k, v in r["terrains"].items()}))
    return out


def sample(tid, sub):
    e = load().get((tid, sub))
    if e is None:
        # any subtype of the same object id shares the body layout
        for (i, s), e2 in load().items():
            if i == tid:
                e = e2
                break
    if e is None:
        raise KeyError(f"no sample object for {tid}:{sub}")
    return copy.deepcopy(e["sample"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", nargs="*")
    ap.add_argument("--zip", nargs="*", default=[])
    ap.add_argument("--show", type=int)
    a = ap.parse_args(argv)
    if a.build is not None:
        defaults = {}
        lib = harvest(iter_maps(a.build, a.zip), defaults)
        DATA.mkdir(exist_ok=True)
        LIB_PATH.write_text(json.dumps(_enc(lib), separators=(",", ":")))
        DEFAULTS_PATH.write_text(json.dumps(_enc(defaults), indent=1))
        print(len(lib), "object types,", sum(len(e["templates"]) for e in lib.values()), "templates ->", LIB_PATH)
    if a.show is not None:
        for t, uses, ters in templates_for(a.show):
            print(t["subid"], t["def"], uses, ters)
    return 0


if __name__ == "__main__":
    sys.exit(main())
