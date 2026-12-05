"""Derived zone layer (task 0.4): regions of free movement and the graph linking them.

    from mapgen.zones import segment
    zone, graph = segment(terrain, objects, templates)

.h3m files store no zones, so they are derived per level:
  * walkable = land (not water, not rock) and not blocked by a permanent object's footprint.
    Pickups (resources, artifacts, treasure chests, campfires...) do not count as blocking: a hero
    takes them. Entrance tiles stay walkable.
  * guard cells = each monster's tile plus its 8 neighbours (its zone of control).
  * zones = 8-connected components of walkable minus guard cells with at least MIN_ZONE tiles;
    smaller pockets get zone 0.
  * graph edges: "guard" between zones touching the same monster's zone of control (with the
    guard value), "teleport" for two-way monoliths of the same subclass and subterranean gates
    (paired across levels by nearest position); starting zones hold an owned town's entrance.
Input objects: rows (z, x, y, cls, sub, tpl, owner, guard_value) with `templates[tpl]` holding
`block`/`visit` (6 bytes each, h3m convention: bit (7-dx) of byte (5-dy), block bit 0 = blocked).
"""
import numpy as np
from scipy import ndimage

WATER, ROCK = 8, 9
MIN_ZONE = 12
MONSTERS = {54, 71, 72, 73, 74, 75, 162, 163, 164}
PICKUPS = {5, 6, 12, 29, 65, 66, 67, 68, 69, 76, 79, 81, 82, 86, 93, 101, 4, 8} | MONSTERS | {34, 70}
TOWNS = {98, 77}
MONOLITH2, GATE = 45, 103


def footprint(t):
    for i in range(6):
        b, v = t["block"][i], t["visit"][i]
        for j in range(8):
            bl, vi = ((b >> j) & 1) == 0, ((v >> j) & 1) == 1
            if bl or vi:
                yield 7 - j, 5 - i, bl, vi


def masks(terrain, objects, templates, permanent_only=True):
    """blocked (permanent objects only when permanent_only) and visit masks [L,S,S]."""
    L, S, _ = terrain.shape
    blocked = np.zeros((L, S, S), bool)
    visit = np.zeros((L, S, S), bool)
    for z, x, y, cls, sub, tpl, owner, gv in objects:
        if permanent_only and cls in PICKUPS:
            continue
        for dx, dy, bl, vi in footprint(templates[tpl]):
            xx, yy = x - dx, y - dy
            if 0 <= xx < S and 0 <= yy < S:
                if bl:
                    blocked[z, yy, xx] = True
                if vi:
                    visit[z, yy, xx] = True
    return blocked, visit


def segment(terrain, objects, templates):
    """terrain [L,S,S] uint8, objects [N,8], templates list -> (zone int16 [L,S,S], graph dict)."""
    terrain = np.asarray(terrain)
    L, S, _ = terrain.shape
    objects = np.asarray(objects).reshape(-1, 8)
    blocked, visit = masks(terrain, objects, templates)
    walk = (terrain != WATER) & (terrain != ROCK) & (~blocked | visit)
    guard_cells = np.zeros((L, S, S), np.int32)  # monster index + 1
    mons = [i for i, r in enumerate(objects) if r[3] in MONSTERS]
    for i in mons:
        z, x, y = objects[i][:3]
        guard_cells[z, max(0, y - 1): y + 2, max(0, x - 1): x + 2] = np.where(
            walk[z, max(0, y - 1): y + 2, max(0, x - 1): x + 2], i + 1, guard_cells[z, max(0, y - 1): y + 2, max(0, x - 1): x + 2])
    free = walk & (guard_cells == 0)
    zone = np.zeros((L, S, S), np.int16)
    nodes, nid = [], 0
    s8 = np.ones((3, 3), bool)
    for z in range(L):
        lab, n = ndimage.label(free[z], structure=s8)
        if n == 0:
            continue
        sizes = ndimage.sum_labels(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        for k in range(1, n + 1):
            if sizes[k - 1] >= MIN_ZONE:
                nid += 1
                zone[z][lab == k] = nid
                ys, xs = np.nonzero(lab == k)
                nodes.append({"id": nid, "level": z, "size": int(sizes[k - 1]),
                              "cx": float(xs.mean()), "cy": float(ys.mean()), "start": None})
    edges = {}
    for i in mons:
        z, x, y = objects[i][:3]
        win = zone[z, max(0, y - 2): y + 3, max(0, x - 2): x + 3]
        ids = sorted(set(win[win > 0].tolist()))
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                key = (ids[a], ids[b], "guard")
                edges[key] = max(edges.get(key, -1), int(objects[i][7]))
    # teleports
    def zone_at_entrance(r):
        z, x, y = r[:3]
        for dx, dy, bl, vi in footprint(templates[r[5]]):
            if vi:
                for ddx in (-1, 0, 1):
                    for ddy in (-1, 0, 1):
                        xx, yy = x - dx + ddx, y - dy + ddy
                        if 0 <= xx < S and 0 <= yy < S and zone[z, yy, xx] > 0:
                            return int(zone[z, yy, xx])
        return 0
    by_sub = {}
    for r in objects:
        if r[3] == MONOLITH2:
            by_sub.setdefault(int(r[4]), []).append(zone_at_entrance(r))
    for zs in by_sub.values():
        zs = sorted(set(z for z in zs if z))
        for a in range(len(zs)):
            for b in range(a + 1, len(zs)):
                edges[(zs[a], zs[b], "teleport")] = 0
    gates = [r for r in objects if r[3] == GATE]
    up = [r for r in gates if r[0] == 0]
    down = [r for r in gates if r[0] == 1]
    for r in up:
        if down:
            d = min(down, key=lambda q: (q[1] - r[1]) ** 2 + (q[2] - r[2]) ** 2)
            a, b = sorted((zone_at_entrance(r), zone_at_entrance(d)))
            if a and b and a != b:
                edges[(a, b, "teleport")] = 0
    for r in objects:
        if r[3] in TOWNS and 0 <= r[6] < 8:
            zi = zone_at_entrance(r)
            if zi:
                nodes[zi - 1]["start"] = int(r[6]) if nodes[zi - 1]["start"] is None else nodes[zi - 1]["start"]
    graph = {"nodes": nodes, "edges": [{"a": a, "b": b, "kind": k, "guard": v} for (a, b, k), v in sorted(edges.items())]}
    return zone, graph
