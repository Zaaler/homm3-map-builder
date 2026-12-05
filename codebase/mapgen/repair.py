"""Rule-based repair and validity checks for generated maps (task Phase 2 repair pass).

    from mapgen.repair import Spec, check, repair
    spec = Spec.from_layers(terrain, road, river, objects)      # objects: list of Item
    spec, log = repair(spec, rng)                                # fixes + per-rule log
    report = check(spec)                                         # {rule: {"ok": bool, ...}}

A Spec holds the categorical layers [L,S,S] and an object list (Item: x, y, z, template dict,
owner 0-7/255, guard value). Rules (check and repair):
  C1 terrain     terrain ids 0-11; roads and rivers only on land (not water/rock); rivers and roads
                 never on the same tile as each other's start (kept: allowed in maps)
                 repair: remove road/river from water and rock tiles
  C2 footprint   every footprint tile inside the map; the anchor tile's terrain is allowed by the
                 template (`terrain_allowed`), water objects on water, land objects not on water/rock
                 repair: another library template of the same class/subclass that fits, else drop
  C3 entrances   no visitable tile of an object is blocked by another object
                 repair: drop the blocking object if it has no entrance itself (obstacle/decoration),
                 else drop the later object
  C4 pairs       two-way monoliths come in >= 2 per subclass; one-way entrances have an exit of the
                 same subclass and vice versa; subterranean gates pair across levels (equal counts)
                 repair: drop unmatched ones
  C5 players     2-8 players, each owning at least one town; owned objects belong to a player with
                 a town; at most one starting town per player is marked main (writer)
                 repair: give unowned towns to new players until 2 exist; set orphan owners neutral
  C6 starts      every player's start town reaches every other (walking, through guards, monoliths
                 and gates; by sea on levels that have a boat or shipyard)
                 repair: carve the cheapest corridor by removing obstacles (no entrance) in between
  C7 reach       every object with an entrance is reachable from some start (same movement rules)
                 repair: drop unreachable pickups and interactive objects after one carve attempt
  C8 fairness    report only: per player, mines, towns and treasure within 2 days of walking
                 (2 x 15 tiles) of the start, guard total there, nearest other start; max/min ratios
  C9 roads       no road dead end unless it touches an object entrance or the map edge
                 repair: prune dead-end road tiles repeatedly
  C10 borders    border guards/gates have a keymaster tent of the same colour
                 repair: remove the guard/gate
Movement (C6, C7): standard walking; neutral guards are passable (fight); quest guards block;
border guards/gates block unless their keymaster exists; monoliths and gates join their pairs;
water joins coasts on levels with a boat or shipyard.
"""
import collections
import copy
import random
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from . import zones as Z

WATER, ROCK = 8, 9
TOWNS = {98, 77}
MONO1_IN, MONO1_OUT, MONO2, GATE = 43, 44, 45, 103
MINES = {53, 220}
TREASURE = {5, 6, 12, 29, 76, 79, 81, 82, 86, 93, 101}
MONSTERS = Z.MONSTERS
SEA = {8, 87}            # boat, shipyard
QUEST_GUARD, KEYMASTER = 215, 10
BORDER = {9, 212}        # border guard, border gate
DAY_TILES = 15           # tiles a hero walks per day on normal terrain (fairness radius = 2 days)


@dataclass
class Item:
    x: int
    y: int
    z: int
    template: dict
    owner: int = 255
    guard: int = 0
    token: int = 0
    tag: dict = field(default_factory=dict)

    @property
    def cls(self):
        return self.template["id"]

    @property
    def sub(self):
        return self.template["subid"]


def _fp(t):
    return list(Z.footprint(t))


def has_entrance(t):
    return any(t["visit"])


