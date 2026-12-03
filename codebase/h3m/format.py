"""Complete .h3m layout (RoE, AB, SoD, HotA subrevisions 0-10) as codec functions.

The field order follows VCMI's loader (lib/mapping/MapFormatH3M.cpp, commit b55cc47),
used as a specification reference. Every byte is kept so that read->write is
byte-identical. Section functions take (c, d) where c is a Codec (c.f = Features).
"""
from .codec import Codec, FormatError
from .features import features_for, HOTA
from . import objects as O

PLAYERS = 8


# ---------------------------------------------------------------- id helpers
def artifact(c, d, k):
    """Artifact id: u16 from AB on, u8 in RoE."""
    return c.u16(d, k) if c.f.ab else c.u8(d, k)


def artifact_with_scroll(c, d):
    artifact(c, d, "art")
    if c.f.h(5):
        c.i16(d, "scroll_spell")


def creature(c, d, k):
    return c.u16(d, k) if c.f.ab else c.u8(d, k)


def creature_stack(c, d):
    creature(c, d, "creature")
    c.u16(d, "count")


def creature_set(c, d):
    c.items(d, "stacks", 7, creature_stack)


def resources(c, d, k):
    if c.reading:
        d[k] = [0] * c.f.resources_count
    for i in range(c.f.resources_count):
        c.i32(d[k], i)


