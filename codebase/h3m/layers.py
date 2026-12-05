"""Stacked categorical layers for diffusion training, shared by `.h3m` (classic) and `.vmap`
(VCMI random generator) maps so both sets use one vocabulary.

    from h3m import read_map
    from h3m.vmap import read_vmap
    from h3m.layers import load_vocab, encode, save_npz
    vocab = load_vocab()
    L = encode(read_map("x.h3m"), vocab)        # or encode(read_vmap("y.vmap"), vocab)
    save_npz("x.npz", L)

Layers, each shaped [levels, size, size] (level 0 surface, 1 underground):
    terrain   uint8   0 dirt 1 sand 2 grass 3 snow 4 swamp 5 rough 6 subterranean 7 lava 8 water
                      9 rock 10 highlands 11 wasteland (h3m terrain ids)
    road      uint8   0 none 1 dirt 2 gravel 3 cobblestone
    river     uint8   0 none 1 clear 2 icy 3 mud 4 lava
    obj       uint16  object token on the object's ANCHOR tile (bottom-right of its footprint, the
                      h3m/VCMI object position); 0 = none, 1 = unknown type. See `object_vocab.json`.
                      When several objects share an anchor tile (3% of objects in random maps, 11%
                      in classic ones, mostly a pickup on a decoration's corner) a visitable
                      object wins over a decoration; `objects` keeps all of them
    owner     uint8   on the anchor tile: 0-7 player, 255 none/neutral
    guard     int32   on the anchor tile of monsters: count x creature AI value; -1 when not
                      fixed in the file (random monster or random count); 0 elsewhere
    blocked   uint8   1 where any object's footprint blocks the tile
    visit     uint8   1 where a tile is an object's entrance (visitable)
    obstacle  uint8   1 where an object with no entrance (tree, mountain, lake, decoration) blocks
                      the tile: the layout part of `blocked`, without mines, towns, pickups, guards
Terrain sprite variants (view/flip) are not stored: they are rebuilt from the terrain types.

Also stored: `objects` (N x 7 int32: x, y, z, token, owner, guard, template_index) so overlapping
anchors are not lost, and `templates` (sprite name per template_index, for rendering).

Vocabulary (`mapgen/data/object_vocab.json`, built by `tools/build_rmg_dataset.py --build-vocab`):
one token per VCMI object `type/subtype` name. VCMI's object table gives the h3m (id, subid) of
every core object; HotA objects, which VCMI renumbers, get their h3m (id, subid) from the HotA mod's
`mapSupport` table. A classic map's (id, subid) and a random map's VCMI name therefore land on the
same token.
"""
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[1] / "mapgen" / "data"
VOCAB_PATH = DATA / "object_vocab.json"
CREATURES_PATH = DATA / "creatures.json"

NONE, UNKNOWN = 0, 1
MONSTER = 54
RANDOM_MONSTERS = (71, 72, 73, 74, 75, 162, 163, 164)


# ------------------------------------------------------------------ vocabulary
# object classes whose subid is an entity index that VCMI renumbers for HotA content, and the
# mapSupport table giving the h3m index
ENTITY_TABLES = {98: "factions", 54: "creatures", 5: "artifacts", 34: "heroClasses"}