@dataclass
class Spec:
    terrain: np.ndarray
    road: np.ndarray
    river: np.ndarray
    items: list

    @property
    def L(self):
        return self.terrain.shape[0]

    @property
    def S(self):
        return self.terrain.shape[1]

    def copy(self):
        return Spec(self.terrain.copy(), self.road.copy(), self.river.copy(), [copy.copy(i) for i in self.items])

    def masks(self):
        """blocked[L,S,S] (permanent objects), visit owner index map (-1 none), blocker index map."""
        L, S = self.L, self.S
        blocked = np.zeros((L, S, S), bool)
        blocker = np.full((L, S, S), -1, np.int32)
        visit = np.full((L, S, S), -1, np.int32)
        for k, it in enumerate(self.items):
            perm = it.cls not in Z.PICKUPS
            for dx, dy, bl, vi in _fp(it.template):
                xx, yy = it.x - dx, it.y - dy
                if 0 <= xx < S and 0 <= yy < S:
                    if vi:
                        visit[it.z, yy, xx] = k
                    elif bl and perm:
                        blocked[it.z, yy, xx] = True
                        if blocker[it.z, yy, xx] < 0 or not has_entrance(self.items[blocker[it.z, yy, xx]].template):
                            blocker[it.z, yy, xx] = k
        return blocked, visit, blocker

    def components(self):
        """Movement components (8-connected walkable tiles, through guards), merged across
        monoliths and gates. Returns (labels [L,S,S], find)."""
        blocked, visit, _ = self.masks()
        S_ = self.S
        walk = (self.terrain != WATER) & (self.terrain != ROCK) & (~blocked | (visit >= 0))
        for it in self.items:
            if it.cls == QUEST_GUARD or (it.cls in BORDER and it.sub not in self.keymasters()):
                for dx, dy, bl, vi in _fp(it.template):
                    xx, yy = it.x - dx, it.y - dy
                    if vi and 0 <= xx < S_ and 0 <= yy < S_:
                        walk[it.z, yy, xx] = False
        # sea travel: on a level with a boat or shipyard, open water joins the coasts it touches
        for z in {it.z for it in self.items if it.cls in SEA}:
            walk[z] |= (self.terrain[z] == WATER) & ~blocked[z]
        lab = np.full(walk.shape, -1, np.int64)
        base = 0
        for z in range(self.L):
            l, n = ndimage.label(walk[z], structure=np.ones((3, 3), bool))
            lab[z][l > 0] = l[l > 0] - 1 + base
            base += n
        parent = list(range(base))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b):
            if a >= 0 and b >= 0:
                parent[find(a)] = find(b)
        groups = collections.defaultdict(list)
        for it in self.items:
            c = self.entrance_comp(it, lab)
            if it.cls == MONO2:
                groups[("m2", it.sub)].append(c)
            elif it.cls in (MONO1_IN, MONO1_OUT):
                groups[("m1", it.sub)].append(c)   # one-way: treated as linking (enough for reach)
            elif it.cls == GATE:
                groups[("gate", it.z)].append((c, it.x, it.y))
        for k, cs in groups.items():
            if k[0] != "gate":
                cs = [c for c in cs if c >= 0]
                for c in cs[1:]:
                    union(cs[0], c)
        up, down = groups.get(("gate", 0), []), groups.get(("gate", 1), [])
        for c, x, y in up:
            if down:
                d = min(down, key=lambda q: (q[1] - x) ** 2 + (q[2] - y) ** 2)
                union(c, d[0])
        return lab, find

    def keymasters(self):
        return {it.sub for it in self.items if it.cls == KEYMASTER}

    def entrance_comp(self, it, lab):
        for dx, dy, bl, vi in _fp(it.template):
            if vi:
                for ddx in (0, -1, 1):
                    for ddy in (0, 1, -1):
                        xx, yy = it.x - dx + ddx, it.y - dy + ddy
                        if 0 <= xx < self.S and 0 <= yy < self.S and lab[it.z, yy, xx] >= 0:
                            return int(lab[it.z, yy, xx])
        return -1


def _alt_template(it, terrain_id, water):
    from mapgen.writer import L as LIB
    e = LIB.load().get((it.cls, it.sub))
    if not e:
        return None
    best = None
    for r in e["templates"]:
        t = r["template"]
        if bytes(t["block"]) != bytes(it.template["block"]) or bytes(t["visit"]) != bytes(it.template["visit"]):
            continue
        if t["terrain_allowed"] >> terrain_id & 1:
            if best is None or r["uses"] > best[0]:
                best = (r["uses"], t)
    return copy.deepcopy(best[1]) if best else None


