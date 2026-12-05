"""Object list + tile layers -> HotA 1.8.0 (version 0x20, subrev 9) map dict for `h3m.write_map`.

    from mapgen.writer import build_h3m, autotile, Obj
    tiles = autotile(terrain, road, river, rng)            # [L,S,S] uint8 layers -> 7-byte tiles
    m, log = build_h3m(size, levels, tiles, objects, name="...")

This is the single writer for every generated or converted map (task 0.1: the writer emits
HotA 1.8 only). In-scope attributes per object: class, subclass, sprite template, owner, guard
count. Everything else is a default payload: the object body HotA 1.8.0 wrote for that class in
a training map (`mapgen/data/library.json`), with owner/count set, messages and custom contents
cleared (see `codebase/README.md` for the list of defaults).

Header (task scope): one player slot per owner of a town, human or AI; main town = that player's
first town; allowed faction = that town's faction (all when the town is random); standard
victory/loss; no teams, rumors, events or custom heroes.
"""
import copy
import random
from dataclasses import dataclass, field

import numpy as np

from mapgen import library as L
from mapgen import tiles as TL

TOWN, RANDOM_TOWN, MONSTER, HERO, RANDOM_HERO, PRISON = 98, 77, 54, 34, 70, 62
RANDOM_MONSTERS = {71, 72, 73, 74, 75, 162, 163, 164}
ALL_FACTIONS = b"\xff\x0f"   # 12 HotA factions
_uid = [0]


@dataclass
class Obj:
    pos: tuple            # (x, y, z) anchor = bottom-right of the footprint
    template: dict        # h3m object template (def, block, visit, terrain_allowed, terrain_menu, id, subid, group, overlay, pad16)
    owner: int = 255      # 0-7 player, 255 none
    count: int = 0        # monsters: creature count (0 = random)
    body: dict = field(default=None)   # optional full body (overrides the default payload)


def autotile(terrain, road, river, rng=None):
    """[L,S,S] categorical layers -> h3m tile bytes (sprite view + flips from mapgen.tiles)."""
    rng = rng or random.Random(0)
    terrain, road, river = (np.asarray(a) for a in (terrain, road, river))
    Lv, S, _ = terrain.shape
    tiles = bytearray(Lv * S * S * 7)
    for z in range(Lv):
        ter = terrain[z].tolist()
        views, _ = TL.paint(ter, S, rng)
        rv = TL.paint_roads(road[z].tolist(), S, rng)
        iv = TL.paint_rivers(river[z].tolist(), S, rng)
        for y in range(S):
            for x in range(S):
                i = ((z * S + y) * S + x) * 7
                view, fl = views[y][x]
                tiles[i] = ter[y][x]
                tiles[i + 1] = view
                if road[z, y, x]:
                    tiles[i + 4] = int(road[z, y, x])
                    tiles[i + 5] = rv[y][x][0]
                    fl |= rv[y][x][1]
                if river[z, y, x]:
                    tiles[i + 2] = int(river[z, y, x])
                    tiles[i + 3] = iv[y][x][0]
                    fl |= iv[y][x][1]
                tiles[i + 6] = fl
    return bytes(tiles)


def _next_id():
    _uid[0] += 1
    return _uid[0]


