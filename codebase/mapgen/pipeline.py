"""End-to-end map generation: layout model -> object model -> factions -> repair -> HotA 1.8.0 map.

    from mapgen.pipeline import Generator
    g = Generator(layout_ckpt, object_ckpt)
    res = g.generate(size=72, underground=True, players=4, seed=1)
    res["map"]  # h3m dict;  res["log"], res["check"], res["layers"], res["objects"]

Conditioning (all optional; omitted = dropped, i.e. unconditional for that input):
  source       0 vcmi / 1 classic (default) / 2 hota
  players      0-8 (number of player-owned towns the model aims for)
  features     map feature vector (mapgen.features), e.g. the mean of reference maps
  sketch       per level 1/8 terrain sketch [ceil(S/8)]^2 (remix of a reference)
  known_layout per level [3,S,S] (-1 = free): items kept fixed (remix / inpainting)
  known_objs   per level [4,S,S] (-1 = free)
  factions     list of faction ids for the players' towns (0 Castle ... 11 Bulwark); default:
               distinct random factions, neutral towns random
Sizes above 144 are sampled with a sliding window (`window` side 144, overlap 48): each window is
inpainted with the already generated parts fixed. Such maps are labelled "extrapolated".
"""
import copy
import random

import numpy as np
import torch

from mapgen.learned import model as LM
from mapgen.learned import objmodel as OM
from mapgen.learned.objdata import grid_to_objects, load_vocab, canvas
from mapgen.repair import Spec, Item, check, repair

_DW = None


def _dwelling_table():
    global _DW
    if _DW is None:
        import json
        from pathlib import Path
        _DW = json.loads((Path(__file__).parent / "data" / "dwellings.json").read_text(encoding="utf-8"))
    return _DW

N_FACTIONS = 12
FACTION_NAMES = ("castle", "rampart", "tower", "inferno", "necropolis", "dungeon", "stronghold", "fortress",
                 "conflux", "cove", "factory", "bulwark")
DWELLING_RADIUS = 30    # a faction dwelling within this many tiles (Chebyshev) of a town follows the town's faction
# Layout sampling temperature per channel (terrain, road, river), chosen on classic val (H22):
# terrain 0.8 gives coherent regions; road/river stay at 1.0 (lower starves those rare channels).
LAYOUT_TEMPERATURE = (0.8, 1.0, 1.0)


def spec_to_h3m(spec, name="Generated map", description="", rng=None):
    """Spec -> HotA 1.8.0 map dict (autotiler + writer). Monster counts from guard values."""
    from mapgen.writer import Obj, autotile, build_h3m, make_template
    from mapgen.dataset import creature_ai, MONSTER
    ai = creature_ai()
    objs = []
    for it in spec.items:
        t = it.template
        if "terrain_menu" not in t:   # vocab templates are partial (parse_tkey): complete from the library
            it.template = make_template(t["def"], t["block"], t["visit"], t["id"], t["subid"],
                                        terrain_allowed=t["terrain_allowed"])
        count = 0
        if it.cls == MONSTER and it.guard > 0 and ai.get(it.sub):
            count = max(1, int(round(it.guard / ai[it.sub])))
        objs.append(Obj(pos=(it.x, it.y, it.z), template=it.template, owner=it.owner, count=count))
    tiles = autotile(spec.terrain, spec.road, spec.river, rng or random.Random(0))
    return build_h3m(spec.S, spec.L, tiles, objs, name=name, description=description)


def load_layout(path, device="cuda"):
    ck = torch.load(path, map_location=device, weights_only=False)
    m = LM.from_config(ck["config"]).to(device)
    if ck.get("lora"):
        LM.add_lora(m, ck["lora"])
        m.to(device)
        m.load_state_dict(ck["ema"])
        LM.merge_lora(m)
    else:
        m.load_state_dict(ck["ema"])
    return m.eval()


def load_objects(path, device="cuda"):
    ck = torch.load(path, map_location=device, weights_only=False)
    m = OM.from_config(ck["config"]).to(device)
    if ck.get("lora"):
        LM.add_lora(m, ck["lora"])
        m.to(device)
        m.load_state_dict(ck["ema"])
        LM.merge_lora(m)
    else:
        m.load_state_dict(ck["ema"])
    return m.eval()