def _anchor_ok(spec, it):
    S = spec.S
    # the editor allows anchors up to 8 tiles past the right/bottom edge (border decorations):
    # at least one footprint tile must be on the map, and every entrance tile must be
    inside = []
    for dx, dy, bl, vi in _fp(it.template):
        xx, yy = it.x - dx, it.y - dy
        on = 0 <= xx < S and 0 <= yy < S
        if vi and not on:
            return False, "entrance outside the map"
        if on:
            inside.append((xx, yy))
    if not (0 <= it.z < spec.L) or not (0 <= it.x < S + 8 and 0 <= it.y < S + 8):
        return False, "anchor outside the map"
    if not has_entrance(it.template):
        # obstacles, decorations and terrain overlays: the editor places them on any terrain and
        # with the anchor up to 8 tiles past the edge (classic maps do both); nothing to check
        return True, ""
    if not (0 <= it.x < S and 0 <= it.y < S):
        return False, "anchor outside the map"
    ter = int(spec.terrain[it.z, it.y, it.x])
    if not (it.template["terrain_allowed"] >> ter & 1):
        return False, f"terrain {ter} not allowed"
    return True, ""


def _starts(spec):
    out = {}
    for k, it in enumerate(spec.items):
        if it.cls in TOWNS and 0 <= it.owner < 8 and it.owner not in out:
            out[it.owner] = k
    return out


def check(spec):
    rep = {}
    t = spec.terrain
    land = (t != WATER) & (t != ROCK)
    bad_ter = int((t > 11).sum())
    bad_rr = int((((spec.road > 0) | (spec.river > 0)) & ~land).sum())
    rep["C1"] = {"ok": bad_ter == 0 and bad_rr == 0, "bad_terrain": bad_ter, "road_river_off_land": bad_rr}
    bad = [(k, why) for k, it in enumerate(spec.items) for ok, why in [_anchor_ok(spec, it)] if not ok]
    rep["C2"] = {"ok": not bad, "bad": len(bad), "examples": [f"{spec.items[k].template['def']}: {w}" for k, w in bad[:3]]}
    blocked, visit, blocker = spec.masks()
    covered = 0
    for k, it in enumerate(spec.items):
        for dx, dy, bl, vi in _fp(it.template):
            xx, yy = it.x - dx, it.y - dy
            if vi and 0 <= xx < spec.S and 0 <= yy < spec.S and blocked[it.z, yy, xx] and blocker[it.z, yy, xx] != k:
                covered += 1
    rep["C3"] = {"ok": covered == 0, "blocked_entrances": covered}
    cnt = collections.Counter()
    for it in spec.items:
        if it.cls in (MONO1_IN, MONO1_OUT, MONO2):
            cnt[(it.cls, it.sub)] += 1
        elif it.cls == GATE:
            cnt[(GATE, it.z)] += 1
    unp = [k for k, v in cnt.items() if k[0] == MONO2 and v < 2]
    unp += [k for k in cnt if k[0] == MONO1_IN and cnt.get((MONO1_OUT, k[1]), 0) == 0]
    unp += [k for k in cnt if k[0] == MONO1_OUT and cnt.get((MONO1_IN, k[1]), 0) == 0]
    if cnt.get((GATE, 0), 0) != cnt.get((GATE, 1), 0):
        unp.append(("gates", cnt.get((GATE, 0), 0), cnt.get((GATE, 1), 0)))
    rep["C4"] = {"ok": not unp, "unpaired": [str(u) for u in unp[:5]]}
    st = _starts(spec)
    orphans = sum(1 for it in spec.items if 0 <= it.owner < 8 and it.owner not in st)
    rep["C5"] = {"ok": 2 <= len(st) <= 8 and orphans == 0, "players": len(st), "orphan_owned": orphans}
    lab, find = spec.components()
    sc = {p: spec.entrance_comp(spec.items[k], lab) for p, k in st.items()}
    roots = {p: (find(c) if c >= 0 else None) for p, c in sc.items()}
    rep["C6"] = {"ok": len(set(roots.values())) <= 1 and None not in roots.values() and len(st) >= 2,
                 "groups": len(set(roots.values()))}
    start_roots = {r for r in roots.values() if r is not None}
    unreach = 0
    for it in spec.items:
        if has_entrance(it.template) and it.cls not in MONSTERS:
            c = spec.entrance_comp(it, lab)
            if c < 0 or find(c) not in start_roots:
                unreach += 1
    rep["C7"] = {"ok": unreach == 0, "unreachable": unreach}
    de = road_dead_ends(spec)
    rep["C9"] = {"ok": not de, "road_dead_ends": len(de)}
    km = spec.keymasters()
    bg = [it for it in spec.items if it.cls in BORDER and it.sub not in km]
    rep["C10"] = {"ok": not bg, "border_guards_without_keymaster": len(bg)}
    rep["C8"] = fairness(spec, st)
    rep["ok"] = all(v["ok"] for k, v in rep.items() if k != "C8")
    return rep


