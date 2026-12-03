"""Render an .h3m as a PNG minimap (terrain colours, obstacles darker, objects marked).

    python tools/minimap.py map.h3m [--out map.png] [--scale 4] [--level 0]

Pure standard library (zlib + struct PNG writer). Colours: terrain like the H3 minimap;
blocked obstacle tiles darkened; towns white, mines yellow, monsters red, other
visitable objects cyan, roads light brown.
"""
import argparse
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import read_map  # noqa: E402
from mapgen.grid import build_grid, object_type, visit_tiles, MONSTER_IDS, TOWN_IDS  # noqa: E402

COLORS = [(82, 57, 8), (222, 206, 140), (0, 140, 0), (230, 230, 240), (74, 132, 107), (132, 115, 49),
          (132, 132, 132), (74, 74, 74), (8, 82, 148), (0, 0, 0), (100, 140, 80), (190, 120, 60)]


def png(path, w, h, rows):
    raw = b"".join(b"\0" + bytes(r) for r in rows)

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    Path(path).write_bytes(data)


def render(m, level=0, scale=4):
    g = build_grid(m)
    S = g.size
    tiles = m["terrain"]["tiles"]
    img = [[(0, 0, 0)] * S for _ in range(S)]
    for y in range(S):
        for x in range(S):
            c = COLORS[g.terrain[level][y][x]]
            if g.blocked[level][y][x] and g.visitable[level][y][x] < 0:
                c = tuple(v * 55 // 100 for v in c)
            if tiles[((level * S + y) * S + x) * 7 + 4]:
                c = (200, 170, 120)
            img[y][x] = c
    for o in m["objects"]:
        tid, _ = object_type(m, o)
        if o["pos"][2] != level:
            continue
        col = (255, 255, 255) if tid in TOWN_IDS else (255, 220, 0) if tid in (53, 220) else \
            (230, 30, 30) if tid in MONSTER_IDS else (0, 230, 230)
        for (x, y, z) in visit_tiles(m, o):
            if 0 <= x < S and 0 <= y < S:
                img[y][x] = col
    rows = []
    for y in range(S):
        row = []
        for x in range(S):
            row += list(img[y][x]) * scale
        rows += [row] * scale
    return S * scale, rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("map")
    ap.add_argument("--out")
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--level", type=int, default=0)
    a = ap.parse_args(argv)
    m = read_map(a.map)
    n, rows = render(m, a.level, a.scale)
    out = a.out or str(Path(a.map).with_suffix(f".L{a.level}.png"))
    png(out, n, n, rows)
    print(out)


if __name__ == "__main__":
    main()
