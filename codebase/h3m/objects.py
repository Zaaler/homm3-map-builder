"""Per-object-type data blocks of .h3m object instances.

Dispatch on the template's (id, subid) mirrors VCMI CMapLoaderH3M::readObject.
Object type ids are the H3/HotA map ids (see brain/KNOWLEDGE.md).
"""
from .codec import FormatError

# object type ids
EVENT, HERO, RANDOM_HERO, PRISON = 26, 34, 70, 62
MONSTER, RANDOM_MONSTER = 54, 71
RANDOM_MONSTER_LV = (72, 73, 74, 75, 162, 163, 164)
OCEAN_BOTTLE, SIGN, SEER_HUT, WITCH_HUT, SCHOLAR = 59, 91, 83, 113, 81
GARRISON, GARRISON2 = 33, 219
ARTIFACT_IDS = (5, 65, 66, 67, 68, 69)
ARTIFACT = 5
SPELL_SCROLL = 93
RANDOM_RESOURCE, RESOURCE = 76, 79
RANDOM_TOWN, TOWN = 77, 98
MINE, ABANDONED_MINE = 53, 220
DWELLINGS = (17, 18, 19, 20)
SHRINES = (88, 89, 90)
PANDORAS_BOX, GRAIL = 6, 36
RANDOM_DWELLING, RANDOM_DWELLING_LVL, RANDOM_DWELLING_FACTION = 216, 217, 218
QUEST_GUARD, SHIPYARD, HERO_PLACEHOLDER, LIGHTHOUSE = 215, 87, 214, 42
BANKS = (16, 24, 25, 84, 85)
PYRAMID = 63
TREASURE_CHEST, CORPSE, WARRIORS_TOMB, SHIPWRECK_SURVIVOR, SEA_CHEST = 101, 22, 108, 86, 82
FLOTSAM, TREE_OF_KNOWLEDGE, CAMPFIRE, LEAN_TO, WAGON = 29, 102, 12, 39, 105
BORDER_GATE = 212
HOTA_OBJ_3, HOTA_OBJ_1, HOTA_OBJ_2 = 144, 145, 146
BLACK_MARKET, UNIVERSITY = 7, 104


def _fmt():
    # late import to avoid a cycle
    from . import format as F
    return F


# ------------------------------------------------------------- shared blocks
def message_and_guards(c, d):
    F = _fmt()
    if c.bool(d, "has_message"):
        c.string(d, "message")
        if c.bool(d, "has_guards"):
            c.sub(d, "guards", F.creature_set)
        c.raw(d, "pad4", 4)


def box_content(c, d):
    F = _fmt()
    c.sub(d, "mg", message_and_guards)
    c.u32(d, "exp")
    c.i32(d, "mana")
    c.i8(d, "morale")
    c.i8(d, "luck")
    F.resources(c, d, "resources")
    c.raw(d, "primary", 4)
    c.counted(d, "skills", "u8", F.sec_skill)
    c.counted(d, "arts", "u8", F.artifact_with_scroll)
    c.counted(d, "spells", "u8", _spell8)
    c.counted(d, "creatures", "u8", F.creature_stack)
    c.raw(d, "pad8", 8)


def _spell8(c, d):
    c.u8(d, "spell")


def box_hota_content(c, d):
    if c.f.h(5):
        c.i32(d, "move_mode"); c.i32(d, "move_amount")
    if c.f.h(6):
        c.i32(d, "difficulties")
    if c.f.h(9):
        if c.bool(d, "uses_script"):
            c.sub(d, "handler", _fmt().event_handler)


def hota_reward_block(c, d):
    c.i32(d, "content"); c.i32(d, "artifact")
    c.i32(d, "amount_a"); c.i8(d, "resource_a")
    c.i32(d, "amount_b"); c.i8(d, "resource_b")


# -------------------------------------------------------------- object kinds
def event(c, d):
    box_content(c, d)
    c.u8(d, "players")
    c.bool(d, "computer_activate")
    c.bool(d, "remove_after_visit")
    c.raw(d, "pad4b", 4)
    if c.f.h(3):
        c.bool(d, "human_activate")
    box_hota_content(c, d)


def pandora(c, d):
    box_content(c, d)
    if c.f.h(5):
        c.u8(d, "pad1")
    box_hota_content(c, d)