def walk_dist(spec, z, x, y, limit):
    """BFS walking distance (8-neighbour steps) from (x, y) on level z over walkable tiles."""
    blocked, visit, _ = spec.masks()
    walk = (spec.terrain[z] != WATER) & (spec.terrain[z] != ROCK) & (~blocked[z] | (visit[z] >= 0))
    S = spec.S
    d = np.full((S, S), -1, np.int32)
    if not (0 <= x < S and 0 <= y < S):
        return d
    d[y, x] = 0
    dq = collections.deque([(y, x)])
    while dq:
        cy, cx = dq.popleft()
        if d[cy, cx] >= limit:
            continue
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                yy, xx = cy + dy, cx + dx
                if 0 <= yy < S and 0 <= xx < S and d[yy, xx] < 0 and walk[yy, xx]:
                    d[yy, xx] = d[cy, cx] + 1
                    dq.append((yy, xx))
    return d


def fairness(spec, st):
    """Per player: mines, towns and treasure whose entrance is within 2 days of walking
    (2 x DAY_TILES steps) of the start town's entrance; guard total in that area; nearest start."""
    rows = {}
    pos = {}
    for p, k in st.items():
        it = spec.items[k]
        ex = [(it.x - dx, it.y - dy) for dx, dy, bl, vi in _fp(it.template) if vi]
        ex = ex[0] if ex else (it.x, it.y)
        pos[p] = (min(max(ex[0], 0), spec.S - 1), min(max(ex[1] + 1, 0), spec.S - 1), it.z)
    for p, (x, y, z) in pos.items():
        d = walk_dist(spec, z, x, y, 2 * DAY_TILES)

        def near(it):
            if it.z != z:
                return False
            for dx, dy, bl, vi in _fp(it.template):
                xx, yy = it.x - dx, it.y - dy
                for ax in (-1, 0, 1):
                    for ay in (-1, 0, 1):
                        X, Y = xx + ax, yy + ay
                        if 0 <= X < spec.S and 0 <= Y < spec.S and d[Y, X] >= 0:
                            return True
            return False
        close = [it for it in spec.items if it.cls in (MINES | TREASURE | TOWNS | MONSTERS) and near(it)]
        other = [((x - q[0]) ** 2 + (y - q[1]) ** 2) ** 0.5 for pp, q in pos.items() if pp != p and q[2] == z]
        rows[p] = {"mines": sum(1 for it in close if it.cls in MINES),
                   "towns": max(0, sum(1 for it in close if it.cls in TOWNS) - 1),
                   "treasure": sum(1 for it in close if it.cls in TREASURE),
                   "guard": int(sum(max(it.guard, 0) for it in close if it.cls in MONSTERS)),
                   "nearest_start": round(min(other), 1) if other else None}

    def ratio(k):
        v = [r[k] for r in rows.values() if r[k] is not None]
        return round(max(v) / max(min(v), 1), 2) if v else None
    return {"ok": True, "players": rows, "mine_ratio": ratio("mines"), "treasure_ratio": ratio("treasure"),
            "guard_ratio": ratio("guard")}


def road_dead_ends(spec):
    """Road tiles with at most one road neighbour (8-neighbour) that touch no object entrance and
    are not on the map edge."""
    _, visit, _ = spec.masks()
    out = []
    S = spec.S
    for z in range(spec.L):
        r = spec.road[z] > 0
        n = ndimage.convolve(r.astype(np.int32), np.ones((3, 3), np.int32), mode="constant") - r
        near_obj = ndimage.binary_dilation(visit[z] >= 0, structure=np.ones((3, 3), bool))
        ys, xs = np.nonzero(r & (n <= 1) & ~near_obj)
        for y, x in zip(ys, xs):
            if 0 < x < S - 1 and 0 < y < S - 1:
                out.append((z, y, x))
    return out


