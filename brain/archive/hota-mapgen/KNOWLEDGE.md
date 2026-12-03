# Knowledge

> Verified facts that are **still true**. Each fact cites its source (file:line or
> command) and the history entry that established it. When a fact stops being true,
> delete it (the history entry keeps the record). Re-check file/function references
> during every prune.

## Codebase map

- Game install: `GOG Galaxy/Games/HoMM 3 Complete/` (inside the repo).
- Our tools: `codebase/` (registered in `brain/TOOLS.md`); Python venv `codebase/.venv`.
- References (byte-exact copies, use these, not the game folder): `reference/maps/` (334 `.h3m`), `reference/templates/`.
- `.gitattributes` keeps `reference/**` byte-exact; never let git convert line endings there.

## Facts

| Fact | Source | From |
|---|---|---|
| Installed HotA version is 1.8.0 | `HoMM 3 Complete/HotA_Setup.ini` `[Version] Main Version=1.8.0` | pre-H1 survey |
| `Maps/` holds 334 `.h3m` reference maps | directory listing | pre-H1 survey |
| Templates: 32 `.h3t` + `Duel/RMG.txt` + `Jebus Outcast/RMG.txt`, copied to `reference/templates/`; 6 `.h3t` have mixed CRLF/LF line endings (LF inside quoted multi-line cells) | `find`, `git ls-files --eol` | H1 |
| `.h3t` templates are **tab-separated text**, not binary. Row 1 = sections (Pack, Map, Zone, Connections); rows 2–3 = column headers; data rows follow | first lines of `HotA_RMGTemplates/1deaL.h3t` | pre-H1 survey |
| `.h3t` columns include per-faction town flags for **Cove, Factory, Bulwark**, terrains incl. Highlands and Wasteland, and airship shipyard settings | header row 3 of `1deaL.h3t` | pre-H1 survey |
| HotA ships its own editors: `h3hota_maped.exe` (maps), `h3hota_tmpled.exe` (templates), `h3hota_cmped.exe` (campaigns) | install listing | pre-H1 survey |
| `random_maps/` is empty | directory listing | pre-H1 survey |
| Reference `.h3m` formats (first uint32 after gunzip): RoE 0x0E ×51, AB 0x15 ×56, SoD 0x1C ×152, HotA 0x20 ×75 (HotA subrevision: 9 ×68, 3 ×4, 1 ×3) | gzip header scan of `Maps/*.h3m` | pre-H1 survey |
| VCMI reads HotA subrevisions 0–10 (`hotaVersion > 10` throws). Feature levels: Cove (factions=10) from 0; Factory (factions=11, heroesBytes 25) from 5; Bulwark (factions=12, creatures 200, heroes 215, skills 30 incl. Runes, heroesBytes 27) from 7; subrev 8 adds `forceMatchingVersion` bool; 9 adds shared campaign variables list in header; 10 adds seer-hut name and quest-timeout text | `scratchpad/ext/vcmi` (sparse clone of github.com/vcmi/vcmi @ b55cc47, 2026-12-02) `lib/mapping/MapFeaturesH3M.cpp:131-190`, `MapFormatH3M.cpp:170-198, 2567, 2715` | H2 |
| **Writer target: HotA subrevision 9.** Newest subrev in all 154 HotA maps we have (75 refs + 79 in VCMI `hota` maps mod); HotA 1.8.0 install ships 68 subrev-9 maps | header scan | H2 |
| Map sizes: S 36, M 72, L 108, XL 144, H 180, XH 216, G 252 | `scratchpad/ext/vcmi` (sparse clone of github.com/vcmi/vcmi @ b55cc47, 2026-12-02) `lib/mapping/CMapHeader.h:220-227` | H2 |
| HotA ids: factions Cove 9, Factory 10, Bulwark 11; terrains Highlands 10, Wasteland 11; HotA creatures from 150; HotA objects e.g. type 144 subtypes 0–12, 145 … (full table) | `My Games/vcmi/Mods/hota/mods/mapSupport/mod.json` → `settings.mapFormat.hornOfTheAbyss` | H2 |
| Town object defs in HotA refs: Cove `avccovf0.def` (22 maps), Factory `avcfacf0.def` (8), Bulwark `avcbulf0.def` (2: `[HotA] Ice Assault`, `[HotA] Invasion`) | regex over gunzipped HotA refs | H2 |
| Balance thresholds (generator gate): fairness max/min ≤ ref median (wood 2.7, ore 2.6, gold 2.5, town 1.8, mines-near 2.5); per-player wood ≤26 tiles, ore ≤28.5, other town ≤64 (ref p90); objects/100 passable tiles 27–55; guards/100 0.8–3.2; guard far/near median ≥ 1 | `mapgen.metrics` on 330 refs | H7 |
| HotA h3m creature ids 150–199 (cannon 150, Cove 151–166, neutrals 167–170, Factory 171–185, Bulwark 186–199) | `hota/mods/mapSupport/mod.json` settings.mapFormat | H7 |
| Gold amounts of resource objects are stored /100 in the file | VCMI map loader; ref values | H7 |
| `.h3t` layout: latin-1, tabs, 3 header rows; column groups Pack 0-14, Map 15-27, Zone 28-126, Connections 127-139; a filled Map/Name cell starts a new map; quoted cells may contain newlines; Map size cells use (size/36)² (S=1 … G=49) and may be "x" | 34 reference templates | H8 |
| Reference density (80 sampled refs): unblocked share of land p10..p90 0.22–0.43 (median 0.30); non-monster visitable objects 4.9–15 per 100 land tiles (median 9.2); obstacle objects 17–45 per 100 | measured in H10 | H10 |
| Native terrains: castle/rampart/conflux grass, tower/bulwark snow, inferno lava, necropolis dirt, dungeon subterranean, stronghold rough, fortress/cove swamp, factory wasteland | VCMI faction configs + hota mod faction json | H10 |
| `player_info.generate_hero=1` + main town makes the game create the starting hero (no hero object needed); VCMI warns "block hiring of defeated heroes / ban combined artifacts not implemented" on every HotA map (benign) | generated maps load | H10 |
| Generator capacity: players per size S 3, M 5, L 6, XL+ 8 (zones need room for town + mines + treasure); lakes ≤ 0.35 of land | H11/H12 sweeps | H12 |
| Movement-cost fairness needs roads to start mines (native terrains differ: swamp 175, snow/sand/wasteland 150, rough/highlands 125, others 100) | G 8p fairness fix | H11 |
| Header `main_town_pos` = town entrance = town anchor − (2,0,0) | 210/210 player main towns in 60 refs | H6 |
| Object footprint: mask byte i, bit j → tile anchor − (7−j, 5−i); block bit 0 = blocked, visit bit 1 = visitable | VCMI `lib/mapObjects/ObjectTemplate.cpp:113-140` | H6 |
| VCMI editor logs "Making object rects" after a map is fully loaded; benign errors on valid maps: empty animation, empty localization, `faction.core.random.name` | `VCMI_Editor_log.txt` on 12 refs | H6 |
| VCMI `hota` mod bundles 79 more HotA maps in `Mods/hota/mods/maps/Mods/{officialMaps,famousMaps}/content.zip` (extra test corpus) | zip scan | H2 |
| `GOG Galaxy/` in the repo is a real 3.2 GB copy (not a link); `Maps/` is ~19 MB | `Get-Item`, size sum | pre-H1 survey |
| VCMI 1.7.5 installed at `C:\Program Files\VCMI`; user data at `OneDrive\Documents\My Games\vcmi` | `VCMI_Client_log.txt` | pre-H1 survey |
| VCMI mods installed: `hota` 1.8.005 (has `cove`, `factory`, `bulwark`, `highlandsTerrain` submods), `wake-of-gods` 9.1.82, `tides-of-war` 1.0.49, `vcmi-extras` 3.9.4 | `My Games/vcmi/Mods/*/mod.json` | pre-H1 survey |
| `VCMI_client.exe` supports `--testmap <map>`, `--headless`, `--onlyAI`, `--autoSkip` | `VCMI_client.exe --help` | pre-H1 survey |

## Dead ends

> Routes proven unfruitful. Do not retry without new evidence that changes the premise.

| Route | Why it failed | Branch / entry |
|---|---|---|
| `VCMI_client --testmap Maps/<name> --headless --onlyAI` for automated load checks | Crashes in runNetwork (null read) on valid reference maps | B3 / H6 |
| Use an off-the-shelf `.h3m` library for HotA subrev 9 | None supports read+write past HotA subrev ~3 (h3m2json) or they are partial/patch-only (img2h3m) or unlicensed (h3m-resize). Re-check only if a new HotA-1.8-capable library appears | B1 / H3 |
