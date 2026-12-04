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

## Carried over (still true; full lists in `archive/hota-mapgen/KNOWLEDGE.md` and `archive/scenario-design/KNOWLEDGE.md`)

- `.h3m` = gzip; HotA version 0x20 + subrev; write subrev 9; 124 zero-byte trailer. Codec: `codebase/h3m`.
- Header `main_town_pos` = town anchor − (2,0,0). Object footprint: mask byte i bit j → anchor − (7−j, 5−i).
- HotA ids: factions cove 9 / factory 10 / bulwark 11; terrains highlands 10 / wasteland 11; creatures 150–199.
- Automated engine check = VCMI map editor (`tools/vcmi_load.py`); VCMI client `--testmap` crashes (dead end).
- Balance thresholds: `codebase/mapgen/metrics.py` THRESHOLDS (calibrated on 330 refs); team thresholds `team_fair`.
- Reference corpus for design comparison: `reference/maps` (334) + HotA `officialMaps`/`famousMaps` `content.zip` under `<Documents>/My Games/vcmi/Mods/hota/mods/maps/Mods/` (349 maps, cache `mapgen/data/design_ref.json`). Never use the game's `Maps/` folder: it holds our generated samples.
- Design gate (`tools/design_gap.py`): median reference map has 4 of 24 features out of the p10–p90 band; references score ~0.46 on the classifier. Generator after scenario-design: 22/24 maps pass, classifier 0.69 on untuned seeds.
- Road sprites join only N/E/S/W: road paths must be 4-connected. Reference regional road nets cover ≤3 zones.
- Known limitations: M with 8 players fails the design gate / balance more often (use L+); S 3p underground warns on ~half the seeds; road_ends above band on some S/L maps.
- Generated maps are deterministic per seed and settings, except the gzip timestamp (compare decompressed content).