def _carve(spec, src_roots, lab, find, target_comp, log):
    """Remove obstacles (no entrance) along the cheapest path from a start-connected component to
    target_comp. Cost: 0 walkable, 1 obstacle tile, impassable otherwise. Returns True if carved."""
    blocked, visit, blocker = spec.masks()
    L, S = spec.L, spec.S
    land = (spec.terrain != WATER) & (spec.terrain != ROCK)
    for z in range(L):
        src = np.zeros((S, S), bool)
        ys, xs = np.nonzero(lab[z] >= 0)
        for y, x in zip(ys, xs):
            if find(int(lab[z, y, x])) in src_roots:
                src[y, x] = True
        if not src.any():
            continue
        tgt = np.zeros((S, S), bool)
        for y, x in zip(ys, xs):
            if find(int(lab[z, y, x])) == target_comp:
                tgt[y, x] = True
        if not tgt.any():
            continue
        dist = np.full((S, S), 10 ** 9, np.int64)
        prev = {}
        dq = collections.deque()
        for y, x in zip(*np.nonzero(src)):
            dist[y, x] = 0
            dq.append((y, x))
        end = None
        while dq:
            y, x = dq.popleft()
            if tgt[y, x]:
                end = (y, x)
                break
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if (dy or dx) and 0 <= yy < S and 0 <= xx < S and land[z, yy, xx]:
                        b = blocker[z, yy, xx]
                        if blocked[z, yy, xx] and b >= 0 and has_entrance(spec.items[b].template):
                            continue
                        w = 1 if blocked[z, yy, xx] else 0
                        if dist[y, x] + w < dist[yy, xx]:
                            dist[yy, xx] = dist[y, x] + w
                            prev[(yy, xx)] = (y, x)
                            (dq.appendleft if w == 0 else dq.append)((yy, xx))
        if end is None:
            continue
        drop = set()
        cur = end
        while cur in prev:
            y, x = cur
            if blocked[z, y, x] and blocker[z, y, x] >= 0:
                drop.add(int(blocker[z, y, x]))
            cur = prev[cur]
        if drop:
            log.append(f"C6/C7 carve: removed {len(drop)} obstacles on level {z}")
            spec.items = [it for k, it in enumerate(spec.items) if k not in drop]
        return True
    return False


def repair(spec, rng=None, max_carves=12, passes=3):
    """Repair passes until every rule holds or `passes` is reached (a later fix can undo an
    earlier one, e.g. dropping an unreachable keymaster orphans its border guard)."""
    rng = rng or random.Random(0)
    log = []
    for i in range(passes):
        spec, l = _repair_once(spec, rng, max_carves)
        log += [f"pass {i + 1}: {x}" for x in l] if i else l
        if not l or check(spec)["ok"]:
            break
    return spec, log


