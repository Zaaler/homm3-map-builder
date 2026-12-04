"""Design gap: how much do maps look like the hand-made reference maps? (scenario-design S1)

    python tools/design_gap.py --build                    # cache reference features (all refs)
    python tools/design_gap.py <maps|folders|lists>       # per-feature table vs same-size refs
    python tools/design_gap.py <maps> --check             # exit 1 if a map is less typical than the median reference
    python tools/design_gap.py <maps> --classify          # can a kNN tell these maps from references?

Reference corpus = ../reference/maps plus the HotA `officialMaps` / `famousMaps` content.zip of the
VCMI HotA mod (found automatically, or pass --zip). The game's own Maps/ folder is never used:
it also holds our generated samples.

Features (per map; land = not water, not rock):
  road_share       road tiles / land tiles
  road_frag        road components (>= 3 tiles) per 1000 road tiles
  road_main        share of towns whose entrance is within 2 tiles of a road net of >= 10 tiles
  road_link        share of road-side towns that sit on the busiest road net (towns linked by road)
  road_ends        road dead ends (tiles with one road neighbour) per 100 road tiles
  river_share      river tiles / land tiles
  road_dist_med    median Chebyshev distance from visitable objects (no guards) to the nearest road
  obst_cluster     share of obstacles with another obstacle of the same type within 3 tiles
  obst_per_100     obstacle objects per 100 land tiles
  open_share       unblocked share of land
  mix_<cat>        category share of non-obstacle, non-monster objects
  guards_per_100   monster stacks per 100 land tiles
  terr_window      mean distinct land terrains per 12x12 window
  terr_patches     terrain patches (4-connected, >= 4 tiles) per 1000 land tiles
  water_share      water / all surface tiles
  land_masses      surface land components of >= 2% of the surface
  ug_rock          rock share of the underground (underground maps only)
  obst_native      share of obstacle tiles whose sprite is native to the terrain under it
                   (>= 15% of that sprite's reference placements are on that terrain;
                   table data/obstacle_terrain.json, built by --build)
  obst_big         share of obstacle tiles belonging to sprites that block >= 8 tiles
  obst_variety     mean distinct sprites / obstacles in 8x8 windows with >= 4 obstacles
  obst_range       tile-weighted median size of 8-connected obstacle masses (log10 tiles)
  coast_straight   share of land/water edges lying in straight runs of >= 6 tiles
  road_straight    share of road tiles in straight runs of >= 8 tiles
  river_straight   share of river tiles in straight runs of >= 6 tiles
  sc_*             scenario fields (reported, not gated): teams, victory/loss, events, rumors,
                   description length
"""
import argparse
import gzip
import json
import random
import statistics
import sys
import zipfile
from collections import Counter, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import decode, load_bytes  # noqa: E402
from mapgen.grid import build_grid, object_type, WATER, ROCK  # noqa: E402
from mapgen.profile import expand  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REF_DIR = ROOT / "reference" / "maps"
CACHE = Path(__file__).resolve().parents[1] / "mapgen" / "data" / "design_ref.json"
ZIP_SUFFIX = Path("My Games/vcmi/Mods/hota/mods/maps/Mods")

# ---- object categories: shared with the generator (mapgen/objmix.py) ------------------------
from mapgen.objmix import CATS, category  # noqa: E402


GATED = ["road_share", "road_frag", "road_main", "road_link", "road_ends", "river_share", "road_dist_med", "obst_cluster",
         "obst_per_100", "open_share", "guards_per_100", "terr_window", "terr_patches",
         "water_share", "land_masses", "ug_rock"] + [f"mix_{c}" for c, _ in CATS]
# visual realism (map-refinement-visual): what the sprite renders showed
REALISM = ["obst_native", "obst_big", "obst_variety", "obst_range", "coast_straight", "road_straight",
           "river_straight"]
GATED += REALISM
NATIVE = Path(__file__).resolve().parents[1] / "mapgen" / "data" / "obstacle_terrain.json"
NATIVE_MIN = 0.15        # a sprite is native on a terrain holding >= 15% of its reference placements