def default_body(tid, sub, owner=255, count=0):
    """Default payload for an object class (library sample with in-scope fields set)."""
    b = L.sample(tid, sub)
    if tid in (TOWN, RANDOM_TOWN):
        b["identifier"] = _next_id()
        b["owner"] = owner
        b["has_name"] = 0
        b.pop("name", None)
        b["has_army"] = 0
        b.pop("army", None)
        b["formation"] = 0
        b["custom_buildings"] = 0
        b.pop("built", None)
        b.pop("forbidden", None)
        b["has_fort"] = 1
        b["obligatory_spells"] = bytes(len(b["obligatory_spells"]))
        b["possible_spells"] = bytes(len(b["possible_spells"]))
        b["events"], b["events#"] = [], 0
        b["alignment"] = 255
        for s in b.get("special_buildings", []):
            s["state"] = 0
        return b
    if tid == MONSTER or tid in RANDOM_MONSTERS:
        b["identifier"] = _next_id()
        b["count"] = count
        b["character"] = 2
        b["has_message"] = 0
        for k in ("message", "resources", "art"):
            b.pop(k, None)
        b.update(never_flees=0, no_grow=0, aggression=-1, join_only_money=0, join_percent=100,
                 upgraded_stack=-1, stacks_count=-1, size_by_value=0, target_value=0)
        return b
    if "identifier" in b:
        b["identifier"] = _next_id()
    if "mg" in b:
        b["mg"] = {"has_message": 0}
    if "owner" in b:
        b["owner"] = owner
    if "amount" in b and tid in (79, 76):     # resources: 0 = random amount
        b["amount"] = 0
    return b


def _player(fac_mask, main=None):
    p = {"can_human": 1, "can_ai": 1, "ai_tactic": 0, "faction_selectable": 0,
         "allowed_factions": fac_mask, "random_faction": int(fac_mask == ALL_FACTIONS), "has_main_town": 0,
         "random_hero": 1, "main_hero": 255, "placeholders": 0, "hero_names#": 0, "hero_names": []}
    if main is not None:
        x, y, z, typ = main
        p.update(has_main_town=1, generate_hero=1, main_town_type=typ, main_town_pos=(max(0, x - 2), y, z))
    return p


def _empty_player():
    return {"can_human": 0, "can_ai": 0, "ai_tactic": 0, "faction_selectable": 0, "allowed_factions": ALL_FACTIONS,
            "random_faction": 0, "has_main_town": 0, "random_hero": 0, "main_hero": 255, "placeholders": 0,
            "hero_names#": 0, "hero_names": []}


