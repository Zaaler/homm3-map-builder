"""Training record of one map (task 0.2-0.4), shared by classic `.h3m` and VCMI `.vmap` maps.

    from mapgen.dataset import from_h3m, from_vmap, save
    rec = from_h3m(read_map("x.h3m"))            # up-converted to HotA 1.8.0 first
    rec = from_vmap("y.vmap", vocab)
    save(rec, "x.npz")

Record (all arrays per level, [L, S, S]):
  terrain, road, river  uint8   categorical tile layers (no sprite variants or flips)
  objects               int32   [N, 8] static objects: z, x, y, class, subclass, template, owner
                                (255 none), guard value (monsters: count x creature AI value;
                                -1 random monster or random count; 0 for non-monsters)
  heroes                int32   [H, 8] heroes and hero placeholders, same columns (separate list)
  templates             str     per local template: "def|block hex|visit hex|class|subclass|terrains"
  blocked, visit        uint8   computed from the object list (never generated)
  zone                  int16   derived zone id (mapgen.zones), 0 = none
  zone_graph            str     JSON: nodes (id, level, size, centre, start owner), edges
  meta                  str     JSON: source, size, levels, players, format, collision stats
Templates are global-vocabulary candidates; ids are assigned when packing (tools/pack_dataset.py).
"""
import json

import numpy as np

from mapgen import zones as Z

HEROES = {34, 70, 214}
MONSTER = 54
RANDOM_MONSTERS = {71, 72, 73, 74, 75, 162, 163, 164}
_AI = None


def creature_ai():
    global _AI
    if _AI is None:
        from h3m.layers import load_creature_ai
        _AI = load_creature_ai()
    return _AI


def tkey(t):
    return f"{t['def'].lower()}|{bytes(t['block']).hex()}|{bytes(t['visit']).hex()}|{t['id']}|{t['subid']}|{t.get('terrain_allowed', 0)}"


def parse_tkey(k):
    d, b, v, i, s, ta = k.split("|")
    return {"def": d, "block": bytes.fromhex(b), "visit": bytes.fromhex(v), "id": int(i), "subid": int(s),
            "terrain_allowed": int(ta)}


def guard_value(cls, sub, count):
    if cls in RANDOM_MONSTERS:
        return -1
    if cls == MONSTER:
        ai = creature_ai().get(sub)
        return count * ai if count and ai else -1
    return 0


def _record(S, L, tiles, objs, source, fmt, players):
    """objs: list of (pos, template dict, owner, count)."""
    t = np.frombuffer(bytes(tiles), np.uint8)[: L * S * S * 7].reshape(L, S, S, 7)
    tindex, templates, rows, heroes = {}, [], [], []
    for pos, tpl, owner, count in objs:
        k = tkey(tpl)
        if k not in tindex:
            tindex[k] = len(templates)
            templates.append(k)
        x, y, z = pos
        cls, sub = tpl["id"], tpl["subid"]
        owner = owner if isinstance(owner, int) and 0 <= owner < 8 else 255
        row = (z, x, y, cls, sub, tindex[k], owner, guard_value(cls, sub, count))
        (heroes if cls in HEROES else rows).append(row)
    objects = np.array(rows, np.int64).reshape(-1, 8)
    if objects.size:
        objects = objects[np.lexsort((objects[:, 1], objects[:, 2], objects[:, 0]))]
    tdicts = [parse_tkey(k) for k in templates]
    terrain = t[..., 0].copy()
    blocked, visit = Z.masks(terrain, objects, tdicts, permanent_only=False)
    zone, graph = Z.segment(terrain, objects, tdicts)
    anchors = {}
    for r in objects:
        anchors.setdefault((r[0], r[1], r[2]), []).append(r)
    coll = sum(len(v) for v in anchors.values() if len(v) > 1)
    hero_in = sum(1 for h in heroes if (h[0], h[1], h[2]) in anchors)
    meta = {"source": source, "size": S, "levels": L, "players": players, "format": fmt,
            "objects": int(len(objects)), "heroes": len(heroes), "anchor_collisions": int(coll),
            "hero_on_object": hero_in, "zones": len(graph["nodes"]),
            "guard_edges": sum(1 for e in graph["edges"] if e["kind"] == "guard"),
            "start_zones": sum(1 for n in graph["nodes"] if n["start"] is not None)}
    return {"terrain": terrain, "river": t[..., 2].copy(), "road": t[..., 4].copy(),
            "objects": objects.astype(np.int32), "heroes": np.array(heroes, np.int32).reshape(-1, 8),
            "templates": np.array(templates), "blocked": blocked.astype(np.uint8), "visit": visit.astype(np.uint8),
            "zone": zone, "zone_graph": json.dumps(graph), "meta": json.dumps(meta)}


def from_h3m(m, source="classic"):
    from h3m.upgrade import upgrade
    fmt = f"0x{m['version']:02x}/{m.get('hota_sub', -1)}"
    if m["version"] != 32 or m.get("hota_sub") != 9:
        m, _ = upgrade(m)
    h = m["header"]
    S, L = h["size"], 2 if h["underground"] else 1
    objs = [(o["pos"], m["templates"][o["template"]], o.get("owner", 255), o.get("count", 0)) for o in m["objects"]]
    players = sum(1 for p in h["players"] if p["can_human"] or p["can_ai"])
    return _record(S, L, m["terrain"]["tiles"], objs, source, fmt, players)


def from_vmap(path, vocab, source="vcmi"):
    from h3m.vmap import read_vmap
    from h3m import layers as LY
    from mapgen.writer import make_template, classes_for_def
    a = read_vmap(path)
    S, L = a["header"]["size"], 2 if a["header"]["has_underground"] else 1
    objs, unknown = [], 0
    for o in a["objects"]:
        tok = vocab.from_vcmi(o["type"], o["subtype"])
        h3m = vocab.tokens[tok]["h3m"] if tok > LY.UNKNOWN else None
        t = a["templates"][o["template"]]
        if not h3m:
            cls = classes_for_def(t["def"])
            h3m = next(iter(cls)) if len(cls) == 1 else None
        if not h3m:
            unknown += 1
            continue
        tpl = make_template(t["def"], t["block"], t["visit"], h3m[0], h3m[1], t.get("group", 1))
        count = ((o["vcmi"].get("options") or {}).get("amount", 0) or 0) if o["type"] == "monster" else 0
        objs.append((o["pos"], tpl, o["owner"], count))
    players = len(a["header"]["vcmi"].get("players", {}))
    rec = _record(S, L, a["terrain"]["tiles"], objs, source, "vmap", players)
    meta = json.loads(str(rec["meta"]))
    meta["unknown_objects"] = unknown
    rec["meta"] = json.dumps(meta)
    return rec


def save(rec, path):
    np.savez_compressed(path, **rec)