def sized_bitmask(c, d, k):
    """u32 count followed by ceil(count/8) mask bytes (HotA)."""
    n = c.u32(d, k + "#")
    c.raw(d, k, (n + 7) // 8)


def event_handler(c, d):
    c.i32(d, "event_id")
    c.bool(d, "sync")


# -------------------------------------------------------------------- header
def hota_header(c, d):
    f = c.f
    if f.h(8):
        c.u32(d, "ver_major"); c.u32(d, "ver_minor"); c.u32(d, "ver_patch")
    if f.h(1):
        c.bool(d, "mirror"); c.bool(d, "arena")
    if f.h(2):
        c.u32(d, "terrain_types")
    if f.h(5):
        c.u32(d, "town_types")
        c.i8(d, "allowed_difficulties")
    if f.h(7):
        c.bool(d, "hire_defeated_heroes")
    if f.h(8):
        c.bool(d, "force_matching_version")
    if f.h(9):
        c.counted(d, "shared_vars", "u32", _shared_var)


def _shared_var(c, d):
    c.string(d, "name"); c.i32(d, "a"); c.u8(d, "b")


def hero_name(c, d):
    c.u8(d, "hero")
    c.string(d, "name")


def player_info(c, d):
    f = c.f
    c.bool(d, "can_human"); c.bool(d, "can_ai"); c.i8(d, "ai_tactic")
    if f.sod:
        c.u8(d, "faction_selectable")
    c.raw(d, "allowed_factions", f.factions_bytes)
    c.bool(d, "random_faction")
    if c.bool(d, "has_main_town"):
        if f.ab:
            c.bool(d, "generate_hero"); c.u8(d, "main_town_type")
        c.pos3(d, "main_town_pos")
    c.bool(d, "random_hero")
    h = c.u8(d, "main_hero")
    if h != 0xFF:
        c.u8(d, "main_hero_portrait")
        c.string(d, "main_hero_name")
    if f.ab:
        c.u8(d, "placeholders")
        c.counted(d, "hero_names", "u32", hero_name)


def victory(c, d):
    t = c.i8(d, "type")
    if t == -1:
        return
    c.bool(d, "allow_normal"); c.bool(d, "applies_to_ai")
    if t == 0:
        artifact(c, d, "art")
    elif t == 1:
        creature(c, d, "creature"); c.i32(d, "value")
    elif t == 2:
        c.u8(d, "resource"); c.i32(d, "value")
    elif t == 3:
        c.pos3(d, "pos"); c.i8(d, "hall"); c.i8(d, "fort")
    elif t in (4, 5, 6, 7):
        c.pos3(d, "pos")
    elif t in (8, 9, 11):
        pass
    elif t == 10:
        c.u8(d, "art"); c.pos3(d, "pos")
    elif t == 12:
        c.u32(d, "value")
    else:
        raise FormatError(f"unknown victory condition {t}")


def loss(c, d):
    t = c.i8(d, "type")
    if t in (0, 1):
        c.pos3(d, "pos")
    elif t == 2:
        c.u16(d, "days")
    elif t != -1:
        raise FormatError(f"unknown loss condition {t}")


def _u8_item(c, d):
    c.u8(d, "v")


def disposed_hero(c, d):
    c.u8(d, "hero"); c.u8(d, "portrait"); c.string(d, "name"); c.u8(d, "players")


def header(c, d):
    f = c.f
    c.bool(d, "any_players")
    c.i32(d, "size")
    c.bool(d, "underground")
    c.string(d, "name")
    c.string(d, "description")
    c.i8(d, "difficulty")
    if f.ab:
        c.i8(d, "level_limit")
    c.items(d, "players", PLAYERS, player_info)
    c.sub(d, "victory", victory)
    c.sub(d, "loss", loss)
    teams = c.u8(d, "teams")
    if teams > 0:
        c.raw(d, "team_of", PLAYERS)
    if f.h0:
        sized_bitmask(c, d, "allowed_heroes")
    else:
        c.raw(d, "allowed_heroes", f.heroes_bytes)
    if f.ab:
        c.counted(d, "placeholder_heroes", "u32", _u8_item)
    if f.sod:
        c.counted(d, "disposed_heroes", "u8", disposed_hero)


def map_options(c, d):
    f = c.f
    c.raw(d, "pad31", 31)
    if f.h0:
        c.bool(d, "special_months"); c.raw(d, "pad3", 3)
    if f.h(1):
        n = c.i32(d, "combined_arts#")
        c.raw(d, "combined_arts_disabled", (n + 7) // 8)
    if f.h(3):
        c.i32(d, "round_limit")
    if f.h(5):
        c.raw(d, "hero_recruitment_blocked", PLAYERS)


def hota_scripts(c, d):
    if not c.f.h(9):
        return
    if c.bool(d, "events_active"):
        from .scripts import script_block
        c.sub(d, "block", script_block)


def allowed_content(c, d):
    f = c.f
    if f.ab:
        if f.h0:
            sized_bitmask(c, d, "allowed_artifacts")
        else:
            c.raw(d, "allowed_artifacts", f.artifacts_bytes)
    if f.sod:
        c.raw(d, "allowed_spells", f.spells_bytes)
        c.raw(d, "allowed_skills", f.skills_bytes)


def rumor(c, d):
    c.string(d, "name"); c.string(d, "text")


def sec_skill(c, d):
    c.u8(d, "skill"); c.i8(d, "level")


def hero_artifacts(c, d):
    if not c.bool(d, "has_arts"):
        return
    c.items(d, "worn", c.f.artifact_slots, artifact_with_scroll)
    c.counted(d, "backpack", "u16", artifact_with_scroll)


def predefined_hero(c, d):
    if not c.bool(d, "custom"):
        return
    if c.bool(d, "has_exp"):
        c.u32(d, "exp")
    if c.bool(d, "has_skills"):
        c.counted(d, "skills", "u32", sec_skill)
    c.sub(d, "arts", hero_artifacts)
    if c.bool(d, "has_bio"):
        c.string(d, "bio")
    c.i8(d, "gender")
    if c.bool(d, "has_spells"):
        c.raw(d, "spells", c.f.spells_bytes)
    if c.bool(d, "has_primary"):
        c.raw(d, "primary", 4)


def hero_level_info(c, d):
    c.bool(d, "always_add_skills"); c.bool(d, "cannot_gain_xp"); c.i32(d, "level")


def predefined_heroes(c, d):
    f = c.f
    if not f.sod:
        return
    if f.h0:
        n = c.u32(d, "count")
    else:
        n = f.heroes_count
    c.items(d, "heroes", n, predefined_hero)
    if f.h(5):
        c.items(d, "levels", n, hero_level_info)


# ------------------------------------------------------------------- terrain
def terrain(c, d, size, levels):
    """7 bytes per tile, stored raw: terrain, view, river, river_dir, road, road_dir, flags."""
    c.raw(d, "tiles", size * size * levels * 7)


# ---------------------------------------------------------- object templates
def object_template(c, d):
    c.string(d, "def")
    c.raw(d, "block", 6)
    c.raw(d, "visit", 6)
    c.u16(d, "terrain_allowed")
    c.u16(d, "terrain_menu")
    c.u32(d, "id")
    c.u32(d, "subid")
    c.u8(d, "group")
    c.u8(d, "overlay")
    c.raw(d, "pad16", 16)


# ------------------------------------------------------------------- objects
def map_object(c, d, templates):
    c.pos3(d, "pos")
    t = c.u32(d, "template")
    if t >= len(templates):
        raise FormatError(f"object at {d['pos']} uses template {t} of {len(templates)}")
    c.raw(d, "pad5", 5)
    tmpl = templates[t]
    O.object_body(c, d, tmpl["id"], tmpl["subid"])


# -------------------------------------------------------------------- events
def event_common(c, d):
    f = c.f
    c.string(d, "name")
    c.string(d, "message")
    resources(c, d, "resources")
    c.u8(d, "players")
    if f.sod:
        c.bool(d, "human")
    c.bool(d, "computer")
    c.u16(d, "first")
    c.u16(d, "interval")
    c.raw(d, "pad16", 16)
    if f.h(7):
        c.i32(d, "difficulties")
    if f.h(9):
        if c.bool(d, "uses_script"):
            c.sub(d, "handler", event_handler)


def global_event(c, d):
    event_common(c, d)
    if c.f.h(5) and not c.f.h(7):
        c.raw(d, "garbage14", 14)


# ---------------------------------------------------------------------- map
def h3m_body(c, d):
    """Everything after the version (and HotA subrevision) words."""
    c.sub(d, "hota", hota_header) if c.f.h0 else None
    c.sub(d, "header", header)
    hd = d["header"]
    c.sub(d, "options", map_options)
    c.sub(d, "scripts", hota_scripts)
    c.sub(d, "allowed", allowed_content)
    c.counted(d, "rumors", "u32", rumor)
    c.sub(d, "heroes", predefined_heroes)
    levels = 2 if hd["underground"] else 1
    c.sub(d, "terrain", terrain, hd["size"], levels)
    c.counted(d, "templates", "u32", object_template)
    c.counted(d, "objects", "u32", map_object, d["templates"])
    c.counted(d, "events", "u32", global_event)
    # trailing bytes (usually 124 zero bytes of padding written by the editors)
    if c.reading:
        d["trailer"] = bytes(c.buf[c.pos:])
        c.pos = len(c.buf)
    else:
        c.buf += d.get("trailer", b"")
