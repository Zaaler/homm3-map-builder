"""Value estimates for guards and treasure (used by metrics and the generator).

Guard value = creature AI value x count (AI values from mapgen/data/creatures.json, built
by tools/build_creature_table.py). Random monsters and "random count" use per-level
averages. Treasure values are rough gold equivalents in the spirit of the H3 RMG
(resources, artifacts by class, chests, pandora boxes, banks).
"""
import json
import statistics
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"

RANDOM_MONSTER_LEVEL = {71: 0, 72: 1, 73: 2, 74: 3, 75: 4, 162: 5, 163: 6, 164: 7}
# typical stack size when the count is left random (H3 rule of thumb, scaled by level)
TYPICAL_COUNT = {0: 15, 1: 35, 2: 25, 3: 18, 4: 13, 5: 9, 6: 6, 7: 3}


@lru_cache(None)
def creatures():
    return {int(k): v for k, v in json.load(open(DATA / "creatures.json")).items()}


@lru_cache(None)
def level_ai():
    by = {}
    for v in creatures().values():
        if 1 <= v["level"] <= 7 and v["ai"] > 0:
            by.setdefault(v["level"], []).append(v["ai"])
    out = {lv: statistics.median(vals) for lv, vals in by.items()}
    out[0] = statistics.median(out.values())
    return out


def guard_value(m, o, kind):
    tid, sub = kind
    count = o.get("count", 0)
    if tid == 54:
        c = creatures().get(sub)
        ai = c["ai"] if c else level_ai()[0]
        lvl = c["level"] if c else 0
    else:
        lvl = RANDOM_MONSTER_LEVEL.get(tid, 0)
        ai = level_ai()[lvl]
    if o.get("size_by_value") and o.get("target_value"):
        return float(o["target_value"])
    if not count:
        count = TYPICAL_COUNT.get(min(lvl, 7), 15)
    return float(ai * count)


ART_VALUE = {65: 6000, 66: 2000, 67: 5000, 68: 10000, 69: 20000, 5: 6000}
RES_UNIT = [100, 200, 100, 200, 200, 200, 100, 1]  # wood merc ore sulf crys gems gold(x100 in file) mithril
FIXED = {101: 1500, 6: 5000, 12: 600, 93: 2500, 16: 5000, 24: 4000, 25: 30000, 84: 3000, 85: 3000,
         82: 1500, 29: 400, 86: 2000, 108: 4000, 105: 500, 39: 300, 22: 1000}


def treasure_value(m, o, kind):
    tid, sub = kind
    if tid in ART_VALUE:
        return ART_VALUE[tid]
    if tid == 79:
        amt = o.get("amount", 0) or (7.5 if sub == 6 else 7)   # random pile: ~750 gold / 7 units
        return amt * RES_UNIT[sub] if sub < len(RES_UNIT) else amt
    if tid == 76:
        return o.get("amount", 0) * 150 or 750
    return FIXED.get(tid, 0)
