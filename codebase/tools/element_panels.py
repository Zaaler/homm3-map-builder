"""Four-panel element view of maps: terrain, roads and rivers, obstacles, objects.

    python tools/element_panels.py --map LABEL=path.h3m [--map ...] --out fig.png [--level 0] [--px 300]
    python tools/element_panels.py --map path.h3m --render render.png --out card.jpg [--px 300]
        (one map: its sprite render on the left, the four panels as a 2x2 grid on the right)

One row per map, four columns:
  Terrain          terrain type, minimap palette (water dark blue)
  Roads & rivers   roads brown, rivers blue, on a pale land / water silhouette
  Obstacles        impassable decoration tiles (trees, mountains, ...) dark, on the silhouette
  Objects          towns (player colour, large squares), monsters (red), mines (yellow),
                   other visitable objects (grey), on the silhouette
Rows are labelled on the left with LABEL. Maps of different sizes are scaled to the same panel
width. Needs numpy + Pillow.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import read_map  # noqa: E402
from h3m.layers import encode, load_vocab  # noqa: E402

TERRAIN = np.array([(82, 57, 8), (222, 206, 140), (0, 140, 0), (230, 230, 240), (74, 132, 107), (132, 115, 49),
                    (132, 132, 132), (74, 74, 74), (8, 82, 148), (0, 0, 0), (100, 140, 80), (190, 120, 60)]
                   + [(255, 0, 255)] * 244, np.uint8)
PLAYER = [(220, 30, 30), (49, 82, 255), (156, 115, 82), (66, 148, 41), (255, 132, 0), (140, 41, 165),
          (8, 156, 165), (198, 123, 140)]
WATER, ROCK = 8, 9
LAND_BG, WATER_BG = (238, 234, 222), (200, 218, 235)
COLS = ["Terrain", "Roads & rivers", "Obstacles", "Objects"]


def silhouette(ter):
    img = np.empty(ter.shape + (3,), np.uint8)
    img[:] = LAND_BG
    img[ter == WATER] = WATER_BG
    img[ter == ROCK] = (90, 90, 90)
    return img


def panels(path, level, px, vocab):
    d, _ = encode(read_map(str(path)), vocab)
    z = min(level, d["terrain"].shape[0] - 1)
    ter = d["terrain"][z]
    S = ter.shape[0]
    k = max(1, px // S)
    up = lambda a: Image.fromarray(a).resize((S * k, S * k), Image.NEAREST).resize((px, px), Image.NEAREST)

    p1 = up(TERRAIN[ter])
    a = silhouette(ter)
    a[d["road"][z] > 0] = (150, 95, 40)
    a[d["river"][z] > 0] = (30, 110, 230)
    p2 = up(a)
    a = silhouette(ter)
    a[d["obstacle"][z] == 1] = (40, 70, 40)
    p3 = up(a)

    p4 = up(silhouette(ter))
    dr = ImageDraw.Draw(p4)
    c = px / S
    for x, y, zz, tok, owner, guard, _ in d["objects"]:
        if zz != z or tok <= 2:
            continue
        typ = (vocab.tokens[tok].get("type") or "")
        cx, cy = (x - 1) * c + c / 2, y * c + c / 2      # anchor is the object's bottom-right tile
        if typ in ("town", "randomTown"):
            r = max(3, 2.2 * c)
            dr.rectangle([cx - r, cy - r, cx + r, cy + r], fill=PLAYER[owner] if owner < 8 else (255, 255, 255),
                         outline=(0, 0, 0))
        elif typ.startswith(("monster", "randomMonster")):
            r = max(1.5, 0.7 * c)
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(215, 25, 25))
        elif typ == "mine":
            r = max(2, 1.0 * c)
            dr.rectangle([cx - r, cy - r, cx + r, cy + r], fill=(240, 190, 0), outline=(90, 70, 0))
        elif d["visit"][z, min(y, S - 1), max(x - 1, 0)] or d["visit"][z, min(y, S - 1), x]:
            r = max(1, 0.45 * c)
            dr.rectangle([cx - r, cy - r, cx + r, cy + r], fill=(110, 110, 110))
    return [p1, p2, p3, p4]


def _font(size):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def card(a, vocab):
    """One map: sprite render (left) next to its 2x2 element panels (right), each panel titled."""
    if len(a.map) != 1:
        sys.exit("--render takes exactly one --map")
    path = a.map[0].partition("=")[2] or a.map[0]
    ps = panels(path, a.level, a.px, vocab)
    gap, title = 10, 40
    R = 2 * a.px + gap + title                      # render height matches the 2x2 grid incl. its titles
    W = R + 2 * gap + 2 * a.px + gap
    fig = Image.new("RGB", (W, title + R), (255, 255, 255))
    dr = ImageDraw.Draw(fig)
    font = _font(28)
    dr.text((R / 2, title / 2), "Map (game sprites)", fill=(30, 30, 30), font=font, anchor="mm")
    fig.paste(Image.open(a.render).convert("RGB").resize((R, R), Image.LANCZOS), (0, title))
    x0 = R + 2 * gap
    for j, (p, name) in enumerate(zip(ps, COLS)):
        x = x0 + (j % 2) * (a.px + gap)
        y = (j // 2) * (a.px + title + gap)
        dr.text((x + a.px / 2, y + title / 2), name, fill=(30, 30, 30), font=font, anchor="mm")
        fig.paste(p, (x, y + title))
    fig.save(a.out, quality=90, optimize=True)
    print(a.out, fig.size)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--map", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--level", type=int, default=0)
    ap.add_argument("--px", type=int, default=300)
    ap.add_argument("--render", help="sprite render of the (single) map: draw it on the left and the four "
                                     "element panels as a 2x2 grid on the right")
    a = ap.parse_args()
    vocab = load_vocab()
    if a.render:
        return card(a, vocab)
    rows = [(lab, panels(p, a.level, a.px, vocab)) for lab, _, p in (m.partition("=") for m in a.map)]
    gap, left, top = 8, 200, 34
    W = left + 4 * a.px + 3 * gap
    H = top + len(rows) * a.px + (len(rows) - 1) * gap
    fig = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(fig)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for j, name in enumerate(COLS):
        x = left + j * (a.px + gap)
        dr.text((x + a.px / 2, top / 2), name, fill=(30, 30, 30), font=font, anchor="mm")
    for i, (lab, ps) in enumerate(rows):
        y = top + i * (a.px + gap)
        for j, p in enumerate(ps):
            fig.paste(p, (left + j * (a.px + gap), y))
        dr.multiline_text((left - 12, y + a.px / 2), lab.replace("\\n", "\n"), fill=(30, 30, 30), font=font,
                          anchor="rm", align="right")
    fig.save(a.out, optimize=True)
    print(a.out, fig.size)


if __name__ == "__main__":
    main()
