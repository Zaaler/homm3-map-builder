"""Terrain and road sprite selection learned from reference maps (S9).

    python -m mapgen.tiles --build ../reference/maps      # writes mapgen/data/tiles.json

An .h3m tile is 7 bytes: terrain, view (sprite frame), river, river view, road, road view,
flags (bit0/1 terrain mirror x/y, bit2/3 river mirror, bit4/5 road mirror, bit6 coast).
Instead of hand-coding the H3 transition rules, we count, over all reference tiles, which
(view, mirror bits) the map editors chose for each terrain and each 8-neighbour pattern:

    terrain key  = (terrain, n0..n7) with n = 0 same terrain, 1 sand, 2 water, 3 rock,
                   4 dirt, 5 other land (neighbours outside the map count as "same")
    road key     = (road type, 4 bits: road on N, E, S, W)
    river key    = (river type, 4 bits: river on N, E, S, W)   (same idea; flag bits 2/3)

and pick from that empirical distribution when painting a generated map. Unseen patterns
fall back to coarser keys (same / different only), then to interior frames.
"""
import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
PATH = DATA / "tiles.json"
NB8 = ((-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0))
NB4 = ((0, -1), (1, 0), (0, 1), (-1, 0))
SAND, WATER, ROCK, DIRT = 1, 8, 9, 0


def nclass(t, u):
    if u == t:
        return 0
    return {SAND: 1, WATER: 2, ROCK: 3, DIRT: 4}.get(u, 5)


def terrain_key(ter, x, y, size):
    t = ter[y][x]
    k = []
    for dx, dy in NB8:
        nx, ny = x + dx, y + dy
        u = ter[ny][nx] if 0 <= nx < size and 0 <= ny < size else t
        k.append(nclass(t, u))
    return t, tuple(k)


def coarse(k):
    return tuple(0 if c == 0 else 1 for c in k)


def road_key(road, x, y, size):
    r = road[y][x]
    bits = 0
    for i, (dx, dy) in enumerate(NB4):
        nx, ny = x + dx, y + dy
        if 0 <= nx < size and 0 <= ny < size and road[ny][nx]:
            bits |= 1 << i
    return r, bits


def build(paths):
    from h3m import read_map
    fine = defaultdict(Counter)
    crs = defaultdict(Counter)
    roads = defaultdict(Counter)
    rivers = defaultdict(Counter)
    n = 0
    for p in paths:
        p = Path(p)
        for f in (sorted(p.rglob("*.h3m")) if p.is_dir() else [p]):
            m = read_map(f)
            size = m["header"]["size"]
            levels = 2 if m["header"]["underground"] else 1
            tiles = m["terrain"]["tiles"]
            for z in range(levels):
                base = z * size * size * 7
                ter = [[tiles[base + (y * size + x) * 7] for x in range(size)] for y in range(size)]
                road = [[tiles[base + (y * size + x) * 7 + 4] for x in range(size)] for y in range(size)]
                river = [[tiles[base + (y * size + x) * 7 + 2] for x in range(size)] for y in range(size)]
                for y in range(size):
                    for x in range(size):
                        i = base + (y * size + x) * 7
                        view, flags = tiles[i + 1], tiles[i + 6]
                        t, k = terrain_key(ter, x, y, size)
                        val = f"{view}:{flags & 0x43}"
                        fine[f"{t}:{''.join(map(str, k))}"][val] += 1
                        crs[f"{t}:{''.join(map(str, coarse(k)))}"][val] += 1
                        if road[y][x]:
                            r, bits = road_key(road, x, y, size)
                            roads[f"{r}:{bits}"][f"{tiles[i + 5]}:{flags & 0x30}"] += 1
                        if river[y][x]:
                            r, bits = road_key(river, x, y, size)
                            rivers[f"{r}:{bits}"][f"{tiles[i + 3]}:{flags & 0x0C}"] += 1
            n += 1
    out = {"maps": n,
           "fine": {k: dict(v.most_common(12)) for k, v in fine.items()},
           "coarse": {k: dict(v.most_common(12)) for k, v in crs.items()},
           "road": {k: dict(v.most_common(6)) for k, v in roads.items()},
           "river": {k: dict(v.most_common(6)) for k, v in rivers.items()}}
    DATA.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(out, separators=(",", ":")))
    print(n, "maps;", len(out["fine"]), "fine keys,", len(out["coarse"]), "coarse keys,",
          len(out["road"]), "road keys ->", PATH)


@lru_cache(None)
def table():
    return json.loads(PATH.read_text())


def _pick(dist, rng):
    items = list(dist.items())
    tot = sum(v for _, v in items)
    r = rng.random() * tot
    for k, v in items:
        r -= v
        if r <= 0:
            break
    view, flags = k.split(":")
    return int(view), int(flags)


def paint(ter, size, rng: random.Random):
    """Return [[(view, flag bits)]] for a terrain grid (one level)."""
    T = table()
    out = [[None] * size for _ in range(size)]
    misses = 0
    for y in range(size):
        for x in range(size):
            t, k = terrain_key(ter, x, y, size)
            d = T["fine"].get(f"{t}:{''.join(map(str, k))}")
            if d is None:
                misses += 1
                d = T["coarse"].get(f"{t}:{''.join(map(str, coarse(k)))}") or T["coarse"].get(f"{t}:00000000")
            out[y][x] = _pick(d, rng)
    return out, misses


def paint_roads(road, size, rng):
    T = table()
    out = [[(0, 0)] * size for _ in range(size)]
    for y in range(size):
        for x in range(size):
            if road[y][x]:
                r, bits = road_key(road, x, y, size)
                d = T["road"].get(f"{r}:{bits}")
                if d is None:
                    d = max((v for k, v in T["road"].items() if k.startswith(f"{r}:")), key=lambda v: sum(v.values()))
                out[y][x] = _pick(d, rng)
    return out


def paint_rivers(river, size, rng):
    """[[(view, flag bits)]] for a river grid (one level); 0 = no river."""
    T = table()
    out = [[(0, 0)] * size for _ in range(size)]
    for y in range(size):
        for x in range(size):
            if river[y][x]:
                r, bits = road_key(river, x, y, size)
                d = T["river"].get(f"{r}:{bits}")
                if d is None:
                    d = max((v for k, v in T["river"].items() if k.startswith(f"{r}:")), key=lambda v: sum(v.values()))
                out[y][x] = _pick(d, rng)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", nargs="+")
    a = ap.parse_args(argv)
    if a.build:
        build(a.build)
    return 0


if __name__ == "__main__":
    sys.exit(main())
