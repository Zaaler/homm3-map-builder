# History

> Append-only. Newest entry at the bottom. Never delete an entry; if a later
> discovery shows it was wrong, add `INVALIDATED by H<id>` (or `SUPERSEDED by H<id>`)
> to its header line.
>
> Entry types: `ATTEMPT` · `DISCOVERY` · `BRANCH-OPENED` · `BRANCH-CLOSED` ·
> `REFORMULATE` · `VERIFY` · `FOLDIN`.
> Use `templates/history-entry.md`. IDs are sequential: H1, H2, ...

---

### H1 — ATTEMPT — S0 repo and environment setup
- **When:** 2026-12-02
- **Step / branch:** S0 / main
- **Hypothesis / intent:** Ignore the 3.2 GB game copy, copy the 334 reference maps and 34
  templates (~19 MB) into `reference/`, create `codebase/.venv`, and make the first commit.
- **Action:** added `.gitignore` (game copy, venv, output) and `.gitattributes`
  (`reference/**` stored byte-exact, no CRLF conversion); copied maps to `reference/maps/`
  and `HotA_RMGTemplates/` to `reference/templates/`; created `codebase/.venv` (Python 3.12.10);
  first commit `f5822ad`.
- **Check:** `git status --short` empty after commit; venv python prints its version.
- **Check output:** `git status --short` → empty; venv → `Python 3.12.10`; md5 of all
  334 maps and all template files match the originals ("maps identical", "templates identical").
- **Outcome:** WORKED
- **Learned:** git autocrlf would have rewritten `.h3t` line endings (breaking byte-exact
  round-trips) — fixed with `.gitattributes`. Template folder holds 32 `.h3t` + 2 `RMG.txt`
  (not 34 `.h3t`); 6 templates have mixed CRLF/LF line endings.
- **Pruned:** KNOWLEDGE fact "34 `.h3t` templates" corrected; STATE blocker about the
  uncommitted repo removed.

### H2 — DISCOVERY — S1 HotA 1.8 format coverage established without user maps
- **When:** 2026-12-02T22:08–22:11
- **Step / branch:** S1 / main
- **Hypothesis / intent:** existing sources (reference maps, VCMI source, VCMI `hota` mod)
  are enough to pin down the HotA 1.8 format, so the user need not make sample maps.
- **Action:** scanned HotA subrevisions in `reference/maps` and in the VCMI `hota` maps mod
  (79 more HotA maps: 64 official subrev 9, 15 famous maps subrev 1–9); sparse-cloned VCMI
  source `scratchpad/ext/vcmi` (sparse clone of github.com/vcmi/vcmi @ b55cc47, 2026-12-02); read `lib/mapping/MapFeaturesH3M.cpp`, `MapFormatH3M.cpp`, `CMapHeader.h`;
  read `My Games/vcmi/Mods/hota/mods/mapSupport/mod.json` → `settings.mapFormat.hornOfTheAbyss`; grepped town def names in HotA reference maps.
- **Check:** facts below, each with its source, now in `KNOWLEDGE.md`.
- **Outcome:** WORKED
- **Learned:** VCMI accepts HotA subrevisions 0–10. Cove from subrev 0, Factory from 5,
  Bulwark from 7; subrev 9 adds shared campaign variables in the header; subrev 10 only adds
  seer-hut names and quest-timeout texts. Newest subrev in any map we have is 9, and the HotA
  1.8.0 install ships 68 subrev-9 maps, so **writer target = subrev 9**. Sizes 36/72/108/144/
  180/216/252. Full HotA id table (factions, creatures, terrains, objects, buildings) is in the
  VCMI `mapSupport` mod. Town defs `avccovf0`, `avcfacf0`, `avcbulf0` occur in reference maps.
- **Remaining gap:** whether HotA 1.8.0 itself saves subrev 9 or 10 (irrelevant for loading:
  it ships and loads subrev 9). Checked later only if a load check fails.
- **Pruned:** STATE requirement "confirm size list in the HotA editor" replaced by the
  verified list; PLAN S1 marked DONE.

### H3 — BRANCH-CLOSED — B1 library survey (MERGED)
- **When:** 2026-12-02T22:08–22:12 (clock); well inside the 60-minute box
- **Step / branch:** S2 / B1
- **Hypothesis / intent:** an existing open-source library can read and write HotA subrev-9
  `.h3m` so we do not have to.
