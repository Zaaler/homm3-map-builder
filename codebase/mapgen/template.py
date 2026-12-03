"""HotA random-map template (.h3t) reader/writer and zone-graph model (S7).

    python -m mapgen.template <file.h3t|dir> [--roundtrip] [--show]

File layout (HotA 1.7+ template editor): latin-1 text, tab-separated cells, three header
rows (group / subgroup / column name), then data rows. Column groups:
  Pack (cols 0-14)  Map (15-27)  Zone (28-126)  Connections (127-139)
A row whose "Map / Name" cell is filled starts a new map (a template pack may hold
several); zone and connection cells continue in the same rows independently.

Low level: ``read_cells(bytes) -> (rows, eols)`` and ``write_cells`` are exact inverses.
High level: ``parse(bytes) -> Pack`` with ``TemplateMap`` (zones + connections), and
``render(pack, skeleton_bytes)`` writes a pack back using a reference file's headers.
"""
import argparse
import csv
import io
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

FACTIONS = ["Castle", "Rampart", "Tower", "Inferno", "Necropolis", "Dungeon", "Stronghold",
            "Fortress", "Conflux", "Cove", "Factory", "Bulwark"]
RESOURCES = ["Wood", "Mercury", "Ore", "Sulfur", "Crystal", "Gems", "Gold"]
TERRAINS = ["Dirt", "Sand", "Grass", "Snow", "Swamp", "Rough", "Cave", "Lava", "Highlands", "Wasteland"]
# template terrain column -> h3m terrain id
TERRAIN_ID = {"Dirt": 0, "Sand": 1, "Grass": 2, "Snow": 3, "Swamp": 4, "Rough": 5, "Cave": 6,
              "Lava": 7, "Highlands": 10, "Wasteland": 11}
STRENGTHS = ["none", "weak", "avg", "strong"]


# ------------------------------------------------------------------ cell level
def read_cells(data: bytes):
    parts = re.split(rb"(\r\n|\n)", data)
    lines, eols = parts[0::2], parts[1::2]
    rows = [ln.decode("latin-1").split("\t") for ln in lines]
    return rows, [e.decode() for e in eols]


def write_cells(rows, eols) -> bytes:
    out = []
    for i, r in enumerate(rows):
        out.append("\t".join(r))
        if i < len(eols):
            out.append(eols[i])
    return "".join(out).encode("latin-1")


def quoted_rows(data: bytes):
    """Rows as the template editor means them: quoted cells may contain newlines/tabs."""
    text = data.decode("latin-1")
    return [r for r in csv.reader(io.StringIO(text, newline=""), delimiter="	")]


def column_index(rows):
    """{(group, subgroup, name): column} from the 3 header rows (repeated names get #2, #3)."""
    idx, grp, sub, seen = {}, "", "", {}
    for i, name in enumerate(rows[2]):
        if i < len(rows[0]) and rows[0][i]:
            grp = rows[0][i]
        if i < len(rows[1]) and rows[1][i]:
            sub = rows[1][i]
        key = (grp, sub, name)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key = (grp, sub, f"{name}#{seen[key]}")
        idx[key] = i
    return idx


# ------------------------------------------------------------------ model
@dataclass
class Zone:
    id: int
    kind: str = "treasure"            # human / computer / treasure / junction
    base_size: int = 10
    owner: int = 0                     # player number (1-based) for start zones, 0 otherwise
    player_towns: int = 0
    player_castles: int = 0
    neutral_towns: int = 0
    neutral_castles: int = 0
    town_types: list = field(default_factory=lambda: list(FACTIONS))
    mines: dict = field(default_factory=dict)       # resource -> minimum count
    terrain_match_town: bool = False
    terrains: list = field(default_factory=list)
    monsters: str = "avg"
    treasure: list = field(default_factory=list)    # [(low, high, density)] x <=3
    image: tuple = (0, 0)
    extra: dict = field(default_factory=dict)       # every other non-empty zone cell


@dataclass
class Connection:
    a: int
    b: int
    value: int = 0
    wide: bool = False
    border_guard: bool = False
    road: str = ""
    type: str = ""
    fictive: bool = False
    extra: dict = field(default_factory=dict)


@dataclass
class TemplateMap:
    name: str
    min_size: int = 1
    max_size: int = 49
    zones: list = field(default_factory=list)
    connections: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def players(self):
        return sum(1 for z in self.zones if z.kind in ("human", "computer"))


@dataclass
class Pack:
    name: str
    description: str = ""
    maps: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


def _int(s, default=0):
    try:
        return int(s)
    except (TypeError, ValueError):
        return default


