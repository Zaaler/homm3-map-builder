# Plan

> **APPROVED by the user on 2026-12-04** (after revisions H2, H3). Manual checks are non-blocking.
> Statuses: `TODO` · `IN-PROGRESS` · `BLOCKED` · `DONE` · `DROPPED`.
> A `DROPPED` step keeps a one-line reason and the history entry that killed it.

## Approach

Today's generator works zone-first: it draws Voronoi zones, walls them with obstacles and
sprinkles objects. Scenario maps are made the other way round, and this plan follows that order:

1. **Geography.** Land masses, sea, ridges, rivers and underground rock come first. Natural
   barriers do the zone separation, instead of obstacle walls.
2. **Territories and teams.** Each player gets a home region. With `--allies`, team mates'
   regions are arranged the way the reference team maps arrange them.
3. **Road network.** One connected network joins every town, mine area, gate and shipyard.
4. **Content.** Objects are placed by **statistics learned from the references**: category
   mix, distance from road, clustering, and guarded treasure groups.
5. **Scenario layer.** Name, description, intro event, victory and loss conditions, quests,
   rumors and Grail.

The existing modules stay as the backbone: codec, library, tiles, validate, metrics and
generate-and-test. Every step is measured by one tool, `tools/design_gap.py` (S1), against
**all available reference maps**: the 334 in `reference/maps` plus the about 80 official and
famous HotA maps in the VCMI mod zips. Maps are compared within the same size class and
underground setting. Wherever a number can be learned from the
references, it is learned, not hand-tuned.

## Steps

### S1 — Design-gap tool and baseline
- **Status:** DONE (evidence: H4)
- **Goal:** turn the inline H1 analysis into a registered tool, so every later step has a number.
- **Features:**
  - roads: road components, share of towns/mines on the main network, road share;
  - river share;
  - object-to-road distance;
  - obstacle clustering (same family within 3 tiles);
  - object-category mix: pickup, mine, dwelling, bank, utility, quest, town, gate;
  - terrain patchiness;
  - water share and number of land masses;
  - underground rock share;
  - zone compactness;
  - scenario fields: teams, victory/loss, events, rumors, seer huts.
- **Reference corpus:** `reference/maps` plus `--zip` of the HotA `officialMaps` and `famousMaps`
  archives. Reference statistics are cached in `mapgen/data/design_ref.json`, built once.
- **Modes:**
  - `--check` passes when every feature is inside the 10th–90th percentile of references of the same size class.
  - `--classify` runs a leave-one-out nearest-centroid (or logistic) classifier, generated vs references, in pure Python.
- **Depends on:** none
- **Files:** `codebase/tools/design_gap.py`, `brain/TOOLS.md`
- **Done when:**
  - `python tools/design_gap.py ../samples` prints the per-feature table against all references;
  - and the baseline classifier accuracy is recorded in HISTORY.

### S2 — Territories, with optional allied teams
- **Status:** DONE (evidence: H5)
- **Goal:**
  - Home regions per player, separated by the barriers from S3.
  - Without `--allies`: free-for-all as today, with every slot human-playable so the
    players can form teams in the game.
  - `--allies 2:<AI team sizes>` sets the header teams.
    - Team 1 is always the 2 human slots.
    - The AI slots (computer-only) are split into the given teams, e.g. `2:6`, `2:1,1,1,1,1,1` or `2:3,2,1`.
    - `--allies` alone picks a random AI split.
  - Raise the player caps per size to what the references contain (8 players exist on S
    and M maps), keeping the start-region space checks.
  - Team mates' placement is learned from the reference team maps (H1: often not
    neighbours on the surface). AI team mates are placed the same way.
  - Balance:
    - The human team is checked against each AI team for team-total resources, distances and enemy reach.
    - Unallied AIs are checked individually.
- **Depends on:** S1
- **Files:** `mapgen/generate.py` (zone graph to region graph), `mapgen/metrics.py` (`--teams`), `mapgen/__main__.py`
- **Done when:**
  - `metrics --check --teams` passes on `2:6`, `2:1,1,1,1,1,1` and `2:3,2,1` at M and L;
  - free-for-all maps still pass `metrics --check`;
  - and the header teams match the request (validate V8, new).

