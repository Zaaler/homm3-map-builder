# Tools Registry

> Every script in `codebase/` and every third-party library we depend on.
> Consult this before writing a new script: reuse or extend an existing tool first.
> Keep it current: when a tool is added, renamed, changed in capability, or deleted,
> update this file in the same step (stale rows are pruned like any other brain state).

## Our scripts (`codebase/`)

| Tool | Path | What it does | Use it when | Inputs → outputs | Status | Verified by |
|---|---|---|---|---|---|---|
| `build_rmg_dataset` | `codebase/tools/build_rmg_dataset.py` | Random-map pretraining set: sampling grid (4 sizes x 2 level counts x every valid template, seed per map) -> VCMI RMG -> layers `.npz` + `manifest.jsonl`; `--jobs`, resume, `--keep-vmap`, `--reencode`, `--classic DIR` (same layers for .h3m), `--build-vocab`. See `docs/rmg_dataset.md` | Building/extending the diffusion training data | settings -> `<out>/layers/*.npz`, `manifest.jsonl`, `plan.json` | WORKING | 2026-12-05 full run v1: 49,991/50,000 maps, 0 unknown objects (see docs/rmg_dataset.md) |
| `h3m.layers` | `codebase/h3m/layers.py` | Shared layer encoder for `.h3m` and `.vmap` dicts: terrain/road/river/obj token/owner/guard/blocked/visit `[levels,S,S]` + object table; vocabulary `mapgen/data/object_vocab.json` (990 VCMI type/subtype tokens with h3m ids from VCMI + HotA mapSupport) | Any model input/output encoding of maps | map dict -> numpy arrays | WORKING | 334/334 classic encoded, 219 of 1.67M objects unknown |
| `show_layers` | `codebase/tools/show_layers.py` | Draws a dataset `.npz` (terrain, roads, rivers, entrances, monsters by guard, owners) as PNG | Checking encoded layers | `.npz` -> PNG | WORKING | 2026-12-04 |
| `vcmi_rmg` | `codebase/tools/vcmi_rmg.py` | Headless VCMI random map generator: calls the RMG in the installed VCMI 1.7.5 `VCMI_lib.dll` via ctypes (no build); size/levels/players/water/monsters/template/seed, `--jobs` workers, single-thread by default (maps still not reproducible from the seed). See `docs/vcmi_rmg.md` | Random maps for the pretraining set | settings + seeds → `<prefix>_<seed>.vmap` + `manifest.jsonl` | WORKING (tied to VCMI 1.7.5 DLL) | 2026-12-04: 45/45 maps, 40 mixed in 52 s with 4 jobs, 2 loaded in VCMI editor, renders OK |
| `h3m.vmap` | `codebase/h3m/vmap.py` | `read_vmap(path)` → `.h3m`-shaped subset dict (header size/levels, 7-byte terrain tiles, templates block/visit, objects pos/owner) with VCMI object JSON kept in `object["vcmi"]` | Reading VCMI `.vmap` maps (RMG output) with our tools, e.g. `render_map.render` | `.vmap` → dict (no object h3m ids yet) | WORKING | 2026-12-04: surface + underground rendered, 0 missing sprites |
| `h3m` package | `codebase/h3m/` | Read/write `.h3m` (RoE/AB/SoD/HotA 0–10) via one bidirectional layout description; `read_map(path)→dict`, `write_map(dict, path)`, `decode(bytes)`, `encode(dict)` | Any time a map must be read, inspected, modified, or written | `.h3m` ⇄ nested dict (strings kept as latin-1; `codec.text()` for display) | WORKING (incl. HotA event scripts, `scripts.py`) | H5: 414/414 maps byte-exact (334 refs + 80 VCMI HotA maps, subrevs 1–9) |
| `vcmi_load` | `codebase/tools/vcmi_load.py` | Opens a map in `VCMI_mapeditor.exe`, waits for "Making object rects" in the editor log, closes it; JSON verdict | Automated "loads in an engine" check for any generated map (~8 s/map, GUI flashes) | `.h3m` paths → JSON, exit 0 iff all loaded with no non-benign errors | WORKING | H6: 12/12 refs, 2/2 broken rejected |
| `mapgen.grid` | `codebase/mapgen/grid.py` | Terrain/footprint/passability grid, region labelling, connectivity via teleports/gates/water | Any spatial analysis of a map (validator, metrics, generator self-check) | map dict → `Grid` | WORKING | H6 |
| `mapgen.validate` | `codebase/mapgen/validate.py` | Structural checks V1–V7 (format, size, terrain, object bounds, players/main towns, visit tiles, reachability) | Gate every generated map (`--generated` also requires HotA sub 9) | paths → report, exit 0 iff no FAIL | WORKING | H6: 315/334 refs (rest are by-design scenario maps) |
| `lod` | `codebase/tools/lod.py` | Lists/extracts files from HoMM3 `.lod` archives (read-only) | Need game text tables (CRTRAITS etc.) | `.lod` path → file bytes | WORKING | H7 |
| `build_creature_table` | `codebase/tools/build_creature_table.py` | Rebuilds `mapgen/data/creatures.json` (id → name, AI value, level, faction) | Only if game/mod data changes | game Data dir, VCMI src, hota mods dir | WORKING | H7 |
| `mapgen.strength` | `codebase/mapgen/strength.py` | Guard value (AI value × count) and treasure value estimates | Metrics; generator guard/treasure budgets | object → number | WORKING | H7 |
| `mapgen.metrics` | `codebase/mapgen/metrics.py` | Per-player distances to mines/towns/enemies, fairness ratios, densities, guard progression; `--check` applies calibrated thresholds | Gate every generated map for balance; profile features | paths → table/JSON, exit 1 on violations | WORKING | H7: 334 refs in 76 s |
| `mapgen.template` | `codebase/mapgen/template.py` | `.h3t` / `RMG.txt` cell codec (byte-exact) + Pack/TemplateMap/Zone/Connection model, `render` writes packs | Read reference templates as zone graphs; write a generated template | bytes ↔ model; CLI `--roundtrip`, `--show` | WORKING | H8: 34/34 |
| `mapgen.profile` | `codebase/mapgen/profile.py` | Map/folder/list → preference profile JSON (size, terrain mix, water, obstacles, factions, densities, guard levels) | Input stage of the generator; comparing generated maps with their sources | paths → JSON (`--per-map` for raw features) | WORKING | H9: 334 maps in 90 s |
| `mapgen.library` | `codebase/mapgen/library.py` | Object templates + sample bodies (+ header defaults) harvested from subrev-9 maps | Any object the generator places; `--show <id>` lists templates | `--build <maps> --zip <zips>` → `mapgen/data/library.json`, `header_defaults.json` | WORKING | H10 |
| `mapgen.tiles` | `codebase/mapgen/tiles.py` | Terrain/road sprite choice learned from refs (neighbour pattern → view + mirror bits) | Painting generated terrain and roads | `--build <maps>` → `mapgen/data/tiles.json` | WORKING | H10 |
| `mapgen.generate` | `codebase/mapgen/generate.py` | The generator (zone graph → .h3m HotA sub 9), generate-and-test against validate + metrics | Making maps | `--out --size --players --underground --seed --from --factions --template-out` | WORKING | H10 |
| `batch_check` | `codebase/tools/batch_check.py` | Generate seed ranges and run validate + metrics (+ `--load` VCMI) with summary.json | Acceptance runs for S9-S12 | seeds/size/players/... → table, exit 0 iff all pass | WORKING | H10 |
| `render_map` | `codebase/tools/render_map.py` | Full-detail render of a map with the game's own sprites (terrain, rivers, roads, every object; 32 px/tile) from H3sprite/H3ab_spr.lod and the VCMI HotA mod zips (read-only). Needs Pillow | Seeing what a map really looks like; side-by-side with references; image data for learning | `python tools/render_map.py <map> [--level 1] [--out f.png] [--half]` -> PNG | WORKING | 2026-12-04, XL sample + 2 Friends rendered, 0 missing sprites |
| `minimap` | `codebase/tools/minimap.py` | PNG minimap (terrain, obstacles, towns/mines/monsters/objects, roads) | Eyeballing layouts; docs | map → PNG | WORKING | H10 |
| `mapgen` CLI | `codebase/mapgen/__main__.py` | `python -m mapgen generate|profile|validate|metrics|template` front door | What a user runs | subcommand + its args | WORKING | H12 |
| `preference_check` | `codebase/tools/preference_check.py` | Generates from two selections + a no-preference baseline; reports feature distances | Proving preference input moves output (S11/S12) | 2 selections → table + report.json; exit 0 iff both move toward | WORKING | H12: sea 1.25 vs 2.59/1.76, land 0.82 vs 2.51/2.38 |
| `h3m.check` | `codebase/h3m/check.py` | Parse + zero-trailer + byte-exact round-trip check over folders and zip files; per-format pass/fail table | After any change to the codec; to validate any map file | paths / `--zip` → report, exit 0 iff all pass | WORKING | H4 |
| `mapgen.generate --allies` | `codebase/mapgen/generate.py` | Allied setup: the 2 human slots on one team vs AI teams (`2:6`, `2:1,1,1,1,1,1`, `2:3,2,1`, or random split); writes header teams | User's co-op games | `generate --allies [SPEC]` | WORKING | H5 |
| `mapgen.geography` | `codebase/mapgen/geography.py` | Sea at edges/borders (noise-warped, `roughen_coast`), underground caves in rock, terrain patches, meandering rivers (`meander_path`; sprites learned in `tiles.json`) | Called by `generate_once` after passages; tune via DEFAULT_WATER / DEFAULT_UG_ROCK / RIVER_SHARE in generate.py | world → world | WORKING | H6 |
| `mapgen.objmix` | `codebase/mapgen/objmix.py` | Object categories (shared with design_gap) + per-type counts over 334 refs; `choices(cat)` = placeable types | Generator object mix; rebuild with `--build ../reference/maps` | `--build`, `--show <cat>` | WORKING | H9 |
| `mapgen.scenario` | `codebase/mapgen/scenario.py` | Map name, story, victory/loss (default / capture central castle / defeat central guard; time limit), intro + AI-bonus events, rumors | Called by `generate_once` after `build_map` | map dict → map dict | WORKING | H10 |
| `run_matrix` | `codebase/tools/run_matrix.sh` | Generates the 12-config acceptance matrix (S-XL, ± underground, free-for-all and allied) per seed, then runs validate, metrics `--check`, `--teams` and design_gap `--check --classify` | VERIFY runs and regression checks after generator changes | `bash tools/run_matrix.sh <outdir> <seeds...>` -> maps + log on stdout | WORKING | H11 |
| `realism_dev` | `codebase/tools/realism_dev.sh` | Quick dev loop: 6 configs x seeds, then balance, the realism features, the design gate, the classifier and the placement features (learned-terrain H4) | Tuning the generator's look (map-refinement-visual) | `bash tools/realism_dev.sh <outdir> <seeds...>` -> summary on stdout | WORKING | H5 |
| `placement_check` | `codebase/tools/placement_check.py` | Roads on town/mine entrance tiles, treasure piles, guards near pickups, pickups behind a guard's zone of control, useless guards; reference bands with `--refs N` | Fixing roads and guarded treasure (learned-terrain) | `python tools/placement_check.py <maps|folders> [--refs N]` -> table + p10/p50/p90 | WORKING | learned-terrain H1 |
| `design_gap` | `codebase/tools/design_gap.py` | 31 design features (roads incl. dead ends, rivers, obstacle clustering, object mix, road distance, terrain patches, water/land masses, underground rock; **realism** (map-refinement-visual H2/H5): obst_native, obst_big, obst_variety, obst_range, coast_straight, road_straight, river_straight; `--build` also writes `mapgen/data/obstacle_terrain.json`) + scenario fields; per-size p10–p90 bands from 349 refs; balanced LOO 5-NN classifier | Measuring how hand-made a map looks; every scenario-design step's done-check | `--build` (cache `mapgen/data/design_ref.json`), `<maps> [--check] [--classify] [--json]` | WORKING | H4: refs classify 0.46 (chance), samples 0.87 |
| `selections/allied.txt` | `codebase/selections/allied.txt` | List of the 66 reference maps with an allied setup (>=2 human slots on one team vs others) | Optional `--from` input for allied-style maps (not the comparison set) | list file -> `mapgen.profile.expand` | WORKING | H1, H2 (scenario-design) |