- **Action:** web search (2 queries); GitHub/npm metadata for 7 candidates; shallow-cloned
  img2h3m, h3m-resize, h3m2json into scratchpad `ext/` and read their HotA handling. Note: a background
  subagent for this survey was refused by the permission classifier, so the survey ran in the
  main thread.
- **Check:** source reading (no candidate was runnable: PHP, Node, Rust are not installed, and
  none claims subrev-9 read+write, so installing runtimes to test them was not worth it).
- **Outcome:** WORKED (question answered; the answer is "no off-the-shelf library")
- **Learned:** no library in any language reads **and** writes full HotA subrev-9 maps.
  Best inputs: VCMI `MapFormatH3M.cpp` (all subrevs 0–10, read side), h3m2json docs (base
  formats, Unlicense), img2h3m (MIT) terrain-transition and obstacle algorithms.
  Decision per user policy: implement our own Python reader/writer (S3/S4) using these as
  references; port img2h3m's terrain logic with attribution when we reach S9.
- **Pruned:** B1 removed from STATE open branches; dead end recorded in KNOWLEDGE.

### H4 — ATTEMPT — S3 Python `.h3m` codec (reader + writer from one description)
- **When:** 2026-12-02 (after H3)
- **Step / branch:** S3 (also covers most of S4) / main
- **Hypothesis / intent:** port VCMI `MapFormatH3M.cpp` field order into a *bidirectional*
  codec (each section described once; the same code reads and writes), so the S4 writer
  comes for free and round-trips are exact by construction.
- **Action:** wrote `codebase/h3m/` — `features.py` (format/subrev feature table),
  `codec.py` (read/write primitives), `format.py` (header, players, conditions, options,
  heroes, terrain, templates, events), `objects.py` (all object kinds + dispatch),
  `__init__.py` (`read_map`/`write_map`), `check.py` (corpus checker).
- **Check:** `cd codebase; .venv/Scripts/python.exe -m h3m.check ../reference/maps`
  ```
  run 1: TOTAL pass 310/334  (15 encode errors, 6 round-trip diffs, 3 scripted maps)
  fix  : seer-hut quest and reward shared one dict; keys "value"/"art" overwrote each other
  run 2: AB 56/56  RoE 51/51  SoD 152/152  HotA1 3/3  HotA3 4/4  HotA9 65/68
         TOTAL pass 331/334; trailer lengths {124: 331} (all zero)
  unseen corpus (VCMI hota maps mod, --zip officialMaps + famousMaps):
         HotA1 2/2 HotA3 3/3 HotA5 1/1 HotA6 2/2 HotA7 2/2 HotA8 2/2 HotA9 64/68 → 76/80
  ```
- **Outcome:** PARTIAL — every map without HotA event scripts parses to the last byte and
  re-encodes byte-identically (407/407). All 7 failures are maps with the HotA 1.7+ event
  script system active, which the codec does not parse yet.
- **Learned:** VCMI's layout is accurate for every format/subrev we have. Every map ends in
  exactly 124 zero bytes. Scripted maps: `[HotA] Ice Assault`, `[HotA] Invasion` (the only
  Bulwark-town examples), `Crapcore_bt_teams`, `[HotA] Valiant Beast Hunting (Allied)`.
- **Pruned:** nothing stale.

### H5 — BRANCH-CLOSED — B2 HotA event scripts (MERGED)
- **When:** 2026-12-02T22:18–22:20 (clock)
- **Step / branch:** S3 / B2 (`brain/hota-mapgen/B2-hota-scripts`)
- **Hypothesis / intent:** the HotA script block (VCMI `HotaScriptConverter.cpp`) has a fully
  determinable byte layout (no length prefixes needed), so it can be described in the same
  bidirectional codec.
- **Action:** `codebase/h3m/scripts.py` — event lists, actions (29 kinds), conditions (23),
  expressions (18), fixed 13-byte message images, variables, event maps; hooked into
  `format.hota_scripts`.
- **Check:** `cd codebase; .venv/Scripts/python.exe -m h3m.check ../reference/maps --zip <officialMaps> --zip <famousMaps>`
  ```
  AB 56/56  RoE 51/51  SoD 152/152  HotA1 5/5  HotA3 7/7  HotA5 1/1  HotA6 2/2
  HotA7 2/2  HotA8 2/2  HotA9 136/136   TOTAL pass 414/414; trailer lengths {124: 414}
  ```
- **Outcome:** WORKED (first run, all 7 scripted maps byte-exact)
- **Learned:** script grammar as in `scripts.py`; question action reads a fixed 2 images unless
  mode is 0/3; resource expression uses a u8 player.
