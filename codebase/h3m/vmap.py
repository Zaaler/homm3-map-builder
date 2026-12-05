"""Read VCMI `.vmap` maps (zip of commented JSON) into the subset of the `.h3m` dict that the
map tools use (header size/levels, terrain tiles, templates, objects).

    from h3m.vmap import read_vmap
    m = read_vmap("rmg_1000.vmap")     # m["terrain"]["tiles"], m["templates"], m["objects"]

Used for maps from VCMI's random map generator (`tools/vcmi_rmg.py`), which can only be saved
as .vmap. The result works with `tools/render_map.py` and anything that reads
terrain/roads/rivers and object footprints. It is NOT a full .h3m dict: object properties
(guards, rewards, town buildings...) stay as VCMI JSON in `object["vcmi"]`, and the object's
type is given by VCMI names (`type`, `subtype`) rather than h3m class ids.

Layout (from VCMI lib/mapping/MapFormatJson.cpp, used as a specification only):
* `header.json`: `mapLevels` {surface/underground: {width, height, index}}, players, name...
* `<level>_terrain.json`: rows of strings, one per tile:
  `<ter><view><flip>[<road><dir><flip>][<river><dir><flip>]`, e.g. `hl108_rw12_` or `dt27_pg3-`.
  Flip codes `_ - | +` = 0..3 (bit 0 horizontal, bit 1 vertical); the terrain/river/road flips
  pack into one byte exactly like the h3m tile flags (bits 0-1, 2-3, 4-5).
* `objects.json`: list (or dict in some versions) of objects with `type`, `subtype`, `x`, `y`,
  `l`, `template` {animation, mask, visitableFrom}, `options`.
  Mask rows run top to bottom and the last column/row is the object's anchor tile (x, y).
  Mask letters: V visible passable, B blocked, A blocked+visitable, T/H invisible
  visitable/blocked, 0 empty.
"""
import json
import re
import zipfile
from pathlib import Path

TERRAIN = {"dt": 0, "sa": 1, "gr": 2, "sn": 3, "sw": 4, "rg": 5, "sb": 6, "lv": 7, "wt": 8, "rc": 9,
           "hl": 10, "ws": 11}
ROAD = {"pd": 1, "pg": 2, "pc": 3}
RIVER = {"rw": 1, "ri": 2, "rm": 3, "rl": 4}
FLIP = {"_": 0, "-": 1, "|": 2, "+": 3}
PLAYERS = ["red", "blue", "tan", "green", "orange", "purple", "teal", "pink"]
LEVEL_NAMES = ["surface", "underground"]

_TILE = re.compile(r"([a-z]{2})(\d+)([_\-|+])")
_COMMENT = re.compile(r"^\s*//.*$", re.M)


def _json(z, name):
    return json.loads(_COMMENT.sub("", z.read(name).decode("utf-8")))


def parse_tile(s):
    """'hl108_rw12_' -> (terrain, view, river, river_dir, road, road_dir, flags)."""
    parts = _TILE.findall(s)
    if not parts:
        raise ValueError(f"bad tile {s!r}")
    code, view, fl = parts[0]
    ter, flags = TERRAIN.get(code, 255), FLIP[fl]
    river = rdir = road = odir = 0
    for code, n, fl in parts[1:]:
        if code in ROAD:
            road, odir, flags = ROAD[code], int(n), flags | FLIP[fl] << 4
        elif code in RIVER:
            river, rdir, flags = RIVER[code], int(n), flags | FLIP[fl] << 2
    return ter, int(view), river, rdir, road, odir, flags


def _masks(mask):
    """VCMI mask rows -> h3m-style (block[6], visit[6]) bytes; bit (7-dx) of byte (5-dy) where
    dx/dy count left/up from the anchor; block bit 1 = passable."""
    block, visit = [0xFF] * 6, [0] * 6
    h = len(mask)
    for r, row in enumerate(mask):
        dy = h - 1 - r
        w = len(row)
        for c, ch in enumerate(row):
            dx = w - 1 - c
            if dy > 5 or dx > 7:
                continue
            bit = 1 << (7 - dx)
            if ch in "BAHT":
                block[5 - dy] &= ~bit & 0xFF
            if ch in "AT":
                visit[5 - dy] |= bit
    return block, visit


def read_vmap(path):
    z = zipfile.ZipFile(Path(path))
    header = _json(z, "header.json")
    levels = sorted(header["mapLevels"].items(), key=lambda kv: kv[1]["index"])
    S = levels[0][1]["width"]
    tiles = bytearray()
    for name, info in levels:
        rows = _json(z, f"{name}_terrain.json")
        for row in rows:
            for cell in row:
                tiles += bytes(parse_tile(cell))
    raw = _json(z, "objects.json")
    raw = list(raw.values()) if isinstance(raw, dict) else raw
    templates, tindex, objects = [], {}, []
    for o in raw:
        t = o.get("template", {})
        key = (t.get("animation", ""), tuple(t.get("mask", [])))
        if key not in tindex:
            block, visit = _masks(t.get("mask", []))
            tindex[key] = len(templates)
            templates.append({"def": Path(t.get("animation", "")).name + ".def", "block": block,
                              "visit": visit, "vcmi_animation": t.get("animation", ""),
                              "group": 0 if o["type"] in OBSTACLE_TYPES else 1})
        owner = (o.get("options") or {}).get("owner")
        objects.append({"pos": [o["x"], o["y"], o.get("l", 0)], "template": tindex[key],
                        "type": o["type"], "subtype": o.get("subtype"),
                        "owner": PLAYERS.index(owner) if owner in PLAYERS else 255, "vcmi": o})
    return {"header": {"size": S, "has_underground": len(levels) > 1, "underground": len(levels) > 1,
                       "vcmi": header,
                       "name": header.get("name")},
            "terrain": {"tiles": bytes(tiles)}, "templates": templates, "objects": objects,
            "format": "vmap"}


# VCMI object types that are pure decoration (drawn first, like h3m templates of group 0)
OBSTACLE_TYPES = {
    "rock", "rubble", "mountain", "trees", "spruces", "pineTrees", "deadVegetation", "crater",
    "lavaFlow", "outcropping", "dirtHills", "shrub", "swampFoliage", "flowers", "mandrake", "stump",
    "lake", "frozenLake", "reef", "oakTrees", "palms", "cactus", "desertHills", "grassHills",
    "lavaLake", "barchanDunes", "sandDune", "sandPit", "limestoneLake", "iceBlock", "mushrooms",
    "brush", "bush", "hole", "kelp", "swampTrees", "volcano", "willowTrees", "yuccaTrees",
    "roughHills", "snowHills", "swampHills", "dirtLake", "fir", "frozenTree", "obstacle",
}
