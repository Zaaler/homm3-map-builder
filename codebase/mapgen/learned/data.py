"""Phase 1 training data: packed tiles, crops and whole maps with their conditions (numpy only).

Packed tile (uint16, written by tools/pack_layout.py):
    bits 0-3 terrain 0-11 (h3m ids: 8 water, 9 rock, 10 highlands, 11 wasteland)
    bits 4-5 road    0 none, 1 dirt, 2 gravel, 3 cobblestone
    bits 6-8 river   0 none, 1 clear, 2 icy, 3 mud, 4 lava

An item is a dict of arrays on a C x C canvas:
    tiles  int64 [3, C, C]   terrain, road, river; PAD (= class count) outside the map
    valid  bool  [C, C]      tile is on the map
    coords float32 [2, C, C] x/S and y/S of each tile in its map (outside 0..1 off the map)
    sketch int64 [C, C]      1/8 terrain sketch of the whole level, upsampled to tiles (PAD off the map)
    cond   dict              source (0 vcmi, 1 classic, 2 hota), underground (0/1), size (S/144),
                             players (0-8), crop (C/S, 1 for whole maps), features [F]
Batches are a crop (64 or 96, random window, 8 symmetries) or whole maps of one size bucket
(36 -> canvas 40, 72, 108 -> 112, 144), as the task asks (crops 64/96 plus full maps).
"""
import json
from pathlib import Path

import numpy as np

from mapgen.features import NAMES as FEATURE_NAMES, sketch as level_sketch

CHANNELS = ("terrain", "road", "river")
CLASSES = (12, 4, 5)  # PAD index for channel c = CLASSES[c]
SOURCES = {"vcmi": 0, "classic": 1, "hota": 2}
N_FEAT = len(FEATURE_NAMES)
SKETCH_K = 8
# batch modes: (kind, crop or canvas, batch size at base batch 32)
MODES = {"crop64": 1.0, "crop96": 0.5, "full": None}
FULL_BATCH = {36: 1.0, 72: 0.5, 108: 0.25, 144: 0.125}


def pack(terrain, road, river):
    t = np.asarray(terrain, np.uint16)
    if t.max() > 11:
        raise ValueError(f"terrain id {t.max()} out of range")
    return t | (np.asarray(road, np.uint16) << 4) | (np.asarray(river, np.uint16) << 6)


def unpack(tiles):
    t = np.asarray(tiles, np.uint16)
    return np.stack([t & 15, (t >> 4) & 3, (t >> 6) & 7]).astype(np.int64)


def dihedral(a, k):
    """One of the 8 symmetries of the square on the last two axes (k in 0..7)."""
    a = np.rot90(a, k % 4, axes=(-2, -1))
    return a[..., ::-1] if k >= 4 else a


def canvas(S):
    return -(-S // 8) * 8


def upsampled_sketch(terrain_level):
    S = terrain_level.shape[0]
    sk = level_sketch(terrain_level, SKETCH_K)
    return np.repeat(np.repeat(sk, SKETCH_K, 0), SKETCH_K, 1)[:S, :S].astype(np.int64)


class LayoutSet:
    """All map levels of a packed dataset, filtered by split and source."""

    def __init__(self, d, split="train", sources=None, sizes=None, levels=None, ids=None, max_size=144):
        d = Path(d)
        idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
        self.mm = np.memmap(d / "layout.u16", np.uint16, "r", shape=(idx["tiles"],))
        self.entries = [e for e in idx["levels"]
                        if (split is None or e["split"] == split) and (sources is None or e["source"] in sources)
                        and (sizes is None or e["size"] in sizes) and e["size"] <= max_size and (levels is None or e["level"] in levels)
                        and (ids is None or e["id"] in ids)]
        if not self.entries:
            raise ValueError(f"no levels for split={split} sources={sources} sizes={sizes} in {d}")
        self.by_size = {}
        for i, e in enumerate(self.entries):
            self.by_size.setdefault(e["size"], []).append(i)

    def __len__(self):
        return len(self.entries)

    def level(self, i):
        e = self.entries[i]
        S = e["size"]
        return np.asarray(self.mm[e["offset"]: e["offset"] + S * S]).reshape(S, S), e

    def weights(self, idx=None):
        """Sampling weight per level, proportional to map side (bigger maps hold more distinct
        content, but not S^2 more: that would leave 36x36 maps almost unseen)."""
        idx = range(len(self)) if idx is None else idx
        w = np.array([self.entries[i]["size"] for i in idx], np.float64)
        return w / w.sum()

    def item(self, i, C, rng, aug=True, whole=False):
        lv, e = self.level(i)
        S = e["size"]
        k = int(rng.integers(8)) if aug else 0
        lv = dihedral(lv, k)
        lay = unpack(lv)
        sk = upsampled_sketch(lay[0])
        tiles = np.empty((3, C, C), np.int64)
        for c in range(3):
            tiles[c] = CLASSES[c]
        skc = np.full((C, C), 12, np.int64)
        valid = np.zeros((C, C), bool)
        if S >= C and not whole:  # window inside the map
            x0, y0 = (int(rng.integers(S - C + 1)) for _ in range(2))
            tiles[:] = lay[:, y0: y0 + C, x0: x0 + C]
            skc[:] = sk[y0: y0 + C, x0: x0 + C]
            valid[:] = True
            ox, oy = -x0, -y0
        else:  # whole map on a padded canvas (top-left when whole, random place for small maps in crops)
            ox, oy = (0, 0) if whole else (int(rng.integers(C - S + 1)), int(rng.integers(C - S + 1)))
            tiles[:, oy: oy + S, ox: ox + S] = lay
            skc[oy: oy + S, ox: ox + S] = sk
            valid[oy: oy + S, ox: ox + S] = True
        yy, xx = np.mgrid[0:C, 0:C].astype(np.float32)
        coords = np.stack([(xx - ox + 0.5) / S, (yy - oy + 0.5) / S])
        cond = {"source": SOURCES[e["source"]], "underground": int(e["level"] == 1), "size": S / 144.0,
                "players": int(e.get("players", 0)), "crop": min(1.0, C / S) if not whole else 1.0,
                "features": np.asarray(e["features"], np.float32)}
        return {"tiles": tiles, "valid": valid, "coords": coords, "sketch": skc, "cond": cond}

    def batch_items(self, idx, C, rng, aug=True, whole=False):
        items = [self.item(int(i), C, rng, aug, whole) for i in idx]
        out = {k: np.stack([it[k] for it in items]) for k in ("tiles", "valid", "coords", "sketch")}
        out["cond"] = {k: np.stack([it["cond"][k] for it in items]) for k in items[0]["cond"]}
        return out

    def batch(self, B, rng, mode="crop64", aug=True):
        """mode: crop64 / crop96 / full (one size bucket, picked in proportion to its levels).
        B is the base batch at crop 64; other modes scale it down to keep memory flat."""
        if mode.startswith("crop"):
            C = int(mode[4:])
            n = max(1, int(round(B * MODES[mode])))
            return self.batch_items(rng.choice(len(self), n, p=self.weights()), C, rng, aug)
        sizes = sorted(self.by_size)
        p = np.array([len(self.by_size[s]) for s in sizes], np.float64)
        S = sizes[int(rng.choice(len(sizes), p=p / p.sum()))]
        n = max(1, int(round(B * FULL_BATCH.get(S, (64 / S) ** 2))))
        idx = rng.choice(self.by_size[S], n)
        return self.batch_items(idx, canvas(S), rng, aug, whole=True)
