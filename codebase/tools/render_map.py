"""Render an .h3m with the game's own sprites: terrain, rivers, roads and every object.

    python tools/render_map.py map.h3m [--level 0] [--out map.L0.full.png] [--half]
        [--h3data "<HoMM 3 Complete>/Data"] [--hota "<My Games>/vcmi/Mods/hota"]

32 px per tile, as in the game (an XL map is 4608 x 4608 px). `--half` also writes a
half-size copy. Needs Pillow and numpy (`pip install pillow numpy`).

Sprite sources, all read-only:
  * HoMM3 Complete `H3sprite.lod` and `H3ab_spr.lod` (.def sprites);
  * the VCMI HotA mod `content.zip` files (.def sprites, .png frames and .json animations),
    which take precedence, as they do in VCMI. HotA's own HotA.lod has scrambled names.

DEF format (as read by VCMI's CDefFile): header (type, w, h, blocks, 256-colour palette),
blocks of frame names and offsets; each frame has a 32-byte header and one of four pixel
encodings (raw, RLE with u32 row offsets, RLE with packed 5-bit lengths, and the same in
32-pixel segments). Palette indices 0-7 of object sprites are transparency and shadow.
"""
import argparse
import glob
import io
import json
import os
import struct
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lod  # noqa: E402
from h3m import read_map  # noqa: E402

DOCS = Path.home() / "OneDrive" / "Documents"
DEFAULT_H3 = Path(__file__).resolve().parents[2] / "GOG Galaxy" / "Games" / "HoMM 3 Complete" / "Data"
if not DEFAULT_H3.exists():
    DEFAULT_H3 = Path.home() / "OneDrive" / "Desktop" / "GOG Galaxy" / "Games" / "HoMM 3 Complete" / "Data"
DEFAULT_HOTA = DOCS / "My Games" / "vcmi" / "Mods" / "hota"

T = 32
TERRAIN_DEF = ["DIRTTL", "SANDTL", "GRASTL", "SNOWTL", "SWMPTL", "ROUGTL", "SUBBTL", "LAVATL",
               "WATRTL", "ROCKTL"]
TERRAIN_PNG = {10: "hglnt{:03d}.png", 11: "wstlt{:03d}.png"}       # highlands, wasteland (HotA)
RIVER_DEF = {1: "CLRRVR", 2: "ICYRVR", 3: "MUDRVR", 4: "LAVRVR"}
ROAD_DEF = {1: "DIRTRD", 2: "GRAVRD", 3: "COBBRD"}
PLAYER_RGB = [(255, 0, 0), (49, 82, 255), (156, 115, 82), (66, 148, 41), (255, 132, 0),
              (140, 41, 165), (8, 156, 165), (198, 123, 140)]
# object sprites: palette indices 0-7 are special (VCMI): transparent, shadow border, shadow body
SPECIAL = {0: (0, 0, 0, 0), 1: (0, 0, 0, 64), 2: (0, 0, 0, 64), 3: (0, 0, 0, 128), 4: (0, 0, 0, 128),
           5: (0, 0, 0, 0), 6: (0, 0, 0, 128), 7: (0, 0, 0, 64)}


# ------------------------------------------------------------------ DEF decoding
def decode_def(data, special=True):
    """{group: [RGBA Image of full size]} for a .def file."""
    typ, _w, _h, nblocks = struct.unpack_from("<4I", data, 0)
    pal = [tuple(data[16 + 3 * i:19 + 3 * i]) + (255,) for i in range(256)]
    if special:
        for k, v in SPECIAL.items():
            pal[k] = v
    flat = bytes(c for p in pal for c in p)
    pos = 16 + 768
    groups = {}
    for _ in range(nblocks):
        gid, n = struct.unpack_from("<2I", data, pos)
        pos += 16 + 13 * n
        offs = struct.unpack_from(f"<{n}I", data, pos)
        pos += 4 * n
        groups[gid] = [_frame(data, o, flat) for o in offs]
    return groups