- **Pruned:** TOOLS `h3m` status PARTIAL → WORKING; STATE open branch B2 removed.

### H6 — ATTEMPT — S5 load-check harness (B3) and structural validator
- **When:** 2026-12-02T22:24–22:35 (clock)
- **Step / branch:** S5 / B3 (load check), main (validator)
- **Hypothesis / intent:** VCMI can load maps unattended; a grid model of terrain + object
  footprints gives a structural validator that accepts hand-made maps and catches broken ones.
- **Action:** (B3) tried `VCMI_client --testmap --headless` → crash; built
  `codebase/tools/vcmi_load.py` driving `VCMI_mapeditor.exe` and reading
  `My Games/vcmi/logs/VCMI_Editor_log.txt` (marker "Making object rects"; 3 benign error kinds
  whitelisted). Built `codebase/mapgen/grid.py` (terrain, footprints, passability, regions,
  teleport/water connectivity) and `codebase/mapgen/validate.py` (V1–V7).
- **Check:**
  ```
  vcmi_load: 12/12 random+HotA refs load (marker seen; only benign errors);
             broken_truncated.h3m → not loaded; broken_badtemplate.h3m → not loaded;
             writer_roundtrip.h3m (renamed via our encoder) → loaded
  validate run 1: 75/334 OK — V5 failed 250: header main-town pos ≠ town anchor
  measured: header pos = town anchor − (2,0,0) in 210/210 cases → fixed
  validate run 2: 315/334 OK; V1–V4 334/334; V5 330 (4 single-player scenarios);
                  V6 2 WARN; V7 319 (15 story maps split by design / script teleports)
  ```
- **Outcome:** WORKED
- **Learned:** header `main_town_pos` is the town entrance = anchor − 2 in x. VCMI client test
  mode crashes; the editor works as an automated loader (GUI window flashes ~8 s per map).
- **Pruned:** PLAN S5 done-criterion "validator passes all references" restated as above
  (story maps legitimately split players); M1 manual check is now partly covered by the
  automated editor load of `output/s5/writer_roundtrip.h3m`.

### H7 — ATTEMPT — S6 balance metrics and calibrated thresholds
- **When:** 2026-12-02 (clock, late evening)
- **Step / branch:** S6 / main
- **Hypothesis / intent:** movement-cost distances from each start + guard/treasure value
  estimates give fairness and density numbers whose reference distribution sets thresholds.
- **Action:** `codebase/tools/lod.py` (read-only LOD reader), `codebase/tools/build_creature_table.py`
  → `codebase/mapgen/data/creatures.json` (199 creatures: CRTRAITS.TXT AI values for 0-149,
  hota mod json for 150-199, id map from `mapSupport/mod.json`), `mapgen/strength.py`,
  `mapgen/metrics.py` (Dijkstra with H3 terrain/road costs, teleports, gates→nearest gate).
- **Check:**
  ```
  run 1: 38% of players "could not reach wood" -> guards/pickups/own heroes blocked paths
         fix: build_grid(skip_removable=True) for pathing
  run 2: d_town median 0 -> `dist or 1<<30` treated distance 0 as unreachable -> fixed
  run 3 (330 refs with >=2 players, 76 s): fairness medians wood 2.68 ore 2.62 gold 2.43
         town 1.75 mines_near 2.43; objects/100 tiles p10..p90 27..55; guards/100 0.8..3.1;
         guard far/near median p10 1.0; abs p90 d_wood 26 tiles, d_ore 28.5, d_town 64
  --check with thresholds = ref medians: 23/334 refs pass (strict on purpose)
  hand-checked: Bay of Broken Ships (start sealed by own hero/pickups before fix),
  Arrogance (own town counted as nearest town before fix), World War (8 players, sane values)
  ```
- **Outcome:** WORKED
- **Learned:** hand-made maps are far less symmetric than RMG maps; a generator gate should
  sit at the reference median, not the tail. Gold resource amounts are stored /100.
- **Pruned:** PLAN S6 "AI playtest" left as optional signal (no headless VCMI client, B3).

### H8 — ATTEMPT — S7 `.h3t` codec and zone-graph model
- **When:** 2026-12-02 (clock, late evening)
- **Step / branch:** S7 / main
- **Hypothesis / intent:** HotA templates are tab-separated text with 3 header rows; a cell
  codec gives exact bytes and a column-index model gives zones/connections.
