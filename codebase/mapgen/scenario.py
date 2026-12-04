"""Scenario layer: name, story, victory/loss conditions, timed events, rumors (scenario-design S7).

The text is assembled from phrase lists seeded by the map itself: its towns, terrain, sea,
underground and team setup. No external service is used. Condition choices follow the
reference distribution (design_gap over 349 maps):

  victory: default (defeat all) 64%, capture a town 10%, defeat a monster 4%, other 22%
  loss:    default 85%, time limit 8%, other 7%
  events:  median 2 per map; 18% of maps have none. rumors: 79% of maps have none.

Only conditions the generator can guarantee are used: default, capture the central castle,
and defeat the centre's strongest guard. Standard victory always stays allowed.
"""
import random

from .grid import TERRAIN_NAMES

ADJ = ["Sundered", "Forgotten", "Shattered", "Burning", "Silent", "Golden", "Drowned", "Ashen",
       "Twilight", "Iron", "Emerald", "Frozen", "Hollow", "Crimson", "Wandering", "Last",
       "Broken", "Whispering", "Gilded", "Storm-torn", "Bleak", "Verdant", "Sunken", "Restless",
       "Cursed", "Amber", "Obsidian", "Windswept", "Shrouded", "Lonely", "Proud", "Scarlet"]
PLACE_SEA = ["Isles", "Coast", "Archipelago", "Shores", "Straits", "Reefs", "Tides", "Bays",
             "Waters", "Atolls", "Sounds", "Capes"]
PLACE_LAND = ["Marches", "Kingdoms", "Frontier", "Valleys", "Highlands", "Dominion", "Crossing", "Realms",
              "Provinces", "Baronies", "Heartlands", "Borderlands", "Steppes", "Fields"]
PLACE_DEEP = ["Depths", "Underworld", "Deep Roads", "Caverns", "Abyss", "Hollows", "Undercity"]
ALLY_TITLE = ["Pact", "Alliance", "Oath", "Covenant", "Brotherhood", "Accord"]

TERRAIN_WORD = {"dirt": "plains", "sand": "deserts", "grass": "meadows", "snow": "snowfields",
                "swamp": "marshes", "rough": "badlands", "subterranean": "caves", "lava": "volcanic wastes",
                "highlands": "highlands", "wasteland": "wastelands"}
FACTION_PEOPLE = {"castle": "knights", "rampart": "elves", "tower": "wizards", "inferno": "demons",
                  "necropolis": "necromancers", "dungeon": "warlocks", "stronghold": "barbarians",
                  "fortress": "beastmasters", "conflux": "elementalists", "cove": "pirates",
                  "factory": "artificers", "bulwark": "giants"}

PREMISE = [
    "For a generation the {people} and the {people2} kept an uneasy peace across the {land}.",
    "When the old king died without an heir, every lord of the {land} raised a banner.",
    "A comet split the sky, and the {land} have known no peace since.",
    "Rumours of a fallen empire's treasure have drawn rival warlords to the {land}.",
    "The {people} have marched out of the {land2}, and the borders burn.",
]
SETUP_ALLIED = [
    "You and your ally must stand together against {n_ai} computer lords{ai_teams}.",
    "Two allied houses face {n_ai} rivals{ai_teams}. Share your strength, or fall apart.",
]
SETUP_FFA = [
    "{n} lords contest the land. Trust no one.",
    "Every banner flies alone: {n} rulers, one crown.",
]
GOAL = {
    -1: "Defeat every enemy to win.",
    6: "Whoever takes the great castle at the heart of the land claims the crown.",
    7: "Slay the {monster} that guards the heart of the land to win.",
}
LOSS_TIME = "You have {months} months before the old powers return."
RUMORS = [
    "They say the castle at the centre of the land is held by its strongest beasts.",
    "Travellers speak of shrines hidden in the {land} far from any road.",
    "A sailor swears the eastern reefs hide more than wrecks.",
    "Creature banks in the wilds are richer than they look, and better guarded.",
    "The roads end where the mountains begin. Bring a strong army.",
]


def _land_words(w):
    from collections import Counter
    c = Counter(w.terrain[0][y][x] for y in range(w.S) for x in range(w.S))
    names = [TERRAIN_NAMES[t] for t, _ in c.most_common() if TERRAIN_NAMES[t] in TERRAIN_WORD]
    return [TERRAIN_WORD[n] for n in names] or ["plains"]


def _water_share(w):
    return sum(1 for y in range(w.S) for x in range(w.S) if w.terrain[0][y][x] == 8) / (w.S * w.S)