### S3 — Geography: land, sea, ridges, rivers, underground rock
- **Status:** DONE (evidence: H6)
- **Goal:**
  - Region shapes come from noise-warped growth, not round blobs.
  - Mountain ridges and water bodies form the borders between regions.
  - Optional sea between land masses, with a shipyard and boat per player who needs one.
  - Rivers run from high ground to water, with river sprites learned like the roads.
  - The underground is mostly rock with carved caves.
  - Terrain varies inside a region: native core plus learned secondary patches.
- **Depends on:** S2
- **Files:** `mapgen/generate.py` (or a new `mapgen/geography.py`), `mapgen/tiles.py` (rivers)
- **Done when:**
  - `design_gap` puts river share, water/land masses, underground rock, patchiness and
    compactness inside p10–p90 on the matrix;
  - and validate plus load pass.

### S4 — One connected road network
- **Status:** DONE (evidence: H7; road_ends above band on S/L, ends are at towns/mines)
- **Goal:**
  - Roads form a graph over towns, mine groups, gates, shipyards and key sites.
  - It is built as a minimum spanning tree plus a few loops, routed by terrain cost.
  - It crosses guarded passes, so the guards sit on the road.
  - Road class matches the references (cobblestone near towns, gravel or dirt outside).
  - No orphan fragments.
- **Depends on:** S3
- **Files:** `mapgen/generate.py`, `mapgen/tiles.py`
- **Done when:**
  - `design_gap` shows one road component per level and land mass, and ≥ 95% of towns and mines on it;
  - and road share is inside p10–p90.

### S5 — Obstacle clustering
- **Status:** DONE (evidence: H8)
- **Goal:**
  - Fill blocked areas with obstacle **families** matched to the terrain: forests, mountain
    chains, rock fields, swamp trees, lava.
  - Family co-occurrence and patch sizes are learned from the references (new `library` statistics).
  - Larger obstacles go in the interior and smaller ones on the edges.
- **Depends on:** S3
- **Files:** `mapgen/library.py` (obstacle family statistics), `mapgen/generate.py`
- **Done when:** `design_gap` puts obstacle clustering inside p10–p90, while open share stays in band.

### S6 — Object mix and placement learned from references
- **Status:** DONE (evidence: H9)
- **Goal:**
  - Category mix learned per map size and treasure level: creature dwellings, creature
    banks, utility buildings, Seer Huts / quest guards, border guards with keymaster tents,
    shrines, scholars and resources.
  - Placement rules learned from the references:
    - distance-to-road distribution per category;
    - neighbour co-occurrence (e.g. treasure piles behind one guard);
    - dwellings near the faction's home terrain.
  - Pickups drop to the reference share.
- **Depends on:** S4, S5
- **Files:** `mapgen/library.py` (placement statistics), `mapgen/generate.py`, `mapgen/strength.py`
- **Done when:**
  - `design_gap` puts the object mix and object-to-road distance inside p10–p90;
  - and balance `--check --teams` still passes.

### S7 — Scenario layer
- **Status:** DONE (evidence: H10)
- **Goal:**
  - Map name and description, plus an intro event (addressed to the team when `--allies` is used).
  - Victory and loss conditions drawn from the reference distribution: defeat all enemies
    (most common), capture a town, defeat a hero, acquire an artifact or the Grail, build;
    lose your town or hero.
  - Rumors, a placed or random Grail, and a few timed events (e.g. an AI invasion).
  - Text comes from phrase templates seeded by the map's geography and factions. No external service.
- **Depends on:** S2 (S6 for quest content)
- **Files:** new `mapgen/scenario.py`, `mapgen/generate.py`
- **Done when:**
  - `design_gap` scenario fields are inside the reference ranges;
  - and the map loads in VCMI showing name, description and conditions (log check).

### S8 — Verify
- **Status:** DONE (evidence: H11)
- **Goal:** run every success criterion in `STATE.md` on the 12-map matrix with untuned
  seeds. Produce sample maps with minimaps (free-for-all and allied 2 vs AI splits) so the user can judge
  them (M5 depends on their quality).
- **Depends on:** S1–S7
- **Done when:** all criteria checked with outputs recorded in HISTORY (VERIFY entry).

## Final step (always last)

### S-FOLDIN — Fold-in
- **Status:** TODO
- **Goal:** Run `FOLDIN.md` after VERIFY passes.
- **Done when:** every box in `FOLDIN.md` is checked and the brain is archived.
