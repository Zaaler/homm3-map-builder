"""Scenario-style geography for the generator (scenario-design S3).

Runs after the zones are shaped and the guarded passages are carved, before any object is
placed. Reference targets (design_gap over 349 maps, brain H6):

  * surface water: median 23-24% of the surface, 68% of maps above 10%. Water collects at the
    map edge and along zone borders, so seas and coasts become natural barriers;
  * underground: median 58% rock. Caves are carved around each cave zone's core, and
    everything else is rock;
  * terrain patches: 2.5-4 per 1000 land tiles. Each zone gets secondary terrain blobs;
  * rivers: about 2% of land. Rivers run inside a zone, from its border (the hills) to water.

Every function keeps the passage corridors (w.reserved) and zone cores open, so the
zone graph stays connected without boats.
"""
import math
from collections import deque

from .grid import WATER, ROCK, SNOW, SWAMP, LAVA, SUBTERRANEAN, TERRAIN_NAMES

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
RIVER_CLEAR, RIVER_ICY, RIVER_MUDDY, RIVER_LAVA = 1, 2, 3, 4


def _noise(S, rng, cell, amp):
    from .generate import value_noise
    return value_noise(S, rng, cell=cell, amp=amp)


def _dist_field(S, sources, passable):
    """4-connected BFS distance from sources over tiles where passable(x, y)."""
    d = [[None] * S for _ in range(S)]
    q = deque()
    for x, y in sources:
        d[y][x] = 0
        q.append((x, y))
    while q:
        x, y = q.popleft()
        for dx, dy in NB4:
            nx, ny = x + dx, y + dy
            if 0 <= nx < S and 0 <= ny < S and d[ny][nx] is None and passable(nx, ny):
                d[ny][nx] = d[y][x] + 1
                q.append((nx, ny))
    return d


def zone_hubs(w, z):
    """Core tile of every zone on level z (town entrance if the zone has a town, else centroid)."""
    from .generate import centroid
    hubs = {}
    for zone, ts in w.zone_tiles.items():
        if not ts or ts[0][2] != z:
            continue
        cx, cy = centroid(w, zone)
        hubs[zone] = (int(round(cx)), int(round(cy)))
    return hubs


def _core_radius(w, zone):
    area = len(w.zone_tiles[zone])
    return max(5.0, 0.42 * math.sqrt(area / math.pi))


def _protected(w, z, x, y, extra=1):
    """Corridors and the tiles right next to them stay land."""
    for dy in range(-extra, extra + 1):
        for dx in range(-extra, extra + 1):
            nx, ny = x + dx, y + dy
            if w.inside(nx, ny) and w.reserved[z][ny][nx]:
                return True
    return False


def _keep_connected(w, z, hubs, fill):
    """Land tiles of a zone that its hub cannot reach (4-connected) become `fill`."""
    S = w.S
    for zone, (hx, hy) in hubs.items():
        ok = lambda x, y, zone=zone: (w.zone[z][y][x] == zone and w.terrain[z][y][x] not in (WATER, ROCK))
        if not ok(hx, hy):
            continue
        d = _dist_field(S, [(hx, hy)], ok)
        for (x, y, _) in w.zone_tiles[zone]:
            if w.terrain[z][y][x] not in (WATER, ROCK) and d[y][x] is None and not w.reserved[z][y][x]:
                w.terrain[z][y][x] = fill


# ------------------------------------------------------------------------------ surface water
COAST_ROUGH = (0.18, 0.14)   # per pass, per shore tile: P(erode a 2x2 block), P(add a 2x2 block)