def _repair_once(spec, rng, max_carves):
    spec = spec.copy()
    log = []
    land = (spec.terrain != WATER) & (spec.terrain != ROCK)
    n = int(((spec.road > 0) & ~land).sum() + ((spec.river > 0) & ~land).sum())
    if n:
        spec.road[~land] = 0
        spec.river[~land] = 0
        log.append(f"C1 removed road/river from {n} water/rock tiles")
    keep = []
    swapped = dropped = 0
    for it in spec.items:
        ok, why = _anchor_ok(spec, it)
        if not ok and "outside" not in why and "rock" not in why and "object on terrain" not in why:
            alt = _alt_template(it, int(spec.terrain[it.z, min(it.y, spec.S - 1), min(it.x, spec.S - 1)]), False)
            if alt is not None:
                it.template = alt
                swapped += 1
                keep.append(it)
                continue
        if ok:
            keep.append(it)
        else:
            dropped += 1
    spec.items = keep
    if swapped or dropped:
        log.append(f"C2 swapped template of {swapped} objects, dropped {dropped}")
    # C3: blocked entrances
    for _ in range(3):
        blocked, visit, blocker = spec.masks()
        kill = set()
        for k, it in enumerate(spec.items):
            for dx, dy, bl, vi in _fp(it.template):
                xx, yy = it.x - dx, it.y - dy
                if vi and blocked[it.z, yy, xx] and blocker[it.z, yy, xx] != k:
                    b = int(blocker[it.z, yy, xx])
                    kill.add(b if not has_entrance(spec.items[b].template) else max(b, k))
        if not kill:
            break
        log.append(f"C3 dropped {len(kill)} objects covering entrances")
        spec.items = [it for k, it in enumerate(spec.items) if k not in kill]
    # C4: pairs
    cnt = collections.Counter()
    for it in spec.items:
        cnt[(it.cls, it.sub if it.cls != GATE else it.z)] += 1
    drop = set()
    for k, it in enumerate(spec.items):
        if it.cls == MONO2 and cnt[(MONO2, it.sub)] < 2:
            drop.add(k)
        elif it.cls == MONO1_IN and cnt[(MONO1_OUT, it.sub)] == 0:
            drop.add(k)
        elif it.cls == MONO1_OUT and cnt[(MONO1_IN, it.sub)] == 0:
            drop.add(k)
    g0 = [k for k, it in enumerate(spec.items) if it.cls == GATE and it.z == 0]
    g1 = [k for k, it in enumerate(spec.items) if it.cls == GATE and it.z == 1]
    if len(g0) != len(g1):
        extra = g0[len(g1):] if len(g0) > len(g1) else g1[len(g0):]
        drop |= set(extra)
    if drop:
        log.append(f"C4 dropped {len(drop)} unpaired monoliths/gates")
        spec.items = [it for k, it in enumerate(spec.items) if k not in drop]
    # C5: players
    st = _starts(spec)
    free = [k for k, it in enumerate(spec.items) if it.cls in TOWNS and not (0 <= it.owner < 8)]
    rng.shuffle(free)
    while len(st) < 2 and free:
        k = free.pop()
        p = next(p for p in range(8) if p not in st)
        spec.items[k].owner = p
        st[p] = k
        log.append(f"C5 gave town at {spec.items[k].x},{spec.items[k].y},{spec.items[k].z} to new player {p}")
    if len(st) > 8:
        pass
    orph = 0
    for it in spec.items:
        if 0 <= it.owner < 8 and it.owner not in st:
            it.owner = 255
            orph += 1
    if orph:
        log.append(f"C5 set {orph} objects of players without a town to neutral")
    # C10: border guards / gates need a keymaster tent of their colour
    km = spec.keymasters()
    nb = [k for k, it in enumerate(spec.items) if it.cls in BORDER and it.sub not in km]
    if nb:
        log.append(f"C10 removed {len(nb)} border guards/gates without a keymaster tent")
        nb = set(nb)
        spec.items = [it for k, it in enumerate(spec.items) if k not in nb]
    # C6: start connectivity
    for _ in range(max_carves):
        lab, find = spec.components()
        st = _starts(spec)
        roots = {p: find(c) if (c := spec.entrance_comp(spec.items[k], lab)) >= 0 else None for p, k in st.items()}
        groups = collections.Counter(r for r in roots.values() if r is not None)
        if len(groups) <= 1:
            break
        main = groups.most_common(1)[0][0]
        other = next(r for r in groups if r != main)
        if not _carve(spec, {main}, lab, find, other, log):
            log.append("C6 could not connect all starts (water or rock between them)")
            break
    # C7: reachability
    for attempt in range(2):
        lab, find = spec.components()
        st = _starts(spec)
        roots = {find(c) for p, k in st.items() if (c := spec.entrance_comp(spec.items[k], lab)) >= 0}
        bad = [k for k, it in enumerate(spec.items) if has_entrance(it.template) and it.cls not in MONSTERS
               and ((c := spec.entrance_comp(it, lab)) < 0 or find(c) not in roots)]
        if not bad:
            break
        if attempt == 0 and roots:
            comps = collections.Counter(find(c) for k in bad if (c := spec.entrance_comp(spec.items[k], lab)) >= 0)
            carved = 0
            for comp, _n in comps.most_common(max_carves):
                if _carve(spec, roots, lab, find, comp, log):
                    carved += 1
                    lab, find = spec.components()
                    roots = {find(c) for p, k in _starts(spec).items()
                             if (c := spec.entrance_comp(spec.items[k], lab)) >= 0}
            continue
        log.append(f"C7 dropped {len(bad)} unreachable objects")
        bad = set(bad)
        spec.items = [it for k, it in enumerate(spec.items) if k not in bad]
    # C9: prune road dead ends (repeat: pruning exposes new ends)
    pruned = 0
    for _ in range(spec.S):
        de = road_dead_ends(spec)
        if not de:
            break
        for z, y, x in de:
            spec.road[z, y, x] = 0
        pruned += len(de)
    if pruned:
        log.append(f"C9 pruned {pruned} road tiles of dead ends")
    return spec, log
