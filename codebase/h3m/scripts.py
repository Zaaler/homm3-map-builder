"""HotA 1.7+ event-script block (present when ``scripts.events_active`` is set, HotA subrev >= 9).

Byte layout follows VCMI's HotaScriptConverter.cpp (spec reference). Scripts are kept as
a structured tree so maps that use them round-trip exactly. The generator never writes
scripts; this exists so scripted reference maps (e.g. the Bulwark campaign maps) can be read.
"""
from .codec import FormatError

IMAGE_BYTES = 13  # kind i32, subtype i32, is_variable u8, value i32


def _images(c, d, k, n):
    c.raw(d, k, n * IMAGE_BYTES)


def _counted_images(c, d, k):
    n = c.i32(d, k + "#")
    _images(c, d, k, n)


# ----------------------------------------------------------------- expressions
def expression(c, d):
    if c.bool(d, "is_expr"):
        c.sub(d, "expr", expression_internal)
    else:
        c.i32(d, "value")


def expression_internal(c, d):
    c.bool(d, "marker")
    code = c.i32(d, "code")
    if code in (0, 1, 11):
        c.i32(d, "value")
    elif code == 2:
        c.i32(d, "one"); c.sub(d, "arg", expression)
    elif code in (3, 4, 6, 7, 8):
        c.sub(d, "left", expression_internal); c.sub(d, "right", expression_internal)
    elif code == 5:
        c.u8(d, "player"); c.i32(d, "resource")
    elif code == 9:
        c.i32(d, "creature")
    elif code in (10, 12, 13, 14):
        pass
    elif code == 15:
        c.i32(d, "skill")
    elif code == 16:
        c.sub(d, "low", expression); c.sub(d, "high", expression)
    elif code == 17:
        c.i32(d, "art"); c.i32(d, "scroll_spell")
    else:
        raise FormatError(f"unknown script expression {code}")


# ------------------------------------------------------------------ conditions
def condition(c, d):
    c.bool(d, "marker")
    c.sub(d, "cond", condition_internal)


def condition_internal(c, d):
    code = c.i32(d, "code")
    if code == 0:
        c.bool(d, "value")
    elif code in (1, 2):
        c.counted(d, "args", "i32", condition_internal)
    elif code in (3, 4, 5, 8, 9, 10):
        c.sub(d, "left", expression); c.sub(d, "right", expression)
    elif code == 6:
        c.sub(d, "arg", condition)
    elif code == 7:
        c.i32(d, "art"); c.i32(d, "scroll_spell")
    elif code in (11, 17, 19):
        c.u32(d, "player")
    elif code == 12:
        c.i32(d, "hero"); c.u32(d, "player")
    elif code in (13, 22):
        c.i32(d, "value")
    elif code in (14, 15, 18):
        c.u32(d, "player"); c.u32(d, "target")
    elif code == 16:
        c.i32(d, "skill"); c.i32(d, "mastery")
    elif code == 20:
        c.u32(d, "player"); c.i32(d, "faction")
    elif code == 21:
        pass
    else:
        raise FormatError(f"unknown script condition {code}")


# --------------------------------------------------------------------- actions
def actions(c, d):
    c.i32(d, "marker")
    c.i8(d, "zero")
    c.counted(d, "list", "i32", action)


def _chain_branch(c, d):
    c.sub(d, "cond", condition)
    c.sub(d, "body", actions)
    c.bool(d, "one")
    c.i32(d, "more")