# ---- feature extraction ---------------------------------------------------------------------
def _components(cells, conn8=True):
    """cells: set of (x, y). Returns list of component sizes and a label dict."""
    lab, sizes = {}, []
    nb = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)] if conn8 else \
        [(-1, 0), (1, 0), (0, -1), (0, 1)]
    for c in cells:
        if c in lab:
            continue
        k = len(sizes)
        lab[c] = k
        q, n = deque([c]), 0
        while q:
            x, y = q.popleft()
            n += 1
            for dx, dy in nb:
                p = (x + dx, y + dy)
                if p in cells and p not in lab:
                    lab[p] = k
                    q.append(p)
        sizes.append(n)
    return sizes, lab


def _dist_to(sources, size):
    """Chebyshev multi-source BFS distance grid (None where unreachable)."""
    d = [[None] * size for _ in range(size)]
    q = deque()
    for x, y in sources:
        d[y][x] = 0
        q.append((x, y))
    while q:
        x, y = q.popleft()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < size and 0 <= ny < size and d[ny][nx] is None:
                    d[ny][nx] = d[y][x] + 1
                    q.append((nx, ny))
    return d


def features(m):
    g = build_grid(m)
    S, L = g.size, g.levels
    tiles = m["terrain"]["tiles"]
    f = {"size": S, "underground": L - 1}
    land = road = river = openl = 0
    road_cells = [set() for _ in range(L)]
    for z in range(L):
        for y in range(S):
            for x in range(S):
                t = g.terrain[z][y][x]
                if t in (WATER, ROCK):
                    continue
                land += 1
                i = ((z * S + y) * S + x) * 7
                if tiles[i + 4]:
                    road += 1
                    road_cells[z].add((x, y))
                if tiles[i + 2]:
                    river += 1
                if not g.blocked[z][y][x]:
                    openl += 1
    land = land or 1
    f["road_share"] = road / land
    f["river_share"] = river / land
    f["open_share"] = openl / land

    # road network shape
    main, labs = [], []
    ncomp = ends = 0
    for z in range(L):
        sizes, lab = _components(road_cells[z])
        labs.append((sizes, lab))
        for (x, y) in road_cells[z]:
            nb = sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                     if (dx or dy) and (x + dx, y + dy) in road_cells[z])
            ends += nb == 1
        ncomp += sum(1 for s in sizes if s >= 3)
        main.append({c for c, k in lab.items() if sizes[k] >= 10})
    f["road_frag"] = 1000 * ncomp / road if road else None
    f["road_ends"] = 100 * ends / road if road else None

    # objects
    cats = Counter()
    obst = []            # (x, y, z, tid)
    vis_pos = []         # (x, y, z) visitable non-guard objects
    town_pos = []
    for o in m["objects"]:
        tid, _ = object_type(m, o)
        c = category(tid)
        x, y, z = o["pos"]
        if c is None or z >= L:
            continue
        cats[c] += 1
        if c == "obstacle":
            obst.append((x, y, z, tid))
        elif c != "monster":
            vis_pos.append((min(max(x - 1, 0), S - 1), min(max(y, 0), S - 1), z))
            if c == "town":
                town_pos.append((min(max(x - 2, 0), S - 1), min(max(y, 0), S - 1), z))
    objs = sum(v for k, v in cats.items() if k not in ("obstacle", "monster")) or 1
    for c, _ in CATS:
        f[f"mix_{c}"] = cats[c] / objs
    f["obst_per_100"] = 100 * cats["obstacle"] / land
    f["guards_per_100"] = 100 * cats["monster"] / land

    # distances to roads / main net
    dmain, droad = [], []
    for z in range(L):
        droad.append(_dist_to(road_cells[z], S) if road_cells[z] else None)
        dmain.append(_dist_to(main[z], S) if main[z] else None)
    rd = [droad[z][y][x] for x, y, z in vis_pos if droad[z] is not None]
    f["road_dist_med"] = statistics.median(rd) if rd else None
    if town_pos:
        f["road_main"] = sum(1 for x, y, z in town_pos
                             if dmain[z] is not None and dmain[z][y][x] <= 2) / len(town_pos)
    else:
        f["road_main"] = None
    # which road net each town touches (nearest road tile within 2)
    nets = []
    for x, y, z in town_pos:
        lab = labs[z][1]
        best = None
        for r in range(3):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if best is None and (x + dx, y + dy) in lab:
                        best = (z, lab[(x + dx, y + dy)])
        if best is not None:
            nets.append(best)
    f["road_link"] = max(Counter(nets).values()) / len(nets) if len(nets) >= 2 else None

    # obstacle clustering (same object type within 3 tiles), bucketed for speed
    buckets = {}
    for x, y, z, t in obst:
        buckets.setdefault((z, x // 4, y // 4), []).append((x, y, t))
    hit = 0
    for x, y, z, t in obst:
        found = False
        for bx in (x // 4 - 1, x // 4, x // 4 + 1):
            for by in (y // 4 - 1, y // 4, y // 4 + 1):
                for (ox, oy, ot) in buckets.get((z, bx, by), ()):
                    if ot == t and (ox, oy) != (x, y) and abs(ox - x) <= 3 and abs(oy - y) <= 3:
                        found = True
                        break
                if found:
                    break
            if found:
                break
        hit += found
    f["obst_cluster"] = hit / len(obst) if obst else None

    # terrain variety
    wins = []
    for z in range(L):
        for wy in range(0, S - 11, 12):
            for wx in range(0, S - 11, 12):
                ts = {g.terrain[z][y][x] for y in range(wy, wy + 12) for x in range(wx, wx + 12)}
                ts -= {WATER, ROCK}
                if ts:
                    wins.append(len(ts))
    f["terr_window"] = statistics.mean(wins) if wins else None
    patches = 0
    for z in range(L):
        by_t = {}
        for y in range(S):
            for x in range(S):
                t = g.terrain[z][y][x]
                if t not in (WATER, ROCK):
                    by_t.setdefault(t, set()).add((x, y))
        for cells in by_t.values():
            sizes, _ = _components(cells, conn8=False)
            patches += sum(1 for s in sizes if s >= 4)
    f["terr_patches"] = 1000 * patches / land

    # geography
    surf = {(x, y) for y in range(S) for x in range(S) if g.terrain[0][y][x] != WATER}
    f["water_share"] = 1 - len(surf) / (S * S)
    sizes, _ = _components({c for c in surf if g.terrain[0][c[1]][c[0]] != ROCK}, conn8=False)
    f["land_masses"] = sum(1 for s in sizes if s >= 0.02 * S * S)
    f["ug_rock"] = (sum(1 for y in range(S) for x in range(S) if g.terrain[1][y][x] == ROCK) / (S * S)
                    if L == 2 else None)

    # scenario fields (reported only)
    h = m["header"]
    f["sc_teams"] = h.get("teams", 0) or 0
    f["sc_victory"] = (h["victory"].get("type", -1) if isinstance(h["victory"], dict) else -1)
    f["sc_loss"] = (h["loss"].get("type", -1) if isinstance(h["loss"], dict) else -1)
    f["sc_events"] = len(m.get("events") or [])
    f["sc_rumors"] = len(m.get("rumors") or [])
    f["sc_desc_len"] = len(h.get("description") or "")
    f.update(realism(m, g, tiles))
    return f


# ---- visual realism (map-refinement-visual) ---------------------------------------------------
def obstacle_records(m, g):
    """[(def name, z, blocked tiles, terrain under most of them)] for every obstacle object."""
    from mapgen.grid import footprint
    S = g.size
    out = []
    for o in m["objects"]:
        t = m["templates"][o["template"]]
        if category(t["id"]) != "obstacle":
            continue
        ax, ay, z = o["pos"]
        if z >= g.levels:
            continue
        bl = [(ax - dx, ay - dy) for dx, dy, b, _ in footprint(t) if b]
        bl = [(x, y) for x, y in bl if 0 <= x < S and 0 <= y < S]
        if not bl:
            continue
        ter = Counter(g.terrain[z][y][x] for x, y in bl).most_common(1)[0][0]
        out.append((t["def"].lower(), z, bl, ter))
    return out


_native = None


def native_table():
    global _native
    if _native is None:
        _native = json.loads(NATIVE.read_text()) if NATIVE.exists() else {}
    return _native


def _runs_share(cells, min_run):
    """Share of cells in a horizontal or vertical run of >= min_run cells."""
    if not cells:
        return None
    hit = set()
    for axis in (0, 1):
        for c in cells:
            prev = (c[0] - 1, c[1]) if axis == 0 else (c[0], c[1] - 1)
            if prev in cells:
                continue
            run = [c]
            while True:
                n = (run[-1][0] + 1, run[-1][1]) if axis == 0 else (run[-1][0], run[-1][1] + 1)
                if n not in cells:
                    break
                run.append(n)
            if len(run) >= min_run:
                hit.update(run)
    return len(hit) / len(cells)


def realism(m, g, tiles):
    import math
    S, L = g.size, g.levels
    f = {}
    recs = obstacle_records(m, g)
    nat = native_table()
    known = tot = 0
    for d, _, bl, ter in recs:
        row = nat.get(d)
        if not row:
            continue
        n = sum(row.values())
        tot += len(bl)
        if row.get(str(ter), 0) / n >= NATIVE_MIN:
            known += len(bl)
    f["obst_native"] = known / tot if tot else None
    alltiles = sum(len(r[2]) for r in recs)
    f["obst_big"] = sum(len(r[2]) for r in recs if len(r[2]) >= 8) / alltiles if alltiles else None
    win = {}
    for d, z, bl, _ in recs:
        x, y = bl[0]
        win.setdefault((z, x // 8, y // 8), []).append(d)
    ratios = [len(set(v)) / len(v) for v in win.values() if len(v) >= 4]
    f["obst_variety"] = statistics.mean(ratios) if ratios else None
    sizes_w = []
    for z in range(L):
        cells = {c for d, zz, bl, _ in recs if zz == z for c in bl}
        sizes, lab = _components(cells)
        sizes_w += [sizes[k] for k in lab.values()]
    f["obst_range"] = math.log10(statistics.median(sizes_w)) if sizes_w else None
    # coastline straightness (surface): edges between water and land, as cells of an edge grid
    hz, vt = set(), set()
    for y in range(S):
        for x in range(S):
            w0 = g.terrain[0][y][x] == WATER
            if x + 1 < S and w0 != (g.terrain[0][y][x + 1] == WATER):
                vt.add((y, x))           # vertical edge after column x; runs go down the rows
            if y + 1 < S and w0 != (g.terrain[0][y + 1][x] == WATER):
                hz.add((x, y))           # horizontal edge below row y; runs go along x
    edges = len(hz) + len(vt)
    if edges:
        sh = _runs_share_axis(hz, 6) * len(hz) + _runs_share_axis(vt, 6) * len(vt)
        f["coast_straight"] = sh / edges
    else:
        f["coast_straight"] = None
    road = [set() for _ in range(L)]
    for z in range(L):
        for y in range(S):
            for x in range(S):
                if tiles[((z * S + y) * S + x) * 7 + 4]:
                    road[z].add((x, y))
    n = sum(len(r) for r in road)
    f["road_straight"] = (sum(_runs_share(r, 8) * len(r) for r in road if r) / n) if n else None
    riv = [{(x, y) for y in range(S) for x in range(S) if tiles[((z * S + y) * S + x) * 7 + 2]} for z in range(L)]
    n = sum(len(r) for r in riv)
    f["river_straight"] = (sum(_runs_share(r, 6) * len(r) for r in riv if r) / n) if n else None
    return f


def _runs_share_axis(cells, min_run):
    """Like _runs_share, along the first coordinate only (edge grids)."""
    if not cells:
        return 0.0
    hit = 0
    for c in cells:
        if (c[0] - 1, c[1]) in cells:
            continue
        k = 1
        while (c[0] + k, c[1]) in cells:
            k += 1
        if k >= min_run:
            hit += k
    return hit / len(cells)


def build_native(zips):
    """data/obstacle_terrain.json: sprite -> {terrain: placements} over all references."""
    tab = {}
    seen = set()
    for name, get in iter_refs(zips):
        key = Path(name).name.lower()
        if key in seen:
            continue
        try:
            m = get()
            g = build_grid(m)
        except Exception:  # noqa: BLE001
            continue
        seen.add(key)
        for d, _, _, ter in obstacle_records(m, g):
            row = tab.setdefault(d, {})
            row[str(ter)] = row.get(str(ter), 0) + 1
    NATIVE.write_text(json.dumps(tab, indent=0, sort_keys=True))
    global _native
    _native = tab
    print(f"{len(tab)} obstacle sprites -> {NATIVE}")


# ---- reference corpus -----------------------------------------------------------------------
def default_zips():
    out = []
    for base in (Path.home() / "OneDrive" / "Documents", Path.home() / "Documents"):
        for name in ("officialMaps", "famousMaps"):
            p = base / ZIP_SUFFIX / name / "content.zip"
            if p.exists():
                out.append(p)
        if out:
            break
    return out


def iter_refs(zips):
    for p in sorted(REF_DIR.glob("*.h3m")):
        yield p.name, lambda p=p: decode(load_bytes(p))
    for zp in zips:
        z = zipfile.ZipFile(zp)
        for n in z.namelist():
            if n.lower().endswith(".h3m"):
                def get(z=z, n=n):
                    raw = z.read(n)
                    return decode(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
                yield f"{zp.parent.name}/{Path(n).name}", get


def build(zips):
    build_native(zips)                  # realism: which terrain each obstacle sprite belongs on
    out, seen = {}, set()
    for name, get in iter_refs(zips):
        key = Path(name).name.lower()
        if key in seen:              # same map in both folders
            continue
        try:
            m = get()
            out[name] = features(m)
            seen.add(key)
        except Exception as e:  # noqa: BLE001
            print(f"skip {name}: {e!r}", file=sys.stderr)
    CACHE.write_text(json.dumps(out, indent=0))
    print(f"{len(out)} reference maps -> {CACHE}")
    return out


def load_refs():
    if not CACHE.exists():
        raise SystemExit("no reference cache; run: python tools/design_gap.py --build")
    return json.loads(CACHE.read_text())


SIZE_ORDER = [36, 72, 108, 144, 180, 216, 252]


def peers(refs, size, ug, min_n=25):
    """Reference maps of the same size (and underground setting), widened until >= min_n."""
    i = SIZE_ORDER.index(size) if size in SIZE_ORDER else 1
    for span in range(len(SIZE_ORDER)):
        sizes = set(SIZE_ORDER[max(0, i - span): i + span + 1])
        sel = [f for f in refs.values() if f["size"] in sizes and f["underground"] == ug]
        if len(sel) >= min_n:
            return sel, sizes
    return list(refs.values()), set(SIZE_ORDER)


def pct(vals, q):
    vals = sorted(vals)
    k = (len(vals) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def bands(refs, size, ug):
    sel, sizes = peers(refs, size, ug)
    out = {}
    for k in GATED:
        vals = [f[k] for f in sel if f.get(k) is not None]
        if len(vals) >= 5:
            out[k] = (pct(vals, 0.10), pct(vals, 0.5), pct(vals, 0.90))
    return out, len(sel), sizes


def check_map(f, refs):
    b, n, sizes = bands(refs, f["size"], f["underground"])
    rows, bad = [], []
    for k in GATED:
        if k not in b or f.get(k) is None:
            continue
        lo, med, hi = b[k]
        ok = lo - 1e-9 <= f[k] <= hi + 1e-9
        rows.append((k, f[k], lo, med, hi, ok))
        if not ok:
            bad.append(k)
    return rows, bad, n, sizes


def ref_out_counts(refs):
    """Out-of-band feature counts of the reference maps themselves (each against its peers)."""
    return sorted(len(check_map(f, refs)[1]) for f in refs.values())


# ---- classifier -----------------------------------------------------------------------------
def classify(gen, refs, k=5, rounds=20, seed=1):
    """Balanced leave-one-out kNN: generated maps vs an equal number of size-matched references.

    Returns mean accuracy over `rounds` reference draws (0.5 = indistinguishable).
    """
    keys = [k_ for k_ in GATED if k_ != "ug_rock"]
    rng = random.Random(seed)
    accs = []
    for _ in range(rounds):
        sample = []
        for f in gen:
            pool, _ = peers(refs, f["size"], f["underground"])
            pool = [r for r in pool if r not in gen]        # a reference never stands in for itself
            sample.append(rng.choice(pool))
        data = [(f, 1) for f in gen] + [(f, 0) for f in sample]
        cols = []
        for key in keys:
            vals = [d[key] for d, _ in data if d.get(key) is not None]
            mu = statistics.mean(vals) if vals else 0
            sd = statistics.pstdev(vals) if len(vals) > 1 else 1
            cols.append((key, mu, sd or 1))

        def vec(d):
            return [((d.get(key) if d.get(key) is not None else mu) - mu) / sd for key, mu, sd in cols]
        V = [(vec(d), y) for d, y in data]
        right = 0
        for i, (v, y) in enumerate(V):
            dist = sorted((sum((a - b) ** 2 for a, b in zip(v, w)), yy) for j, (w, yy) in enumerate(V) if j != i)
            vote = sum(yy for _, yy in dist[:k])
            right += (vote * 2 > k) == bool(y)
        accs.append(right / len(V))
    return statistics.mean(accs)


# ---- CLI ------------------------------------------------------------------------------------
def fmt(v):
    return "-" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("maps", nargs="*")
    ap.add_argument("--build", action="store_true", help="rebuild the reference feature cache")
    ap.add_argument("--zip", nargs="*", help="reference zips (default: VCMI HotA officialMaps/famousMaps)")
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if a map has more out-of-band features than the median reference map")
    ap.add_argument("--classify", action="store_true", help="balanced LOO kNN accuracy (0.5 = indistinguishable)")
    ap.add_argument("--json", help="write per-map features and verdicts here")
    a = ap.parse_args(argv)
    if a.build:
        build(a.zip if a.zip is not None else default_zips())
    if not a.maps:
        return 0
    refs = load_refs()
    gen, report = [], {}
    for p in expand(a.maps):
        f = features(decode(load_bytes(p)))
        gen.append(f)
        rows, bad, n, sizes = check_map(f, refs)
        report[p.name] = {"features": f, "out_of_band": bad}
        print(f"\n{p.name}  (size {f['size']}, underground {f['underground']}; "
              f"{n} refs of size {sorted(sizes)})  out of band: {len(bad)}/{len(rows)}")
        print(f"  {'feature':16} {'value':>8} {'p10':>8} {'p50':>8} {'p90':>8}")
        for k, v, lo, med, hi, ok in rows:
            print(f"  {k:16} {fmt(v):>8} {fmt(lo):>8} {fmt(med):>8} {fmt(hi):>8}  {'' if ok else 'OUT'}")
        print("  scenario: " + ", ".join(f"{k[3:]}={f[k]}" for k in f if k.startswith("sc_")))
    if a.classify:
        acc = classify(gen, refs)
        report["_classifier_accuracy"] = acc
        print(f"\nclassifier (balanced LOO 5-NN, {len(gen)} maps vs {len(gen)} size-matched refs x20): "
              f"accuracy {acc:.3f}  (0.5 = indistinguishable; gate <= 0.75)")
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1))
    if a.check:
        # a single map rarely sits inside all ~24 bands: only ~5% of the references do (H4).
        # Gate = no more out-of-band features than the median reference map.
        limit = statistics.median_low(ref_out_counts(refs))
        ok = [n for n, r in report.items() if not n.startswith("_") and len(r["out_of_band"]) <= limit]
        print(f"\n{len(ok)}/{len(gen)} maps with <= {limit} out-of-band features (median reference map)")
        if len(ok) < len(gen) or (a.classify and report["_classifier_accuracy"] > 0.75):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