def _frame(data, off, flat_pal):
    size, fmt, fw, fh, w, h, left, top = struct.unpack_from("<6I2i", data, off)
    base = off + 32
    px = bytearray(w * h)
    if fmt == 0:
        px[:] = data[base:base + w * h]
    elif fmt == 1:
        rows = struct.unpack_from(f"<{h}I", data, base)
        for y in range(h):
            p = base + rows[y]
            x = 0
            while x < w:
                code, n = data[p], data[p + 1] + 1
                p += 2
                if code == 0xFF:
                    px[y * w + x:y * w + x + n] = data[p:p + n]
                    p += n
                else:
                    px[y * w + x:y * w + x + n] = bytes([code]) * n
                x += n
    elif fmt in (2, 3):
        p = base + struct.unpack_from("<H", data, base)[0]
        for y in range(h):
            if fmt == 3:
                p = base + struct.unpack_from("<H", data, base + y * 2 * (w // 32))[0]
            x = 0
            while x < w:
                seg = data[p]
                p += 1
                code, n = seg >> 5, (seg & 31) + 1
                if code == 7:
                    px[y * w + x:y * w + x + n] = data[p:p + n]
                    p += n
                else:
                    px[y * w + x:y * w + x + n] = bytes([code]) * n
                x += n
    img = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    if w and h:
        part = Image.frombytes("P", (w, h), bytes(px))
        part.putpalette(flat_pal, rawmode="RGBA")
        img.paste(part.convert("RGBA"), (left, top))
    return img


# ------------------------------------------------------------------ sprite sources
class Sprites:
    def __init__(self, h3data, hota):
        self.lods = []
        for name in ("H3ab_spr.lod", "H3sprite.lod"):
            p = Path(h3data) / name
            if p.exists():
                self.lods.append((str(p), lod.entries(str(p))))
        self.zip_index = {}
        self.zips = {}
        for z in sorted(glob.glob(str(Path(hota) / "**" / "content.zip"), recursive=True)):
            zf = zipfile.ZipFile(z)
            self.zips[z] = zf
            for n in zf.namelist():
                if not n.endswith("/"):
                    self.zip_index.setdefault(os.path.basename(n).lower(), (z, n))
        self.missing = set()

    def raw(self, filename):
        hit = self.zip_index.get(filename.lower())
        if hit:
            return self.zips[hit[0]].read(hit[1])
        for path, ent in self.lods:
            if filename.upper() in ent:
                return lod.read(path, filename)
        return None

    @lru_cache(None)
    def def_groups(self, name, special=True):
        stem = name.rsplit(".", 1)[0]
        data = self.raw(stem + ".def")
        if data is not None:
            try:
                return decode_def(data, special)
            except Exception:  # noqa: BLE001
                pass
        data = self.raw(stem + ".json")            # VCMI animation of .png frames
        if data is not None:
            try:
                anim = json.loads(data)
                hit = self.zip_index.get((stem + ".json").lower())
                folder = os.path.dirname(hit[1]) if hit else ""
                groups = {}
                for im in anim.get("images", []):
                    f = im["file"]
                    raw = self.raw(os.path.basename(f))
                    if raw is None and folder:
                        raw = self.zips[hit[0]].read(folder + "/" + f) if folder + "/" + f in self.zips[hit[0]].namelist() else None
                    if raw is None:
                        continue
                    groups.setdefault(im.get("group", 0), []).append(_png_rgba(raw))
                if groups:
                    return groups
            except Exception:  # noqa: BLE001
                pass
        self.missing.add(name)
        return None

    def first_frame(self, name):
        g = self.def_groups(name)
        if not g:
            return None
        frames = g.get(0) or next(iter(g.values()))
        return frames[0] if frames else None

    @lru_cache(None)
    def png(self, filename):
        raw = self.raw(filename)
        return Image.open(io.BytesIO(raw)).convert("RGBA") if raw else None


def _png_rgba(raw):
    """PNG frame as RGBA; HoMM3-style key colours (pure cyan, magenta) become transparent."""
    import numpy as np
    a = np.array(Image.open(io.BytesIO(raw)).convert("RGBA"))
    rgb = a[..., :3]
    key = ((rgb == (0, 255, 255)).all(-1)) | ((rgb == (255, 0, 255)).all(-1))
    a[key] = 0
    return Image.fromarray(a, "RGBA")


def _flip(img, flags, bx, by):
    if flags & bx:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    if flags & by:
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    return img


def tile_frame(sp, deffile, view, special):
    g = sp.def_groups(deffile, special)
    if not g:
        return None
    frames = [f for k in sorted(g) for f in g[k]]
    return frames[view] if view < len(frames) else None


# ------------------------------------------------------------------ render
def render(m, sp, level=0):
    S = m["header"]["size"] if "size" in m["header"] else int((len(m["terrain"]["tiles"]) // 7 // (2 if m["header"].get("has_underground") else 1)) ** 0.5)
    tiles = m["terrain"]["tiles"]
    img = Image.new("RGBA", (S * T, S * T), (0, 0, 0, 255))
    at = lambda x, y: ((level * S + y) * S + x) * 7  # noqa: E731
    for y in range(S):
        for x in range(S):
            i = at(x, y)
            ter, view, flags = tiles[i], tiles[i + 1], tiles[i + 6]
            if ter in TERRAIN_PNG:
                f = sp.png(TERRAIN_PNG[ter].format(view))
            elif ter < len(TERRAIN_DEF):
                f = tile_frame(sp, TERRAIN_DEF[ter] + ".def", view, False)
            else:
                f = None
            if f is not None:
                img.alpha_composite(_flip(f, flags, 1, 2), (x * T, y * T))
    for y in range(S):                                         # rivers
        for x in range(S):
            i = at(x, y)
            if tiles[i + 2] in RIVER_DEF:
                f = tile_frame(sp, RIVER_DEF[tiles[i + 2]] + ".def", tiles[i + 3], True)
                if f is not None:
                    img.alpha_composite(_flip(f, tiles[i + 6], 4, 8), (x * T, y * T))
    for y in range(S):                                         # roads: drawn half a tile lower
        for x in range(S):
            i = at(x, y)
            if tiles[i + 4] in ROAD_DEF:
                f = tile_frame(sp, ROAD_DEF[tiles[i + 4]] + ".def", tiles[i + 5], True)
                if f is not None:
                    f = _flip(f, tiles[i + 6], 16, 32)
                    oy = y * T + T // 2
                    if oy + T > S * T:
                        f = f.crop((0, 0, T, S * T - oy))
                    img.alpha_composite(f, (x * T, oy))
    objs = []
    for o in m["objects"]:
        x, y, z = o["pos"]
        if z != level:
            continue
        t = m["templates"][o["template"]]
        flat = 0 if (t.get("group", 0) == 0 and not any(t["block"][i] != 0xFF for i in range(6))) else 1
        objs.append((flat, y, x, o, t))
    objs.sort(key=lambda k: (k[0], k[1], k[2]))
    for _, y, x, o, t in objs:
        f = sp.first_frame(t["def"])
        if f is None:
            _placeholder(img, x, y, t)
            continue
        px, py = (x + 1) * T - f.width, (y + 1) * T - f.height
        _paste(img, f, px, py)
        owner = o.get("owner", 255)
        if isinstance(owner, int) and owner < 8:
            _flag(img, x, y, t, PLAYER_RGB[owner])
    return img


def _paste(img, f, px, py):
    W, H = img.size
    l, tp = max(0, -px), max(0, -py)
    r, b = min(f.width, W - px), min(f.height, H - py)
    if r > l and b > tp:
        img.alpha_composite(f.crop((l, tp, r, b)), (px + l, py + tp))


def _placeholder(img, x, y, t):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for dy in range(6):
        for dx in range(8):
            if not (t["block"][5 - dy] >> (7 - dx)) & 1:
                X, Y = (x - dx) * T, (y - dy) * T
                d.rectangle((X + 2, Y + 2, X + T - 3, Y + T - 3), outline=(255, 0, 255, 255), width=2)


def _flag(img, x, y, t, rgb):
    """A small owner banner on the object's top-left blocked tile (the game recolours flags)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    X, Y = x * T, y * T
    d.rectangle((X + 20, Y - T + 4, X + 30, Y - T + 12), fill=rgb + (255,), outline=(0, 0, 0, 255))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("map")
    ap.add_argument("--level", type=int, default=0)
    ap.add_argument("--out")
    ap.add_argument("--half", action="store_true", help="also write a half-size copy")
    ap.add_argument("--h3data", default=str(DEFAULT_H3))
    ap.add_argument("--hota", default=str(DEFAULT_HOTA))
    a = ap.parse_args(argv)
    m = read_map(a.map)
    sp = Sprites(a.h3data, a.hota)
    img = render(m, sp, a.level)
    out = a.out or str(Path(a.map).with_suffix(f".L{a.level}.full.png"))
    img.convert("RGB").save(out, optimize=True)
    print(out, img.size)
    if a.half:
        h = out.replace(".full.png", ".half.png") if ".full.png" in out else out[:-4] + ".half.png"
        img.convert("RGB").resize((img.width // 2, img.height // 2), Image.LANCZOS).save(h, optimize=True)
        print(h)
    if sp.missing:
        print("missing sprites:", len(sp.missing), sorted(sp.missing)[:20], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
