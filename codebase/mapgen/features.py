"""Map-level feature vector: model conditioning (Phase 1/2), preference input (Phase 3) and evaluation.

    from mapgen.features import features, NAMES
    v = features(terrain, road, river, objects)   # float32 [len(NAMES)]

terrain/road/river: [L,S,S] categorical layers. objects: [N,8] rows (z, x, y, cls, sub, tpl,
owner, guard) as in mapgen.dataset (guard = creature count x AI value, -1 random, 0 not a monster).
Every entry is a share, a density, or a log-scaled count, so values are around 0..1:
  t_<terrain>   share of the map's non-rock tiles (water included), all levels
  rock          share of all tiles that are rock (mostly underground)
  road, river   share of non-rock tiles with a road / river
  objects       objects per non-rock tile x 10
  towns         log1p(town count) / log(17)
  players       players / 8 (owners of towns)
  monsters      monsters per non-rock tile x 50
  guard         mean log10(guard value) / 6 over monsters with a known value
  mines         mines per non-rock tile x 200
  underground   1 if the map has two levels
"""
import numpy as np

TERRAIN_NAMES = ["dirt", "sand", "grass", "snow", "swamp", "rough", "subterranean", "lava", "water",
                 "rock", "highlands", "wasteland"]
T_IDX = [i for i in range(12) if i != 9]
NAMES = [f"t_{TERRAIN_NAMES[i]}" for i in T_IDX] + ["rock", "road", "river", "objects", "towns", "players",
                                                     "monsters", "guard", "mines", "underground"]
TOWNS = {98, 77}
MONSTERS = {54, 71, 72, 73, 74, 75, 162, 163, 164}
MINES = {53, 220}
# features a user can steer with in Phase 3 and that the contrast check uses
PREFERENCE = ["t_water", "objects", "towns", "guard"] + [f"t_{TERRAIN_NAMES[i]}" for i in T_IDX]


def features(terrain, road, river, objects=None):
    t = np.asarray(terrain)
    L = t.shape[0]
    rock = t == 9
    nr = max(int((~rock).sum()), 1)
    v = {}
    for i in T_IDX:
        v[f"t_{TERRAIN_NAMES[i]}"] = float((t == i).sum()) / nr
    v["rock"] = float(rock.mean())
    v["road"] = float(((np.asarray(road) > 0) & ~rock).sum()) / nr
    v["river"] = float(((np.asarray(river) > 0) & ~rock).sum()) / nr
    o = np.zeros((0, 8), np.int64) if objects is None else np.asarray(objects).reshape(-1, 8)
    cls = o[:, 3] if len(o) else np.zeros(0, int)
    towns = np.isin(cls, list(TOWNS))
    mons = np.isin(cls, list(MONSTERS))
    v["objects"] = len(o) / nr * 10
    v["towns"] = float(np.log1p(towns.sum()) / np.log(17))
    v["players"] = len({int(r[6]) for r in o[towns] if 0 <= r[6] < 8}) / 8
    v["monsters"] = float(mons.sum()) / nr * 50
    g = o[mons, 7] if len(o) else np.zeros(0)
    g = g[g > 0]
    v["guard"] = float(np.log10(g).mean() / 6) if len(g) else 0.0
    v["mines"] = float(np.isin(cls, list(MINES)).sum()) / nr * 200
    v["underground"] = float(L == 2)
    return np.array([v[n] for n in NAMES], np.float32)


def sketch(terrain_level, k=8):
    """1/k terrain sketch of one level: majority terrain per k x k block -> [ceil(S/k)]^2 uint8."""
    t = np.asarray(terrain_level)
    S = t.shape[0]
    n = -(-S // k)
    pad = np.full((n * k, n * k), 255, np.int64)
    pad[:S, :S] = t
    blocks = pad.reshape(n, k, n, k).transpose(0, 2, 1, 3).reshape(n, n, k * k)
    counts = np.stack([(blocks == c).sum(-1) for c in range(12)], -1)
    return counts.argmax(-1).astype(np.uint8)