- **Action:** `codebase/mapgen/template.py` (read_cells/write_cells, parse → Pack/TemplateMap/
  Zone/Connection, render with a reference file's headers).
- **Check:**
  ```
  run 1: bytes 34/34, model 30/34 — "Maximum Size" cell holds "x" in 4 packs -> raw cells win
  run 2: still 30/34 — 1deaL/Duel descriptions are quoted multi-line cells -> csv-quoted reader/writer
  run 3: 34/34 bytes exact and model parse(render(parse(f))) == parse(f)
  generated 2-player pack written to output/s7/gen_2p.h3t and re-parsed: zones/connections equal
  ```
- **Outcome:** WORKED (manual editor/RMG check queued as M2)
- **Learned:** template packs hold many maps (Default Random Map: 56); quoted cells can span lines.

### H9 — ATTEMPT — S8 preference profile
- **When:** 2026-12-02 (clock, late evening)
- **Step / branch:** S8 / main
- **Action:** `codebase/mapgen/profile.py`: per-map features (size, levels, players, land
  terrain mix, water/obstacle/road share, town factions, all S6 metrics) aggregated by
  median / normalised weights. Inputs: a map, a folder, or a `.txt` list.
- **Check:**
  ```
  1 map  (Bay of Broken Ships): size 72, water 0.40, dirt .52 swamp .24 sand .18, necro/cove
  list (Arrogance, World War): 2 sources, terrain incl. subterranean .31, 9 factions
  folder (334 refs, 90 s): size mode 72; grass .28 dirt .16 sub .12; objects/100 37.5;
         water .16; obstacles .58 of land; cove .023 factory .005 bulwark .0015
  first list run: relative paths resolved against the list's folder only -> now cwd first
  ```
- **Outcome:** WORKED
- **Learned:** the reference set hardly uses the HotA factions/terrains, so the generator
  must not copy faction/terrain weights blindly — new factions need a floor (S10/S11).

### H10 — ATTEMPT — S9 generator MVP (size M, surface)
- **When:** 2026-12-02 22:50–23:20 (clock)
- **Step / branch:** S9 / main
- **Hypothesis / intent:** harvest objects and tile sprites from references instead of
  hand-coding them; build maps as zone graph → shapes → terrain → passages → objects →
  path tree → obstacles → encode; accept a seed only if validate + metrics pass.
- **Action:** `mapgen/library.py` (865 object types / 2296 templates + sample bodies from 148
  subrev-9 maps incl. the VCMI hota map zips; header defaults), `mapgen/tiles.py` (13,779
  neighbour patterns → sprite + mirror bits from 334 refs), `mapgen/generate.py`,
  `tools/batch_check.py`, `tools/minimap.py`.
- **Check:**
  ```
  first map: validate 7/7, VCMI editor loads (0 errors), only guards/100 3.45 > 3.2
  batch 1-20: 18/20 (progression inverted s9, d_ore 2.83 s10) -> stronger far guards +
              generate-and-test (up to 8 sub-seeds) -> 20/20 (2 needed attempt 2)
  minimap vs Carpe Jugulum: far too many pickups, too few obstacles; refs keep ~30% of land
              open (p10..p90 .22-.43), ~9 visitable objects/100 tiles -> new gates
              visitable_per_100, open_share; fill target = profile obstacle share
  open share stuck at .52: hub->object shortest paths reserved 41% of tiles
              -> sparse path tree (join nearest tree tile): reserved drops, 6/6 pass
  bug: random gold pile valued 100,000 (amount 0 * 1000 * 100) -> 7.5 * 100
  acceptance (output/s9/final, seeds 1-20, M 2p): 20/20 validate + balance + VCMI load
  ```
- **Outcome:** WORKED (manual HotA check queued as M3)
- **Learned:** data-driven sprites/objects avoid porting img2h3m; reserving full shortest
  paths starves obstacle placement — a tree is enough for reachability.

### H11 — ATTEMPT — S10 all sizes, underground, HotA factions
- **When:** 2026-12-02 23:20–23:55 (clock)
- **Step / branch:** S10 / main
- **Action:** generation sweep over sizes/players/underground, then the matrix script
  `output/s10_matrix.sh` (7 sizes × surface/underground, Cove/Factory/Bulwark forced in
  half the configs, `batch_check --load`).
- **Check / fixes (in order):**
  ```
  S 36: "guard progression inverted: far 0" -> all guards are "near" on S; skip check when no far guards
  M underground: "no room for a subterranean gate" -> place gates before treasure;
                 later also allow the lower gate at the nearest free tile (not same x,y)
  H/XH/G 6-8p: "zones 7 and 13 are not adjacent" -> ring geometry per player count
                 (treasure ring 0.30S, centre weight 1.1 for P>4) + drop a connection if the
                 zone graph stays connected without it
  G 8p: fairness d_ore 3.34 -> native terrains have different move costs (swamp 175 vs
                 grass 100); added town->mine roads (RMG practice) -> d_ore 1.48, first attempt
  matrix: S..H surface+underground and XH surface: every config PASS validate+balance+load
  ```
- **Final matrix (seed 101, `output/s10_matrix.log`):** 16/16 configs PASS validate + balance +
  VCMI load: 36-2p, 72-2p, 72-4p, 108-4p, 144-4p, 180-6p, 216-8p, 252-8p, each surface and
  underground; Cove/Factory/Bulwark forced in 8 configs (S, M-4p, XL, XH).
- **Outcome:** WORKED
- **Learned:** balance must account for movement cost, not tile distance; roads fix it.

### H12 — ATTEMPT — S11 preference input and CLI
- **When:** 2026-12-02 23:35–23:55 (clock)
- **Step / branch:** S11 / main
- **Action:** `mapgen/__main__.py` (generate/profile/validate/metrics/template),
  `settings_from()` (CLI > profile > defaults for size/players/underground/water),
  lakes (`add_lakes`, profile water share, ≤ 0.35), unreachable objects dropped,
  `tools/preference_check.py`, `codebase/selections/{sea,land_underground}.txt`.
- **Check:**
  ```
  sea (6 maps, water .60-.68) vs land (6 maps, no water, underground, snow/lava/rough):
  first run: land profile chose size 36 (tied mode) with 6 players -> gate placement failed
     -> profile size = median; per-size player cap (S 3, M 5, L 6, XL+ 8)
  selection A (sea):  distance own 1.25 | other selection's maps 2.59 | no-pref baseline 1.76
  selection B (land): distance own 0.82 | other 2.51 | baseline 2.38   -> both MOVE TOWARD
  ```
- **Outcome:** WORKED
- **Learned:** water share is the hardest preference to match (lakes capped at 0.35 to
  keep land routes; sea maps would need boats/shipyards — future work).

### H13 — VERIFY — S12 untuned seeds (PROTOCOL §6)
- **When:** 2026-12-03 ~00:00–00:15 (clock)
- **Step / branch:** S12 / main
- **Action:** `output/s12_verify.sh`: seeds 9001+ (never used while tuning) across M 2p, S 3p
  Cove/Factory/Bulwark, L 4p underground, XL 6p with HotA towns, H 8p underground, both
  `--from` selections, G 8p underground with only HotA towns; all gates incl. VCMI load.
- **Check:**
  ```
  20/21 PASS validate + balance + load
  FAIL: --from selections/sea.txt seed 9001 — guard progression near 4234 > far 4160
        (marginal; all 8 variants missed; map is valid and loads)
  must-not-break: `git status reference` clean; 0 files in GOG Galaxy/ newer than the brain
  ```
- **Outcome:** PASSED with one known limitation (not tuned away, per protocol): lake-heavy
  maps can miss guard progression; the CLI now warns and exits 3 when it delivers a map
  that still violates a balance threshold, so the user can pick another seed.

### FOLDIN — hota-mapgen
- **When:** 2026-12-03 (clock)
- **Documented:** `codebase/README.md` rewritten as the user guide (CLI, options, what a map
  contains, the three gates, layout, credits); module docstrings on every new module;
  `samples/` with 6 maps + minimaps + one `.h3t`.
- **Removed:** unused imports (h3m/__init__, check, format; mapgen/library, metrics;
  tools/preference_check, vcmi_load); unused parameters in generate.py (place_guard zone/
  allow_border, connect_everything rng, obstacle_fits allow_border); README's stale
  `third_party/` paragraph. No closed-branch code existed (B1–B3 merged; no git branches).
- **Final checks:**
  ```
  python -m h3m.check ../reference/maps           -> TOTAL pass 334/334
  python -m mapgen.template ../reference/templates -> 34/34 templates round-trip
  python -m mapgen.validate ../samples            -> maps OK 6/6
  python -m mapgen.metrics ../samples --check     -> 6/6 OK
  python tools/vcmi_load.py ../samples/*.h3m      -> 6/6 loaded, 0 errors
  ```
- **Open for the user:** manual HotA checks M1–M4 (carried into the new live STATE).