def build_vocab(vcmi_ids, hota):
    """vcmi_ids: [(vcmi_id, vcmi_sub, type, subtype)] from tools/vcmi_rmg.py Vcmi.object_ids().
    hota: the HotA mapSupport `settings.mapFormat.hornOfTheAbyss` dict: its "objects" table
    {type: [id, sub] | {subtype: [id, sub]}} and the entity tables (factions, creatures, ...).
    Returns {"tokens": [{name, type, subtype, h3m: [id, sub] | null, src, alias?}], ...}.

    h3m pairs: from mapSupport ("hota": HotA objects and entities, authoritative) first, then
    VCMI's own index ("vcmi", right for core H3 content) where no HotA entry claims that pair
    (kept as `h3m_alt` when the token also has a HotA pair).
    A VCMI object whose HotA pair is already taken by another VCMI object (e.g. VCMI's 8
    cracked-ice variants, one h3m object 141/0) gets `alias` = that token, so both sources encode
    it the same way."""
    subs_of = {}
    for vid, vsub, t, st in vcmi_ids:
        subs_of.setdefault(t, []).append(st)
    entries = {}
    for vid, vsub, t, st in sorted(vcmi_ids):
        e = {"type": t, "subtype": st, "h3m": None, "src": None, "vcmi_pair": [vid, vsub]}
        if vid in ENTITY_TABLES and st in hota.get(ENTITY_TABLES[vid], {}):
            e.update(h3m=[vid, hota[ENTITY_TABLES[vid]][st]], src="hota")
        entries[(t, st)] = e
    for t, v in hota["objects"].items():
        pairs = [(None, v)] if isinstance(v, list) else list(v.items())
        for st, idsub in pairs:
            if st is None:
                st = subs_of[t][0] if len(subs_of.get(t, [])) == 1 else t
            e = entries.setdefault((t, st), {"type": t, "subtype": st, "h3m": None, "src": None})
            if e["src"] != "hota":
                e.update(h3m=list(idsub), src="hota")
    keys = sorted(entries)
    tokens = [{"name": "<none>", "type": None, "subtype": None, "h3m": None},
              {"name": "<unknown>", "type": None, "subtype": None, "h3m": None}]
    index = {k: i + 2 for i, k in enumerate(keys)}
    claimed = {}
    for k in keys:                                   # HotA pairs first
        e = entries[k]
        if e["src"] == "hota":
            p = tuple(e["h3m"])
            if p in claimed:
                e["alias"] = claimed[p]
            else:
                claimed[p] = index[k]
    for k in keys:                                   # then VCMI's own index where free
        e = entries[k]
        vp = e.get("vcmi_pair")
        if vp and vp[0] < 256 and tuple(vp) not in claimed and "alias" not in e:
            if e["src"] is None:
                e.update(h3m=vp, src="vcmi")
            elif vp != e["h3m"]:
                e["h3m_alt"] = [vp]   # e.g. core shrine 88/0, which HotA also lists as 88/1
            claimed[tuple(vp)] = index[k]
    for k in keys:
        e = entries[k]
        tokens.append({"name": f"{k[0]}/{k[1]}", **{a: b for a, b in e.items() if b is not None or a == "h3m"}})
    return {"version": 2, "tokens": tokens,
            "note": "token 0 = no object, 1 = unknown; index = position in this list; "
                    "a token with `alias` is encoded as the alias token"}


class Vocab:
    def __init__(self, data):
        self.tokens = data["tokens"]
        self.by_name, self.by_h3m, self.by_type = {}, {}, {}
        for i, t in enumerate(self.tokens):
            if t["type"] is None:
                continue
            tok = t.get("alias", i)
            self.by_name[(t["type"], t["subtype"])] = tok
            self.by_type.setdefault(t["type"], []).append(tok)
            if "alias" not in t:
                for p in [t["h3m"]] + t.get("h3m_alt", []):
                    if p:
                        self.by_h3m.setdefault(tuple(p), i)

    def __len__(self):
        return len(self.tokens)

    def from_h3m(self, oid, sub):
        return self.by_h3m.get((oid, sub), UNKNOWN)

    def from_vcmi(self, typ, sub):
        i = self.by_name.get((typ, sub))
        if i is None:
            only = set(self.by_type.get(typ, []))
            i = only.pop() if len(only) == 1 else UNKNOWN
        return i


def load_vocab(path=VOCAB_PATH):
    return Vocab(json.loads(Path(path).read_text(encoding="utf-8")))


def load_creature_ai(path=CREATURES_PATH):
    return {int(k): v["ai"] for k, v in json.loads(Path(path).read_text(encoding="utf-8")).items()}


# ------------------------------------------------------------------ encoding
def _footprint(t):
    for i in range(6):
        b, v = t["block"][i], t["visit"][i]
        for j in range(8):
            bl, vi = ((b >> j) & 1) == 0, ((v >> j) & 1) == 1
            if bl or vi:
                yield 7 - j, 5 - i, bl, vi