def build_h3m(size, levels, tiles, objects, name="Generated map", description=""):
    """Returns (map dict, log). `objects`: list of Obj. Objects owned by a player without a town
    become neutral (logged): every player slot needs a town to start from."""
    D = L.header_defaults()
    log = []
    # players from towns
    mains = {}
    for o in objects:
        t = o.template
        if t["id"] in (TOWN, RANDOM_TOWN) and 0 <= o.owner < 8 and o.owner not in mains:
            typ = t["subid"] if t["id"] == TOWN else 255
            mains[o.owner] = (o.pos[0], o.pos[1], o.pos[2], typ)
    players = []
    for p in range(8):
        if p in mains:
            typ = mains[p][3]
            mask = ALL_FACTIONS if typ == 255 else bytes([(1 << typ) & 0xFF, (1 << typ) >> 8])
            players.append(_player(mask, mains[p] if typ != 255 else None))
        else:
            players.append(_empty_player())
    for o in objects:
        if 0 <= o.owner < 8 and o.owner not in mains:
            log.append(f"owner {o.owner} of {o.template['def']} at {o.pos} has no town: set neutral")
            o.owner = 255
    hd = D["header.allowed_heroes"]
    m = {"version": 32, "hota_sub": 9,
         "hota": {"ver_major": 1, "ver_minor": 8, "ver_patch": 0, "mirror": 0, "arena": 0, "terrain_types": 12,
                  "town_types": 12, "allowed_difficulties": 31, "hire_defeated_heroes": 0,
                  "force_matching_version": 0, "shared_vars#": 0, "shared_vars": []}}
    m["header"] = {"any_players": 1, "size": size, "underground": int(levels == 2), "name": name,
                   "description": description[:2000], "difficulty": 1, "level_limit": 0, "players": players,
                   "victory": {"type": -1}, "loss": {"type": -1}, "teams": 0,
                   "allowed_heroes#": hd["count"], "allowed_heroes": hd["value"],
                   "placeholder_heroes#": 0, "placeholder_heroes": [], "disposed_heroes#": 0, "disposed_heroes": []}
    m["options"] = {"pad31": bytes(31), "special_months": 0, "pad3": bytes(3), "combined_arts#": 16,
                    "combined_arts_disabled": D["options.combined_arts_disabled"]["value"], "round_limit": -1,
                    "hero_recruitment_blocked": bytes(8)}
    m["scripts"] = {"events_active": 0}
    m["allowed"] = {"allowed_artifacts#": D["allowed.allowed_artifacts"]["count"],
                    "allowed_artifacts": D["allowed.allowed_artifacts"]["value"],
                    "allowed_spells": D["allowed.allowed_spells"]["value"],
                    "allowed_skills": D["allowed.allowed_skills"]["value"]}
    m["rumors#"], m["rumors"] = 0, []
    nh = hd["count"]
    m["heroes"] = {"count": nh, "heroes": [{"custom": 0} for _ in range(nh)],
                   "levels": [{"always_add_skills": 1, "cannot_gain_xp": 0, "level": 1} for _ in range(nh)]}
    m["terrain"] = {"tiles": bytes(tiles)}
    tindex, templates, objs = {}, [], []
    for o in sorted(objects, key=lambda o: (o.pos[2], o.pos[1], o.pos[0])):
        t = o.template
        key = (t["def"].lower(), bytes(t["block"]), bytes(t["visit"]), t["id"], t["subid"])
        if key not in tindex:
            tindex[key] = len(templates)
            templates.append(copy.deepcopy(t))
        body = copy.deepcopy(o.body) if o.body is not None else default_body(t["id"], t["subid"], o.owner, o.count)
        rec = {"pos": tuple(o.pos), "template": tindex[key], "pad5": bytes(5)}
        rec.update(body)
        objs.append(rec)
    m["templates#"], m["templates"] = len(templates), templates
    m["objects#"], m["objects"] = len(objs), objs
    m["events#"], m["events"] = 0, []
    m["trailer"] = bytes(124)
    return m, log


# ------------------------------------------------------------------ templates
_TPL_BY_DEF = {}


def library_template(def_name, tid, sub):
    """The library's h3m template for a sprite (by def name) and class, or None."""
    if not _TPL_BY_DEF:
        for (i, s), e in L.load().items():
            for r in e["templates"]:
                t = r["template"]
                _TPL_BY_DEF.setdefault((t["def"].lower(), i, s), t)
                _TPL_BY_DEF.setdefault((t["def"].lower(), i, None), t)
    key = def_name.lower()
    return _TPL_BY_DEF.get((key, tid, sub)) or _TPL_BY_DEF.get((key, tid, None))


_CLASSES_BY_DEF = {}


def classes_for_def(def_name):
    """{(class, subclass)} the library has seen for a sprite (def name, case-insensitive)."""
    if not _CLASSES_BY_DEF:
        for (i, s), e in L.load().items():
            for r in e["templates"]:
                _CLASSES_BY_DEF.setdefault(r["template"]["def"].lower(), set()).add((i, s))
    return _CLASSES_BY_DEF.get(def_name.lower(), set())


def make_template(def_name, block, visit, tid, sub, group=0, terrain_allowed=None):
    """h3m template: from the library when that sprite is known for the class, else constructed
    (allowed terrains: every land terrain unless given)."""
    t = library_template(def_name, tid, sub)
    if t is not None and bytes(t["block"]) == bytes(block) and bytes(t["visit"]) == bytes(visit):
        t = copy.deepcopy(t)
        t["id"], t["subid"] = tid, sub
        return t
    allowed = terrain_allowed if terrain_allowed is not None else 0x0EFF
    return {"def": def_name, "block": bytes(block), "visit": bytes(visit), "terrain_allowed": allowed,
            "terrain_menu": allowed, "id": tid, "subid": sub, "group": group, "overlay": 0, "pad16": bytes(16)}