def parse(data: bytes) -> Pack:
    rows = quoted_rows(data)
    col = column_index(rows)
    body = [r for r in rows[3:]]

    def cell(r, key):
        i = col.get(key)
        return r[i] if i is not None and i < len(r) else ""

    first = body[0]
    pack = Pack(cell(first, ("Pack", "Options", "Name")), cell(first, ("Pack", "Options", "Description")))
    pack.extra = {k: cell(first, k) for k in col if k[0] == "Pack" and cell(first, k)}
    cur = None
    for r in body:
        if not any(c.strip() for c in r):
            continue
        name = cell(r, ("Map", "Options", "Name"))
        if name:
            cur = TemplateMap(name, _int(cell(r, ("Map", "Options", "Minimum Size")), 1),
                              _int(cell(r, ("Map", "Options", "Maximum Size")), 49))
            cur.extra = {k: cell(r, k) for k in col if k[0] == "Map" and cell(r, k)}
            pack.maps.append(cur)
        zid = cell(r, ("Zone", "Options", "Id"))
        if zid and cur is not None:
            z = Zone(_int(zid))
            for kind, key in (("human", "human start"), ("computer", "computer start"),
                              ("treasure", "Treasure"), ("junction", "Junction")):
                if cell(r, ("Zone", "Type", key)):
                    z.kind = kind
                    break
            z.base_size = _int(cell(r, ("Zone", "Type", "Base Size")), 10)
            z.owner = _int(cell(r, ("Zone", "Player towns", "Ownership")))
            z.player_towns = _int(cell(r, ("Zone", "Player towns", "Minimum towns")))
            z.player_castles = _int(cell(r, ("Zone", "Player towns", "Minimum castles")))
            z.neutral_towns = _int(cell(r, ("Zone", "Neutral towns", "Minimum towns")))
            z.neutral_castles = _int(cell(r, ("Zone", "Neutral towns", "Minimum castles")))
            z.town_types = [f for f in FACTIONS if cell(r, ("Zone", "Town types", f))]
            z.mines = {res: _int(cell(r, ("Zone", "Minimum mines", res))) for res in RESOURCES
                       if _int(cell(r, ("Zone", "Minimum mines", res)))}
            z.terrain_match_town = bool(cell(r, ("Zone", "Terrain", "Match to town")))
            z.terrains = [t for t in TERRAINS if cell(r, ("Zone", "Terrain", t))]
            z.monsters = cell(r, ("Zone", "Monsters", "Strength")) or "avg"
            for n in ("", "#2", "#3"):
                lo = cell(r, ("Zone", "Treasure", "Low" + n))
                hi = cell(r, ("Zone", "Treasure", "High" + n))
                de = cell(r, ("Zone", "Treasure", "Density" + n))
                if lo or hi or de:
                    z.treasure.append((_int(lo), _int(hi), _int(de)))
            img = cell(r, ("Zone", "Options", "Image settings")).split()
            z.image = (_int(img[0]), _int(img[1])) if len(img) >= 2 else (0, 0)
            used = {"Id", "human start", "computer start", "Treasure", "Junction", "Base Size",
                    "Ownership", "Image settings"}
            z.extra = {k: cell(r, k) for k in col if k[0] == "Zone" and cell(r, k)
                       and k[1] not in ("Town types", "Minimum mines", "Terrain", "Treasure",
                                        "Player towns", "Neutral towns")
                       and k[2] not in used and k[:2] != ("Zone", "Monsters")}
            for f in FACTIONS:
                if cell(r, ("Zone", "Monsters", f)):
                    z.extra.setdefault("monster_factions", []).append(f)
            for k in (("Zone", "Monsters", "Neutral"), ("Zone", "Monsters", "Match to town")):
                if cell(r, k):
                    z.extra[k] = cell(r, k)
            cur.zones.append(z)
        za = cell(r, ("Connections", "Zones", "Zone 1"))
        if za and cur is not None:
            c = Connection(_int(za), _int(cell(r, ("Connections", "Zones", "Zone 2"))),
                           _int(cell(r, ("Connections", "Options", "Value"))),
                           bool(cell(r, ("Connections", "Options", "Wide"))),
                           bool(cell(r, ("Connections", "Options", "Border Guard"))),
                           cell(r, ("Connections", "Options", "Road")),
                           cell(r, ("Connections", "Options", "Type")),
                           bool(cell(r, ("Connections", "Options", "Fictive"))))
            c.extra = {k: cell(r, k) for k in col if k[0] == "Connections" and k[1] == "Restrictions" and cell(r, k)}
            cur.connections.append(c)
    return pack


