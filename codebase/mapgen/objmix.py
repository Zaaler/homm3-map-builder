"""Object categories and the object mix learned from the reference maps (scenario-design S6).

    python -m mapgen.objmix --build ../reference/maps      # writes mapgen/data/object_mix.json
    python -m mapgen.objmix --show utility                 # most used types of a category

Categories (HoMM3 + HotA object ids) are shared with tools/design_gap.py so the generator
and the yardstick agree on what a "dwelling" or a "utility" is. For each category the
build counts how often every (id, subid) appears over all references. The generator draws
from those counts, restricted to types it can place (GENERATABLE: land templates in the
object library and a body it can fill in).
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
PATH = DATA / "object_mix.json"

MONSTER_IDS = {54, 71, 72, 73, 74, 75, 162, 163, 164}
PICKUP = {5, 6, 12, 29, 59, 65, 66, 67, 68, 69, 76, 79, 81, 82, 86, 93, 101, 145}
MINE = {53, 220, 42}
DWELLING = {17, 18, 19, 20, 216, 217, 218}
BANK = {16, 24, 25, 63, 84, 85}
TOWN = {77, 98}
QUEST = {9, 10, 62, 83, 212, 215}
TRANSPORT = {8, 43, 44, 45, 87, 103, 111}
UTILITY = {2, 4, 7, 11, 13, 14, 15, 22, 23, 27, 28, 30, 31, 32, 33, 35, 37, 38, 39, 41, 47, 48,
           49, 51, 52, 55, 56, 57, 58, 60, 61, 64, 78, 80, 88, 89, 90, 91, 92, 94, 95, 96, 97,
           99, 100, 102, 104, 105, 106, 107, 108, 109, 110, 112, 113, 142, 144, 146, 213, 219, 221}
IGNORE = {26, 34, 36, 70, 214, 21, 46} | set(range(222, 232))    # events, heroes, grail, special ground
CATS = [("pickup", PICKUP), ("mine", MINE), ("dwelling", DWELLING), ("bank", BANK), ("town", TOWN),
        ("quest", QUEST), ("transport", TRANSPORT), ("utility", UTILITY)]

# types the generator will not place from the mix: water-only, needs an owner/army/quest/hero,
# or a random-content body we cannot fill safely
NOT_GENERATED = {11, 52, 92, 24, 85, 42,            # water objects (buoy, mermaid, sirens, ships, lighthouse)
                 33, 219,                           # garrisons (need an army)
                 216, 217, 218,                     # random dwellings (need linked-town data)
                 63,                                # pyramid (special content)
                 91,                                # signs (need text)
                 6, 59,                             # pandora's box / ocean bottle (content)
                 145}                               # HotA pickups (handled by treasure)


def category(tid):
    if tid in MONSTER_IDS:
        return "monster"
    if tid in IGNORE:
        return None
    for name, ids in CATS:
        if tid in ids:
            return name
    return "obstacle"


def build(paths):
    from h3m import read_map
    counts = defaultdict(Counter)
    n = 0
    for p in paths:
        p = Path(p)
        for f in (sorted(p.rglob("*.h3m")) if p.is_dir() else [p]):
            try:
                m = read_map(f)
            except Exception as e:  # noqa: BLE001
                print(f"skip {f.name}: {e!r}", file=sys.stderr)
                continue
            n += 1
            for o in m["objects"]:
                t = m["templates"][o["template"]]
                c = category(t["id"])
                if c in ("dwelling", "bank", "utility", "transport", "quest"):
                    counts[c][f'{t["id"]}:{t["subid"]}'] += 1
    out = {"maps": n, "mix": {c: dict(v.most_common()) for c, v in counts.items()}}
    DATA.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(out, indent=0))
    print(n, "maps ->", PATH, {c: sum(v.values()) for c, v in counts.items()})


@lru_cache(None)
def table():
    return json.loads(PATH.read_text())


@lru_cache(None)
def choices(cat):
    """[((tid, sub), weight)] the generator may place for a category."""
    from . import library as L
    out = []
    for k, n in table()["mix"].get(cat, {}).items():
        tid, sub = (int(v) for v in k.split(":"))
        if tid in NOT_GENERATED:
            continue
        if not L.templates_for(tid, sub):
            continue
        try:
            L.sample(tid, sub)
        except KeyError:
            continue
        out.append(((tid, sub), n))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", nargs="+")
    ap.add_argument("--show")
    a = ap.parse_args(argv)
    if a.build:
        build(a.build)
    if a.show:
        for (tid, sub), n in sorted(choices(a.show), key=lambda kv: -kv[1])[:40]:
            print(tid, sub, n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
