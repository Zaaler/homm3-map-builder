"""Playability and balance metrics for .h3m maps (S6).

    python -m mapgen.metrics map.h3m [more maps or folders] [--json out.json] [--check]

Per playable player, from the start tile (main town entrance or first hero):
  * movement-cost distance (H3 terrain costs, roads, diagonal = same cost) to the
    nearest wood, ore and gold mine, nearest non-own town, nearest other start;
  * mines and treasure value within a "start radius" (cost <= RADIUS);
  * strength of the weakest guard that must be beaten to leave the start area.
Fairness = max/min of each per-player number across players (1.0 = identical).
Map-level: object, guard and treasure density per passable tile; guard progression
(median guard strength near starts vs far from starts).

Guards are crossable for distance purposes (they can be fought). Distances use the
connectivity rules of mapgen.grid (teleports/gates/water with ships count as links of
cost TELEPORT_COST).
"""
import argparse
import heapq
import json
import statistics
import sys
from pathlib import Path

from h3m import read_map
from .grid import (build_grid, object_type, visit_tiles, ROCK, WATER,
                   TOWN_IDS, MINE_ID, ABANDONED_MINE_ID, MONSTER_IDS,
                   TWO_WAY_MONOLITH, ONE_WAY_ENTRANCE, ONE_WAY_EXIT, SUBTERRANEAN_GATE, WHIRLPOOL)
from .strength import guard_value, treasure_value

# H3/HotA movement cost per terrain id (dirt sand grass snow swamp rough sub lava water rock high waste)
TERRAIN_COST = [100, 150, 100, 150, 175, 125, 100, 100, 100, 0, 125, 150]
ROAD_COST = {1: 75, 2: 65, 3: 50}
TELEPORT_COST = 100
RADIUS = 1500 * 3          # ~3 days of a 1500-MP hero
NEAR = 1500 * 2            # guards within 2 days of a start count as "near"

WOOD, MERCURY, ORE, SULFUR, CRYSTAL, GEMS, GOLD = range(7)


def tile_cost(m, g):
    size, tiles = g.size, m["terrain"]["tiles"]
    cost = [[[0] * size for _ in range(size)] for _ in range(g.levels)]
    for z in range(g.levels):
        for y in range(size):
            base = (z * size + y) * size
            row = cost[z][y]
            for x in range(size):
                i = (base + x) * 7
                road = tiles[i + 4]
                row[x] = ROAD_COST.get(road) or TERRAIN_COST[tiles[i]] or 100
    return cost


def teleport_links(m, g):
    """{(x,y,z): [(x,y,z), ...]} visit tile -> visit tiles reachable by teleport/gate."""
    groups = {}
    for o in m["objects"]:
        tid, sub = object_type(m, o)
        if tid in (TWO_WAY_MONOLITH, ONE_WAY_ENTRANCE, ONE_WAY_EXIT, SUBTERRANEAN_GATE, WHIRLPOOL):
            vt = [t for t in visit_tiles(m, o) if g.inside(*t)]
            if not vt:
                continue
            if tid == SUBTERRANEAN_GATE:
                key = "gate"
            elif tid in (ONE_WAY_ENTRANCE, ONE_WAY_EXIT):
                key = ("oneway", sub)
            else:
                key = (tid, sub)
            groups.setdefault(key, []).append((tid, vt[0]))
    links = {}
    for key, items in groups.items():
        if key == "gate":
            # each gate links to the nearest gate on the other level (VCMI rule)
            for _, a in items:
                others = [b for _, b in items if b[2] != a[2]]
                if others:
                    b = min(others, key=lambda b: abs(b[0] - a[0]) + abs(b[1] - a[1]))
                    links.setdefault(a, []).append(b)
            continue
        exits = [t for tid, t in items if tid != ONE_WAY_ENTRANCE]
        for tid, a in items:
            if tid == ONE_WAY_EXIT:
                continue
            links.setdefault(a, []).extend(b for b in exits if b != a)
    return links


