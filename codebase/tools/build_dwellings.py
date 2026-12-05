"""Dwelling table for faction reassignment: creature-generator subclass (class 17) -> faction, level.

    python tools/build_dwellings.py

Reads the dwelling definitions of the installed VCMI (config/objects/dwellings.json) and of the
HotA mod for VCMI (every *.json in the mod's content zips with "creatureGeneratorCommon"), maps
each dwelling's first creature to its faction and level through `mapgen/data/creatures.json`,
and writes `mapgen/data/dwellings.json`: {subclass: {"faction": name, "level": n, "creature": key}}.
"""
import glob
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve()
OUT = HERE.parents[1] / "mapgen" / "data" / "dwellings.json"
VCMI = Path("C:/Program Files/VCMI/config/objects/dwellings.json")
HOTA = Path.home() / "OneDrive" / "Documents" / "My Games" / "vcmi" / "Mods" / "hota"


def lax(t):
    # drop // and /* */ comments outside strings (strings may hold URLs)
    t = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or "", t, flags=re.S)
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", t), strict=False)


def types_of(d):
    out = {}
    for k, v in d.items():
        if k.startswith("creatureGeneratorCommon") or k == "creatureGeneratorCommon":
            out.update((v.get("types") or {}))
        elif isinstance(v, dict) and k.endswith("creatureGeneratorCommon"):
            out.update((v.get("types") or {}))
    return out


def main():
    cre = json.loads((HERE.parents[1] / "mapgen" / "data" / "creatures.json").read_text(encoding="utf-8"))
    by_key = {v["key"]: v for v in cre.values()}
    types = dict(types_of(lax(VCMI.read_text(encoding="utf-8"))))
    for zp in glob.glob(str(HOTA / "**" / "*.zip"), recursive=True):
        try:
            z = zipfile.ZipFile(zp)
        except zipfile.BadZipFile:
            continue
        for n in z.namelist():
            if n.lower().endswith(".json"):
                try:
                    d = lax(z.read(n).decode("utf-8", "replace"))
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(d, dict):
                    types.update(types_of(d))
    # HotA: mapSupport maps dwelling names to (17, subclass); the creature lists sit in nested
    # faction configs, so walk every JSON for dicts named like a dwelling that list creatures
    ms = lax((HOTA / "mods" / "mapSupport" / "mod.json").read_text(encoding="utf-8"))
    hota_sub = {}

    def find_ms(d):
        if isinstance(d, dict):
            for k, v in d.items():
                if k == "creatureGeneratorCommon" and isinstance(v, dict) and all(isinstance(x, list) for x in v.values()):
                    hota_sub.update({n: x[1] for n, x in v.items() if x and x[0] == 17})
                else:
                    find_ms(v)
        elif isinstance(d, list):
            for v in d:
                find_ms(v)
    find_ms(ms)
    found = {}

    def walk(d):
        if isinstance(d, dict):
            for k, v in d.items():
                if k in hota_sub and isinstance(v, dict) and v.get("creatures"):
                    found[k] = v
                walk(v)
        elif isinstance(d, list):
            for v in d:
                walk(v)
    for zp in glob.glob(str(HOTA / "**" / "*.zip"), recursive=True):
        try:
            z = zipfile.ZipFile(zp)
        except zipfile.BadZipFile:
            continue
        for n in z.namelist():
            if n.lower().endswith(".json") and "translation" not in n:
                try:
                    walk(lax(z.read(n).decode("utf-8", "replace")))
                except Exception:  # noqa: BLE001
                    pass
    for name, v in found.items():
        types[name] = dict(v, index=hota_sub[name])
    table = {}
    for name, v in types.items():
        if not isinstance(v, dict) or "index" not in v or not v.get("creatures"):
            continue
        key = v["creatures"][0][0].split(":")[-1]
        c = by_key.get(key)
        if c:
            table[str(v["index"])] = {"faction": c["faction"], "level": c["level"], "creature": key, "name": name}
    # Halfling is a neutral creature in VCMI's table but HotA's Factory level-1 dwelling
    if "103" in table:
        table["103"].update(faction="factory", level=1)
    OUT.write_text(json.dumps(table, indent=1, sort_keys=True), encoding="utf-8")
    fac = sorted({v["faction"] for v in table.values()})
    print(f"{len(table)} dwellings; factions {fac}")


if __name__ == "__main__":
    sys.exit(main())
