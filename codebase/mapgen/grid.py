"""Spatial view of a decoded .h3m map: terrain, object footprints, passability, regions.

Footprint rule (VCMI ObjectTemplate::readMap): for mask byte i (0..5) and bit j (0..7),
the tile at anchor - (7 - j, 5 - i) is BLOCKED when the block bit is 0 and VISITABLE
when the visit bit is 1. The anchor is the object's bottom-right tile.
"""
from collections import deque
from dataclasses import dataclass, field

# terrain ids (H3 + HotA)
DIRT, SAND, GRASS, SNOW, SWAMP, ROUGH, SUBTERRANEAN, LAVA, WATER, ROCK, HIGHLANDS, WASTELAND = range(12)
TERRAIN_NAMES = ["dirt", "sand", "grass", "snow", "swamp", "rough", "subterranean", "lava",
                 "water", "rock", "highlands", "wasteland"]

# object ids used for connectivity / analysis
TOWN_IDS = (77, 98)
HERO_IDS = (34, 70)
MONSTER_IDS = (54, 71, 72, 73, 74, 75, 162, 163, 164)
MINE_ID, ABANDONED_MINE_ID = 53, 220
TWO_WAY_MONOLITH, ONE_WAY_ENTRANCE, ONE_WAY_EXIT = 45, 43, 44
SUBTERRANEAN_GATE, WHIRLPOOL = 103, 111
SHIPYARD, BOAT = 87, 8
# objects that disappear when visited (fought / picked up) or that a hero can walk off
REMOVABLE_IDS = frozenset((5, 65, 66, 67, 68, 69, 76, 79, 93, 101, 12, 29, 82, 86) +
                          MONSTER_IDS + HERO_IDS)
BORDER_GUARD, BORDER_GATE, KEYMASTER, QUEST_GUARD, GARRISON, GARRISON2 = 9, 212, 10, 215, 33, 219


def footprint(tmpl):
    """Yield (dx, dy, blocked, visitable) offsets (subtract from the anchor)."""
    for i in range(6):
        b, v = tmpl["block"][i], tmpl["visit"][i]
        for j in range(8):
            blocked = ((b >> j) & 1) == 0
            visitable = ((v >> j) & 1) == 1
            if blocked or visitable:
                yield 7 - j, 5 - i, blocked, visitable


@dataclass
class Grid:
    size: int
    levels: int
    terrain: list            # [z][y][x] terrain id
    blocked: list            # [z][y][x] bool
    visitable: list          # [z][y][x] index of a visitable object or -1
    owner_obj: dict = field(default_factory=dict)   # (x,y,z) -> object index (anchor)

    def inside(self, x, y, z=0):
        return 0 <= x < self.size and 0 <= y < self.size and 0 <= z < self.levels

    def passable(self, x, y, z, allow_water=False):
        t = self.terrain[z][y][x]
        if t == ROCK or (t == WATER and not allow_water):
            return False
        return (not self.blocked[z][y][x]) or self.visitable[z][y][x] >= 0


def build_grid(m: dict, skip_removable: bool = False) -> Grid:
    """skip_removable: leave out guards, pickups and heroes (the map after they are cleared)."""
    size = m["header"]["size"]
    levels = 2 if m["header"]["underground"] else 1
    tiles = m["terrain"]["tiles"]
    terrain = [[[tiles[((z * size + y) * size + x) * 7] for x in range(size)] for y in range(size)]
               for z in range(levels)]
    blocked = [[[False] * size for _ in range(size)] for _ in range(levels)]
    visitable = [[[-1] * size for _ in range(size)] for _ in range(levels)]
    templates = m["templates"]
    for idx, o in enumerate(m["objects"]):
        ax, ay, az = o["pos"]
        if az >= levels:
            continue
        t = templates[o["template"]]
        if skip_removable and t["id"] in REMOVABLE_IDS:
            continue
        for dx, dy, bl, vi in footprint(t):
            x, y = ax - dx, ay - dy
            if 0 <= x < size and 0 <= y < size:
                if bl:
                    blocked[az][y][x] = True
                if vi:
                    visitable[az][y][x] = idx
    return Grid(size, levels, terrain, blocked, visitable)


def object_type(m, o):
    t = m["templates"][o["template"]]
    return t["id"], t["subid"]


def visit_tiles(m, o):
    t = m["templates"][o["template"]]
    ax, ay, az = o["pos"]
    return [(ax - dx, ay - dy, az) for dx, dy, bl, vi in footprint(t) if vi]


def regions(g: Grid, allow_water=False):
    """Label 8-connected passable components. Returns (labels[z][y][x], count)."""
    lab = [[[-1] * g.size for _ in range(g.size)] for _ in range(g.levels)]
    n = 0
    for z in range(g.levels):
        for y in range(g.size):
            for x in range(g.size):
                if lab[z][y][x] != -1 or not g.passable(x, y, z, allow_water):
                    continue
                q = deque([(x, y)])
                lab[z][y][x] = n
                while q:
                    cx, cy = q.popleft()
                    for ddx in (-1, 0, 1):
                        for ddy in (-1, 0, 1):
                            nx, ny = cx + ddx, cy + ddy
                            if (0 <= nx < g.size and 0 <= ny < g.size and lab[z][ny][nx] == -1
                                    and g.passable(nx, ny, z, allow_water)):
                                lab[z][ny][nx] = n
                                q.append((nx, ny))
                n += 1
    return lab, n


def connectivity(m: dict, g: Grid):
    """Union regions linked by teleports, gates and (if any shipyard/boat exists) water.

    Returns (find, labels) where find(label) gives the merged component id.
    """
    has_ships = any(object_type(m, o)[0] in (SHIPYARD, BOAT) for o in m["objects"])
    lab, n = regions(g, allow_water=has_ships)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        if a >= 0 and b >= 0:
            parent[find(a)] = find(b)

    groups = {}
    for o in m["objects"]:
        tid, sub = object_type(m, o)
        if tid in (TWO_WAY_MONOLITH, ONE_WAY_ENTRANCE, ONE_WAY_EXIT, SUBTERRANEAN_GATE, WHIRLPOOL):
            key = ("gate",) if tid == SUBTERRANEAN_GATE else (tid if tid == TWO_WAY_MONOLITH else "oneway", sub)
            for (x, y, z) in visit_tiles(m, o):
                if g.inside(x, y, z) and lab[z][y][x] >= 0:
                    groups.setdefault(key, []).append(lab[z][y][x])
                    break
    for key, labs in groups.items():
        if key == ("gate",):
            # subterranean gates link to the nearest gate on the other level; approximate by
            # linking all gate regions together
            pass
        for a in labs[1:]:
            union(labs[0], a)
    return find, lab