def action(c, d):
    t = c.i32(d, "type")
    if t == 29:  # show message
        c.string(d, "text"); _counted_images(c, d, "images")
    elif t == 6:  # show rewards message
        c.string(d, "text"); c.sub(d, "body", actions)
    elif t in (5, 27):
        pass
    elif t == 7:  # quest
        c.sub(d, "cond", condition)
        for k in ("proposal", "progression", "completion", "hint"):
            c.string(d, k)
        c.sub(d, "reward", actions); c.bool(d, "one")
    elif t == 13:  # if / else
        c.sub(d, "cond", condition); c.sub(d, "then", actions); c.sub(d, "else", actions)
    elif t == 1:  # if / elseif chain
        if c.reading:
            d["branches"] = []
            while True:
                b = {}
                _chain_branch(c, b)
                d["branches"].append(b)
                if b["more"] == 0:
                    break
        else:
            for b in d["branches"]:
                _chain_branch(c, b)
        c.i32(d, "trailing")
    elif t == 28:  # for loop
        c.sub(d, "body", actions); c.sub(d, "from", expression); c.sub(d, "to", expression)
        c.i32(d, "variable")
    elif t == 11:  # set quest hint
        c.string(d, "text"); _counted_images(c, d, "images"); c.bool(d, "show_in_log")
    elif t == 12:  # question
        mode = c.i8(d, "mode")
        c.string(d, "text")
        c.sub(d, "yes", actions); c.sub(d, "no", actions)
        if mode == 2:
            c.sub(d, "cancel", actions)
        if mode in (0, 3):
            _counted_images(c, d, "images")
        else:
            _images(c, d, "images", 2)
        if mode in (1, 2):
            c.bool(d, "show_or"); _counted_images(c, d, "extra_images")
    elif t == 9:  # artifact
        c.bool(d, "take"); c.i32(d, "art"); c.i32(d, "scroll_spell"); c.bool(d, "show")
    elif t == 25:  # war machine
        c.bool(d, "take"); c.i32(d, "art"); c.raw(d, "pad4", 4); c.bool(d, "show")
    elif t == 15:  # spell
        c.i32(d, "spell"); c.bool(d, "show")
    elif t == 26:  # spellbook
        c.bool(d, "take"); c.raw(d, "pad8", 8); c.bool(d, "show")
    elif t == 8:  # creatures
        c.bool(d, "take"); c.i32(d, "creature"); c.sub(d, "count", expression); c.bool(d, "show")
    elif t == 23:  # start combat
        c.items(d, "stacks", 7, _combat_stack)
    elif t == 20:  # secondary skill
        c.i32(d, "mastery"); c.i32(d, "skill"); c.bool(d, "show")
    elif t in (21, 22):  # luck / morale
        c.i32(d, "amount"); c.bool(d, "show")
    elif t == 16:  # experience
        c.sub(d, "amount", expression); c.bool(d, "show")
    elif t in (17, 18):  # spell points / movement points
        c.sub(d, "amount", expression); c.i32(d, "mode"); c.bool(d, "show")
    elif t == 14:  # creatures to hire
        c.u32(d, "level"); c.sub(d, "amount", expression); c.i32(d, "unknown"); c.bool(d, "show")
    elif t == 10:  # construct building
        c.i32(d, "building"); c.i16(d, "faction"); c.i16(d, "unknown"); c.bool(d, "show")
    elif t == 24:  # execute event
        c.i32(d, "event_type"); c.i32(d, "event_id")
    elif t == 4:  # resources
        c.i8(d, "mode"); c.items(d, "amounts", 7, expression); c.bool(d, "show")
    elif t == 19:  # primary skill
        c.sub(d, "amount", expression); c.i32(d, "skill"); c.bool(d, "show")
    elif t == 3:  # modify variable
        c.i32(d, "variable"); c.i8(d, "mode"); c.sub(d, "value", expression_internal)
    elif t == 2:  # set variable conditionally
        c.i32(d, "variable"); c.sub(d, "cond", condition)
        c.sub(d, "if_true", expression); c.sub(d, "if_false", expression)
    else:
        raise FormatError(f"unknown script action {t}")


def _combat_stack(c, d):
    c.sub(d, "count", expression)
    c.i32(d, "creature")


# ---------------------------------------------------------------- top level
def _event(c, d):
    c.i32(d, "id")
    c.sub(d, "body", actions)
    c.string(d, "name")


def _variable(c, d):
    c.i32(d, "uid")
    c.string(d, "name")
    c.bool(d, "persist")
    if not c.bool(d, "import"):
        c.i32(d, "initial")


def _i32_item(c, d):
    c.i32(d, "v")


def script_block(c, d):
    for bucket in ("hero_events", "player_events", "town_events", "quest_events"):
        c.counted(d, bucket, "i32", _event)
    for k in ("next_var", "next_hero_event", "next_player_event", "next_town_event", "next_quest_event"):
        c.i32(d, k)
    c.counted(d, "variables", "i32", _variable)
    for k in ("map_hero", "map_player", "map_town", "map_quest", "map_vars"):
        c.counted(d, k, "i32", _i32_item)
