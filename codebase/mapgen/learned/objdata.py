"""Phase 2 object data: vocabulary, anchor rasterization, grid/set items, decoding (numpy only).

Grid form (per tile, at the object's anchor = bottom-right of its footprint):
    channel 0  token of anchor layer A (vocabulary id, 0 none)
    channel 1  token of anchor layer B (second object on the same anchor, 0 none)
    channel 2  owner of A: 0-7 players, 8 none
    channel 3  guard bucket of A (guard_bucket)
Set form (one slot per object in a crop, sorted by y then x; padded with empty slots):
    fields token (0 = empty slot), x, y (crop coordinates), owner, guard bucket.
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .data import CLASSES as LAYOUT_CLASSES, unpack, dihedral, SOURCES, canvas, upsampled_sketch

VOCAB_PATH = Path(__file__).resolve().parents[1] / "data" / "template_vocab.json"
GUARD_EDGES = (1000, 3000, 10000, 30000, 100000, 300000)
N_GUARD = 2 + len(GUARD_EDGES) + 1   # 0 not a monster, 1 random count, 2..8 value bins
N_OWNER = 9


def guard_bucket(g):
    """creature count x AI value -> bucket (task 0.3); -1 = random count."""
    if g == 0:
        return 0
    if g < 0:
        return 1
    return 2 + int(np.searchsorted(GUARD_EDGES, g, side="right"))


BUCKET_VALUE = {0: 0, 1: -1, 2: 500, 3: 2000, 4: 6000, 5: 18000, 6: 60000, 7: 180000, 8: 400000}


class Vocab:
    def __init__(self, d):
        self.size = d["size"]
        self.templates = {t["id"]: t for t in d["templates"]}
        self.token_of_key = d["token_of_key"]
        self.cls = np.zeros(self.size, np.int32)
        self.sub = np.zeros(self.size, np.int32)
        self.has_entrance = np.zeros(self.size, bool)
        for t in d["templates"]:
            self.cls[t["id"]] = t["cls"]
            self.sub[t["id"]] = t["sub"]
            self.has_entrance[t["id"]] = any(bytes.fromhex(t["visit"]))

    def template(self, tok):
        """h3m template dict for a token (the token's most used full template)."""
        from mapgen.dataset import parse_tkey
        return parse_tkey(self.templates[int(tok)]["key"])


@lru_cache(1)
def load_vocab():
    return Vocab(json.loads(VOCAB_PATH.read_text(encoding="utf-8")))


def rasterize(objects, templates, L, S, vocab):
    """Record objects [N,8] + template keys -> obj uint16 [L,S,S,2], attr uint8 [L,S,S,2], stats."""
    obj = np.zeros((L, S, S, 2), np.uint16)
    attr = np.zeros((L, S, S, 2), np.uint8)
    attr[..., 0] = 8
    st = {"objects": 0, "layer_b": 0, "dropped": 0, "unknown": 0}
    by_anchor = {}
    for r in np.asarray(objects).reshape(-1, 8):
        z, x, y = int(r[0]), int(r[1]), int(r[2])
        tok = vocab.token_of_key.get(templates[int(r[5])], 0)
        st["objects"] += 1
        if tok == 0:
            st["unknown"] += 1
            continue
        if not (0 <= x < S and 0 <= y < S):
            st["dropped"] += 1
            continue
        by_anchor.setdefault((z, y, x), []).append((tok, int(r[6]), int(r[7])))
    for (z, y, x), items in by_anchor.items():
        items.sort(key=lambda it: not vocab.has_entrance[it[0]])   # interactive first
        tok, owner, g = items[0]
        obj[z, y, x, 0] = tok
        attr[z, y, x, 0] = owner if 0 <= owner < 8 else 8
        attr[z, y, x, 1] = guard_bucket(g)
        if len(items) > 1:
            obj[z, y, x, 1] = items[1][0]
            st["layer_b"] += 1
        st["dropped"] += max(0, len(items) - 2)
    return obj, attr, st


class ObjectSet:
    """Levels of the Phase 1 pack with their object layers (tools/pack_objects.py)."""

    def __init__(self, d, split="train", sources=None, sizes=None, ids=None, max_size=144):
        d = Path(d)
        idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
        self.lay = np.memmap(d / "layout.u16", np.uint16, "r", shape=(idx["tiles"],))
        self.obj = np.load(d / "obj.npy", mmap_mode="r")
        self.attr = np.load(d / "attr.npy", mmap_mode="r")
        self.entries = [e for e in idx["levels"]
                        if (split is None or e["split"] == split) and (sources is None or e["source"] in sources)
                        and (sizes is None or e["size"] in sizes) and e["size"] <= max_size and (ids is None or e["id"] in ids)]
        if not self.entries:
            raise ValueError(f"no levels for split={split} sources={sources}")
        self.by_size = {}
        for i, e in enumerate(self.entries):
            self.by_size.setdefault(e["size"], []).append(i)

    def __len__(self):
        return len(self.entries)

    def weights(self):
        w = np.array([e["size"] for e in self.entries], np.float64)
        return w / w.sum()

    def level(self, i):
        e = self.entries[i]
        S, o = e["size"], e["offset"]
        lay = unpack(np.asarray(self.lay[o: o + S * S]).reshape(S, S))
        ob = np.asarray(self.obj[o: o + S * S]).reshape(S, S, 2)
        at = np.asarray(self.attr[o: o + S * S]).reshape(S, S, 2)
        return lay, np.stack([ob[..., 0], ob[..., 1], at[..., 0], at[..., 1]]).astype(np.int64), e

    def item(self, i, C, rng, aug=True, whole=False):
        """Grid item. Symmetries: anchors are bottom-right of the footprint, so rotations and
        mirrors would move objects off their footprints; only the identity is used."""
        lay, ob, e = self.level(i)
        S = e["size"]
        pad_lay = [LAYOUT_CLASSES[c] for c in range(3)]
        tiles = np.empty((3, C, C), np.int64)
        for c in range(3):
            tiles[c] = pad_lay[c]
        objs = np.zeros((4, C, C), np.int64)
        objs[2] = 8
        valid = np.zeros((C, C), bool)
        sk = upsampled_sketch(lay[0])
        skc = np.full((C, C), 12, np.int64)
        if S >= C and not whole:
            x0, y0 = (int(rng.integers(S - C + 1)) for _ in range(2))
            tiles[:] = lay[:, y0: y0 + C, x0: x0 + C]
            objs[:] = ob[:, y0: y0 + C, x0: x0 + C]
            skc[:] = sk[y0: y0 + C, x0: x0 + C]
            valid[:] = True
            ox, oy = -x0, -y0
        else:
            ox, oy = (0, 0) if whole else (int(rng.integers(C - S + 1)), int(rng.integers(C - S + 1)))
            tiles[:, oy: oy + S, ox: ox + S] = lay
            objs[:, oy: oy + S, ox: ox + S] = ob
            skc[oy: oy + S, ox: ox + S] = sk
            valid[oy: oy + S, ox: ox + S] = True
        yy, xx = np.mgrid[0:C, 0:C].astype(np.float32)
        coords = np.stack([(xx - ox + 0.5) / S, (yy - oy + 0.5) / S])
        cond = {"source": SOURCES[e["source"]], "underground": int(e["level"] == 1), "size": S / 144.0,
                "players": int(e.get("players", 0)), "crop": min(1.0, C / S) if not whole else 1.0,
                "features": np.asarray(e["features"], np.float32)}
        return {"tiles": tiles, "objs": objs, "valid": valid, "coords": coords, "sketch": skc, "cond": cond}

    def batch_items(self, idx, C, rng, aug=False, whole=False):
        items = [self.item(int(i), C, rng, aug, whole) for i in idx]
        out = {k: np.stack([it[k] for it in items]) for k in ("tiles", "objs", "valid", "coords", "sketch")}
        out["cond"] = {k: np.stack([it["cond"][k] for it in items]) for k in items[0]["cond"]}
        return out

    def batch(self, B, rng, mode="crop64"):
        if mode.startswith("crop"):
            C = int(mode[4:])
            n = max(1, int(round(B * (64 / C) ** 2)))
            return self.batch_items(rng.choice(len(self), n, p=self.weights()), C, rng)
        sizes = sorted(self.by_size)
        p = np.array([len(self.by_size[s]) for s in sizes], np.float64)
        S = sizes[int(rng.choice(len(sizes), p=p / p.sum()))]
        n = max(1, int(B * (64 / canvas(S)) ** 2))   # tile budget of the padded canvas (OOM fix)
        return self.batch_items(rng.choice(self.by_size[S], n), canvas(S), rng, whole=True)


def to_set(objs, valid, K):
    """Grid objs [4,C,C] -> slots [K,5] (token, x, y, owner, guard) sorted by (y, x); layer B objects
    become extra slots at the same anchor. Returns slots, number of objects that did not fit."""
    rows = []
    ys, xs = np.nonzero((objs[0] > 0) & valid)
    for y, x in zip(ys, xs):
        rows.append((objs[0, y, x], x, y, objs[2, y, x], objs[3, y, x]))
        if objs[1, y, x] > 0:
            rows.append((objs[1, y, x], x, y, 8, 0))
    rows.sort(key=lambda r: (r[2], r[1]))
    out = np.zeros((K, 5), np.int64)
    out[:, 3] = 8
    n = min(K, len(rows))
    if n:
        out[:n] = np.array(rows[:n])
    return out, max(0, len(rows) - K)


def from_set(slots, C):
    """Slots [K,5] -> grid objs [4,C,C] (inverse of to_set; a third object on an anchor is dropped)."""
    objs = np.zeros((4, C, C), np.int64)
    objs[2] = 8
    for tok, x, y, ow, g in slots:
        if tok <= 0 or not (0 <= x < C and 0 <= y < C):
            continue
        if objs[0, y, x] == 0:
            objs[0, y, x], objs[2, y, x], objs[3, y, x] = tok, ow, g
        elif objs[1, y, x] == 0:
            objs[1, y, x] = tok
    return objs


def grid_to_objects(objs, level, vocab):
    """Grid objs [4,S,S] of one level -> list of (x, y, z, token, owner, guard_value)."""
    out = []
    ys, xs = np.nonzero(objs[0] > 0)
    for y, x in zip(ys, xs):
        out.append((int(x), int(y), level, int(objs[0, y, x]), int(objs[2, y, x]) if objs[2, y, x] < 8 else 255,
                    BUCKET_VALUE.get(int(objs[3, y, x]), 0)))
        if objs[1, y, x] > 0:
            out.append((int(x), int(y), level, int(objs[1, y, x]), 255, 0))
    return out