class Generator:
    def __init__(self, layout_ckpt, object_ckpt, device="cuda"):
        self.device = device
        self.layout = load_layout(layout_ckpt, device)
        self.objects = load_objects(object_ckpt, device) if object_ckpt else None
        self.vocab = load_vocab()

    # ---- layout ----
    def sample_layout(self, S, ug, *, source, players, features, sketch, known, steps, guidance, temperature, seed,
                      window=144, overlap=48):
        if S <= window:
            o = LM.sample(self.layout, S, source=source, underground=ug, players=players, features=features,
                          sketch=sketch, steps=steps, guidance=guidance, temperature=temperature, known=known,
                          batch=1, device=self.device, seed=seed)
            return o[0].cpu().numpy(), False
        out = np.full((3, S, S), -1, np.int64)
        if known is not None:
            out[:] = known
        stride = window - overlap
        starts = list(range(0, S - window, stride)) + [S - window]
        k = 0
        for y0 in starts:
            for x0 in starts:
                kn = out[:, y0: y0 + window, x0: x0 + window]
                sk = None
                if sketch is not None:
                    sk = np.asarray(sketch)[y0 // 8: y0 // 8 + window // 8, x0 // 8: x0 // 8 + window // 8]
                o = LM.sample(self.layout, window, source=source, underground=ug, players=None, features=features,
                              sketch=sk, steps=steps, guidance=guidance, temperature=temperature, known=kn,
                              batch=1, device=self.device, seed=seed + 7919 * k)
                out[:, y0: y0 + window, x0: x0 + window] = o[0].cpu().numpy()
                k += 1
        return out, True

    # ---- objects ----
    def sample_objects(self, lay, ug, *, source, players, features, known, steps, temperature, guidance, seed,
                       window=144, overlap=48):
        S = lay.shape[1]
        if S > window:
            out = np.full((4, S, S), -1, np.int64)
            if known is not None:
                out[:] = known
            stride = window - overlap
            starts = list(range(0, S - window, stride)) + [S - window]
            k = 0
            for y0 in starts:
                for x0 in starts:
                    sub = self.sample_objects(lay[:, y0: y0 + window, x0: x0 + window], ug, source=source, players=None,
                                              features=features, known=out[:, y0: y0 + window, x0: x0 + window],
                                              steps=steps, temperature=temperature, guidance=guidance, seed=seed + 31 * k)
                    out[:, y0: y0 + window, x0: x0 + window] = sub
                    k += 1
            return out
        H = canvas(S)
        dev = self.device
        tiles = torch.zeros(1, 3, H, H, dtype=torch.long, device=dev)
        for c, n in enumerate((12, 4, 5)):
            tiles[:, c] = n
        tiles[0, :, :S, :S] = torch.as_tensor(lay, device=dev)
        valid = torch.zeros(1, H, H, dtype=torch.bool, device=dev)
        valid[:, :S, :S] = True
        yy, xx = torch.meshgrid(torch.arange(H, device=dev), torch.arange(H, device=dev), indexing="ij")
        coords = torch.stack([(xx + 0.5) / S, (yy + 0.5) / S]).float()[None]
        from mapgen.learned.data import N_FEAT, upsampled_sketch
        skc = torch.full((1, H, H), 12, dtype=torch.long, device=dev)
        skc[0, :S, :S] = torch.as_tensor(upsampled_sketch(lay[0]), device=dev)
        b = {"sketch": skc, "cond": {
            "source": torch.tensor([0 if source is None else source], device=dev),
            "underground": torch.tensor([ug], device=dev), "size": torch.tensor([S / 144.0], device=dev),
            "players": torch.tensor([0 if players is None else players], device=dev),
            "crop": torch.ones(1, device=dev),
            "features": (torch.as_tensor(features, device=dev).float()[None] if features is not None
                         else torch.zeros(1, N_FEAT, device=dev))}}
        drop = {k: torch.zeros(1, dtype=torch.bool, device=dev) for k in LM.DROPPABLE}
        for k, v in (("source", source), ("players", players), ("features", features)):
            if v is None:
                drop[k][:] = True
        cond, sk = LM.drop_conditions(b, drop=drop)
        kn = None
        if known is not None:
            kn = torch.full((1, 4, H, H), -1, dtype=torch.long, device=dev)
            kn[0, :, :S, :S] = torch.as_tensor(known, device=dev)
        o = OM.grid_sample(self.objects, tiles, valid, coords, sk, cond, steps=steps, temperature=temperature,
                           guidance=guidance, seed=seed, known=kn)
        return o[0, :, :S, :S].cpu().numpy()

    # ---- factions ----
    def reassign_factions(self, items, factions, rng):
        towns = [it for it in items if it.cls in (98, 77)]
        owners = sorted({it.owner for it in towns if 0 <= it.owner < 8})
        if factions:
            fac = {p: factions[i % len(factions)] for i, p in enumerate(owners)}
        else:
            pool = list(range(N_FACTIONS))
            rng.shuffle(pool)
            fac = {p: pool[i % N_FACTIONS] for i, p in enumerate(owners)}
        log = []
        for it in towns:
            f = fac.get(it.owner, rng.randrange(N_FACTIONS)) if it.cls == 98 or 0 <= it.owner < 8 else None
            if f is None:
                continue
            t = self._town_template(f, it.template)
            if t is not None:
                it.template = t
        log += self._reassign_dwellings(items, towns)
        if fac:
            log.append("factions: " + ", ".join(f"player {p} -> {f}" for p, f in fac.items()))
        return log

    def _reassign_dwellings(self, items, towns):
        """Faction dwellings near a town (after town reassignment) become the same-level dwelling of that
        town's faction. Random towns (class 77) and dwellings farther than DWELLING_RADIUS are left alone.
        Heroes need no change: the writer lets the game generate each start hero for the main town's faction."""
        table = _dwelling_table()
        by_fac_level = {}
        for sub, d in table.items():
            if d["faction"] in FACTION_NAMES:
                by_fac_level.setdefault((FACTION_NAMES.index(d["faction"]), d["level"]), []).append(int(sub))
        fixed = [t for t in towns if t.cls == 98]
        n = 0
        for it in items:
            if it.cls != 17 or str(it.sub) not in table or table[str(it.sub)]["faction"] not in FACTION_NAMES:
                continue
            near = [t for t in fixed if t.z == it.z and max(abs(t.x - it.x), abs(t.y - it.y)) <= DWELLING_RADIUS]
            if not near:
                continue
            town = min(near, key=lambda t: max(abs(t.x - it.x), abs(t.y - it.y)))
            f, lvl = town.sub, table[str(it.sub)]["level"]
            if FACTION_NAMES.index(table[str(it.sub)]["faction"]) == f:
                continue
            for sub in sorted(by_fac_level.get((f, lvl), [])):
                t = self._template_like(17, sub, it.template)
                if t is not None:
                    it.template = t
                    n += 1
                    break
        return [f"dwellings: {n} reassigned to their nearest town's faction"] if n else []

    def _template_like(self, cls, sub, like):
        best = None
        for t in self.vocab.templates.values():
            if t["cls"] == cls and t["sub"] == sub:
                tt = self.vocab.template(t["id"])
                score = (bytes(tt["block"]) == bytes(like["block"])) * 2 + (bytes(tt["visit"]) == bytes(like["visit"]))
                u = sum(t["uses"].values())
                if best is None or (score, u) > best[0]:
                    best = ((score, u), tt)
        return copy.deepcopy(best[1]) if best else None

    def _town_template(self, f, like):
        best = None
        for t in self.vocab.templates.values():
            if t["cls"] == 98 and t["sub"] == f:
                tt = self.vocab.template(t["id"])
                score = (bytes(tt["block"]) == bytes(like["block"])) * 2 + (bytes(tt["visit"]) == bytes(like["visit"]))
                u = sum(t["uses"].values())
                if best is None or (score, u) > best[0]:
                    best = ((score, u), tt)
        return copy.deepcopy(best[1]) if best else None

    # ---- whole map ----
    def generate(self, size=72, underground=False, players=None, source=1, features=None, sketch=None,
                 known_layout=None, known_objs=None, factions=None, seed=0, steps=256, obj_steps=48,
                 guidance=1.0, obj_guidance=1.0, temperature=LAYOUT_TEMPERATURE, obj_temperature=1.0, name=None,
                 do_repair=True):
        rng = random.Random(seed)
        L = 2 if underground else 1
        layers, extrap = [], False
        for z in range(L):
            lay, ex = self.sample_layout(size, z, source=source, players=players, features=features,
                                         sketch=None if sketch is None else sketch[z],
                                         known=None if known_layout is None else known_layout[z],
                                         steps=steps, guidance=guidance, temperature=temperature, seed=seed * 10 + z)
            layers.append(lay)
            extrap |= ex
        layers = np.stack(layers)           # [L,3,S,S]
        objs = []
        grids = []
        if self.objects is not None:
            for z in range(L):
                g = self.sample_objects(layers[z], z, source=source, players=players, features=features,
                                        known=None if known_objs is None else known_objs[z], steps=obj_steps,
                                        temperature=obj_temperature, guidance=obj_guidance, seed=seed * 10 + z)
                grids.append(g)
                objs += grid_to_objects(g, z, self.vocab)
        items = [Item(x, y, z, self.vocab.template(tok), ow, gv, tok) for x, y, z, tok, ow, gv in objs]
        spec = Spec(layers[:, 0].copy(), layers[:, 1].copy(), layers[:, 2].copy(), items)
        log = [f"sampled: size {size}, levels {L}, objects {len(items)}, seed {seed}" + (" (extrapolated)" if extrap else "")]
        log += self.reassign_factions(spec.items, factions, rng)
        before = check(spec)
        if do_repair:
            spec, rlog = repair(spec, rng)
            log += rlog
        after = check(spec)
        m, wlog = spec_to_h3m(spec, name=name or f"Generated {size}x{size}", rng=rng)
        log += wlog[:20]
        return {"map": m, "spec": spec, "log": log, "check_before": before, "check": after, "layers": layers,
                "grids": grids, "extrapolated": extrap}
