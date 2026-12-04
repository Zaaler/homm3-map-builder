# Knowledge

> Verified facts that are **still true**. Each fact cites its source (file:line or
> command) and the history entry that established it. When a fact stops being true,
> delete it (the history entry keeps the record). Re-check file/function references
> during every prune.

## Codebase map

_Key files, entry points, build and test commands._

## Facts

| Fact | Source | From |
|---|---|---|
| | | |

## Dead ends

> Routes proven unfruitful. Do not retry without new evidence that changes the premise.

| Route | Why it failed | Branch / entry |
|---|---|---|
| | | |

## Carried over (still true; full lists in `archive/hota-mapgen/`, `archive/scenario-design/`, `archive/map-refinement-visual/` KNOWLEDGE and HISTORY)

- `.h3m` = gzip; HotA version 0x20 + subrev; write subrev 9; 124 zero-byte trailer. Codec: `codebase/h3m`.
- Header `main_town_pos` = town anchor − (2,0,0). Object footprint: mask byte i bit j → anchor − (7−j, 5−i).
- HotA ids: factions cove 9 / factory 10 / bulwark 11; terrains highlands 10 / wasteland 11; creatures 150–199.
- Automated engine check = VCMI map editor (`tools/vcmi_load.py`); VCMI client `--testmap` crashes (dead end).
- Balance thresholds: `codebase/mapgen/metrics.py` THRESHOLDS (calibrated on 330 refs); team thresholds `team_fair`. "Near" = 2 days (3000 move points) from a start; on S with 3 players it covers most of the map, so guard progression inverts (map-refinement-visual H8).
- Reference corpus for design comparison: `reference/maps` (334) + HotA `officialMaps`/`famousMaps` `content.zip` under `<Documents>/My Games/vcmi/Mods/hota/mods/maps/Mods/` (349 maps, cache `mapgen/data/design_ref.json`, rebuild `design_gap.py --build` ~2 min). Never use the game's `Maps/` folder: it holds our generated samples.
- Design gate (`tools/design_gap.py`): 31 features incl. 7 realism features; the median reference map has 5 out of the p10–p90 band; references score ~0.46 on the classifier. After map-refinement-visual: 22/24 pass, classifier 0.65 on untuned seeds.
- Obstacle sprite ↔ terrain table: `mapgen/data/obstacle_terrain.json` (983 sprites); hand-made maps keep ~15% of obstacles off their native terrain, so sample proportionally, do not hard-filter.
- Sprites for rendering: H3sprite.lod / H3ab_spr.lod (DEF) + VCMI HotA mod `content.zip` (DEF/PNG/JSON); `HotA.lod` names are scrambled (dead end). `tools/render_map.py`.
- Road sprites join only N/E/S/W: road paths must be 4-connected. Reference regional road nets cover ≤3 zones.
- Known limitations: M with 8 players fails the design gate / balance more often (use L+); S 3p underground misses balance on ~half the seeds; coasts step in 2×2 blocks and big bays follow zone borders.
- User judgement of the renders (2026-12-04): terrain "average and novice"; guarded treasure collocation mostly absent, guards sometimes misplaced relative to items; roads stop one tile short of town and mine entrances.
- Generated maps are deterministic per seed and settings, except the gzip timestamp (compare decompressed content).
