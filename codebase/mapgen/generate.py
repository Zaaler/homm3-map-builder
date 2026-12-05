"""HotA 1.8 (.h3m, subrev 9) random map generator (S9-S11).

    python -m mapgen.generate --out map.h3m [--size 72] [--players 2] [--underground]
                              [--seed 1] [--from <map|folder|list.txt>] [--factions cove,factory]

Pipeline (each stage is a function below):
  1. zone graph   - player start zones on a ring, treasure zones between them, a rich centre
                    zone; the same graph per level, levels joined by subterranean gates.
                    The graph is a mapgen.template TemplateMap, so it can also be written
                    out as an .h3t (--template-out).
  2. zone shapes  - noisy weighted Voronoi; border tiles between zones become walls.
  3. passages     - one gap per connection, guarded by a monster sized by connection value.
  4. terrain      - start zones get the native terrain of their town; others are drawn from
                    the preference profile; smoothed; sprites from mapgen.tiles.
  5. objects      - towns, mines, treasure, guards from the object library (mapgen.library),
                    with a reserved approach tile below every visitable tile.
  6. roads        - BFS paths town -> passages, painted with mapgen.tiles road sprites.
  7. obstacles    - fill walls first (big to small), then interior up to the target share;
                    reserved paths are never blocked.
  8. encode       - header from library defaults, written as HotA subrev 9.
Every map is checked by mapgen.validate and mapgen.metrics before it is reported OK.
"""
import argparse
import copy
import json
import math
import random
import sys
from collections import deque
from pathlib import Path

from h3m import write_map, encode, decode
from . import library as L
from . import tiles as TL
from .grid import footprint, WATER, ROCK, TERRAIN_NAMES
from . import geography as GEO
from . import objmix as OM
from . import scenario as SC
from .strength import creatures
from .template import Pack, TemplateMap, Zone, Connection, render as render_template

SIZES = (36, 72, 108, 144, 180, 216, 252)
FACTIONS = ["castle", "rampart", "tower", "inferno", "necropolis", "dungeon", "stronghold",
            "fortress", "conflux", "cove", "factory", "bulwark"]
NATIVE = {"castle": 2, "rampart": 2, "tower": 3, "inferno": 7, "necropolis": 0, "dungeon": 6,
          "stronghold": 5, "fortress": 4, "conflux": 2, "cove": 4, "factory": 11, "bulwark": 3}
# most players a size can hold with this layout (zones need room for towns + treasure)
# measured capacity of the zone pipeline (H5); references reach 8 players even at S
MAX_PLAYERS = {36: 3, 72: 8, 108: 8, 144: 8, 180: 8, 216: 8, 252: 8}
MAX_PLAYERS_S_UNDERGROUND = 3
# S3 geography defaults = reference medians (design_gap, H6)
DEFAULT_WATER, MAX_WATER, DEFAULT_UG_ROCK, RIVER_SHARE = 0.22, 0.45, 0.55, 0.02
ROAD_NET_ZONES = 3              # zones per regional road net (H7)
# S6 object mix: reference medians (design_gap over 349 maps; visitable density from H10 of hota-mapgen)
VISITABLE_PER_TILE = 0.092
MIX_SHARE = {"pickup": 0.56, "utility": 0.20, "dwelling": 0.035, "bank": 0.028}
TWO_WAY = 45
SURFACE_TERRAINS = [0, 1, 2, 3, 4, 5, 7, 10, 11]          # no water/rock/subterranean
UNDER_TERRAINS = [6, 6, 6, 0, 7, 5]                        # underground mostly subterranean

TOWN, MINE, MONSTER, GATE = 98, 53, 54, 103
RESOURCE, CHEST, CAMPFIRE = 79, 101, 12
ART_TREASURE, ART_MINOR, ART_MAJOR, ART_RELIC = 66, 67, 68, 69
WOOD, MERCURY, ORE, SULFUR, CRYSTAL, GEMS, GOLD = range(7)
MINE_VALUE = {WOOD: 1500, ORE: 1500, MERCURY: 3500, SULFUR: 3500, CRYSTAL: 3500, GEMS: 3500, GOLD: 7000}

class GenError(Exception):
    pass


# ======================================================================= settings
class Settings:
    def __init__(self, size=72, players=2, underground=False, seed=1, profile=None, factions=None,
                 name=None, water=None, allies=None):
        if size not in SIZES:
            raise GenError(f"size must be one of {SIZES}")
        if allies:                      # explicit AI team sizes fix the player count
            players = 2 + sum(allies)
        cap = MAX_PLAYERS_S_UNDERGROUND if (size == 36 and underground) else MAX_PLAYERS[size]
        if not 2 <= players <= cap:
            raise GenError(f"players must be 2..{cap} for size {size}{' with underground' if underground else ''}")
        self.size, self.players, self.underground, self.seed = size, players, underground, seed
        self.profile = profile or {}
        self.factions = factions
        self.name = name or f"mapgen {size} {players}p s{seed}"
        self.levels = 2 if underground else 1
        self.water = water          # None = take the profile's water share
        # allies: None = free-for-all; [] = humans pair + random AI split; [a, b, ..] = AI team sizes
        self.team_of = None
        if allies is not None:
            self.team_of = assign_teams(players, allies, random.Random(seed * 7919 + 1))


def parse_allies(spec):
    """'2:6' / '2:3,2,1' / '6' / '1,1,1' / 'random' -> list of AI team sizes ([] = random split)."""
    if spec in (None, "", "random"):
        return []
    if ":" in spec:
        humans, spec = spec.split(":", 1)
        if humans.strip() != "2":
            raise GenError("the human team is always 2 players (e.g. --allies 2:6)")
    try:
        sizes = [int(v) for v in spec.split(",") if v.strip()]
    except ValueError:
        raise GenError(f"bad --allies value {spec!r}; use e.g. 2:6, 2:1,1,1,1,1,1 or 2:3,2,1")
    if not sizes or min(sizes) < 1:
        raise GenError("AI team sizes must be >= 1")
    return sizes


def assign_teams(players, ai_teams, rng):
    """team_of[player] for players 0..players-1. Team 0 = the two humans.

    Ring positions are random relative to teams: in the allied references an ally is no
    more likely than chance to be a player's nearest neighbour (H5).
    """
    n_ai = players - 2
    if n_ai < 1:
        raise GenError("--allies needs at least 3 players (2 humans + AI)")
    if not ai_teams:                       # random split of the AI players
        ai_teams, left = [], n_ai
        while left:
            k = rng.randint(1, left)
            ai_teams.append(k)
            left -= k
    if sum(ai_teams) != n_ai:
        raise GenError(f"AI team sizes {ai_teams} do not add up to {n_ai} AI players")
    teams = [0, 0] + [t + 1 for t, k in enumerate(ai_teams) for _ in range(k)]
    rng.shuffle(teams)
    return teams