def render(pack: Pack, skeleton: bytes) -> bytes:
    """Write a Pack using the header rows (and EOL style) of a reference template."""
    rows = quoted_rows(skeleton)
    _, eols = read_cells(skeleton)
    head = rows[:3]
    width = len(head[2])
    col = column_index(rows)
    eol = eols[0] if eols else "\r\n"
    nrows = max(sum(max(len(m.zones), len(m.connections), 1) for m in pack.maps), 1)
    body = [[""] * width for _ in range(nrows)]

    def put(r, key, v):
        if key in col and v not in (None, "", 0, False):
            body[r][col[key]] = "x" if v is True else str(v)

    # pack row: copy field counts from the skeleton
    for i in range(7):
        body[0][i] = rows[3][i]
    for k, v in pack.extra.items():
        put(0, k, v)
    put(0, ("Pack", "Options", "Name"), pack.name)
    put(0, ("Pack", "Options", "Description"), pack.description)
    r0 = 0
    for m in pack.maps:
        put(r0, ("Map", "Options", "Name"), m.name)
        put(r0, ("Map", "Options", "Minimum Size"), m.min_size)
        put(r0, ("Map", "Options", "Maximum Size"), m.max_size)
        for k, v in m.extra.items():   # raw cells win (e.g. size given as "x")
            put(r0, k, v)
        for j, z in enumerate(m.zones):
            r = r0 + j
            put(r, ("Zone", "Options", "Id"), z.id)
            put(r, ("Zone", "Type", {"human": "human start", "computer": "computer start",
                                     "treasure": "Treasure", "junction": "Junction"}[z.kind]), True)
            put(r, ("Zone", "Type", "Base Size"), z.base_size)
            put(r, ("Zone", "Player towns", "Ownership"), z.owner)
            put(r, ("Zone", "Player towns", "Minimum towns"), z.player_towns)
            put(r, ("Zone", "Player towns", "Minimum castles"), z.player_castles)
            put(r, ("Zone", "Neutral towns", "Minimum towns"), z.neutral_towns)
            put(r, ("Zone", "Neutral towns", "Minimum castles"), z.neutral_castles)
            for f in z.town_types:
                put(r, ("Zone", "Town types", f), True)
            for res, n in z.mines.items():
                put(r, ("Zone", "Minimum mines", res), n)
            put(r, ("Zone", "Terrain", "Match to town"), z.terrain_match_town)
            for t in z.terrains:
                put(r, ("Zone", "Terrain", t), True)
            put(r, ("Zone", "Monsters", "Strength"), z.monsters)
            for f in z.extra.get("monster_factions", []):
                put(r, ("Zone", "Monsters", f), True)
            for n, (lo, hi, de) in zip(("", "#2", "#3"), z.treasure):
                put(r, ("Zone", "Treasure", "Low" + n), lo)
                put(r, ("Zone", "Treasure", "High" + n), hi)
                put(r, ("Zone", "Treasure", "Density" + n), de)
            put(r, ("Zone", "Options", "Image settings"), f"{z.image[0]} {z.image[1]}")
            for k, v in z.extra.items():
                if isinstance(k, tuple):
                    put(r, k, v)
        for j, c in enumerate(m.connections):
            r = r0 + j
            put(r, ("Connections", "Zones", "Zone 1"), c.a)
            put(r, ("Connections", "Zones", "Zone 2"), c.b)
            put(r, ("Connections", "Options", "Value"), c.value)
            put(r, ("Connections", "Options", "Wide"), c.wide)
            put(r, ("Connections", "Options", "Border Guard"), c.border_guard)
            put(r, ("Connections", "Options", "Road"), c.road)
            put(r, ("Connections", "Options", "Type"), c.type)
            put(r, ("Connections", "Options", "Fictive"), c.fictive)
            for k, v in c.extra.items():
                put(r, k, v)
        r0 += max(len(m.zones), len(m.connections), 1)
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter="	", lineterminator=eol).writerows(head + body)
    return buf.getvalue().encode("latin-1")


def summary(pack: Pack) -> str:
    out = [f"pack {pack.name!r}: {len(pack.maps)} map(s)"]
    for m in pack.maps:
        kinds = {}
        for z in m.zones:
            kinds[z.kind] = kinds.get(z.kind, 0) + 1
        out.append(f"  map {m.name!r} size {m.min_size}-{m.max_size} players {m.players} "
                   f"zones {len(m.zones)} {kinds} connections {len(m.connections)}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--roundtrip", action="store_true", help="cell-level and model-level round trip")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    files = []
    for p in a.paths:
        p = Path(p)
        files += sorted(list(p.rglob("*.h3t")) + list(p.rglob("*.txt"))) if p.is_dir() else [p]
    ok = 0
    for f in files:
        data = f.read_bytes()
        try:
            rows, eols = read_cells(data)
            exact = write_cells(rows, eols) == data
            pack = parse(data)
            again = parse(render(pack, data))
            model_ok = again == pack
        except Exception as e:  # noqa: BLE001
            print(f.name, "ERROR", repr(e))
            continue
        ok += exact and model_ok
        if a.roundtrip:
            print(f"{f.name:40s} bytes {'OK' if exact else 'DIFF'}  model {'OK' if model_ok else 'DIFF'}  "
                  f"maps {len(pack.maps)} zones {sum(len(m.zones) for m in pack.maps)}")
        if a.show:
            print(summary(pack))
    print(f"{ok}/{len(files)} templates round-trip")
    return 0 if ok == len(files) else 1


if __name__ == "__main__":
    sys.exit(main())
