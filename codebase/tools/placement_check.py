"""Placement realism: do roads reach entrances, and do monsters guard the treasure?

Measures, per map (all levels):

* ``ent_road_town`` / ``ent_road_mine``: share of towns / mines with a road tile on the
  entrance (visit) tile itself, among those that have a road within 4 tiles of it. Hand-made
  maps run the road under the town gate (median 1.00). Mines: wood and ore only; hand-made maps
  give roads to sawmills and ore pits (road at the entrance on 36% of all of them, against 15%
  for the other mines, where a road usually just passes by).
* ``pick_cluster``: share of pickups with another pickup within 2 tiles (treasure piles).
* ``pick_guard_near``: share of pickups (resources, artifacts, chests...) with a monster within
  2 tiles of their visit tile (Chebyshev).
* ``pick_behind_guard``: share of pickups a hero cannot reach from any town without entering a
  monster's zone of control (the 3x3 around it), among the pickups reachable when monsters are
  ignored.
* ``guard_useless``: share of monsters standing within 2 tiles of a pickup whose nearby
  pickups are all reachable without entering that monster's zone of control (a guard beside the
  treasure, not in front of it).

Usage::

    python tools/placement_check.py <maps|folders> [--refs N]   # --refs: also N reference maps
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from h3m import decode, load_bytes  # noqa: E402
from mapgen.grid import build_grid, footprint, WATER, ROCK  # noqa: E402
from mapgen.objmix import category  # noqa: E402

FEATURES = ["ent_road_town", "ent_road_mine", "pick_cluster", "pick_guard_near",
            "pick_behind_guard", "guard_useless"]
N8 = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


def _visit(t, ax, ay):
    return [(ax - dx, ay - dy) for dx, dy, bl, vi in footprint(t) if vi]


def _reach(g, z, starts, wall):
    """Tiles reachable (8-connected) from starts over open land, never entering wall."""
    S = g.size
    seen = set()
    q = deque()
    for p in starts:
        if p not in wall and p not in seen:
            seen.add(p)
            q.append(p)
    while q:
        x, y = q.popleft()
        for dx, dy in N8:
            n = (x + dx, y + dy)
            if n in seen or n in wall or not (0 <= n[0] < S and 0 <= n[1] < S):
                continue
            if g.blocked[z][n[1]][n[0]] or g.terrain[z][n[1]][n[0]] in (WATER, ROCK):
                continue
            seen.add(n)
            q.append(n)
    return seen


def measure(m):
    g = build_grid(m)
    S, L = g.size, g.levels
    tiles = m["terrain"]["tiles"]

    def road(x, y, z):
        return 0 <= x < S and 0 <= y < S and tiles[((z * S + y) * S + x) * 7 + 4]

    towns, mines, picks, mons = [], [], [], []
    for o in m["objects"]:
        t = m["templates"][o["template"]]
        ax, ay, z = o["pos"]
        if z >= L:
            continue
        c = category(t["id"])
        vis = _visit(t, ax, ay)
        if c == "monster":
            mons.append((ax, ay, z))
        elif not vis:
            continue
        elif c == "town":
            towns.append((vis[0], z))
        elif c == "mine" and t["id"] == 53 and t["subid"] in (0, 2):     # sawmill, ore pit
            mines.append((vis[0], z))
        elif c == "pickup":
            picks.append((vis[0], z))

    f = {}
    for name, objs in (("ent_road_town", towns), ("ent_road_mine", mines)):
        hit = n = 0
        for (vx, vy), z in objs:
            if not any(road(vx + dx, vy + dy, z) for dx in range(-4, 5) for dy in range(-4, 5)):
                continue
            n += 1
            hit += bool(road(vx, vy, z))
        f[name] = hit / n if n else None

    clu = [any(q != p and qz == z and max(abs(q[0] - p[0]), abs(q[1] - p[1])) <= 2
               for q, qz in picks) for p, z in picks]
    f["pick_cluster"] = sum(clu) / len(clu) if clu else None
    near = [any(mz == z and max(abs(mx - x), abs(my - y)) <= 2 for mx, my, mz in mons)
            for (x, y), z in picks]
    f["pick_guard_near"] = sum(near) / len(near) if near else None

    # reachability from every town's front tile, with and without monster zones of control
    behind = total = 0
    useless = guarding = 0
    for z in range(L):
        starts = [(vx, vy + 1) for (vx, vy), tz in towns if tz == z]
        zp = [p for p, pz in picks if pz == z]
        zm = [(mx, my) for mx, my, mz in mons if mz == z]
        if not starts or not zp:
            continue
        zoc = {(mx + dx, my + dy) for mx, my in zm for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        free = _reach(g, z, starts, set())
        guarded = _reach(g, z, starts, zoc)

        def touches(region, p):
            return any((p[0] + dx, p[1] + dy) in region for dx, dy in N8)

        for p in zp:
            if not touches(free, p):
                continue
            total += 1
            behind += not touches(guarded, p)
        for mx, my in zm:
            mine_p = [p for p in zp if max(abs(p[0] - mx), abs(p[1] - my)) <= 2 and touches(free, p)]
            if not mine_p:
                continue
            guarding += 1
            own = {(mx + dx, my + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
            without = _reach(g, z, starts, own)
            useless += all(touches(without, p) for p in mine_p)
    f["pick_behind_guard"] = behind / total if total else None
    f["guard_useless"] = useless / guarding if guarding else None
    return f


def _maps(paths):
    for p in paths:
        p = Path(p)
        yield from (sorted(p.glob("*.h3m")) if p.is_dir() else [p])


def _fmt(v):
    return "  -  " if v is None else f"{v:5.2f}"


def summary(rows):
    out = {}
    for k in FEATURES:
        vals = sorted(r[k] for r in rows if r.get(k) is not None)
        if vals:
            out[k] = (vals[len(vals) // 10], statistics.median(vals), vals[(9 * len(vals)) // 10])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("maps", nargs="*")
    ap.add_argument("--refs", type=int, default=0, help="also measure N random reference maps")
    a = ap.parse_args(argv)
    print(f"{'map':40s} " + " ".join(f"{k[:12]:>12s}" for k in FEATURES))
    rows = []
    for p in _maps(a.maps):
        f = measure(decode(load_bytes(p)))
        rows.append(f)
        print(f"{p.name[:40]:40s} " + " ".join(f"{_fmt(f[k]):>12s}" for k in FEATURES))
    if rows:
        print("ours p10/p50/p90: " + "  ".join(f"{k} {lo:.2f}/{md:.2f}/{hi:.2f}"
                                                for k, (lo, md, hi) in summary(rows).items()))
    if a.refs:
        refs = sorted((Path(__file__).resolve().parents[2] / "reference" / "maps").glob("*.h3m"))
        random.Random(1).shuffle(refs)
        rr = []
        for p in refs[:a.refs]:
            try:
                rr.append(measure(decode(load_bytes(p))))
            except Exception as e:  # noqa: BLE001 - a broken reference is skipped, not fatal
                print(f"skip {p.name}: {e}", file=sys.stderr)
        print(f"refs ({len(rr)}) p10/p50/p90: " + "  ".join(
            f"{k} {lo:.2f}/{md:.2f}/{hi:.2f}" for k, (lo, md, hi) in summary(rr).items()))


if __name__ == "__main__":
    main()
