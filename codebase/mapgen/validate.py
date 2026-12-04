"""Structural validator for .h3m maps.

    python -m mapgen.validate map.h3m [more maps or folders] [--json]

Checks (FAIL = hard error, WARN = reported only):
  V1 format      HotA subrevision readable; generated maps must be HotA sub 9   (FAIL)
  V2 size        size is a HotA map size (36..252)                               (FAIL)
  V3 terrain     every tile terrain id < 12; underground flag matches tile count (FAIL)
  V4 objects     every object anchor inside the map                             (FAIL)
  V5 players     >= 2 playable players; each main town is a town owned by it     (FAIL)
  V6 visits      visitable tiles of objects are not blocked by another object   (WARN)
  V7 reach       every playable player's start can reach every other start      (FAIL)
  V8 teams       if teams are set: every playable player has a team < teams and every team
                 has a player; generated maps: all human slots on one team of 2   (FAIL)
Exit code 0 when no map has a FAIL.
"""
import argparse
import json
import sys
from pathlib import Path

from h3m import read_map
from h3m.features import HOTA
from .grid import (build_grid, connectivity, object_type, visit_tiles, TOWN_IDS, HERO_IDS)

SIZES = {36, 72, 108, 144, 180, 216, 252}


def player_starts(m, g):
    """(player, (x,y,z)) start tile per playable player: main town entrance, else a hero."""
    starts = {}
    objs = m["objects"]
    for p, info in enumerate(m["header"]["players"]):
        if not (info["can_human"] or info["can_ai"]):
            continue
        tile = None
        if info.get("has_main_town"):
            # the header stores the town entrance, which is 2 tiles left of the anchor (H6)
            tile = tuple(info["main_town_pos"])
        if tile is None:
            for o in objs:
                if object_type(m, o)[0] in HERO_IDS and o.get("owner") == p:
                    tile = tuple(o["pos"])
                    break
        if tile is None:
            for o in objs:
                if object_type(m, o)[0] in TOWN_IDS and o.get("owner") == p:
                    vt = visit_tiles(m, o)
                    tile = vt[0] if vt else tuple(o["pos"])
                    break
        starts[p] = tile
    return starts


def validate(m: dict, generated: bool = False) -> dict:
    res = {"checks": {}, "fail": [], "warn": []}

    def put(code, ok, msg="", warn=False):
        res["checks"][code] = "PASS" if ok else ("WARN" if warn else "FAIL")
        if not ok:
            (res["warn"] if warn else res["fail"]).append(f"{code}: {msg}")

    hd = m["header"]
    size, levels = hd["size"], 2 if hd["underground"] else 1
    # V1
    if generated:
        put("V1", m["version"] == HOTA and m.get("hota_sub") == 9, "generated maps must be HotA subrev 9")
    else:
        put("V1", True)
    # V2
    put("V2", size in SIZES, f"size {size}")
    # V3
    tiles = m["terrain"]["tiles"]
    bad = sum(1 for i in range(0, len(tiles), 7) if tiles[i] >= 12)
    put("V3", bad == 0 and len(tiles) == size * size * levels * 7, f"{bad} tiles with unknown terrain")
    # V4
    out = [o["pos"] for o in m["objects"] if not (o["pos"][0] < size + 8 and o["pos"][1] < size + 8 and o["pos"][2] < levels)]
    put("V4", not out, f"{len(out)} objects outside the map, e.g. {out[:3]}")
    g = build_grid(m)
    # V5
    starts = player_starts(m, g)
    problems = []
    for p, info in enumerate(hd["players"]):
        if not (info["can_human"] or info["can_ai"]):
            continue
        if info.get("has_main_town"):
            ex, ey, ez = info["main_town_pos"]
            pos = (ex + 2, ey, ez)
            towns = [o for o in m["objects"] if object_type(m, o)[0] in TOWN_IDS and tuple(o["pos"]) == pos]
            if not towns:
                problems.append(f"player {p} main town {pos} has no town object")
            elif towns[0].get("owner") != p:
                problems.append(f"player {p} main town owned by {towns[0].get('owner')}")
        if starts.get(p) is None:
            problems.append(f"player {p} has no town or hero")
    put("V5", len(starts) >= 2 and not problems, "; ".join(problems) or f"only {len(starts)} playable players")
    # V6
    blocked_visits = 0
    for idx, o in enumerate(m["objects"]):
        for (x, y, z) in visit_tiles(m, o):
            if g.inside(x, y, z) and g.visitable[z][y][x] != idx and g.blocked[z][y][x]:
                blocked_visits += 1
    put("V6", blocked_visits == 0, f"{blocked_visits} visitable tiles covered by other objects", warn=True)
    # V7
    find, lab = connectivity(m, g)
    comps = {}
    for p, (x, y, z) in ((p, t) for p, t in starts.items() if t):
        best = -1
        for dx in (0, -1, 1, 0, 0):
            for dy in (0, 0, 0, -1, 1):
                if g.inside(x + dx, y + dy, z) and lab[z][y + dy][x + dx] >= 0:
                    best = lab[z][y + dy][x + dx]
                    break
            if best >= 0:
                break
        comps[p] = find(best) if best >= 0 else None
    groups = set(comps.values())
    put("V7", len(groups) == 1 and None not in groups,
        f"players split into components {comps}")
    # V8
    if hd.get("teams"):
        nt, tof = hd["teams"], list(hd["team_of"])
        act = [p for p, pl in enumerate(hd["players"]) if pl["can_human"] or pl["can_ai"]]
        used = {tof[p] for p in act}
        ok = all(tof[p] < nt for p in act) and used == set(range(nt))
        msg = f"teams {nt}, team_of {[tof[p] for p in act]}"
        if ok and generated:
            hum = [p for p in act if hd["players"][p]["can_human"]]
            ok = len(hum) == 2 and tof[hum[0]] == tof[hum[1]] and                 all(tof[p] != tof[hum[0]] for p in act if p not in hum)
            msg += f"; human slots {hum}"
        put("V8", ok, msg)
    res["ok"] = not res["fail"]
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--generated", action="store_true", help="also require HotA subrev 9")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    files = []
    for p in a.paths:
        p = Path(p)
        files += sorted(p.rglob("*.h3m")) if p.is_dir() else [p]
    tally = {}
    n_ok = 0
    reports = {}
    for f in files:
        try:
            r = validate(read_map(f), a.generated)
        except Exception as e:  # noqa: BLE001
            r = {"ok": False, "fail": [f"read: {e}"], "warn": [], "checks": {}}
        reports[f.name] = r
        n_ok += r["ok"]
        for code, st in r["checks"].items():
            tally.setdefault(code, {}).setdefault(st, 0)
            tally[code][st] += 1
        if not a.json and (not r["ok"] or len(files) == 1):
            print(f.name, "OK" if r["ok"] else "FAIL", r["fail"], r["warn"])
    if a.json:
        print(json.dumps(reports, indent=1))
    else:
        print(f"maps OK {n_ok}/{len(files)}")
        for code in sorted(tally):
            print(" ", code, tally[code])
    return 0 if n_ok == len(files) else 1


if __name__ == "__main__":
    sys.exit(main())
