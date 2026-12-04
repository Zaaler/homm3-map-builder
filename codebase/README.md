# mapgen: Horn of the Abyss random map generator

Generates playable `.h3m` maps for **Heroes of Might and Magic III: Horn of the Abyss 1.8**
(HotA map format subrevision 9). It supports every HotA map size (S 36 to G 252), maps with or
without an underground level, all 12 towns including **Cove, Factory and Bulwark**, the HotA
terrains (Highlands, Wasteland) and lakes. You can steer it with **reference maps**: pick
one map, a folder or a list, and the generator copies their size, player count, underground
use, terrain mix, water share, town factions, obstacle density and treasure level.

Pure Python 3.12 standard library. No packages to install.

## Quick start

```powershell
cd codebase
python -m mapgen generate --out ..\output\my_map.h3m                       # M, 2 players
python -m mapgen generate --size 144 --players 6 --underground --seed 7 --out ..\output\xl.h3m
python -m mapgen generate --factions cove,factory,bulwark --players 3 --size 108 --out ..\output\hota.h3m
python -m mapgen generate --from "..\reference\maps\[HotA] Carpe Jugulum.h3m" --out ..\output\like_carpe.h3m
python -m mapgen generate --from ..\reference\maps --out ..\output\like_everything.h3m   # a folder
python -m mapgen generate --from selections\sea.txt --out ..\output\sea.h3m             # a list file
```

Copy the `.h3m` into `<HoMM3 folder>\Maps\` to play it.

`generate` options:

| Option | Meaning | Default |
|---|---|---|
| `--out FILE` | output `.h3m` | required |
| `--from PATH...` | preference input: `.h3m` files, folders, or `.txt` lists (one path per line) | none |
| `--size N` | 36, 72, 108, 144, 180, 216, 252 | from `--from`, else 72 |
| `--players N` | 2 to 3 (S), 8 (M and up) | from `--from`, else 2 |
| `--underground` / `--no-underground` | second level, joined by subterranean gates | from `--from`, else off |
| `--water F` | share of the surface that is sea, lakes and coast (0 to 0.45) | from `--from`, else 0.22 (reference median) |
| `--factions a,b,...` | player towns (castle, rampart, tower, inferno, necropolis, dungeon, stronghold, fortress, conflux, cove, factory, bulwark) | weighted by `--from`, every town possible |
| `--seed N` | same seed and options give the same map | 1 |
| `--template-out FILE` | also write the map's zone graph as a HotA `.h3t` template | off |
| `--allies [2:A,B,..]` | allied game: the 2 human slots on one team against computer-only AI teams of sizes A, B, ... (`2:6` one AI team, `2:1,1,1,1,1,1` all unallied, no value = random split) | free-for-all |

## What a generated map looks like

* Each player starts in their own zone: a town (with fort) of the player's faction on its
  native terrain, a sawmill and an ore pit 5 to 8 tiles away on a road, and a guarded
  rare-resource mine. The starting hero is created by the game.
* Treasure zones between the players hold a neutral town, gold and rare mines, utility
  buildings and treasure. A rich centre zone holds a neutral castle and the best treasure,
  behind the strongest guards.
* Zones are walled by obstacles. Each connection is a passage held by a monster stack scaled
  to the connection (about 5–7k AI value into treasure zones, about 16–24k into the centre).
  Valuable piles and mines have their own guards.
* The underground mirrors this with cave zones, reached through guarded subterranean gates.

Each map is checked before it is written. The generator tries up to 8 variants of the seed
and keeps the first one that passes:

1. **Structure** (`mapgen.validate`): HotA subrev 9, legal size and terrain, objects inside
   the map, every player has a main town, every start can reach every other start.
2. **Balance** (`mapgen.metrics --check`): thresholds calibrated on the 334 reference maps.
   Per-player distance to wood, ore, gold and the next town is at least as fair as a typical
   hand-made map. Guards get stronger away from the starts. Object, guard, visitable-object
   and open-ground densities stay inside the reference 10th to 90th percentile.
3. **Engine load** (optional, `tools/vcmi_load.py`): opens the map in the VCMI map editor
   (VCMI 1.7 with the HotA mod) and fails on any error in its log.

## Other commands

```powershell
python -m mapgen profile  <maps|folders|lists> --out profile.json   # preference profile of a selection
python -m mapgen validate <maps> [--generated]                       # structure checks V1-V7
python -m mapgen metrics  <maps> [--check] [--teams]                 # balance numbers / thresholds (--teams: allied setup)
python tools\design_gap.py <maps> [--check] [--classify]            # how hand-made does a map look?
python -m mapgen template <file.h3t> --show                          # read HotA templates
python tools\batch_check.py --seeds 1-20 --size 72 --players 2 --load  # acceptance run
python tools\minimap.py <map.h3m> [--level 1]                        # PNG minimap
python tools\preference_check.py selections\sea.txt selections\land_underground.txt
python -m h3m.check <maps>                                           # codec byte-exact round trip
```

## Layout

| Path | What |
|---|---|
| `h3m/` | Byte-exact `.h3m` codec for RoE, AB, SoD and HotA 0–10, including HotA event scripts. Every section is described once and read/written by the same code. |
| `mapgen/generate.py` | The generator pipeline: zone graph, zone shapes, terrain, passages, lakes, objects, path tree and roads, obstacles, encode. |
| `mapgen/validate.py`, `metrics.py`, `strength.py`, `grid.py` | Structure checks, balance metrics, guard and treasure values, spatial model. |
| `mapgen/profile.py` | Turns reference maps into a preference profile. |
| `mapgen/template.py` | HotA `.h3t` template reader/writer and zone-graph model. |
| `mapgen/library.py`, `tiles.py` | Object templates/bodies and terrain/road sprite rules **learned from the reference maps** (rebuild with `--build`). |
| `mapgen/data/` | Built data: `library.json`, `tiles.json`, `header_defaults.json`, `creatures.json`. |
| `tools/` | Engine load check, batch acceptance runner, minimap, preference check, LOD reader, creature table builder. |
| `selections/` | Example `--from` list files. |

The full tool registry (status, evidence, when to use each) is `../brain/TOOLS.md`.

## Data and credits

* Reference maps (`../reference/maps`, 334 HoMM3 Complete + HotA maps) and templates are the
  game's own files, used to learn map structure. Never modified.
* The format layout follows VCMI's open-source map loader (GPL, used as a specification;
  no code copied). Creature AI values come from the game's `CRTRAITS.TXT` and the VCMI HotA
  mod's creature configs. HotA id tables come from the VCMI HotA mod's `mapSupport`.
* No third-party code is vendored. Every `.h3m` library we surveyed failed on HotA
  subrev 9 (see `../brain/KNOWLEDGE.md`, dead ends), so the codec was written here.