def distances(m, g, cost, start, allow_water, links):
    """Dijkstra over passable tiles from start; returns dict (x,y,z) -> cost."""
    size = g.size
    dist = {start: 0}
    pq = [(0, start)]
    while pq:
        d, (x, y, z) = heapq.heappop(pq)
        if d > dist.get((x, y, z), 1 << 60):
            continue
        # visitable-but-blocked tiles (towns, mines...) can be entered but not crossed
        if g.blocked[z][y][x] and (x, y, z) != start:
            continue
        step = cost[z][y][x]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if not dx and not dy:
                    continue
                nx, ny = x + dx, y + dy
                if 0 <= nx < size and 0 <= ny < size and g.passable(nx, ny, z, allow_water):
                    nd = d + step
                    if nd < dist.get((nx, ny, z), 1 << 60):
                        dist[(nx, ny, z)] = nd
                        heapq.heappush(pq, (nd, (nx, ny, z)))
        for t in links.get((x, y, z), ()):
            nd = d + TELEPORT_COST
            if nd < dist.get(t, 1 << 60):
                dist[t] = nd
                heapq.heappush(pq, (nd, t))
    return dist


def obj_dist(dist, m, o):
    vt = visit_tiles(m, o) or [tuple(o["pos"])]
    best = None
    for t in vt:
        if t in dist and (best is None or dist[t] < best):
            best = dist[t]
    return best


def _far(d):
    return (1 << 30) if d is None else d


def _fair(vals):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return None
    lo, hi = min(vals), max(vals)
    if lo <= 0:
        return None if hi <= 0 else float(hi + 1) / (lo + 1)
    return hi / lo


