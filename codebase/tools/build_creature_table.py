"""Build mapgen/data/creatures.json: h3m creature id -> name, AI value, level, faction.

    python tools/build_creature_table.py --h3data "<HoMM 3 Complete>/Data" \
        --vcmi <vcmi source checkout> --hota "<My Games>/vcmi/Mods/hota/mods"

Sources (all read-only): CRTRAITS.TXT in H3bitmap.lod (ids 0-149, AI value),
VCMI config/creatures/*.json (level, faction, index for ids 0-149),
VCMI hota mod: mapSupport/mod.json (HotA id map 150-199) and creature jsons (AI value, level).
"""
import argparse
import csv
import io
import glob
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
import lod  # noqa: E402


def loose_json(text):
    text = re.sub(r"(^|\s)//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--h3data", required=True)
    ap.add_argument("--vcmi", required=True)
    ap.add_argument("--hota", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "mapgen", "data", "creatures.json"))
    a = ap.parse_args()
    table = {}
    text = lod.read(os.path.join(a.h3data, "H3bitmap.lod"), "CRTRAITS.TXT").decode("latin-1")
    # quoted multi-line cells and blank separator rows between towns
    rows = [r for r in csv.reader(io.StringIO(text), delimiter="	") if len(r) > 10 and r[0].strip()][2:]
    for i, c in enumerate(rows[:150]):
        table[i] = {"name": c[0], "ai": int(c[10]), "level": 0, "faction": "neutral"}
    for f in glob.glob(os.path.join(a.vcmi, "config", "creatures", "*.json")):
        for key, v in loose_json(open(f, encoding="utf-8").read()).items():
            if "index" in v and v["index"] in table:
                t = table[v["index"]]
                t["level"] = v.get("level", 0)
                t["faction"] = v.get("faction", os.path.basename(f)[:-5])
                t["key"] = key
    ms = loose_json(open(os.path.join(a.hota, "mapSupport", "mod.json"), encoding="utf-8").read())
    idmap = ms["settings"]["mapFormat"]["hornOfTheAbyss"]["creatures"]
    hota = {}
    for zp in glob.glob(os.path.join(a.hota, "**", "content.zip"), recursive=True):
        z = zipfile.ZipFile(zp)
        for n in z.namelist():
            if n.endswith(".json") and not n.startswith("translation"):
                try:
                    data = loose_json(z.read(n).decode("utf-8", "replace"))
                except ValueError:
                    continue
                for key, v in data.items():
                    if isinstance(v, dict) and "aiValue" in v:
                        hota[key] = v
    for key, cid in idmap.items():
        v = hota.get(key)
        if v is None:
            print("no data for", key, cid)
            continue
        table[cid] = {"name": v.get("name", {}).get("singular", key), "ai": v["aiValue"],
                      "level": v.get("level", 0), "faction": v.get("faction", "neutral"), "key": key}
    json.dump({str(k): table[k] for k in sorted(table)}, open(a.out, "w"), indent=0)
    print(len(table), "creatures ->", a.out)


if __name__ == "__main__":
    main()