def encode(m, vocab: Vocab, creature_ai=None):
    """Map dict (from read_map or read_vmap) -> dict of numpy arrays + stats."""
    creature_ai = creature_ai if creature_ai is not None else load_creature_ai()
    is_vmap = m.get("format") == "vmap"
    h = m["header"]
    S = h["size"]
    L = 2 if (h.get("underground") or h.get("has_underground")) else 1
    tiles = np.frombuffer(bytes(m["terrain"]["tiles"]), dtype=np.uint8)[: L * S * S * 7].reshape(L, S, S, 7)
    out = {"terrain": tiles[..., 0].copy(), "river": tiles[..., 2].copy(), "road": tiles[..., 4].copy(),
           "obj": np.zeros((L, S, S), np.uint16), "owner": np.full((L, S, S), 255, np.uint8),
           "guard": np.zeros((L, S, S), np.int32), "blocked": np.zeros((L, S, S), np.uint8),
           "visit": np.zeros((L, S, S), np.uint8), "obstacle": np.zeros((L, S, S), np.uint8)}
    rows, unknown, overlaps = [], {}, 0
    anchor_vis = np.zeros((L, S, S), bool)
    for o in m["objects"]:
        x, y, z = o["pos"]
        if not (0 <= x < S and 0 <= y < S and 0 <= z < L):
            continue
        t = m["templates"][o["template"]]
        guard = 0
        if is_vmap:
            tok = vocab.from_vcmi(o["type"], o["subtype"])
            name = f"{o['type']}/{o['subtype']}"
            h3m = vocab.tokens[tok]["h3m"] if tok > UNKNOWN else None
            if o["type"] == "monster":
                amount = (o["vcmi"].get("options") or {}).get("amount", 0)
                cid = h3m[1] if h3m and h3m[0] == MONSTER else None
                guard = amount * creature_ai[cid] if amount and cid in creature_ai else -1
            elif o["type"].startswith("randomMonster"):
                guard = -1
        else:
            tok = vocab.from_h3m(t["id"], t["subid"])
            name = f"{t['id']}/{t['subid']}"
            if t["id"] == MONSTER:
                cnt = o.get("count", 0)
                guard = cnt * creature_ai[t["subid"]] if cnt and t["subid"] in creature_ai else -1
            elif t["id"] in RANDOM_MONSTERS:
                guard = -1
        if tok == UNKNOWN:
            unknown[name] = unknown.get(name, 0) + 1
        owner = o.get("owner", 255)
        owner = owner if isinstance(owner, int) and 0 <= owner < 8 else 255
        visitable = any(vi for _, _, _, vi in _footprint(t))
        if out["obj"][z, y, x]:
            overlaps += 1
        # one token per anchor tile: a visitable object wins over a decoration anchored there
        if visitable or not anchor_vis[z, y, x]:
            out["obj"][z, y, x] = tok
            out["owner"][z, y, x] = owner
            out["guard"][z, y, x] = guard
            anchor_vis[z, y, x] = visitable
        for dx, dy, bl, vi in _footprint(t):
            xx, yy = x - dx, y - dy
            if 0 <= xx < S and 0 <= yy < S:
                if bl:
                    out["blocked"][z, yy, xx] = 1
                    if not visitable:
                        out["obstacle"][z, yy, xx] = 1
                if vi:
                    out["visit"][z, yy, xx] = 1
        rows.append((x, y, z, tok, owner, guard, o["template"]))
    out["objects"] = np.array(rows, np.int32).reshape(-1, 7)
    out["templates"] = np.array([Path(t["def"]).name for t in m["templates"]])
    stats = {"size": S, "levels": L, "objects": len(rows), "unknown_objects": sum(unknown.values()),
             "unknown_names": unknown, "anchor_overlaps": overlaps}
    return out, stats


def save_npz(path, layers):
    np.savez_compressed(path, **layers)