def map_name(w, st, rng):
    water = _water_share(w)
    if st.underground and rng.random() < 0.3:
        place = rng.choice(PLACE_DEEP)
    elif water > 0.18:
        place = rng.choice(PLACE_SEA)
    else:
        place = rng.choice(PLACE_LAND)
    name = f"The {rng.choice(ADJ)} {place}"
    if st.team_of is not None and rng.random() < 0.5:
        name = f"{rng.choice(ALLY_TITLE)} of the {rng.choice(ADJ)} {place}"
    return name


def central_targets(m, w, tm):
    """(town anchor, strongest guard anchor and creature id) in the centre zone, if any."""
    centre = [zn.id for zn in tm.zones if zn.neutral_castles]
    town = guard = gcid = None
    best = -1
    for o in m["objects"]:
        t = m["templates"][o["template"]]
        x, y, z = o["pos"]
        ex, ey = max(0, min(w.S - 1, x - 1)), max(0, min(w.S - 1, y))
        zone = w.zone[z][ey][ex] if z < w.levels else None
        if zone not in centre:
            continue
        if t["id"] == 98 and o.get("owner", 255) == 255:
            town = o["pos"]
        if t["id"] == 54:
            v = o.get("count", 0)
            if v > best:
                best, guard, gcid = v, o["pos"], t["subid"]
    return town, guard, gcid


def apply(m, w, st, tm, rng: random.Random):
    """Fill the header text, conditions, events and rumors of a built map dict."""
    from .generate import FACTIONS
    h = m["header"]
    lands = _land_words(w)
    facs = [FACTIONS[p["main_town_type"]] for p in h["players"] if p.get("has_main_town")]
    people = [FACTION_PEOPLE[f] for f in facs] or ["knights"]
    fill = {"people": rng.choice(people), "people2": rng.choice(people), "land": rng.choice(lands[:3]),
            "land2": rng.choice(lands), "n": st.players}
    h["name"] = map_name(w, st, rng)

    # conditions
    town, guard, gcid = central_targets(m, w, tm)
    r = rng.random()
    victory = {"type": -1}
    if r < 0.12 and town:
        victory = {"type": 6, "allow_normal": 1, "applies_to_ai": 1, "pos": tuple(town)}
    elif r < 0.18 and guard:
        victory = {"type": 7, "allow_normal": 1, "applies_to_ai": 1, "pos": tuple(guard)}
    h["victory"] = victory
    loss = {"type": -1}
    months = 0
    if rng.random() < 0.08:
        months = rng.choice((6, 8, 10, 12))
        loss = {"type": 2, "days": months * 28}
    h["loss"] = loss

    # description
    parts = [rng.choice(PREMISE).format(**fill)]
    if st.team_of is not None:
        sizes = [st.team_of.count(t) for t in range(1, max(st.team_of) + 1)]
        ai_teams = "" if len(sizes) == 1 else (" who fight each other as much as you" if all(s == 1 for s in sizes)
                                                else f" in {len(sizes)} factions")
        parts.append(rng.choice(SETUP_ALLIED).format(n_ai=st.players - 2, ai_teams=ai_teams))
    else:
        parts.append(rng.choice(SETUP_FFA).format(**fill))
    monster = "guardian"
    if gcid is not None:
        monster = "great beast"
    parts.append(GOAL[victory["type"]].format(monster=monster))
    if months:
        parts.append(LOSS_TIME.format(months=months))
    h["description"] = " ".join(parts)[:600]

    # timed events: an intro for the humans; for allied games a modest AI head start
    events = [_event("Intro", " ".join(parts[:2]), human=1, computer=0, first=0)]
    if st.team_of is not None:
        events.append(_event("AI bonus", "", human=0, computer=1, first=0,
                             resources=[10, 5, 10, 5, 5, 5, 5000]))
    m["events"] = events
    m["events#"] = len(events)

    # rumors: most reference maps have none; a third of ours get one or two
    rumors = []
    if rng.random() < 0.3:
        for text in rng.sample(RUMORS, rng.randint(1, 2)):
            rumors.append({"name": "Rumor", "text": text.format(**fill)})
    m["rumors"] = rumors
    m["rumors#"] = len(rumors)
    return {"name": h["name"], "victory": victory["type"], "loss": loss["type"], "events": len(events),
            "rumors": len(rumors)}


def _event(name, message, human, computer, first, resources=None):
    return {"name": name, "message": message, "resources": list(resources or [0] * 7),
            "players": 255, "human": human, "computer": computer, "first": first, "interval": 0,
            "pad16": bytes(16), "difficulties": 31, "uses_script": 0}