def hero(c, d):
    F = _fmt()
    f = c.f
    if f.ab:
        c.u32(d, "identifier")
    c.u8(d, "owner")
    c.u8(d, "hero_type")
    if c.bool(d, "has_name"):
        c.string(d, "name")
    if f.sod:
        if c.bool(d, "has_exp"):
            c.u32(d, "exp")
    else:
        c.u32(d, "exp")
    if c.bool(d, "has_portrait"):
        c.u8(d, "portrait")
    if c.bool(d, "has_skills"):
        c.counted(d, "skills", "u32", F.sec_skill)
    if c.bool(d, "has_army"):
        c.sub(d, "army", F.creature_set)
    c.i8(d, "formation")
    c.sub(d, "arts", F.hero_artifacts)
    c.u8(d, "patrol")
    if f.ab:
        if c.bool(d, "has_bio"):
            c.string(d, "bio")
        c.i8(d, "gender")
    if f.sod:
        if c.bool(d, "has_spells"):
            c.raw(d, "spells", f.spells_bytes)
    elif f.ab:
        c.u8(d, "spell")
    if f.sod:
        if c.bool(d, "has_primary"):
            c.raw(d, "primary", 4)
    c.raw(d, "pad16", 16)
    if f.h(5):
        F.hero_level_info(c, d)


def monster(c, d):
    F = _fmt()
    f = c.f
    if f.ab:
        c.u32(d, "identifier")
    c.u16(d, "count")
    c.i8(d, "character")
    if c.bool(d, "has_message"):
        c.string(d, "message")
        F.resources(c, d, "resources")
        F.artifact(c, d, "art")
    c.bool(d, "never_flees")
    c.bool(d, "no_grow")
    c.raw(d, "pad2", 2)
    if f.h(3):
        c.i32(d, "aggression"); c.bool(d, "join_only_money"); c.i32(d, "join_percent")
        c.i32(d, "upgraded_stack"); c.i32(d, "stacks_count")
    if f.h(5):
        c.bool(d, "size_by_value"); c.i32(d, "target_value")


def sign(c, d):
    c.string(d, "message")
    c.raw(d, "pad4", 4)


def witch_hut(c, d):
    if c.f.ab:
        c.raw(d, "skills", c.f.skills_bytes)


def scholar(c, d):
    c.i8(d, "bonus_type"); c.u8(d, "bonus_id"); c.raw(d, "pad6", 6)


def garrison(c, d):
    c.u32(d, "owner")
    c.sub(d, "army", _fmt().creature_set)
    if c.f.ab:
        c.bool(d, "removable")
    c.raw(d, "pad8", 8)


def artifact_obj(c, d):
    c.sub(d, "mg", message_and_guards)
    if c.f.h(5):
        c.u32(d, "pickup_mode"); c.u8(d, "pickup_flags")


def scroll(c, d):
    c.sub(d, "mg", message_and_guards)
    c.i32(d, "spell")


def resource(c, d):
    c.sub(d, "mg", message_and_guards)
    c.u32(d, "amount")
    c.raw(d, "pad4", 4)


def owner32(c, d):
    c.u32(d, "owner")


def abandoned_mine(c, d):
    c.raw(d, "resources", 4)
    if c.f.h(5):
        if c.bool(d, "custom_guards"):
            c.i32(d, "creature"); c.i32(d, "min"); c.i32(d, "max")
        else:
            c.raw(d, "unused12", 12)


def dwelling_random(c, d, tid):
    c.u32(d, "owner")
    if tid in (RANDOM_DWELLING, RANDOM_DWELLING_LVL):
        if c.u32(d, "linked_town") == 0:
            c.raw(d, "factions", c.f.factions_bytes)
    if tid in (RANDOM_DWELLING, RANDOM_DWELLING_FACTION):
        c.i8(d, "min_level"); c.i8(d, "max_level")


def shrine(c, d):
    c.i32(d, "spell")


def _placeholder_unit(c, d):
    c.i32(d, "amount"); c.u32(d, "creature")


def hero_placeholder(c, d):
    F = _fmt()
    c.u8(d, "owner")
    if c.u8(d, "hero_type") == 0xFF:
        c.u8(d, "power_rank")
    if c.f.h(5):
        if c.bool(d, "custom_units"):
            c.items(d, "units", 7, _placeholder_unit)
        c.counted(d, "arts", "i32", F.artifact_with_scroll)


def grail(c, d):
    c.i32(d, "radius")