def measure(m: dict) -> dict:
    from .validate import player_starts
    g = build_grid(m, skip_removable=True)
    starts = {p: (min(t[0], g.size - 1), min(t[1], g.size - 1), min(t[2], g.levels - 1))
              for p, t in player_starts(m, build_grid(m)).items() if t}
    has_ships = any(object_type(m, o)[0] in (87, 8) for o in m["objects"])
    cost = tile_cost(m, g)
    links = teleport_links(m, g)
    objs = m["objects"]
    kinds = [object_type(m, o) for o in objs]
    towns = [i for i, (tid, _) in enumerate(kinds) if tid in TOWN_IDS]
    mines = [i for i, (tid, _) in enumerate(kinds) if tid in (MINE_ID, ABANDONED_MINE_ID)]
    monsters = [i for i, (tid, _) in enumerate(kinds) if tid in MONSTER_IDS]
    gvals = {i: guard_value(m, objs[i], kinds[i]) for i in monsters}
    tvals = {i: v for i, v in ((i, treasure_value(m, objs[i], kinds[i])) for i in range(len(objs))) if v}

    per = {}
    dists = {}
    for p, s in starts.items():
        d = distances(m, g, cost, s, has_ships, links)
        dists[p] = d
        own_town = None
        for i in towns:
            if objs[i].get("owner") == p and _far(obj_dist(d, m, objs[i])) <= 300:
                own_town = i
        r = {"start": s}
        for name, sub in (("wood", WOOD), ("ore", ORE), ("gold", GOLD)):
            ds = [obj_dist(d, m, objs[i]) for i in mines if kinds[i] == (MINE_ID, sub)]
            ds = [x for x in ds if x is not None]
            r[f"d_{name}"] = min(ds) if ds else None
        ds = [obj_dist(d, m, objs[i]) for i in towns if i != own_town]
        ds = [x for x in ds if x is not None]
        r["d_town"] = min(ds) if ds else None
        r["mines_near"] = sum(1 for i in mines if _far(obj_dist(d, m, objs[i])) <= RADIUS)
        r["treasure_near"] = sum(v for i, v in tvals.items() if _far(obj_dist(d, m, objs[i])) <= RADIUS)
        near_guards = [gvals[i] for i in monsters if _far(obj_dist(d, m, objs[i])) <= NEAR]
        r["guard_near_median"] = statistics.median(near_guards) if near_guards else 0
        r["guard_near_max"] = max(near_guards) if near_guards else 0
        per[p] = r
    hdr = m["header"]
    team_of = list(hdr.get("team_of") or b"") if hdr.get("teams") else None

    def team(p):
        return team_of[p] if team_of else p
    for p in per:
        per[p]["team"] = team(p)
        others = [dists[p].get(s) for q, s in starts.items() if team(q) != team(p)]
        others = [x for x in others if x is not None]
        per[p]["d_enemy"] = min(others) if others else None
    # team view: humans' team vs AI teams (only when the header defines teams)
    teams = None
    if team_of:
        teams = {}
        for p, r in per.items():
            t = teams.setdefault(str(team(p)), {"players": [], "human": False})
            t["players"].append(p)
            t["human"] |= bool(hdr["players"][p]["can_human"])
        for t in teams.values():
            ds = [per[p]["d_enemy"] for p in t["players"] if per[p]["d_enemy"] is not None]
            t["d_enemy"] = min(ds) if ds else None          # team exposure: closest enemy start
            for k in ("mines_near", "treasure_near"):
                t[k] = statistics.mean(per[p][k] for p in t["players"])

    passable = sum(1 for z in range(g.levels) for y in range(g.size) for x in range(g.size)
                   if g.terrain[z][y][x] not in (ROCK, WATER))
    full = build_grid(m)
    open_tiles = sum(1 for z in range(g.levels) for y in range(g.size) for x in range(g.size)
                     if g.terrain[z][y][x] not in (ROCK, WATER) and not full.blocked[z][y][x])
    n_visitable = sum(1 for i, o in enumerate(objs) if i not in gvals and visit_tiles(m, o))
    # guard progression: guards near any start vs all others
    near, far = [], []
    for i in monsters:
        dmin = min(_far(obj_dist(dists[p], m, objs[i])) for p in dists) if dists else 1 << 30
        (near if dmin <= NEAR else far).append(gvals[i])
    fair = {}
    for k in ("d_wood", "d_ore", "d_gold", "d_town", "d_enemy", "mines_near", "treasure_near"):
        fair[k] = _fair([per[p][k] for p in per])
    return {
        "size": g.size, "levels": g.levels, "players": len(starts),
        "passable_tiles": passable,
        "objects_per_100": 100.0 * len(objs) / max(passable, 1),
        "guards_per_100": 100.0 * len(monsters) / max(passable, 1),
        "visitable_per_100": 100.0 * n_visitable / max(passable, 1),
        "open_share": open_tiles / max(passable, 1),
        "guard_value_per_tile": sum(gvals.values()) / max(passable, 1),
        "treasure_per_tile": sum(tvals.values()) / max(passable, 1),
        "mines_per_player": len(mines) / max(len(starts), 1),
        "towns_per_player": len(towns) / max(len(starts), 1),
        "guard_near_median": statistics.median(near) if near else 0,
        "guard_far_median": statistics.median(far) if far else 0,
        "fairness": fair,
        "teams": teams,
        "team_fairness": ({k: _fair([t[k] for t in teams.values()]) for k in ("d_enemy", "mines_near", "treasure_near")}
                          if teams and len(teams) > 1 else None),
        "per_player": {str(p): {k: v for k, v in r.items() if k != "start"} for p, r in per.items()},
    }


