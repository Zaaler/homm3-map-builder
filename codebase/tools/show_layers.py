"""Draw the training layers of a dataset .npz (from build_rmg_dataset.py) as a PNG, to check them.

    python tools/show_layers.py C:/Users/ZackA/homm3-data/rmg_pretrain/pilot/layers/rmg_100000.npz [--level 0]

Per tile: terrain colour (minimap palette), darker where `blocked`, rivers blue, roads tan,
entrances (`visit`) cyan, and on anchor tiles of visitable objects (decorations skipped):
monsters red (brighter = stronger `guard`), owned objects in the player colour, other objects
white. Needs numpy + Pillow.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m.layers import load_vocab  # noqa: E402

TERRAIN = np.array([(82, 57, 8), (222, 206, 140), (0, 140, 0), (230, 230, 240), (74, 132, 107), (132, 115, 49),
                    (132, 132, 132), (74, 74, 74), (8, 82, 148), (0, 0, 0), (100, 140, 80), (190, 120, 60)]
                   + [(255, 0, 255)] * 244, np.uint8)
PLAYER = np.array([(255, 0, 0), (49, 82, 255), (156, 115, 82), (66, 148, 41), (255, 132, 0), (140, 41, 165),
                   (8, 156, 165), (198, 123, 140)], np.uint8)


def draw(d, level=0, scale=6):
    vocab = load_vocab()
    monster = np.array([(t["type"] or "").startswith(("monster", "randomMonster")) for t in vocab.tokens])
    img = TERRAIN[d["terrain"][level]].astype(np.int32)
    img[d["blocked"][level] == 1] = img[d["blocked"][level] == 1] * 55 // 100
    img[d["river"][level] > 0] = (40, 120, 255)
    img[d["road"][level] > 0] = (200, 170, 120)
    img[d["visit"][level] == 1] = (0, 230, 230)
    obj, own, guard = d["obj"][level], d["owner"][level], d["guard"][level]
    vis = d["visit"][level] == 1
    near = vis | np.roll(vis, -1, 1) | np.roll(vis, -2, 1)   # entrance at or left of the anchor
    anchors = (obj > 0) & near                               # skip pure decorations
    img[anchors] = (255, 255, 255)
    mon = anchors & monster[obj]
    g = np.clip(np.log10(np.maximum(guard, 1)) / 5.0, 0.2, 1.0)
    img[mon] = np.stack([255 * g[mon], 30 * np.ones(mon.sum()), 30 * np.ones(mon.sum())], -1).astype(np.int32)
    owned = anchors & (own < 8)
    img[owned] = PLAYER[own[owned]]
    im = Image.fromarray(img.astype(np.uint8), "RGB")
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("npz")
    ap.add_argument("--level", type=int, default=0)
    ap.add_argument("--out")
    a = ap.parse_args()
    d = np.load(a.npz)
    out = a.out or str(Path(a.npz).with_suffix(f".layers.L{a.level}.png"))
    draw(d, a.level).save(out)
    print(out)


if __name__ == "__main__":
    main()