def _seer_reward(c, d):
    F = _fmt()
    t = c.i8(d, "reward_type")
    if t == 0:
        pass
    elif t in (1, 2):
        c.u32(d, "value")
    elif t in (3, 4):
        c.i8(d, "value")
    elif t == 5:
        c.u8(d, "resource"); c.u32(d, "value")
    elif t == 6:
        c.u8(d, "skill"); c.u8(d, "value")
    elif t == 7:
        c.u8(d, "skill"); c.i8(d, "value")
    elif t == 8:
        F.artifact_with_scroll(c, d)
    elif t == 9:
        c.u8(d, "spell")
    elif t == 10:
        F.creature_stack(c, d)
    else:
        raise FormatError(f"unknown seer reward {t}")


def _art_req(c, d):
    _fmt().artifact_with_scroll(c, d)


def quest(c, d):
    """Returns the mission id (0 = none). Mirrors CMapLoaderH3M::readQuest."""
    F = _fmt()
    m = c.i8(d, "mission")
    if m == 0:
        return 0
    if m == 2:
        c.raw(d, "primary", 4)
    elif m == 1:
        c.u32(d, "level")
    elif m in (3, 4):
        c.u32(d, "target_id")
    elif m == 5:
        c.counted(d, "arts", "u8", _art_req)
    elif m == 6:
        c.counted(d, "army", "u8", F.creature_stack)
    elif m == 7:
        c.raw(d, "resources", 28)
    elif m in (8, 9):
        c.u8(d, "value")
    elif m == 10:
        sub = c.u32(d, "hota_sub")
        if sub == 0:
            F.sized_bitmask(c, d, "hero_classes")
        elif sub == 1:
            c.u32(d, "days")
        elif sub == 2:
            c.i32(d, "difficulties")
        elif sub == 3:
            c.sub(d, "handler", F.event_handler)
        else:
            raise FormatError(f"unknown HotA quest subtype {sub}")
    else:
        raise FormatError(f"unknown quest mission {m}")
    c.i32(d, "last_day")
    c.string(d, "first_visit"); c.string(d, "next_visit"); c.string(d, "completed")
    return m


def _quest_timeout(c, d):
    if c.f.h(10):
        c.string(d, "timeout_text")


def _roe_quest(c, d):
    _fmt().artifact(c, d, "art")


def seer_quest(c, d):
    """Quest and reward live in separate sub-dicts: their field names overlap."""
    if c.f.ab:
        c.sub(d, "quest", quest)
        m = d["quest"]["mission"]
    else:
        c.sub(d, "quest", _roe_quest)
        m = 0 if d["quest"]["art"] == 0xFF else 5
    if m != 0:
        _quest_timeout(c, d)
        c.sub(d, "reward", _seer_reward)
    else:
        c.u8(d, "pad1")


def seer_hut(c, d):
    if c.f.h(3):
        c.counted(d, "quests", "u32", seer_quest)
        c.counted(d, "repeatable", "u32", seer_quest)
    else:
        c.items(d, "quests", 1, seer_quest)
    if c.f.h(10):
        if c.bool(d, "has_name"):
            c.string(d, "seer_name")
    c.raw(d, "pad2", 2)


def quest_guard(c, d):
    quest(c, d)
    _quest_timeout(c, d)


def bank(c, d):
    if c.f.h(3):
        c.i32(d, "guards_preset"); c.i8(d, "upgraded")
        c.counted(d, "arts", "u32", _art32)


def _art32(c, d):
    c.i32(d, "art")


def two_i32(c, d):
    if c.f.h(5):
        c.i32(d, "content"); c.i32(d, "extra")


def reward_with_garbage(c, d):
    if c.f.h(5):
        c.i32(d, "content"); c.raw(d, "garbage4", 4)


def reward_block(c, d):
    if c.f.h(5):
        hota_reward_block(c, d)


def trapper_lodge(c, d):
    if c.f.h(9):
        c.i32(d, "content"); c.i32(d, "gold"); c.i32(d, "amount"); c.u32(d, "creature")


def black_market(c, d):
    if c.f.h(5):
        c.items(d, "arts", 7, _fmt().artifact_with_scroll)


def university(c, d):
    if c.f.h(5):
        c.i32(d, "customized"); c.raw(d, "skills", c.f.skills_bytes)


def _special_state(c, d):
    c.i8(d, "state")