Status: `WORKING` · `PARTIAL` (state the gap) · `BROKEN` · `DEPRECATED` (name the replacement).

## Third-party libraries

| Library | Source / version | License | What we use it for | Known gaps (e.g. HotA support) | Status |
|---|---|---|---|---|---|
| VCMI source (C++) | github.com/vcmi/vcmi @ b55cc47 (sparse clone in scratchpad `ext/vcmi`; re-clone if gone) | GPL-2.0 | **Spec reference** for `.h3m` layout per format/HotA subrev (`lib/mapping/MapFormatH3M.cpp`, `MapFeaturesH3M.cpp`) and RMG design (`lib/rmg/`) | Reads only; writes `.vmap`, not `.h3m`. Do not copy code into our MIT/own code without honoring GPL | SPEC-REFERENCE |
| h3m2json (PHP) | github.com/HeroWO-js/h3m2json (pushed 2023-05; cloned to scratchpad `ext/`) | Unlicense | **Spec reference** for RoE/AB/SoD layout: `references/h3m*.txt` full format docs; parser + compiler | HotA only up to subrev ~3 (`format1` "typically 1 or 3"); no Factory/Bulwark; PHP not installed | SPEC-REFERENCE |
| img2h3m (Rust) | github.com/sn-blg/img2h3m (pushed 2026-07; cloned to scratchpad `ext/`) | MIT | **Algorithm reference**: terrain tile-variant/transition code (`src/h3m/terrain_map/`) and obstacle placement (`src/h3m/obstacle_generator/`); header byte counts per HotA subrev 1/3/6/7/8/9 | Not a library: patches terrain+obstacles into an existing editor-made HotA map; partial parser; Rust not installed. MIT → may port logic with attribution | ALGORITHM-REFERENCE |
| h3m-resize (JS) | github.com/phts/h3m-resize (pushed 2026-10) | none (all rights reserved) | — | 38-line offset-based parser; no license | REJECT |
| homm3-parsers (npm) | 0.8.11, 2019-12 | MIT | — | Pre-dates Cove/Factory/Bulwark; no HotA mention | REJECT |
| Others seen, not tested | H3M Sharp (C#), Makt (Swift, 2023), h3_go (Go, 2024), h3mextractor (Python; repo not reachable) | — | — | No evidence of HotA subrev ≥5 support | NOT-TESTED |
| VCMI `hota` mod data | `My Games/vcmi/Mods/hota` 1.8.005 | VCMI mod (HotA Crew assets) | HotA id table (`mods/mapSupport/mod.json`), object configs, 79 extra HotA test maps | — | DATA-REFERENCE |

Policy: prefer an open-source library. If it fails for our needs (e.g. no HotA 1.8
support), record the failure in `HISTORY.md`, then implement the missing piece
ourselves in `codebase/` and register it here.

## Game tools (installed, not ours)

| Tool | Path | Use it when |
|---|---|---|
| HotA map editor | `GOG Galaxy/Games/HoMM 3 Complete/h3hota_maped.exe` | Manual load check of a generated `.h3m` |
| HotA template editor | `GOG Galaxy/Games/HoMM 3 Complete/h3hota_tmpled.exe` | Manual load check of a generated `.h3t` |
| HotA game (HD) | `GOG Galaxy/Games/HoMM 3 Complete/h3hota HD.exe` | In-game load check |
| VCMI 1.7.5 client | `C:\Program Files\VCMI\VCMI_client.exe` | Automated load check: `--testmap <map> --headless` (untested yet) |
| VCMI map editor | `C:\Program Files\VCMI\VCMI_mapeditor.exe` | Second manual load check; saves `.vmap`, not `.h3m` |