# Thresholds calibrated on the 330 references with >= 2 players (H7, brain/KNOWLEDGE.md).
# Fairness limits = reference MEDIAN (a generated map must be at least as fair as a typical
# hand-made map); absolute distances = reference 90th percentile; densities = p10..p90.
THRESHOLDS = {
    "fair": {"d_wood": 2.7, "d_ore": 2.6, "d_gold": 2.5, "d_town": 1.8, "mines_near": 2.5},
    "max_dist": {"d_wood": 2600, "d_ore": 2850, "d_town": 6400},
    "progression_min": 1.0,          # far-guard median >= near-guard median (ref p10 = 1.0)
    "objects_per_100": (27.0, 55.0),
    "guards_per_100": (0.8, 3.2),
    "visitable_per_100": (4.9, 15.0),   # non-monster visitable objects, ref p10..p90 (H10)
    "open_share": (0.22, 0.45),         # unblocked land share, ref p10..p90 (H10)
    # --teams: team exposure (closest enemy start) and per-member team means; limit = d_town fairness
    "team_fair": {"d_enemy": 1.8, "mines_near": 2.5},
}


def check(r: dict, teams: bool = False) -> list:
    """Return threshold violations (empty list = balanced enough).

    teams=True also requires a team setup with a 2-player human team, and team fairness.
    """
    bad = []
    if teams:
        if not r.get("teams"):
            bad.append("no teams in the header")
        else:
            hum = [t for t in r["teams"].values() if t["human"]]
            if len(hum) != 1 or len(hum[0]["players"]) != 2:
                bad.append("expected exactly one human team of 2 players")
            if any(t["human"] for t in r["teams"].values() if t not in hum):
                bad.append("AI teams must be computer-only")
            for k, lim in THRESHOLDS["team_fair"].items():
                v = (r.get("team_fairness") or {}).get(k)
                if v is not None and v > lim:
                    bad.append(f"team fairness {k} {v:.2f} > {lim}")
    T = THRESHOLDS
    for k, lim in T["fair"].items():
        v = r["fairness"].get(k)
        if v is not None and v > lim:
            bad.append(f"fairness {k} {v:.2f} > {lim}")
    for p, pr in r["per_player"].items():
        for k, lim in T["max_dist"].items():
            if pr[k] is None:
                bad.append(f"player {p} has no reachable {k[2:]}")
            elif pr[k] > lim:
                bad.append(f"player {p} {k} {pr[k]} > {lim}")
    # (on small maps every guard is "near" a start; progression then does not apply)
    if r["guard_near_median"] and r["guard_far_median"] and             r["guard_far_median"] < T["progression_min"] * r["guard_near_median"]:
        bad.append(f"guard progression inverted: near {r['guard_near_median']:.0f} > far {r['guard_far_median']:.0f}")
    for k in ("objects_per_100", "guards_per_100", "visitable_per_100", "open_share"):
        lo, hi = T[k]
        if not lo <= r[k] <= hi:
            bad.append(f"{k} {r[k]:.2f} outside {lo}..{hi}")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--check", action="store_true", help="apply THRESHOLDS, exit 1 on violation")
    ap.add_argument("--teams", action="store_true", help="with --check: also require the allied team setup")
    a = ap.parse_args(argv)
    files = []
    for p in a.paths:
        p = Path(p)
        files += sorted(p.rglob("*.h3m")) if p.is_dir() else [p]
    out, ok = {}, True
    for f in files:
        try:
            r = measure(read_map(f))
        except Exception as e:  # noqa: BLE001
            r = {"error": repr(e)}
        out[f.name] = r
        if "error" in r:
            print(f.name, "ERROR", r["error"])
            ok = False
            continue
        fa = r["fairness"]
        line = (f"{f.name[:40]:40s} P{r['players']} obj/100 {r['objects_per_100']:5.1f} "
                f"guard near/far {r['guard_near_median']:7.0f}/{r['guard_far_median']:7.0f} "
                + " ".join(f"{k}={v:.2f}" for k, v in fa.items() if v is not None))
        if r.get("team_fairness"):
            line += " | teams " + " ".join(f"{k}={v:.2f}" for k, v in r["team_fairness"].items() if v is not None)
        if a.check:
            bad = check(r, teams=a.teams)
            r["violations"] = bad
            ok &= not bad
            line += "  OK" if not bad else "  FAIL " + "; ".join(bad)
        print(line)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