def town_event(c, d):
    F = _fmt()
    F.event_common(c, d)
    if c.f.h(5):
        c.i32(d, "growth8"); c.i32(d, "special_size"); c.u32(d, "special_mask_lo"); c.u16(d, "special_mask_hi")
    if c.f.h(7):
        c.bool(d, "neutral_affected")
    c.raw(d, "buildings", c.f.buildings_bytes)
    c.raw(d, "creatures", 14)
    c.raw(d, "pad4", 4)


def town(c, d):
    F = _fmt()
    f = c.f
    if f.ab:
        c.u32(d, "identifier")
    c.u8(d, "owner")
    if c.bool(d, "has_name"):
        c.string(d, "name")
    if c.bool(d, "has_army"):
        c.sub(d, "army", F.creature_set)
    c.i8(d, "formation")
    if c.bool(d, "custom_buildings"):
        c.raw(d, "built", f.buildings_bytes)
        c.raw(d, "forbidden", f.buildings_bytes)
    else:
        c.bool(d, "has_fort")
    if f.ab:
        c.raw(d, "obligatory_spells", f.spells_bytes)
    c.raw(d, "possible_spells", f.spells_bytes)
    if f.h(1):
        c.bool(d, "spell_research")
    if f.h(5):
        c.counted(d, "special_buildings", "u32", _special_state)
    c.counted(d, "events", "u32", town_event)
    if f.sod:
        c.u8(d, "alignment")
    c.raw(d, "pad3", 3)


# ------------------------------------------------------------------ dispatch
def object_body(c, d, tid, sub):
    if tid == EVENT:
        return event(c, d)
    if tid in (HERO, RANDOM_HERO, PRISON):
        return hero(c, d)
    if tid in (MONSTER, RANDOM_MONSTER) or tid in RANDOM_MONSTER_LV:
        return monster(c, d)
    if tid in (OCEAN_BOTTLE, SIGN):
        return sign(c, d)
    if tid == SEER_HUT:
        return seer_hut(c, d)
    if tid == WITCH_HUT:
        return witch_hut(c, d)
    if tid == SCHOLAR:
        return scholar(c, d)
    if tid in (GARRISON, GARRISON2):
        return garrison(c, d)
    if tid in ARTIFACT_IDS:
        return artifact_obj(c, d)
    if tid == SPELL_SCROLL:
        return scroll(c, d)
    if tid in (RANDOM_RESOURCE, RESOURCE):
        return resource(c, d)
    if tid in (RANDOM_TOWN, TOWN):
        return town(c, d)
    if tid == MINE:
        return owner32(c, d) if sub < 7 else abandoned_mine(c, d)
    if tid == ABANDONED_MINE:
        return abandoned_mine(c, d)
    if tid in DWELLINGS:
        return owner32(c, d)
    if tid in SHRINES:
        return shrine(c, d)
    if tid == PANDORAS_BOX:
        return pandora(c, d)
    if tid == GRAIL:
        return grail(c, d) if sub < 1000 else None
    if tid in (RANDOM_DWELLING, RANDOM_DWELLING_LVL, RANDOM_DWELLING_FACTION):
        return dwelling_random(c, d, tid)
    if tid == QUEST_GUARD:
        return quest_guard(c, d)
    if tid in (SHIPYARD, LIGHTHOUSE):
        return owner32(c, d)
    if tid == HERO_PLACEHOLDER:
        return hero_placeholder(c, d)
    if tid in BANKS:
        return bank(c, d)
    if tid in (PYRAMID, TREASURE_CHEST, CORPSE, WARRIORS_TOMB, SHIPWRECK_SURVIVOR, SEA_CHEST):
        return two_i32(c, d)
    if tid in (FLOTSAM, TREE_OF_KNOWLEDGE):
        return reward_with_garbage(c, d)
    if tid in (CAMPFIRE, LEAN_TO, WAGON):
        return reward_block(c, d)
    if tid == BORDER_GATE:
        if sub == 1000:
            return quest_guard(c, d)
        if sub == 1001:
            return reward_block(c, d)
        return None
    if tid == HOTA_OBJ_1:
        if sub in (0, 1):
            return reward_block(c, d)
        return reward_with_garbage(c, d)
    if tid == HOTA_OBJ_2:
        return university(c, d) if sub == 0 else None
    if tid == HOTA_OBJ_3:
        return trapper_lodge(c, d) if sub == 12 else None
    if tid == BLACK_MARKET:
        return black_market(c, d)
    if tid == UNIVERSITY:
        return university(c, d)
    return None  # generic object: no extra data
