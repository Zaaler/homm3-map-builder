"""Reference analysis -> preference profile (S8).

    python -m mapgen.profile <map.h3m | folder | list.txt> [...] [--out profile.json]

Per map: size, levels, players, terrain mix (land tiles), water share, obstacle share,
road share, town factions present, and the balance metrics of mapgen.metrics
(object/guard/treasure density, mines and towns per player, guard levels).
The profile aggregates them (medians for numbers, normalised weights for categories),
and is what the generator reads (`mapgen generate --from ...`).
A .txt argument is a list of map paths, one per line (relative to the current
folder, else to the list's folder).
"""
import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from h3m import read_map
from .grid import build_grid, object_type, TERRAIN_NAMES, WATER, ROCK
from .metrics import measure

FACTION_NAMES = ["castle", "rampart", "tower", "inferno", "necropolis", "dungeon", "stronghold",
                 "fortress", "conflux", "cove", "factory", "bulwark"]
NUMERIC = ["objects_per_100", "guards_per_100", "guard_value_per_tile", "treasure_per_tile",
           "mines_per_player", "towns_per_player", "guard_near_median", "guard_far_median",
           "water_share", "obstacle_share", "road_share", "underground"]


def map_features(m: dict) -> dict:
    g = build_grid(m)
    tiles = m["terrain"]["tiles"]
    n = g.size * g.size * g.levels
    terr = Counter(tiles[i * 7] for i in range(n))
    land = sum(v for t, v in terr.items() if t not in (WATER, ROCK)) or 1
    roads = sum(1 for i in range(n) if tiles[i * 7 + 4])
    # obstacle = blocked, not visitable, on land
    obst = 0
    for z in range(g.levels):
        for y in range(g.size):
            for x in range(g.size):
                if g.terrain[z][y][x] not in (WATER, ROCK) and g.blocked[z][y][x] and g.visitable[z][y][x] < 0:
                    obst += 1
    factions = Counter()
    for o in m["objects"]:
        tid, sub = object_type(m, o)
        if tid == 98 and sub < len(FACTION_NAMES):
            factions[FACTION_NAMES[sub]] += 1
    met = measure(m)
    f = {
        "size": g.size,
        "underground": 1.0 if g.levels == 2 else 0.0,
        "players": met["players"],
        "terrain_mix": {TERRAIN_NAMES[t]: v / land for t, v in terr.items() if t not in (WATER, ROCK)},
        "water_share": terr.get(WATER, 0) / n,
        "obstacle_share": obst / land,
        "road_share": roads / land,
        "factions": dict(factions),
    }
    for k in NUMERIC:
        if k in met:
            f[k] = met[k]
    f["fairness"] = met["fairness"]
    return f


def expand(args):
    files = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            files += sorted(p.rglob("*.h3m"))
        elif p.suffix.lower() == ".txt":
            base = p.parent
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    q = Path(line)
                    files.append(q if q.is_absolute() or q.exists() else base / q)
        else:
            files.append(p)
    return files


def _weights(counter):
    tot = sum(counter.values())
    return {k: v / tot for k, v in sorted(counter.items(), key=lambda kv: -kv[1])} if tot else {}


def build_profile(files, per_map_out=None) -> dict:
    feats = {}
    for f in files:
        try:
            feats[f.name] = map_features(read_map(f))
        except Exception as e:  # noqa: BLE001
            print(f"skip {f.name}: {e!r}", file=sys.stderr)
    if per_map_out is not None:
        per_map_out.update(feats)
    if not feats:
        raise SystemExit("no readable maps")
    F = list(feats.values())
    terrain, factions = Counter(), Counter()
    for f in F:
        for k, v in f["terrain_mix"].items():
            terrain[k] += v / len(F)
        for k, v in f["factions"].items():
            factions[k] += v
    prof = {
        "sources": sorted(feats),
        "n_maps": len(F),
        "size": statistics.median_low(f["size"] for f in F),     # median: no ties
        "size_weights": _weights(Counter(str(f["size"]) for f in F)),
        "players": int(statistics.median(f["players"] for f in F)) or 2,
        "terrain_mix": _weights(terrain),
        "factions": _weights(factions),
    }
    for k in NUMERIC:
        vals = [f[k] for f in F if f.get(k) is not None]
        if vals:
            prof[k] = statistics.median(vals)
    prof["size"] = int(prof["size"])
    return prof


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--per-map", help="also write per-map features JSON here")
    a = ap.parse_args(argv)
    per = {} if a.per_map else None
    prof = build_profile(expand(a.inputs), per)
    text = json.dumps(prof, indent=1)
    if a.out:
        Path(a.out).write_text(text)
    else:
        print(text)
    if a.per_map:
        Path(a.per_map).write_text(json.dumps(per, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