# ======================================================================= 1. zone graph
def zone_graph(st: Settings, rng):
    """Return (TemplateMap, layout) where layout maps zone id -> (level, cx, cy, weight)."""
    S, P = st.size, st.players
    code = (S // 36) ** 2 * st.levels          # template size code: S=1, M=4 ... G=49, x2 underground
    tm = TemplateMap(st.name, code, code)
    layout = {}
    rot = rng.random() * 2 * math.pi
    c = S / 2
    rs = 0.36 * S
    zid = 1
    starts, treasures = [], []
    for i in range(P):
        a = rot + 2 * math.pi * i / P
        layout[zid] = (0, c + rs * math.cos(a), c + rs * math.sin(a), 1.0)
        tm.zones.append(Zone(zid, "human", 20, owner=i + 1, player_castles=1, monsters="weak",
                             mines={"Wood": 1, "Ore": 1}, terrain_match_town=True,
                             treasure=[(500, 3000, 9), (3000, 6000, 6)]))
        starts.append(zid)
        zid += 1
    for i in range(P):
        a = rot + 2 * math.pi * (i + 0.5) / P
        r = 0.33 * S if P == 2 else (0.36 * S if P <= 4 else 0.30 * S)
        layout[zid] = (0, c + r * math.cos(a), c + r * math.sin(a), 0.8)
        tm.zones.append(Zone(zid, "treasure", 15, neutral_towns=1, monsters="avg",
                             mines={"Gold": 1, "Mercury": 1}, treasure=[(3000, 9000, 8), (9000, 15000, 3)]))
        treasures.append(zid)
        zid += 1
    centre = zid
    layout[centre] = (0, c, c, 0.6 if P == 2 else (0.75 if P <= 4 else 1.1))
    tm.zones.append(Zone(centre, "treasure", 15, neutral_castles=1, monsters="strong",
                         mines={"Gold": 1, "Crystal": 1, "Gems": 1, "Sulfur": 1},
                         treasure=[(9000, 20000, 6), (20000, 30000, 2)]))
    zid += 1
    for i in range(P):
        tm.connections.append(Connection(starts[i], treasures[i], 6000))
        tm.connections.append(Connection(starts[i], treasures[i - 1], 6000))
        tm.connections.append(Connection(treasures[i], centre, 20000))
    if st.underground:
        # mirrored underground: one cave zone per player under its start + a cave centre
        under = []
        for i in range(P):
            a = rot + 2 * math.pi * (i + 0.5) / P
            layout[zid] = (1, c + 0.33 * S * math.cos(a), c + 0.33 * S * math.sin(a), 1.0)
            tm.zones.append(Zone(zid, "treasure", 15, neutral_towns=1, monsters="avg",
                                 mines={"Sulfur": 1, "Gems": 1}, treasure=[(3000, 9000, 8), (9000, 15000, 3)]))
            under.append(zid)
            zid += 1
        ucentre = zid
        layout[ucentre] = (1, c, c, 0.7)
        tm.zones.append(Zone(ucentre, "treasure", 15, monsters="strong", mines={"Gold": 1},
                             treasure=[(9000, 20000, 6), (20000, 30000, 2)]))
        zid += 1
        for i in range(P):
            tm.connections.append(Connection(under[i], ucentre, 15000))
            tm.connections.append(Connection(treasures[i], under[i], 9000, type="underground"))
    return tm, layout


# ======================================================================= 2. zone shapes
def value_noise(size, rng, cell=9, amp=4.0):
    n = size // cell + 2
    g = [[rng.uniform(-amp, amp) for _ in range(n + 1)] for _ in range(n + 1)]
    out = [[0.0] * size for _ in range(size)]
    for y in range(size):
        gy, fy = divmod(y / cell, 1)
        gy = int(gy)
        fy = fy * fy * (3 - 2 * fy)          # smoothstep: no straight ridges along the grid lines
        for x in range(size):
            gx, fx = divmod(x / cell, 1)
            gx = int(gx)
            fx = fx * fx * (3 - 2 * fx)
            a = g[gy][gx] * (1 - fx) + g[gy][gx + 1] * fx
            b = g[gy + 1][gx] * (1 - fx) + g[gy + 1][gx + 1] * fx
            out[y][x] = a * (1 - fy) + b * fy
    return out


class World:
    def __init__(self, st):
        S, Lv = st.size, st.levels
        self.st = st
        self.S, self.levels = S, Lv
        self.zone = [[[0] * S for _ in range(S)] for _ in range(Lv)]
        self.border = [[[False] * S for _ in range(S)] for _ in range(Lv)]
        self.terrain = [[[2] * S for _ in range(S)] for _ in range(Lv)]
        self.occ = [[[-1] * S for _ in range(S)] for _ in range(Lv)]      # object index / -2 obstacle
        self.reserved = [[[False] * S for _ in range(S)] for _ in range(Lv)]
        self.keepout = [[[False] * S for _ in range(S)] for _ in range(Lv)]
        self.road = [[[0] * S for _ in range(S)] for _ in range(Lv)]
        self.objects = []        # (tid, sub, template, (x,y,z), body)
        self.zone_tiles = {}
        self.towns = {}          # zone id -> (object index, entrance tile)
        self.passages = []       # (zone_a, zone_b, tile_a, tile_b, guard tile, value)

    def inside(self, x, y):
        return 0 <= x < self.S and 0 <= y < self.S


def shape_zones(w: World, layout, rng):
    S = w.S
    for z in range(w.levels):
        noise = value_noise(S, rng)
        # low-frequency octave: bends zone borders into organic shapes (S3)
        low = value_noise(S, rng, cell=max(12, S // 5), amp=max(4.0, 0.05 * S))
        ids = [(zid, cx, cy, wt) for zid, (lv, cx, cy, wt) in layout.items() if lv == z]
        for y in range(S):
            for x in range(S):
                best, bz = 1e18, 0
                for zid, cx, cy, wt in ids:
                    d = math.hypot(x - cx, y - cy) / wt + noise[y][x] + low[y][x]
                    if d < best:
                        best, bz = d, zid
                w.zone[z][y][x] = bz
        # smooth zone ids (majority of 3x3) to remove slivers
        for _ in range(2):
            new = [row[:] for row in w.zone[z]]
            for y in range(1, S - 1):
                for x in range(1, S - 1):
                    cnt = {}
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            v = w.zone[z][y + dy][x + dx]
                            cnt[v] = cnt.get(v, 0) + 1
                    v, n = max(cnt.items(), key=lambda kv: kv[1])
                    if n >= 5:
                        new[y][x] = v
            w.zone[z] = new
        drop_enclaves(w, z, ids)
        for y in range(S):
            for x in range(S):
                me = w.zone[z][y][x]
                for dx, dy in TL.NB8:
                    nx, ny = x + dx, y + dy
                    if w.inside(nx, ny) and w.zone[z][ny][nx] != me:
                        w.border[z][y][x] = True
                        break
                if x == 0 or y == 0 or x == S - 1 or y == S - 1:
                    w.border[z][y][x] = True        # map edge acts as a wall too
                w.zone_tiles.setdefault(me, []).append((x, y, z))


def drop_enclaves(w, z, ids):
    """Each zone keeps only its largest 4-connected piece; other pieces join the neighbour
    zone they touch most."""
    S = w.S
    seen = [[False] * S for _ in range(S)]
    pieces = {}
    for y in range(S):
        for x in range(S):
            if seen[y][x]:
                continue
            zid = w.zone[z][y][x]
            comp, q = [], [(x, y)]
            seen[y][x] = True
            while q:
                cx, cy = q.pop()
                comp.append((cx, cy))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < S and 0 <= ny < S and not seen[ny][nx] and w.zone[z][ny][nx] == zid:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            pieces.setdefault(zid, []).append(comp)
    for zid, comps in pieces.items():
        comps.sort(key=len, reverse=True)
        for comp in comps[1:]:
            cnt = {}
            cs = set(comp)
            for (x, y) in comp:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < S and 0 <= ny < S and (nx, ny) not in cs:
                        v = w.zone[z][ny][nx]
                        cnt[v] = cnt.get(v, 0) + 1
            if cnt:
                to = max(cnt.items(), key=lambda kv: kv[1])[0]
                for (x, y) in comp:
                    w.zone[z][y][x] = to


# ======================================================================= 3. terrain
def assign_terrain(w: World, tm: TemplateMap, layout, town_faction, rng):
    prof = w.st.profile.get("terrain_mix") or {}
    weights = {}
    for name, v in prof.items():
        if name in TERRAIN_NAMES:
            t = TERRAIN_NAMES.index(name)
            if t in SURFACE_TERRAINS:
                weights[t] = v
    for t in SURFACE_TERRAINS:          # every terrain stays possible (HotA terrains included)
        weights[t] = weights.get(t, 0) + 0.03
    zt = {}
    for zn in tm.zones:
        lv = layout[zn.id][0]
        if zn.id in town_faction and lv == 0:
            zt[zn.id] = NATIVE[town_faction[zn.id]]
        elif lv == 1:
            zt[zn.id] = rng.choice(UNDER_TERRAINS)
        else:
            ks = list(weights)
            zt[zn.id] = rng.choices(ks, [weights[k] for k in ks])[0]
    w.zone_terrain = zt
    for z in range(w.levels):
        for y in range(w.S):
            for x in range(w.S):
                w.terrain[z][y][x] = zt[w.zone[z][y][x]]
        smooth_terrain(w, z)
    return zt


def smooth_terrain(w: World, z):
    """Remove terrain features that the H3 tile set cannot draw (1-tile spikes/strips)."""
    S = w.S
    for _ in range(4):
        changed = 0
        for y in range(S):
            for x in range(S):
                t = w.terrain[z][y][x]
                same = 0
                cnt = {}
                for dx, dy in TL.NB8:
                    nx, ny = x + dx, y + dy
                    u = w.terrain[z][ny][nx] if w.inside(nx, ny) else t
                    same += u == t
                    cnt[u] = cnt.get(u, 0) + 1
                # a tile must have a same-terrain neighbour on both axes to be drawable
                h = any(w.inside(x + d, y) and w.terrain[z][y][x + d] == t for d in (-1, 1)) or not (0 < x < S - 1)
                v = any(w.inside(x, y + d) and w.terrain[z][y + d][x] == t for d in (-1, 1)) or not (0 < y < S - 1)
                if same < 3 or not (h and v):
                    w.terrain[z][y][x] = max(cnt.items(), key=lambda kv: kv[1])[0]
                    changed += 1
        if not changed:
            break


# ======================================================================= placement core
def tmpl_tiles(t, ax, ay):
    blocked, visit = [], []
    for dx, dy, bl, vi in footprint(t):
        p = (ax - dx, ay - dy)
        if vi:
            visit.append(p)
        elif bl:
            blocked.append(p)
    return blocked, visit


def can_place(w: World, t, ax, ay, z, zone=None, interior=True, spacing=True):
    blocked, visit = tmpl_tiles(t, ax, ay)
    approach = []
    for (x, y) in blocked + visit:
        if not w.inside(x, y) or w.occ[z][y][x] != -1 or w.reserved[z][y][x]:
            return None
        if w.terrain[z][y][x] in (WATER, ROCK):
            return None
        if zone is not None and w.zone[z][y][x] != zone:
            return None
        if interior and w.border[z][y][x]:
            return None
        if spacing and w.keepout[z][y][x]:
            return None
    for (x, y) in visit:
        a = (x, y + 1)
        if a in blocked or a in visit:
            return None
        if not w.inside(*a) or w.occ[z][a[1]][a[0]] != -1 or w.border[z][a[1]][a[0]]:
            return None
        if w.terrain[z][a[1]][a[0]] in (WATER, ROCK):
            return None
        approach.append(a)
    return blocked, visit, approach


def put(w: World, tid, sub, t, ax, ay, z, body, fit, keep=1):
    blocked, visit, approach = fit
    idx = len(w.objects)
    w.objects.append((tid, sub, t, (ax, ay, z), body))
    for (x, y) in blocked + visit:
        w.occ[z][y][x] = idx
    for (x, y) in approach:
        w.reserved[z][y][x] = True
    for (x, y) in blocked + visit + approach:
        for dy in range(-keep, keep + 1):
            for dx in range(-keep, keep + 1):
                if w.inside(x + dx, y + dy):
                    w.keepout[z][y + dy][x + dx] = True
    return idx


def pick_template(tid, sub, terrain=None, rng=None):
    ts = L.templates_for(tid, sub)
    if not ts:
        raise GenError(f"no template for object {tid}:{sub}")
    if terrain is not None:
        native = [r for r in ts if r[2].get(terrain)]
        allowed = [r for r in ts if r[0]["terrain_allowed"] >> terrain & 1]
        ts = native or allowed or ts
    if rng is None:
        return max(ts, key=lambda r: r[1])[0]
    return rng.choices([r[0] for r in ts], [r[1] for r in ts])[0]


def place_near(w, tid, sub, body, z, zone, target, rng, rmin=0, rmax=999, keep=1, tmpl=None):
    """Place an object in zone as close as possible to distance band [rmin, rmax] from target."""
    tiles = [p for p in w.zone_tiles.get(zone, []) if p[2] == z]
    tx, ty = target
    cand = []
    for (x, y, _) in tiles:
        d = math.hypot(x - tx, y - ty)
        if rmin <= d <= rmax:
            cand.append((abs(d - (rmin + rmax) / 2 if rmax < 999 else d) + rng.random() * 2, x, y))
    cand.sort()
    for _, x, y in cand:
        t = tmpl or pick_template(tid, sub, w.terrain[z][y][x])
        fit = can_place(w, t, x, y, z, zone)
        if fit:
            return put(w, tid, sub, t, x, y, z, body, fit, keep)
    return None


# ======================================================================= bodies
_uid = [1000]


def uid():
    _uid[0] += 1
    return _uid[0]


def town_body(owner):
    b = L.sample(TOWN, 0)
    b["identifier"] = uid()
    b["owner"] = owner
    b["has_name"] = 0
    b.pop("name", None)
    b["has_army"] = 0
    b.pop("army", None)
    b["formation"] = 0
    b["custom_buildings"] = 0
    b.pop("built", None)
    b.pop("forbidden", None)
    b["has_fort"] = 1
    b["obligatory_spells"] = bytes(len(b["obligatory_spells"]))
    b["possible_spells"] = bytes(len(b["possible_spells"]))     # bit set = banned; none banned
    b["events"] = []
    b["events#"] = 0
    b["alignment"] = 255
    for s in b.get("special_buildings", []):
        s["state"] = 0
    return b


def monster_body(count):
    b = L.sample(MONSTER, 1)
    b["identifier"] = uid()
    b["count"] = count
    b["character"] = 2          # aggressive-ish default; HotA "aggression" -1 = use character
    b["has_message"] = 0
    for k in ("message", "resources", "art"):
        b.pop(k, None)
    b["never_flees"] = 0
    b["no_grow"] = 0
    b["aggression"] = -1
    b["join_only_money"] = 0
    b["join_percent"] = 100
    b["upgraded_stack"] = -1
    b["stacks_count"] = -1
    b["size_by_value"] = 0
    b["target_value"] = 0
    return b


def simple_body(tid, sub):
    b = L.sample(tid, sub)
    if "mg" in b:
        b["mg"] = {"has_message": 0}
    if "owner" in b:
        b["owner"] = 255
    if "amount" in b:
        b["amount"] = 0
    return b


# ======================================================================= guards
_mon_cache = {}


def monster_choices():
    if not _mon_cache:
        for cid, c in creatures().items():
            if c["ai"] > 0 and 1 <= c["level"] <= 7 and L.templates_for(MONSTER, cid):
                _mon_cache[cid] = c
    return _mon_cache


def place_guard(w, tile, z, value, rng):
    """Put a monster stack worth ~value on tile (which must be free)."""
    x, y = tile
    if not w.inside(x, y) or w.occ[z][y][x] != -1:
        return None
    cands = []
    for cid, c in monster_choices().items():
        n = value / c["ai"]
        if 4 <= n <= 45:
            cands.append((cid, c))
    if not cands:
        cid, c = min(monster_choices().items(), key=lambda kv: abs(value / kv[1]["ai"] - 10))
        cands = [(cid, c)]
    cid, c = rng.choice(cands)
    count = max(1, round(value / c["ai"]))
    t = pick_template(MONSTER, cid)
    blocked, visit = tmpl_tiles(t, x, y)
    if any(not w.inside(*p) or w.occ[z][p[1]][p[0]] != -1 for p in blocked + visit):
        return None
    idx = len(w.objects)
    w.objects.append((MONSTER, cid, t, (x, y, z), monster_body(count)))
    for (px, py) in blocked + visit:
        w.occ[z][py][px] = idx
    return idx


# ======================================================================= 4. passages
def graph_connected(ids, cons):
    parent = {i: i for i in ids}

    def f(a):
        while parent[a] != a:
            a = parent[a]
        return a
    for c in cons:
        parent[f(c.a)] = f(c.b)
    return len({f(i) for i in ids}) == 1


def carve_passages(w: World, tm: TemplateMap, layout, rng):
    S = w.S
    dropped = []
    for con in list(tm.connections):
        if con.type == "underground":
            continue
        za, zb = con.a, con.b
        z = layout[za][0]
        pairs = []
        for (x, y, lz) in w.zone_tiles[za]:
            if lz != z or x in (0, S - 1) or y in (0, S - 1):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 < nx < S - 1 and 0 < ny < S - 1 and w.zone[z][ny][nx] == zb:
                    pairs.append(((x, y), (nx, ny)))
        if not pairs:
            others = [c2 for c2 in tm.connections if c2 is not con and c2 not in dropped]
            if graph_connected([zn.id for zn in tm.zones], others):
                dropped.append(con)          # the zones ended up apart; graph still connected
                continue
            raise GenError(f"zones {za} and {zb} are not adjacent")
        ca = centroid(w, za)
        cb = centroid(w, zb)
        mx, my = (ca[0] + cb[0]) / 2, (ca[1] + cb[1]) / 2
        pairs.sort(key=lambda p: math.hypot(p[0][0] - mx, p[0][1] - my) + rng.random())
        (ax, ay), (bx, by) = pairs[0]
        # open a corridor: 3x3 around both sides, continue 2 more tiles into each zone
        opened = set()
        for (px, py), (qx, qy) in (((ax, ay), (ax - (bx - ax), ay - (by - ay))),
                                   ((bx, by), (bx + (bx - ax), by + (by - ay)))):
            for cx, cy in ((px, py), (qx, qy)):
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if 0 < cx + dx < S - 1 and 0 < cy + dy < S - 1:
                            opened.add((cx + dx, cy + dy))
        for (x, y) in opened:
            w.border[z][y][x] = False
            w.reserved[z][y][x] = True
        # guard on the "far" side (higher zone id = treasure / centre side)
        gx, gy = (bx, by) if zb > za else (ax, ay)
        w.reserved[z][gy][gx] = False
        place_guard(w, (gx, gy), z, con.value * rng.uniform(0.8, 1.2), rng)
        w.passages.append((za, zb, (ax, ay), (bx, by), (gx, gy), z))
    for con in dropped:
        tm.connections.remove(con)


def centroid(w, zone):
    ts = w.zone_tiles[zone]
    return sum(t[0] for t in ts) / len(ts), sum(t[1] for t in ts) / len(ts)


# ======================================================================= 5. objects
def choose_factions(st: Settings, rng):
    if st.factions:
        fs = [f for f in st.factions if f in FACTIONS]
        return [fs[i % len(fs)] for i in range(st.players)]
    weights = dict(st.profile.get("factions") or {})
    for f in FACTIONS:                       # keep every faction possible (HotA floor)
        weights[f] = weights.get(f, 0) + 0.04
    out = []
    for _ in range(st.players):
        ks = [f for f in FACTIONS if f not in out] or FACTIONS
        out.append(rng.choices(ks, [weights[k] for k in ks])[0])
    return out


def place_town(w, zone, faction, owner, z, rng, centre=None):
    sub = FACTIONS.index(faction)
    t = pick_template(TOWN, sub)
    if not t["def"].lower().endswith("f0.def") and "fo" not in t["def"].lower():
        fort = [r[0] for r in L.templates_for(TOWN, sub) if "f" in r[0]["def"].lower()[-6:-4]]
        t = fort[0] if fort else t
    c = centre or centroid(w, zone)
    idx = place_near(w, TOWN, sub, town_body(owner), z, zone, c, rng, keep=2, tmpl=t)
    if idx is None:
        raise GenError(f"no room for a town in zone {zone}")
    _, _, t, (ax, ay, _), _ = w.objects[idx]
    w.towns[zone] = (idx, (ax - 2, ay, z))
    return idx


def place_mine(w, zone, res, z, around, rng, rmin, rmax, guard=0):
    t = pick_template(MINE, res, None)
    idx = place_near(w, MINE, res, simple_body(MINE, res), z, zone, around, rng, rmin, rmax, tmpl=t)
    if idx is None:
        idx = place_near(w, MINE, res, simple_body(MINE, res), z, zone, around, rng, tmpl=t)
    if idx is not None and guard:
        guard_object(w, idx, guard, rng)
    return idx


def guard_object(w, idx, value, rng):
    """Put a guard next to the approach tile of object idx."""
    _, _, t, (ax, ay, z), _ = w.objects[idx]
    _, visit = tmpl_tiles(t, ax, ay)
    for (vx, vy) in visit:
        a = (vx, vy + 1)
        for dx, dy in ((0, 1), (-1, 1), (1, 1), (-1, 0), (1, 0)):
            g = (a[0] + dx, a[1] + dy)
            if (w.inside(*g) and w.occ[z][g[1]][g[0]] == -1 and not w.border[z][g[1]][g[0]]
                    and not w.reserved[z][g[1]][g[0]] and w.terrain[z][g[1]][g[0]] not in (WATER, ROCK)):
                gi = place_guard(w, g, z, value, rng)
                if gi is not None:
                    return gi
    return None


# Guarded treasure piles (learned-terrain S3). Offsets from the guard tile g:
PILE_SLOTS = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0)]       # items: inside g's zone of control
PILE_FRONT = [(-1, 1), (0, 1), (1, 1)]                           # the only way in (kept open)
PILE_WALL = [(dx, dy) for dx in range(-2, 3) for dy in range(-2, 2)
             if max(abs(dx), abs(dy)) == 2]                       # 11 tiles: back and sides, walled


def _pile_site(w, z, zone, g, n_items):
    """Score a guard tile for a pile, or None if the nook cannot be built there."""
    gx, gy = g
    for dx, dy in [(0, 0)] + PILE_SLOTS + PILE_FRONT:
        x, y = gx + dx, gy + dy
        if (not w.inside(x, y) or w.occ[z][y][x] != -1 or w.reserved[z][y][x] or w.border[z][y][x]
                or w.keepout[z][y][x] or w.zone[z][y][x] != zone
                or w.terrain[z][y][x] in (WATER, ROCK)):
            return None
    walls = 0
    for dx, dy in PILE_WALL:
        x, y = gx + dx, gy + dy
        if not w.inside(x, y):
            return None
        if w.terrain[z][y][x] in (WATER, ROCK) or (w.border[z][y][x] and not w.reserved[z][y][x]):
            walls += 1                       # already a wall: the nook leans on it
        elif w.occ[z][y][x] != -1 or w.reserved[z][y][x]:
            return None
    # the front must open onto ground a hero can walk to
    fx, fy = gx, gy + 2
    if not w.inside(fx, fy) or w.terrain[z][fy][fx] in (WATER, ROCK) or w.occ[z][fy][fx] != -1:
        return None
    return walls


def place_pile(w, zone, z, target, items, strength, rng, rmax=8):
    """A treasure pile in a walled nook with its guard in the mouth (learned-terrain S3).

    items: [(tid, sub, value)], 2-5 one-tile pickups. Every tile next to an item is either in
    the guard's 3x3 zone of control or a wall tile, so the treasure cannot be taken without
    fighting the guard (as on hand-made maps). The wall tiles are marked as zone border, so the
    obstacle pass fills them like any other wall. Returns the guard index, or None.
    """
    tmpls = []
    for tid, sub, v in items:
        t = pick_template(tid, sub, None)
        bl, vi = tmpl_tiles(t, 0, 0)
        if bl or len(vi) != 1:
            return None
        tmpls.append(t)
    tx, ty = target
    cands = []
    for (x, y, tz) in w.zone_tiles.get(zone, []):
        if tz != z:
            continue
        d = math.hypot(x - tx, y - ty)
        if d <= rmax:
            cands.append((d + rng.random() * 3, (x, y)))
    cands.sort()
    best = None
    for k, (d, g) in enumerate(cands[:400]):
        walls = _pile_site(w, z, zone, g, len(items))
        if walls is None:
            continue
        score = d - 0.6 * walls
        if best is None or score < best[0]:
            best = (score, g)
        if best and k > 60:
            break
    if best is None:
        return None
    gx, gy = best[1]
    gi = place_guard(w, (gx, gy), z, max(1500, sum(v for _, _, v in items) * strength), rng)
    if gi is None:
        return None
    # a monster template may cover the tile to its left as well: never put an item there
    slots = [(dx, dy) for dx, dy in PILE_SLOTS if w.occ[z][gy + dy][gx + dx] == -1]
    rng.shuffle(slots)
    slots.sort(key=lambda s: s[1])           # back row first: the pile sits behind the guard
    for (tid, sub, v), t, (dx, dy) in zip(items, tmpls, slots):    # (at most 4 items fit beside a 2-tile guard)
        x, y = gx + dx, gy + dy
        idx = len(w.objects)
        w.objects.append((tid, sub, t, (x, y, z), simple_body(tid, sub)))
        w.occ[z][y][x] = idx
    for dx, dy in PILE_SLOTS + PILE_FRONT:
        x, y = gx + dx, gy + dy
        if w.occ[z][y][x] == -1:
            w.reserved[z][y][x] = True       # stays open: inside the zone of control
    for dx, dy in PILE_WALL:
        x, y = gx + dx, gy + dy
        if w.terrain[z][y][x] not in (WATER, ROCK):
            w.border[z][y][x] = True         # filled by the wall pass of place_obstacles
    for dx in range(-3, 4):
        for dy in range(-3, 3):
            if w.inside(gx + dx, gy + dy):
                w.keepout[z][gy + dy][gx + dx] = True
    return gi


def treasure_items(rng, budget, lo, hi):
    """Yield (tid, sub, value) until budget is spent."""
    pool = [((RESOURCE, WOOD), 700), ((RESOURCE, ORE), 700), ((RESOURCE, MERCURY), 800),
            ((RESOURCE, SULFUR), 800), ((RESOURCE, CRYSTAL), 800), ((RESOURCE, GEMS), 800),
            ((RESOURCE, GOLD), 750), ((CHEST, 0), 1500), ((CAMPFIRE, 0), 600),
            ((ART_TREASURE, 0), 2000), ((ART_MINOR, 0), 5000), ((ART_MAJOR, 0), 10000),
            ((ART_RELIC, 0), 20000)]
    spent = 0
    while spent < budget:
        ok = [(k, v) for k, v in pool if lo * 0.2 <= v <= hi]
        (tid, sub), v = rng.choice(ok or pool[:7])
        spent += v
        yield tid, sub, v


def populate(w: World, tm: TemplateMap, layout, factions, rng):
    st = w.st
    zones = {z.id: z for z in tm.zones}
    town_faction = {}
    # start towns
    for zn in tm.zones:
        if zn.kind == "human":
            town_faction[zn.id] = factions[zn.owner - 1]
    tpp = st.profile.get("treasure_per_tile", 320)
    tpp = min(max(tpp, 150), 650)
    for zn in sorted(tm.zones, key=lambda z: z.id):
        z = layout[zn.id][0]
        c = centroid(w, zn.id)
        if zn.kind == "human":
            place_town(w, zn.id, town_faction[zn.id], zn.owner - 1, z, rng)
            _, ent = w.towns[zn.id][0], w.towns[zn.id][1]
            around = (ent[0], ent[1])
            place_mine(w, zn.id, WOOD, z, around, rng, 5, 8)
            place_mine(w, zn.id, ORE, z, around, rng, 5, 8)
            place_mine(w, zn.id, rng.choice([MERCURY, SULFUR, CRYSTAL, GEMS]), z, around, rng, 9, 14, guard=2500)
            strength = 0.5
        else:
            if zn.neutral_towns or zn.neutral_castles:
                f = rng.choice(factions + [rng.choice(FACTIONS)])
                town_faction[zn.id] = f
                place_town(w, zn.id, f, 255, z, rng)
            for res_name, n in zn.mines.items():
                res = ["Wood", "Mercury", "Ore", "Sulfur", "Crystal", "Gems", "Gold"].index(res_name)
                rmin, rmax = (2, 8) if res == GOLD else (3, 14)     # gold near the hub: fair d_gold (H8)
                for _ in range(n):
                    place_mine(w, zn.id, res, z, c, rng, rmin, rmax, guard=MINE_VALUE[res] * 1.2)
            strength = 1.3 if zn.monsters == "avg" else 2.0
        # object mix learned from the references (S6): visitable budget split by category
        area = len(w.zone_tiles[zn.id])
        land = sum(1 for (x, y, _) in w.zone_tiles[zn.id] if w.terrain[z][y][x] not in (WATER, ROCK))
        budget_n = land * VISITABLE_PER_TILE
        ter = w.zone_terrain.get(zn.id)
        wants = [("utility", MIX_SHARE["utility"])]
        if zn.kind != "human":                      # dwelling / bank levels vary: keep starts fair
            wants += [("dwelling", MIX_SHARE["dwelling"] * 1.6), ("bank", MIX_SHARE["bank"] * 1.6)]
        for cat, share in wants:
            opts = OM.choices(cat)
            if not opts:
                continue
            n = int(budget_n * share + rng.random())
            for _ in range(n):
                (tid, sub) = rng.choices([o[0] for o in opts], [o[1] for o in opts])[0]
                t = pick_template(tid, sub, ter, rng)
                pos = rng.choice(w.zone_tiles[zn.id])
                place_near(w, tid, sub, mix_body(tid, sub), z, zn.id, pos[:2], rng, 0, 10, tmpl=t)
        pickup_cap = int(budget_n * MIX_SHARE["pickup"]) + 1
        # treasure
        lo = min(t[0] for t in zn.treasure) if zn.treasure else 500
        hi = max(t[1] for t in zn.treasure) if zn.treasure else 5000
        budget = area * tpp * 0.5
        items = list(treasure_items(rng, budget, lo, hi))[:pickup_cap]
        thr = 2000 * (1.5 if zn.kind == "human" else 1.0)
        valuable = [it for it in items if it[2] >= thr]
        cheap = [it for it in items if it[2] < thr]
        rng.shuffle(cheap)
        # valuable treasure: guarded piles in walled nooks, topped up with cheap pickups (S3)
        for it in valuable:
            pile = [it] + [cheap.pop() for _ in range(min(len(cheap), rng.randint(1, 3)))]
            pos = rng.choice(w.zone_tiles[zn.id])
            if place_pile(w, zn.id, z, pos[:2], pile, strength, rng) is None:
                for k, (tid, sub, v) in enumerate(pile):   # no room for a nook: as before
                    idx = place_near(w, tid, sub, simple_body(tid, sub), z, zn.id, pos[:2], rng, 0, 6)
                    if idx is not None and k == 0:
                        guard_object(w, idx, max(1500, v * strength), rng)
        # cheap treasure: free pickings, in small groups as on hand-made maps
        while cheap:
            pos = rng.choice(w.zone_tiles[zn.id])[:2]
            for _ in range(min(len(cheap), rng.choice((1, 2, 2, 3)))):
                tid, sub, v = cheap.pop()
                idx = place_near(w, tid, sub, simple_body(tid, sub), z, zn.id, pos, rng, 0, 6, keep=0)
                if idx is not None:
                    pos = w.objects[idx][3][:2]
    place_monoliths(w, tm, layout, rng)
    return town_faction


def mix_body(tid, sub):
    """Body for a type drawn from the learned mix, with the editor's 'random' defaults."""
    b = simple_body(tid, sub)
    if tid in (88, 89, 90):
        b["spell"] = 255                       # shrine: random spell of its level
    if tid == 113 and "skills" in b:
        b["skills"] = bytes.fromhex("bfefff1f")[:len(b["skills"])]   # witch hut: editor default
    if "guards_preset" in b:
        b["guards_preset"] = -1                # creature bank: random guards
    return b


def place_monoliths(w, tm, layout, rng):
    """Two-way monolith pairs between treasure zones of the same level (transport ~2%; H9)."""
    subs = [s for (tid, s), _ in OM.choices("transport") if tid == TWO_WAY]
    if not subs:
        return 0
    rng.shuffle(subs)
    made = 0
    for z in range(w.levels):
        zs = [zn.id for zn in tm.zones if zn.kind != "human" and layout[zn.id][0] == z]
        pairs = max(0, len(zs) // 3)
        for _ in range(pairs):
            if len(zs) < 2 or not subs:
                break
            a, b = rng.sample(zs, 2)
            sub = subs.pop()
            t = pick_template(TWO_WAY, sub)
            ia = place_near(w, TWO_WAY, sub, simple_body(TWO_WAY, sub), z, a, centroid(w, a), rng, 4, 14, tmpl=t)
            if ia is None:
                continue
            ib = place_near(w, TWO_WAY, sub, simple_body(TWO_WAY, sub), z, b, centroid(w, b), rng, 4, 14, tmpl=t)
            if ib is None:
                remove_object(w, ia)
                continue
            made += 1
    return made


# ======================================================================= 6. underground gates
def place_gates(w: World, tm: TemplateMap, layout, rng):
    """One subterranean gate pair per underground connection. Prefer the same (x, y) on
    both levels; otherwise the lower gate takes the nearest free spot in its zone (the
    game links a gate to the nearest gate on the other level)."""
    t = pick_template(GATE, 0)
    for con in tm.connections:
        if con.type != "underground":
            continue
        top, bottom = (con.a, con.b) if layout[con.a][0] == 0 else (con.b, con.a)
        cb = centroid(w, bottom)
        tops = sorted(w.zone_tiles[top], key=lambda p: math.hypot(p[0] - cb[0], p[1] - cb[1]) + rng.random())
        bottoms = w.zone_tiles[bottom]
        placed = False
        for (x, y, _) in tops[:400]:
            f0 = can_place(w, t, x, y, 0, top)
            if not f0:
                continue
            for (bx, by, _) in sorted(bottoms, key=lambda p: math.hypot(p[0] - x, p[1] - y))[:400]:
                f1 = can_place(w, t, bx, by, 1, bottom)
                if f1:
                    i0 = put(w, GATE, 0, t, x, y, 0, simple_body(GATE, 0), f0)
                    put(w, GATE, 0, t, bx, by, 1, simple_body(GATE, 0), f1)
                    guard_object(w, i0, con.value, rng)
                    placed = True
                    break
            if placed:
                break
        if not placed:
            raise GenError(f"no room for a subterranean gate between {top} and {bottom}")


# ======================================================================= 7. roads + reachability
def prune_road_ends(w):
    """Cut road branches that lead nowhere: a road tile with <= 1 road neighbour (N/E/S/W)
    is removed unless it touches a town, mine or gate. Returns tiles removed."""
    keep = set()
    for o in w.objects:
        if o is None or o[0] not in (TOWN, 77, MINE, GATE):
            continue
        tid, sub, t, (ax, ay, z), body = o
        _, visit = tmpl_tiles(t, ax, ay)
        for (vx, vy) in visit:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1, 2):
                    keep.add((vx + dx, vy + dy, z))
    removed = 0
    for z in range(w.levels):
        R = w.road[z]
        tips = [(x, y) for y in range(w.S) for x in range(w.S) if R[y][x]]
        while tips:
            nxt = []
            for (x, y) in tips:
                if not R[y][x] or (x, y, z) in keep:
                    continue
                nb = [(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                      if w.inside(x + dx, y + dy) and R[y + dy][x + dx]]
                if len(nb) <= 1:
                    R[y][x] = 0
                    removed += 1
                    nxt += nb
            tips = nxt
    return removed


ROAD_WANDER = 3.0          # extra land cost range of the road noise (map-refinement-visual)


def road_noise(w, z):
    """[y][x] smooth extra road cost in [0, ROAD_WANDER], fixed per world and level."""
    cache = w.__dict__.setdefault("_road_noise", {})
    if z not in cache:
        rng = random.Random(f"road-{w.S}-{z}-{getattr(w, 'seed', 0)}")
        n = value_noise(w.S, rng, cell=4, amp=1.0)
        lo = min(min(r) for r in n)
        hi = max(max(r) for r in n)
        cache[z] = [[ROAD_WANDER * (v - lo) / ((hi - lo) or 1) for v in r] for r in n]
    return cache[z]


RUN_FREE = 5               # straight road tiles that cost nothing extra (XL+: size // 24); tile k
RUN_PENALTY = 1.5          # beyond costs k x RUN_PENALTY x min(1, 72 / size): XL roads run straighter
DIRS = ((0, 1), (1, 0), (0, -1), (-1, 0))


def road_route(w, z, src, goal, through=(), to_road=False):
    """4-connected least-cost road path src -> goal (or, with to_road, to the nearest road tile).

    Walkable: free land tiles off walls, reserved corridor tiles, and `through` (a passage's
    guard and mouth). Existing road is cheap so routes merge; rivers are avoided.
    map-refinement-visual: smooth cost noise makes roads wander, and the search state carries
    the current straight run so long straight runs cost extra; diagonal routes then become
    staircases, as on hand-made maps (design_gap road_straight).
    """
    import heapq
    through = set(through)
    noise = road_noise(w, z)
    river = getattr(w, "river", None)
    S = w.S
    run_free = max(RUN_FREE, S // 24)          # hand-made XL roads have longer straight stretches
    step = RUN_PENALTY * min(1.0, 72 / S)
    start = (src, -1, 0)
    dist = {start: 0}
    prev = {start: None}
    pq = [(0, start)]
    while pq:
        d, st = heapq.heappop(pq)
        if d > dist[st]:
            continue
        p, pd, run = st
        if p == goal or (to_road and p != src and w.road[z][p[1]][p[0]]):
            path = []
            while st is not None:
                path.append(st[0])
                st = prev[st]
            return path[::-1]
        x, y = p
        for k, (dx, dy) in enumerate(DIRS):
            n = (x + dx, y + dy)
            nx, ny = n
            if not (0 <= nx < S and 0 <= ny < S):
                continue
            if n not in through and n != goal:
                if w.occ[z][ny][nx] != -1 or w.terrain[z][ny][nx] in (WATER, ROCK):
                    continue
                if w.border[z][ny][nx] and not w.reserved[z][ny][nx]:
                    continue
            on_road = w.road[z][ny][nx]
            c = 1 if on_road else (3 if not (river and river[z][ny][nx]) else 6)
            nrun = min(run + 1, run_free + 8) if k == pd else 1
            if not on_road:
                c += noise[ny][nx]
                if nrun > run_free:
                    c += step * (nrun - run_free)
            ns = (n, k, nrun)
            nd = d + c
            if nd < dist.get(ns, 1 << 30):
                dist[ns] = nd
                prev[ns] = st
                heapq.heappush(pq, (nd, ns))
    return None


def bfs_to_tree(w, z, src, tree):
    """BFS from src over walkable tiles until a tile of `tree` is reached; returns the path."""
    prev = {src: None}
    q = deque([src])
    while q:
        p = q.popleft()
        if p in tree:
            path = []
            while p is not None:
                path.append(p)
                p = prev[p]
            return path
        x, y = p
        for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (-1, 1), (1, -1), (-1, -1)):
            n = (x + dx, y + dy)
            if n in prev or not w.inside(*n):
                continue
            if n not in tree:
                if w.occ[z][n[1]][n[0]] != -1 or w.terrain[z][n[1]][n[0]] in (WATER, ROCK):
                    continue
                if w.border[z][n[1]][n[0]] and not w.reserved[z][n[1]][n[0]]:
                    continue
            prev[n] = p
            q.append(n)
    return None


def remove_object(w: World, idx):
    tid, sub, t, (ax, ay, z), body = w.objects[idx]
    bl, vi = tmpl_tiles(t, ax, ay)
    for (x, y) in bl + vi:
        if w.inside(x, y) and w.occ[z][y][x] == idx:
            w.occ[z][y][x] = -1
    w.objects[idx] = None


def road_into_entrances(w: World):
    """Run the road onto the entrance tile of towns and of sawmills / ore pits whose front tile
    is on a road (learned-terrain S2). Hand-made maps draw the road under the town gate (median
    1.00) and under 62% of the road-served wood/ore mines; other mines get roads only in passing."""
    for o in w.objects:
        if o is None:
            continue
        tid, sub, t, (ax, ay, z), body = o
        if not (tid in (TOWN, 77) or (tid == MINE and sub in (WOOD, ORE))):
            continue
        _, visit = tmpl_tiles(t, ax, ay)
        for (vx, vy) in visit[:1]:
            if w.inside(vx, vy + 1) and w.road[z][vy + 1][vx] and not w.road[z][vy][vx]:
                w.road[z][vy][vx] = w.road[z][vy + 1][vx]


def connect_everything(w: World):
    """Reserve a sparse path tree per level: hubs -> passages (roads), then every object's
    approach tile joins the nearest tile already on the tree. Returns #unreachable."""
    hubs = {}
    for zone, (idx, ent) in w.towns.items():
        hubs[zone] = (ent[0], ent[1] + 1, ent[2])
    for zone, ts in w.zone_tiles.items():
        if zone not in hubs:
            c = centroid(w, zone)
            z = ts[0][2]
            free = [p for p in ts if w.occ[z][p[1]][p[0]] == -1 and not w.border[z][p[1]][p[0]]]
            if free:
                hubs[zone] = min(free, key=lambda p: math.hypot(p[0] - c[0], p[1] - c[1]))
    unreachable = 0
    trees = {z: set() for z in range(w.levels)}
    for zone, h in hubs.items():
        trees[h[2]].add(h[:2])
        w.reserved[h[2]][h[1]][h[0]] = True
    # one road type per zone, drawn from the reference mix (dirt 64%, gravel 19%, cobble 17%; H7)
    rrng = random.Random(w.st.seed * 31 + 7)
    rtype = {zone: rrng.choices((1, 2, 3), (64, 19, 17))[0] for zone in w.zone_tiles}
    # roads: hub A -> hub B through every passage (under its guard), 4-connected so the
    # road sprites join; routes prefer existing road and merge into one network
    # References keep several regional road nets: only ~30% of towns share the busiest net
    # (design_gap road_link p50 0.25-0.35). Passages are taken in random order and get a road
    # only while it joins two separate nets and the result spans <= ROAD_NET_ZONES zones.
    net = {zone: zone for zone in w.zone_tiles}
    members = {zone: 1 for zone in w.zone_tiles}

    def root(a):
        while net[a] != a:
            a = net[a]
        return a
    # fairness: every start zone gets exactly one road passage (to its lowest-id neighbour);
    # the random regional nets only use passages that do not touch a start zone
    starts = getattr(w, "start_zones", set())
    first, rest = [], []
    for zs in sorted(starts):
        mine = [p for p in w.passages if zs in (p[0], p[1])]
        if mine:
            first.append(min(mine, key=lambda p: p[1] if p[0] == zs else p[0]))
    rest = [p for p in w.passages if p[0] not in starts and p[1] not in starts]
    rrng.shuffle(rest)
    for (za, zb, ta, tb, g, z) in first + rest:
        ha, hb = hubs.get(za), hubs.get(zb)
        ra, rb = root(za), root(zb)
        if ha is None or hb is None or ra == rb:
            continue
        if members[ra] + members[rb] > ROAD_NET_ZONES and not (za in starts or zb in starts):
            continue
        net[ra] = rb
        members[rb] += members[ra]
        path = road_route(w, z, ha[:2], hb[:2], through={g, ta, tb})
        if path is None:
            unreachable += 1
            continue
        for (x, y) in path:
            if (x, y) != g:
                w.reserved[z][y][x] = True
            trees[z].add((x, y))
            w.road[z][y][x] = rtype[w.zone[z][y][x]]
    # roads from each town to the mines of its zone (equalises terrain movement costs)
    for idx, o in enumerate(w.objects):
        if o is None:
            continue
        tid, sub, t, (ax, ay, z), body = o
        if tid != MINE:
            continue
        _, visit = tmpl_tiles(t, ax, ay)
        a = (visit[0][0], visit[0][1] + 1) if visit else None
        if a is None or not w.inside(*a):
            continue
        zone = w.zone[z][a[1]][a[0]]
        if zone not in w.towns or w.objects[idx][1] not in (WOOD, ORE):
            continue                     # spurs only to a town's sawmill and ore pit (fairness)
        if w.road[z][a[1]][a[0]]:
            continue                     # the road already passes the entrance
        # to the nearest road tile (a short spur when a road passes close by), else to the hub
        path = road_route(w, z, a, hubs[zone][:2], to_road=True)
        if path is None:
            continue
        for (x, y) in path:
            w.reserved[z][y][x] = True
            trees[z].add((x, y))
            if not w.road[z][y][x]:
                w.road[z][y][x] = rtype[zone]
    road_into_entrances(w)
    # every visitable object's approach tile joins the tree (nearest objects first)
    jobs = []
    for idx, o in enumerate(w.objects):
        if o is None:
            continue
        tid, sub, t, (ax, ay, z), body = o
        if tid == MONSTER:
            continue
        _, visit = tmpl_tiles(t, ax, ay)
        if not visit:
            continue
        a = (visit[0][0], visit[0][1] + 1)
        if not w.inside(*a):
            continue
        zone = w.zone[z][a[1]][a[0]]
        hub = hubs.get(zone)
        d = math.hypot(a[0] - hub[0], a[1] - hub[1]) if hub else 0
        jobs.append((d, a, z, idx))
    for _, a, z, idx in sorted(jobs):
        if a in trees[z]:
            continue
        path = bfs_to_tree(w, z, a, trees[z])
        if path is None:
            unreachable += 1
            remove_object(w, idx)            # cut off (e.g. by a lake): drop it
            continue
        for (x, y) in path:
            w.reserved[z][y][x] = True
            trees[z].add((x, y))
    return unreachable


# ======================================================================= 8. obstacles
_obst_cache = {}


NATIVE_FLOOR = 0.05        # never place a sprite on a terrain with < 5% of its reference placements


def _native_table():
    if "native" not in _obst_cache:
        p = Path(__file__).parent / "data" / "obstacle_terrain.json"
        _obst_cache["native"] = json.loads(p.read_text()) if p.exists() else {}
    return _obst_cache["native"]


def obstacles_for(terrain):
    """[(template, weight, n blocked)] of obstacles usable on a terrain (map-refinement-visual).

    The weight is how often the hand-made maps put that sprite on this terrain, not its total
    use, so sprites appear on a terrain as often as in the references. A sprite with less than
    NATIVE_FLOOR of its placements on this terrain is never used there.
    """
    if terrain not in _obst_cache:
        nat = _native_table()
        lst = []
        for (tid, sub), e in L.load().items():
            for r in e["templates"]:
                t = r["template"]
                if any(t["visit"]):
                    continue
                if not (t["terrain_allowed"] >> terrain & 1):
                    continue
                bl, _ = tmpl_tiles(t, 0, 0)
                if not bl or tid in (26, 0):
                    continue
                row = nat.get(t["def"].lower())
                if row:
                    n_here = row.get(str(terrain), 0)
                    if n_here / sum(row.values()) < NATIVE_FLOOR:
                        continue
                    weight = n_here           # P(sprite, terrain) as in the references
                else:
                    weight = r["terrains"].get(str(terrain), 0)
                if weight <= 0:
                    continue
                lst.append((t, weight, len(bl)))
        _obst_cache[terrain] = lst
    return _obst_cache[terrain]


def families_for(terrain):
    """{object id: [(template, uses, n blocked tiles)]} of the obstacles usable on a terrain."""
    fam = {}
    for o in obstacles_for(terrain):
        fam.setdefault(o[0]["id"], []).append(o)
    return fam


def nearby_family(w, z, x, y, fams, r=3):
    """Object id of an obstacle within r tiles whose family also fits this terrain."""
    seen = {}
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            nx, ny = x + dx, y + dy
            if w.inside(nx, ny):
                i = w.occ[z][ny][nx]
                if i >= 0 and w.objects[i] is not None and w.objects[i][0] in fams:
                    seen[w.objects[i][0]] = seen.get(w.objects[i][0], 0) + 1
    return max(seen.items(), key=lambda kv: kv[1])[0] if seen else None


def pick_family(fams, rng):
    ks = list(fams)
    return rng.choices(ks, [sum(o[1] for o in fams[k]) for k in ks])[0]


SIZE_BIAS = 1.0            # sprite weight x (blocked tiles ** bias): favours mountains over pebbles


def try_family(w, z, x, y, fam, rng, big_first=True):
    """Place one obstacle of the family so that a blocked tile covers (x, y).

    Candidates are drawn by reference weight x size bias (map-refinement-visual), then the
    three smallest sprites as a fallback for tight spots.
    """
    bias = SIZE_BIAS if big_first else SIZE_BIAS / 3
    pool = list(fam)
    opts = []
    for _ in range(min(8, len(pool))):
        o = rng.choices(pool, [max(p[1], 1) * p[2] ** bias for p in pool])[0]
        pool.remove(o)
        opts.append(o)
    opts += sorted(fam, key=lambda o: o[2])[:3]
    for t, _, _ in opts:
        bl, _ = tmpl_tiles(t, 0, 0)
        for (bx, by) in rng.sample(bl, len(bl)):
            if obstacle_fits(w, t, x - bx, y - by, z):
                put_obstacle(w, t, x - bx, y - by, z)
                return True
    return False


BIG_TILES = 8              # a "big" sprite blocks >= 8 tiles (design_gap obst_big)
BIG_SHARE = 0.20           # aim: share of obstacle tiles in big sprites (references p50 0.18)


def _place_big(w, z, x, y, cands, rng):
    """Place one big sprite covering (x, y); returns its blocked tile count or 0."""
    pool = list(cands)
    for _ in range(min(6, len(pool))):
        o = rng.choices(pool, [max(p[1], 1) for p in pool])[0]
        pool.remove(o)
        t = o[0]
        bl, _ = tmpl_tiles(t, 0, 0)
        for (bx, by) in rng.sample(bl, len(bl)):
            if obstacle_fits(w, t, x - bx, y - by, z):
                put_obstacle(w, t, x - bx, y - by, z)
                return len(bl)
    return 0


def place_ranges(w: World, z, rng, land, target_share):
    """Mountain ranges and forests: chains of big native sprites (map-refinement-visual S3).

    Placed before walls and clumps, on any free unreserved land (walls included), until
    BIG_SHARE of the expected obstacle tiles are in big sprites. A chain keeps one object
    family most of the time and walks in a slowly turning direction.
    """
    goal = BIG_SHARE * target_share * land
    big = {}
    seeds = [(x, y) for y in range(w.S) for x in range(w.S)
             if w.occ[z][y][x] == -1 and not w.reserved[z][y][x] and w.terrain[z][y][x] not in (WATER, ROCK)]
    rng.shuffle(seeds)
    done = 0
    for (sx, sy) in seeds:
        if done >= goal:
            break
        if w.occ[z][sy][sx] != -1:
            continue
        ter = w.terrain[z][sy][sx]
        if ter not in big:
            big[ter] = [o for o in obstacles_for(ter) if o[2] >= BIG_TILES]
        cands = big[ter]
        if not cands:
            continue
        ang = rng.uniform(0, 2 * math.pi)
        x, y = sx, sy
        fam = None
        for _ in range(rng.randint(2, 5)):
            pool = [o for o in cands if fam is None or o[0]["id"] == fam] if rng.random() < 0.7 else cands
            n = _place_big(w, z, x, y, pool or cands, rng)
            if not n:
                break
            done += n
            if fam is None:
                fam = w.objects[-1][0]
            ang += rng.uniform(-0.6, 0.6)
            step = rng.uniform(2.5, 4.0)
            x, y = int(round(x + step * math.cos(ang))), int(round(y + step * math.sin(ang)))
            if not w.inside(x, y) or w.terrain[z][y][x] != ter:
                break
    return done


def place_obstacles(w: World, rng, target_share):
    for z in range(w.levels):
        land = sum(1 for y in range(w.S) for x in range(w.S) if w.terrain[z][y][x] not in (WATER, ROCK))
        place_ranges(w, z, rng, land, target_share)
        # walls: every unreserved border tile must end up blocked
        border_tiles = [(x, y) for y in range(w.S) for x in range(w.S)
                        if w.border[z][y][x] and not w.reserved[z][y][x] and w.occ[z][y][x] == -1]
        rng.shuffle(border_tiles)
        for (x, y) in border_tiles:
            if w.occ[z][y][x] != -1:
                continue
            fams = families_for(w.terrain[z][y][x])
            if not fams:
                continue
            # ridges and forest belts: keep the family of the neighbouring wall pieces (S5)
            near = nearby_family(w, z, x, y, fams)
            first = near if near is not None and rng.random() < 0.55 else pick_family(fams, rng)
            if not try_family(w, z, x, y, fams[first], rng):
                for k in sorted(fams, key=lambda k: -len(fams[k])):
                    if k != first and try_family(w, z, x, y, fams[k], rng):
                        break
        # interior fill
        free = [(x, y) for y in range(w.S) for x in range(w.S)
                if not w.border[z][y][x] and w.occ[z][y][x] == -1 and not w.reserved[z][y][x]
                and w.terrain[z][y][x] not in (WATER, ROCK)]
        land = sum(1 for y in range(w.S) for x in range(w.S) if w.terrain[z][y][x] not in (WATER, ROCK))
        rng.shuffle(free)
        # clumps: one family per clump, grown outward from a seed tile (S5)
        for (sx, sy) in free:
            if _obstacle_share(w, z, land) >= target_share:
                break
            if w.occ[z][sy][sx] != -1:
                continue
            fams = families_for(w.terrain[z][sy][sx])
            if not fams:
                continue
            near = nearby_family(w, z, sx, sy, fams, r=4)
            fk = near if near is not None and rng.random() < 0.3 else pick_family(fams, rng)
            want = rng.randint(2, 6)
            frontier = [(sx, sy)]
            placed = 0
            while frontier and placed < want:
                x, y = frontier.pop(rng.randrange(len(frontier)))
                if not w.inside(x, y) or w.occ[z][y][x] != -1 or w.terrain[z][y][x] != w.terrain[z][sy][sx]:
                    continue
                if try_family(w, z, x, y, fams[fk], rng, big_first=rng.random() < 0.5):
                    placed += 1
                    for _ in range(4):
                        frontier.append((x + rng.randint(-3, 3), y + rng.randint(-3, 3)))
    # anything still open in a wall becomes rock (impassable) so guards cannot be bypassed
    holes = 0
    for z in range(w.levels):
        for y in range(w.S):
            for x in range(w.S):
                if (w.border[z][y][x] and not w.reserved[z][y][x] and w.occ[z][y][x] == -1
                        and w.terrain[z][y][x] not in (WATER, ROCK)):
                    holes += 1
    return holes


def _obstacle_share(w, z, land):
    return w.obstacle_tiles.get(z, 0) / max(land, 1)


def obstacle_fits(w, t, ax, ay, z):
    bl, vi = tmpl_tiles(t, ax, ay)
    for (x, y) in bl:
        if not w.inside(x, y) or w.occ[z][y][x] != -1 or w.reserved[z][y][x]:
            return False
        if w.terrain[z][y][x] in (WATER, ROCK):
            return False
    # the terrain under most of the sprite must be one it is native to (map-refinement-visual)
    row = _native_table().get(t["def"].lower())
    if row and bl:
        cnt = {}
        for (x, y) in bl:
            cnt[w.terrain[z][y][x]] = cnt.get(w.terrain[z][y][x], 0) + 1
        ter = max(cnt, key=cnt.get)
        if row.get(str(ter), 0) / sum(row.values()) < NATIVE_FLOOR:
            return False
    return True


def put_obstacle(w, t, ax, ay, z):
    bl, _ = tmpl_tiles(t, ax, ay)
    idx = len(w.objects)
    w.objects.append((t["id"], t["subid"], t, (ax, ay, z), {"pad5": bytes(5)}))
    for (x, y) in bl:
        w.occ[z][y][x] = idx
    w.obstacle_tiles[z] = w.obstacle_tiles.get(z, 0) + len(bl)


def plug_holes(w: World):
    """Wall tiles that no obstacle could cover: try 1-tile obstacles, else fail loudly."""
    left = []
    for z in range(w.levels):
        for y in range(w.S):
            for x in range(w.S):
                if (w.border[z][y][x] and not w.reserved[z][y][x] and w.occ[z][y][x] == -1
                        and w.terrain[z][y][x] not in (WATER, ROCK)):       # water/rock already wall
                    done = False
                    for t, _, n in sorted(obstacles_for(w.terrain[z][y][x]), key=lambda o: o[2]):
                        bl, _ = tmpl_tiles(t, 0, 0)
                        for (bx, by) in bl:
                            if obstacle_fits(w, t, x - bx, y - by, z):
                                put_obstacle(w, t, x - bx, y - by, z)
                                done = True
                                break
                        if done:
                            break
                    if not done:
                        left.append((x, y, z))
    return left


# ======================================================================= 9. encode
def build_map(w: World, st: Settings, town_faction, tm, rng):
    D = L.header_defaults()
    m = {"version": 32, "hota_sub": 9}
    m["hota"] = {"ver_major": 1, "ver_minor": 8, "ver_patch": 0, "mirror": 0, "arena": 0,
                 "terrain_types": 12, "town_types": 12, "allowed_difficulties": 31,
                 "hire_defeated_heroes": 0, "force_matching_version": 0,
                 "shared_vars#": 0, "shared_vars": []}
    players = []
    starts = {zn.owner - 1: zn.id for zn in tm.zones if zn.kind == "human"}
    for p in range(8):
        if p in starts:
            zone = starts[p]
            fac = FACTIONS.index(town_faction[zone])
            ent = w.towns[zone][1]
            mask = 1 << fac
            human = st.team_of is None or st.team_of[p] == 0
            players.append({"can_human": int(human), "can_ai": 1, "ai_tactic": 0, "faction_selectable": 0,
                            "allowed_factions": bytes([mask & 0xFF, mask >> 8]), "random_faction": 0,
                            "has_main_town": 1, "generate_hero": 1, "main_town_type": fac,
                            "main_town_pos": ent, "random_hero": 1, "main_hero": 255,
                            "placeholders": 0, "hero_names#": 0, "hero_names": []})
        else:
            players.append({"can_human": 0, "can_ai": 0, "ai_tactic": 0, "faction_selectable": 0,
                            "allowed_factions": b"\xff\x0f", "random_faction": 0, "has_main_town": 0,
                            "random_hero": 0, "main_hero": 255, "placeholders": 0,
                            "hero_names#": 0, "hero_names": []})
    hd = D["header.allowed_heroes"]
    src = ", ".join(st.profile.get("sources", [])[:5]) or "built-in defaults"
    m["header"] = {
        "any_players": 1, "size": st.size, "underground": int(st.underground),
        "name": st.name,
        "description": (f"Generated by mapgen (seed {st.seed}). {st.players} players"
                        f"{team_text(st)}, "
                        f"{'with' if st.underground else 'no'} underground. Preferences from: {src}")[:2000],
        "difficulty": 1, "level_limit": 0, "players": players,
        "victory": {"type": -1}, "loss": {"type": -1}, **team_header(st),
        "allowed_heroes#": hd["count"], "allowed_heroes": hd["value"],
        "placeholder_heroes#": 0, "placeholder_heroes": [],
        "disposed_heroes#": 0, "disposed_heroes": [],
    }
    m["options"] = {"pad31": bytes(31), "special_months": 0, "pad3": bytes(3),
                    "combined_arts#": 16, "combined_arts_disabled": D["options.combined_arts_disabled"]["value"],
                    "round_limit": -1, "hero_recruitment_blocked": bytes(8)}
    m["scripts"] = {"events_active": 0}
    m["allowed"] = {"allowed_artifacts#": D["allowed.allowed_artifacts"]["count"],
                    "allowed_artifacts": D["allowed.allowed_artifacts"]["value"],
                    "allowed_spells": D["allowed.allowed_spells"]["value"],
                    "allowed_skills": D["allowed.allowed_skills"]["value"]}
    m["rumors#"] = 0
    m["rumors"] = []
    nh = D["header.allowed_heroes"]["count"]
    m["heroes"] = {"count": nh, "heroes": [{"custom": 0} for _ in range(nh)],
                   "levels": [{"always_add_skills": 1, "cannot_gain_xp": 0, "level": 1} for _ in range(nh)]}
    # terrain bytes
    S = st.size
    tiles = bytearray(S * S * st.levels * 7)
    for z in range(st.levels):
        views, misses = TL.paint(w.terrain[z], S, rng)
        rv = TL.paint_roads(w.road[z], S, rng)
        river = getattr(w, "river", None)
        riv = TL.paint_rivers(river[z], S, rng) if river else None
        for y in range(S):
            for x in range(S):
                i = ((z * S + y) * S + x) * 7
                view, fl = views[y][x]
                tiles[i] = w.terrain[z][y][x]
                tiles[i + 1] = view
                if w.road[z][y][x]:
                    tiles[i + 4] = w.road[z][y][x]
                    tiles[i + 5] = rv[y][x][0]
                    fl |= rv[y][x][1]
                if riv and river[z][y][x]:
                    tiles[i + 2] = river[z][y][x]
                    tiles[i + 3] = riv[y][x][0]
                    fl |= riv[y][x][1]
                tiles[i + 6] = fl
    m["terrain"] = {"tiles": bytes(tiles)}
    # templates + objects (H3 editors list objects top-to-bottom; keep that order)
    tindex, templates, objects = {}, [], []
    order = sorted((i for i in range(len(w.objects)) if w.objects[i] is not None),
                   key=lambda i: (w.objects[i][3][2], w.objects[i][3][1], w.objects[i][3][0]))
    for i in order:
        tid, sub, t, pos, body = w.objects[i]
        key = (t["def"].lower(), bytes(t["block"]), bytes(t["visit"]), t["id"], t["subid"])
        if key not in tindex:
            tindex[key] = len(templates)
            templates.append(copy.deepcopy(t))
        o = {"pos": pos, "template": tindex[key]}
        o.update(body)
        objects.append(o)
    m["templates#"] = len(templates)
    m["templates"] = templates
    m["objects#"] = len(objects)
    m["objects"] = objects
    m["events#"] = 0
    m["events"] = []
    m["trailer"] = bytes(124)
    return m


def team_header(st):
    if st.team_of is None:
        return {"teams": 0}
    tof = list(st.team_of) + [0] * (8 - len(st.team_of))
    return {"teams": max(st.team_of) + 1, "team_of": bytes(tof)}


def team_text(st):
    if st.team_of is None:
        return ""
    sizes = [st.team_of.count(t) for t in range(1, max(st.team_of) + 1)]
    return f" (allied: 2 humans vs AI teams {'+'.join(map(str, sizes))})"


# ======================================================================= driver
def generate(st: Settings, attempts: int = 8):
    """Generate-and-test: build variants of the seed until one passes validate + metrics."""
    from .validate import validate
    from .metrics import measure, check
    best, err = None, None
    for k in range(attempts):
        try:
            m, pack, info = generate_once(st, st.seed * 1000 + k)
        except GenError as e:
            err = e
            continue
        m2 = decode(encode(m))
        v = validate(m2, generated=True)
        bad = check(measure(m2)) if v["ok"] else v["fail"]
        info["attempt"] = k + 1
        info["violations"] = bad
        if not bad:
            return m, pack, info
        # keep the variant with the fewest violations (a later GenError must not discard it; H9)
        if v["ok"] and (best is None or len(bad) < len(best[2]["violations"])):
            best = (m, pack, info)
    if best is None:
        raise err or GenError("generation failed")
    return best


def generate_once(st: Settings, seed):
    rng = random.Random(seed)
    _uid[0] = 1000
    tm, layout = zone_graph(st, rng)
    w = World(st)
    w.seed = seed
    w.start_zones = {zn.id for zn in tm.zones if zn.kind == "human"}
    w.obstacle_tiles = {}
    shape_zones(w, layout, rng)
    factions = choose_factions(st, rng)
    town_faction = {zn.id: factions[zn.owner - 1] for zn in tm.zones if zn.kind == "human"}
    assign_terrain(w, tm, layout, town_faction, rng)
    carve_passages(w, tm, layout, rng)
    # S3 geography: sea and coasts, caves, terrain patches, rivers
    water = st.profile.get("water_share", DEFAULT_WATER) if st.water is None else st.water
    room = st.size * st.size / st.players          # crowded maps (S with 4 players) keep more land
    GEO.add_sea(w, rng, min(water, MAX_WATER) * min(1.0, room / 600))
    GEO.carve_caves(w, rng, st.profile.get("ug_rock", DEFAULT_UG_ROCK))
    GEO.add_patches(w, rng, GEO.terrain_weights(st.profile, SURFACE_TERRAINS))
    GEO.add_rivers(w, rng, RIVER_SHARE)
    if st.underground:
        place_gates(w, tm, layout, rng)          # before treasure fills the zones
    town_faction = populate(w, tm, layout, factions, rng)
    unreachable = connect_everything(w)
    prune_road_ends(w)
    share = st.profile.get("obstacle_share", 0.55)
    place_obstacles(w, rng, min(max(share, 0.35), 0.62))
    left = plug_holes(w)
    for (x, y, z) in left:              # last resort: impassable rock
        w.terrain[z][y][x] = ROCK
    m = build_map(w, st, town_faction, tm, rng)
    # S7: name, story, conditions. Seeded by every setting so different maps get different text.
    scen = SC.apply(m, w, st, tm, random.Random(f"{seed}-{st.size}-{st.players}-{st.levels}-{st.team_of}"))
    m["header"]["description"] = (m["header"]["description"] + f" [mapgen seed {st.seed}]")[:1000]
    pack = Pack(st.name, "Zone graph of a mapgen map", maps=[tm])
    info = {"factions": factions, "zones": len(tm.zones), "connections": len(tm.connections),
            "objects": len(m["objects"]), "unreachable": unreachable, "rock_plugs": len(left),
            "scenario": scen}
    return m, pack, info


def settings_from(profile, size=None, players=None, underground=None, seed=1, factions=None, water=None,
                  allies=None):
    """CLI values win; otherwise the preference profile decides; otherwise defaults."""
    if size is None:
        size = int(profile.get("size", 72))
        size = min(SIZES, key=lambda v: abs(v - size))
    if allies:
        players = 2 + sum(allies)
    if players is None:
        players = max(2, min(MAX_PLAYERS[size], int(profile.get("players", 2))))
        if allies is not None:
            players = max(players, 4)          # 2 humans + at least 2 AI
    if underground is None:
        underground = profile.get("underground", 0.0) >= 0.5
    return Settings(size, players, underground, seed, profile, factions, water=water, allies=allies)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, help="36..252 (default: from --from, else 72)")
    ap.add_argument("--players", type=int, help="2..8 (default: from --from, else 2)")
    ap.add_argument("--underground", action="store_true", default=None)
    ap.add_argument("--no-underground", dest="underground", action="store_false")
    ap.add_argument("--water", type=float, help="surface water share 0..0.45 (default: from --from, else 0.22)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--from", dest="src", nargs="*", help="maps / folders / list files used as preference")
    ap.add_argument("--profile", help="precomputed profile JSON")
    ap.add_argument("--factions", help="comma list, e.g. cove,factory,bulwark")
    ap.add_argument("--template-out", help="also write the zone graph as .h3t")
    ap.add_argument("--allies", nargs="?", const="random",
                    help="you two on one team vs AI teams: 2:6 (one AI team), 2:1,1,1,1,1,1 (all unallied), "
                         "2:3,2,1 (mixed); no value = random AI split")
    a = ap.parse_args(argv)
    profile = {}
    if a.profile:
        profile = json.loads(Path(a.profile).read_text())
    elif a.src:
        from .profile import build_profile, expand
        profile = build_profile(expand(a.src))
    try:
        allies = parse_allies(a.allies) if a.allies is not None else None
        st = settings_from(profile, a.size, a.players, a.underground, a.seed,
                           a.factions.split(",") if a.factions else None, a.water, allies)
    except GenError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    try:
        m, pack, info = generate(st)
    except GenError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    write_map(m, a.out)
    if a.template_out:
        skel = Path(__file__).resolve().parents[2] / "reference" / "templates" / "Jebus Cross.h3t"
        Path(a.template_out).write_bytes(render_template(pack, skel.read_bytes()))
    print(json.dumps({"out": a.out, **info}))
    if info.get("violations"):
        print("warning: no variant of this seed met every balance threshold; the map is valid but "
              "check: " + "; ".join(map(str, info["violations"])) + " (try another --seed)", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