def open_water(w, z):
    """Morphological opening of the sea (3x3): water strips narrower than 3 tiles become land.

    Thin slivers (often one tile along the map edge) make long straight coasts that no
    hand-made map has (map-refinement-visual S4). Tiles outside the map count as water.
    """
    S = w.S
    wet = [[w.terrain[z][y][x] == WATER for x in range(S)] for y in range(S)]

    def is_wet(x, y):
        return not (0 <= x < S and 0 <= y < S) or wet[y][x]
    core = [[wet[y][x] and all(is_wet(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
             for x in range(S)] for y in range(S)]
    for y in range(S):
        for x in range(S):
            if wet[y][x] and not any(0 <= x + dx < S and 0 <= y + dy < S and core[y + dy][x + dx]
                                     for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                w.terrain[z][y][x] = w.zone_terrain[w.zone[z][y][x]]


def roughen_coast(w, z, rng, hubs, radius, passes=5):
    """Zigzag along the shore (map-refinement-visual S4): hand-drawn coasts rarely run straight
    for 6 tiles. Works in 2x2 blocks, because smooth_terrain erases 1-tile bumps (the tile set
    cannot draw them). Zone cores, corridors and reserved tiles are never flooded."""
    S = w.S

    def floodable(x, y):
        if w.terrain[z][y][x] == WATER:
            return True
        if w.reserved[z][y][x] or _protected(w, z, x, y, 2):
            return False
        zone = w.zone[z][y][x]
        hx, hy = hubs.get(zone, (x, y))
        return math.hypot(x - hx, y - hy) / radius.get(zone, 8) >= 1.0

    for _ in range(passes):
        flips = {}
        for y in range(1, S - 1):
            for x in range(1, S - 1):
                wet = w.terrain[z][y][x] == WATER
                nb = sum(1 for dx, dy in NB4 if (w.terrain[z][y + dy][x + dx] == WATER) != wet)
                if not nb or rng.random() >= COAST_ROUGH[1 if wet else 0] * nb / 2:
                    continue
                ox, oy = x - rng.randint(0, 1), y - rng.randint(0, 1)
                block = [(ox + a, oy + b) for a in (0, 1) for b in (0, 1)]
                if not all(0 < bx < S - 1 and 0 < by < S - 1 for bx, by in block):
                    continue
                if wet:                                    # accretion: the block becomes land
                    for bx, by in block:
                        if w.terrain[z][by][bx] == WATER:
                            flips[(bx, by)] = w.zone_terrain[w.zone[z][by][bx]]
                elif all(floodable(bx, by) for bx, by in block):   # erosion: the block becomes sea
                    for bx, by in block:
                        flips[(bx, by)] = WATER
        for (x, y), t in flips.items():
            w.terrain[z][y][x] = t


COAST_WARP = 0.07          # edge-distance warp, as a share of the map size


def add_sea(w, rng, share):
    """Turn `share` of the surface into water, preferring map edges and zone borders."""
    if share < 0.02:
        return 0
    S = w.S
    z = 0
    hubs = zone_hubs(w, z)
    radius = {zone: _core_radius(w, zone) for zone in hubs}
    low = _noise(S, rng, cell=max(10, S // 5), amp=1.0)
    mid = _noise(S, rng, cell=7, amp=0.35)
    # map-refinement-visual: the distance to the map edge is warped by noise and fine noise roughens
    # the coast, so coastlines do not run straight and parallel to the map border
    warp = _noise(S, rng, cell=max(6, S // 9), amp=1.0)
    fine = _noise(S, rng, cell=3, amp=0.25)
    border_d = _dist_field(S, [(x, y) for y in range(S) for x in range(S) if w.border[z][y][x]],
                           lambda x, y: True)
    cand = []
    for y in range(S):
        for x in range(S):
            if w.reserved[z][y][x] or _protected(w, z, x, y, 2):
                continue
            zone = w.zone[z][y][x]
            hx, hy = hubs.get(zone, (x, y))
            core = math.hypot(x - hx, y - hy) / radius.get(zone, 8)
            if core < 1.0:
                continue                     # the zone's heart stays land
            edge = min(x, y, S - 1 - x, S - 1 - y) / S + COAST_WARP * warp[y][x]   # ~0 at the map edge
            score = (low[y][x] + mid[y][x] + fine[y][x] + 2.2 * edge + 0.10 * (border_d[y][x] or 0)
                     - 0.35 * min(core, 3.0))
            cand.append((score, x, y))
    cand.sort()
    want = int(share * S * S)
    made = 0
    for _, x, y in cand[:want]:
        w.terrain[z][y][x] = WATER
        made += 1
    open_water(w, z)
    roughen_coast(w, z, rng, hubs, radius)
    from .generate import smooth_terrain
    smooth_terrain(w, z)
    for y in range(S):
        for x in range(S):
            if w.terrain[z][y][x] == WATER and w.reserved[z][y][x]:
                w.terrain[z][y][x] = w.zone_terrain[w.zone[z][y][x]]
    _keep_connected(w, z, hubs, WATER)
    smooth_terrain(w, z)
    for y in range(S):
        for x in range(S):
            if w.terrain[z][y][x] == WATER and w.reserved[z][y][x]:
                w.terrain[z][y][x] = w.zone_terrain[w.zone[z][y][x]]
    return made


# ------------------------------------------------------------------------------ underground
def carve_caves(w, rng, rock_share):
    """Underground: rock everywhere except a noisy cave around each zone core and the corridors."""
    if w.levels < 2:
        return 0
    S = w.S
    z = 1
    hubs = zone_hubs(w, z)
    warp = _noise(S, rng, cell=8, amp=1.0)
    warp2 = _noise(S, rng, cell=max(10, S // 6), amp=1.0)
    score = []
    for y in range(S):
        for x in range(S):
            zone = w.zone[z][y][x]
            hx, hy = hubs[zone]
            r = math.hypot(x - hx, y - hy) / (math.sqrt(len(w.zone_tiles[zone]) / math.pi) or 1)
            score.append((r + 0.22 * warp[y][x] + 0.30 * warp2[y][x] + (0.25 if w.border[z][y][x] else 0), x, y))
    score.sort(reverse=True)
    want = int(rock_share * S * S)
    made = 0
    for _, x, y in score:
        if made >= want:
            break
        if w.reserved[z][y][x] or _protected(w, z, x, y, 1):
            continue
        w.terrain[z][y][x] = ROCK
        made += 1
    # corridors must reach their cave: dig the shortest way through rock
    for zone, (hx, hy) in hubs.items():
        w.terrain[z][hy][hx] = w.zone_terrain[zone]
    for (za, zb, ta, tb, g, lz) in w.passages:
        if lz != z:
            continue
        for zone, t in ((za, ta), (zb, tb)):
            _dig(w, z, t, hubs[zone], zone)
    from .generate import smooth_terrain
    smooth_terrain(w, z)
    for y in range(S):
        for x in range(S):
            if w.terrain[z][y][x] == ROCK and w.reserved[z][y][x]:
                w.terrain[z][y][x] = w.zone_terrain[w.zone[z][y][x]]
    _keep_connected(w, z, hubs, ROCK)
    return sum(1 for y in range(S) for x in range(S) if w.terrain[z][y][x] == ROCK)


def _dig(w, z, start, goal, zone):
    """Open a 2-wide path of zone terrain from start to goal (4-connected, inside the zone)."""
    S = w.S
    prev = {start: None}
    q = deque([start])
    while q:
        p = q.popleft()
        if p == goal:
            break
        for dx, dy in NB4:
            n = (p[0] + dx, p[1] + dy)
            if (0 < n[0] < S - 1 and 0 < n[1] < S - 1 and n not in prev
                    and (w.zone[z][n[1]][n[0]] == zone or w.reserved[z][n[1]][n[0]])):
                prev[n] = p
                q.append(n)
    if goal not in prev:
        return
    p = goal
    while p is not None:
        for dx, dy in ((0, 0), (1, 0), (0, 1)):
            x, y = p[0] + dx, p[1] + dy
            if w.inside(x, y) and w.terrain[z][y][x] == ROCK and w.zone[z][y][x] == zone:
                w.terrain[z][y][x] = w.zone_terrain[zone]
        p = prev[p]


# ------------------------------------------------------------------------------ terrain patches
def add_patches(w, rng, weights, per_tiles=650):
    """Secondary terrain blobs inside each zone, away from its hub and the corridors."""
    S = w.S
    made = 0
    for z in range(w.levels):
        hubs = zone_hubs(w, z)
        for zone, (hx, hy) in hubs.items():
            base = w.zone_terrain[zone]
            tiles = [(x, y) for (x, y, _) in w.zone_tiles[zone]
                     if w.terrain[z][y][x] == base and not w.border[z][y][x]
                     and math.hypot(x - hx, y - hy) > 6 and not _protected(w, z, x, y, 1)]
            if not tiles:
                continue
            n = int(len(w.zone_tiles[zone]) / per_tiles + rng.random())    # ~1 per per_tiles tiles
            if z == 1:
                pool = {t: 1.0 for t in (0, 5, 7, 4, 1) if t != base}
            else:
                pool = {t: v for t, v in weights.items() if t != base}
            ks = list(pool)
            for _ in range(n):
                ter = rng.choices(ks, [pool[k] for k in ks])[0]
                sx, sy = rng.choice(tiles)
                size = rng.randint(25, 70)
                q, seen = [(sx, sy)], {(sx, sy)}
                while q and size > 0:
                    x, y = q.pop(rng.randrange(len(q)))
                    if w.terrain[z][y][x] != base:
                        continue
                    w.terrain[z][y][x] = ter
                    size -= 1
                    for dx, dy in NB4:
                        nx, ny = x + dx, y + dy
                        if (w.inside(nx, ny) and (nx, ny) not in seen and w.zone[z][ny][nx] == zone
                                and math.hypot(nx - hx, ny - hy) > 5):
                            seen.add((nx, ny))
                            q.append((nx, ny))
                made += 1
        from .generate import smooth_terrain
        smooth_terrain(w, z)
    return made


# ------------------------------------------------------------------------------ rivers
def river_type(ter):
    return {SNOW: RIVER_ICY, SWAMP: RIVER_MUDDY, LAVA: RIVER_LAVA}.get(ter, RIVER_CLEAR)


RIVER_WANDER, RIVER_RUN_FREE, RIVER_RUN_PENALTY, RIVER_BORDER_COST = 3.0, 3, 2.0, 2.0


def meander_path(w, z, src, goal, ok, noise):
    """Least-cost 4-connected path from src to a tile where goal(x, y) (map-refinement-visual S4).

    Cost per tile: 1 + smooth noise + a penalty past RIVER_RUN_FREE straight tiles + a cost for
    tiles next to a zone border, so rivers meander through the zone instead of hugging its wall.
    """
    import heapq
    lo = min(min(r) for r in noise)
    hi = max(max(r) for r in noise) - lo or 1
    start = (src, -1, 0)
    dist = {start: 0}
    prev = {start: None}
    pq = [(0, start)]
    while pq:
        d, st = heapq.heappop(pq)
        if d > dist[st]:
            continue
        p, pd, run = st
        if goal(*p):
            out = []
            while st is not None:
                out.append(st[0])
                st = prev[st]
            return out
        x, y = p
        for k, (dx, dy) in enumerate(NB4):
            nx, ny = x + dx, y + dy
            if not (w.inside(nx, ny) and ok(nx, ny)):
                continue
            nrun = min(run + 1, RIVER_RUN_FREE + 1) if k == pd else 1
            c = 1 + RIVER_WANDER * (noise[ny][nx] - lo) / hi
            if nrun > RIVER_RUN_FREE:
                c += RIVER_RUN_PENALTY
            if any(w.inside(nx + ex, ny + ey) and w.border[z][ny + ey][nx + ex] for ex, ey in NB4):
                c += RIVER_BORDER_COST
            ns = ((nx, ny), k, nrun)
            if d + c < dist.get(ns, 1 << 30):
                dist[ns] = d + c
                prev[ns] = st
                heapq.heappush(pq, (d + c, ns))
    return None


def add_rivers(w, rng, share=0.02):
    """Rivers from a zone's border (its hills) to the nearest water of the same zone.

    River tiles are reserved (they stay open: no obstacles or objects on them) and never touch
    a border tile, so they cannot open a gap in a zone wall.
    """
    S = w.S
    z = 0
    w.river = [[[0] * S for _ in range(S)] for _ in range(w.levels)]
    land = sum(1 for y in range(S) for x in range(S) if w.terrain[z][y][x] not in (WATER, ROCK))
    want = int(share * land)
    hubs = zone_hubs(w, z)
    zones = list(hubs)
    rng.shuffle(zones)
    noise = _noise(S, rng, cell=4, amp=1.0)
    made, tries = 0, 0
    while made < want and tries < 6 * len(zones):
        zone = zones[tries % len(zones)]
        tries += 1
        hx, hy = hubs[zone]

        def ok(x, y, zone=zone):
            return (w.zone[z][y][x] == zone and not w.border[z][y][x]
                    and w.terrain[z][y][x] not in (WATER, ROCK, SUBTERRANEAN)
                    and math.hypot(x - hx, y - hy) > 4 and not w.reserved[z][y][x]
                    and w.river[z][y][x] == 0)
        # sources: tiles next to the zone border
        src = [(x, y) for (x, y, _) in w.zone_tiles[zone] if ok(x, y)
               and any(w.inside(x + dx, y + dy) and w.border[z][y + dy][x + dx] for dx, dy in NB4)]
        if not src:
            continue
        sx, sy = rng.choice(src)

        # goal: water touching the zone (river mouth), at least 8 tiles from the source
        def goal(x, y, sx=sx, sy=sy):
            return (any(w.inside(x + dx, y + dy) and w.terrain[z][y + dy][x + dx] == WATER for dx, dy in NB4)
                    and abs(x - sx) + abs(y - sy) >= 8)
        path = meander_path(w, z, (sx, sy), goal, ok, noise)
        if path is None:
            continue
        if len(path) > max(45, S // 2):
            continue
        for (x, y) in path:
            w.river[z][y][x] = river_type(w.terrain[z][y][x])
            w.reserved[z][y][x] = True
        made += len(path)
    return made


def terrain_weights(profile, surface_terrains):
    weights = {}
    for name, v in (profile.get("terrain_mix") or {}).items():
        if name in TERRAIN_NAMES:
            t = TERRAIN_NAMES.index(name)
            if t in surface_terrains:
                weights[t] = v
    for t in surface_terrains:
        weights[t] = weights.get(t, 0) + 0.03
    return weights


__all__ = ["add_sea", "carve_caves", "add_patches", "add_rivers", "terrain_weights"]
