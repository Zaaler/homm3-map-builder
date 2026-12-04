# History

> Append-only. Newest entry at the bottom. Never delete an entry; if a later
> discovery shows it was wrong, add `INVALIDATED by H<id>` (or `SUPERSEDED by H<id>`)
> to its header line.
>
> Entry types: `ATTEMPT` · `DISCOVERY` · `BRANCH-OPENED` · `BRANCH-CLOSED` ·
> `REFORMULATE` · `VERIFY` · `FOLDIN`.
> Use `templates/history-entry.md`. IDs are sequential: H1, H2, ...
> Previous feature's history: `archive/hota-mapgen/HISTORY.md` (H1–H13).

---

### H1 — DISCOVERY — Design gap vs references; allied reference set
- **When:** 2026-12-04
- **Step / branch:** FORMULATE / main
- **Hypothesis / intent:** the user reports maps "not well constructed". Measure how
  generated maps differ from hand-made ones, and find which references match the target
  (Allied maps: user + friend vs computer).
- **Action:** two inline Python surveys (scratch scripts, not kept):
  1. 60 random references vs the 6 `samples/` maps on structural features;
  2. all 334 references for team setups. The 66 allied maps were saved to `codebase/selections/allied.txt`.
- **Check:** inline scripts
  ```
  feature              ref p25/p50/p75        generated median
  road_share           0.018/0.035/0.068      0.051
  river_share          0.007/0.016/0.031      0.000
  road_dist_med        5/8/12                 3.5
  obst_same_def        0.141/0.187/0.238      0.027
  terr_per_window      1.17/1.57/2.0          1.58
  mix_pickup           0.513/0.579/0.62       0.876
  mix_utility          0.215/0.282/0.326      0.055
  mix_dwelling         0.023/0.033/0.049      0
  mix_bank             0.016/0.023/0.039      0
  mix_mine / mix_town  0.06 / 0.015           0.051 / 0.020   (ok)

  334 maps; 66 allied (>=2 human slots same team vs others)
  sizes {72:23, 144:17, 108:16, 252:6, 36:4}; underground 49/66
  team layouts: (2,2) 20, (2,2,2) 9, (2,2,2,2) 7, 6xFFA+pair 5, (1,2,2,2) 4, (1,2,2) 4 ...
  victory: default 50, other 16 (capture town / defeat hero / artifact / build ...)
  ally main-town distance / size: median 0.60; enemy pairs 0.57 (allies are not
  placed closer on the surface; often linked through the underground or a shared region)
  ```
- **Outcome:** WORKED
- **Learned:**
  - Generated maps are recognisable by object mix (too many pickups; no dwellings, banks
    or utilities), scattered obstacles, objects hugging roads, no rivers, and road fragments.
  - Terrain variety per window already matches.
  - The allied target is mostly 2v2 (also 2v2v2, 2v2v2v2, 2v1).
  - Ally distance shows allies are not simply neighbours. S2 keeps "bordering home regions"
    as the default, but this should be revisited with design_gap data.
- **Pruned:** live STATE: manual checks M1 and M4 marked done (user confirmed load in editor
  and game); feature formulated; PLAN written.

### H2 — REFORMULATE — Reference set is all maps; allied setup is optional
- **When:** 2026-12-04
- **Step / branch:** PLAN (before approval) / main
- **Hypothesis / intent:** the user corrected the H1 framing. They sometimes take
  free-for-all maps and play them as allies, so generation must not be restricted to allied
  maps, and every available map is a valid reference.
- **Action:**
  - Changed STATE, PLAN (approach, S1, S2, S7, S8) and the manual queue.
  - Slug changed from `scenario-allied` to `scenario-design`.
  - Located the extra corpus (below).
- **Check:** `find ... -ipath "*Maps/Mods/*" -iname content.zip`
  ```
  .../My Games/vcmi/Mods/hota/mods/maps/Mods/famousMaps/content.zip  (+ officialMaps)
  Game Maps/ folder: 340 .h3m = the 334 references + 6 of OUR generated samples (exclude)
  ```
- **Outcome:** WORKED
- **Learned:**
  - The reference corpus is `reference/maps` (334) plus the two HotA zips (about 80).
  - The game `Maps/` folder must not be scanned as-is, because it now contains our samples.
  - Allied play is an option: `--allies`, and a free-for-all map keeps every slot
    human-playable so teams can be set in the game.
  - M5 is gated on map quality.
- **Pruned:**
  - STATE "allied reference set" replaced.
  - `selections/allied.txt` is kept as an optional `--from` list only.

### H3 — REFORMULATE — Allied setup = the 2 humans vs any AI team split
- **When:** 2026-12-04
- **Step / branch:** PLAN (before approval) / main
- **Hypothesis / intent:** the user specified their allied setup. The two of them are
  always one team; the other AI players are some mix of allied and unallied.
- **Action:** STATE success criteria, PLAN S2 and S8, and the matrix were changed to
  `--allies 2:<AI team sizes>` (e.g. `2:6`, `2:1,1,1,1,1,1`, `2:3,2,1`; no value = random split).
- **Check:** inline count of 7–8-player reference maps by size
  ```
  (36,7) 2  (36,8) 3  (72,7) 5  (72,8) 6  (108,7) 4  (108,8) 13  (144,8) 52  (252,8) 9 ...
  8-player S/M maps: [HotA] Before the Storm, Gambit, King of the Hill, Realm of Chaos(A), ...
  ```
- **Outcome:** WORKED
- **Learned:**
  - The user's typical game has many AI players, often 8 players total.
  - The references put 8 players even on S and M maps, so the hota-mapgen caps
    (S 3, M 5, L 6) are stricter than the references and must be raised in S2.
- **Pruned:** "2v2/2v1/3v3/4v4" team specs were removed from STATE and PLAN.

### H4 — ATTEMPT — S1 design-gap tool and baseline
- **When:** 2026-12-04
- **Step / branch:** S1 / main
- **Hypothesis / intent:**
  - A pure-Python feature extractor (roads, rivers, object mix, road distance, obstacle
    clustering, terrain patchiness, water/land masses, underground rock, scenario fields)
    over all references gives per-size p10–p90 bands.
  - A balanced leave-one-out kNN on z-scored features tells generated maps from references.
  - Expect today's samples to be outside the bands on mix, clustering, road distance and
    rivers, and to be classified near 100%.
- **Action:**
  - Wrote `codebase/tools/design_gap.py`.
  - The reference cache is `codebase/mapgen/data/design_ref.json`: 349 maps, the 334 in
    `reference/maps` plus 15 new maps from the HotA zips (the other 65 zip maps were duplicates).
  - Added `road_link` and `road_ends`, because the user's complaint was disjointed roads and the first
    road features (fragments, towns on a net) did not separate us from the references.
- **Check:** `python tools/design_gap.py ../samples --check --classify` (log `output/s1_baseline.txt`)
  ```
  out of band (of 23-24): from_land_ug 10, from_sea 9, L_4p_ug 16, M_2p 12, S_2p 7, XL_6p 12
  most common: road_ends 6/6, obst_cluster 6/6, mix_pickup 6/6, mix_dwelling 6/6, mix_bank 6/6,
               mix_utility 6/6, river_share 5/6, mix_town 4/6, mix_transport 4/6, road_link 3/6,
               terr_patches 3/6
  road_ends: ours 8.3-15.6 dead ends per 100 road tiles; references p50 1.9-3.3
  classifier: samples 0.871; 12 random references posing as "generated" 0.467 / 0.444 / 0.465
  references themselves, out-of-band counts: 0:18 1:43 2:42 3:44 4:44 5:46 6:41 7:22 8+:49
  (median 4; only 18/349 = 5% are inside every band)
  ```
- **Outcome:** WORKED
- **Learned:**
  - "Every feature inside p10–p90" is impossible even for hand-made maps (5% pass). The gate
    is now: **no more out-of-band features than the median reference map (4)**, plus the
    classifier ≤ 0.75 (reference maps score ~0.46, chance level).
  - The disjointed roads are measurable as `road_ends`, now the headline road gate.
  - The obstacle clustering gap is real even with the coarser "same object type" measure
    (ours 0.55, refs p10 0.65–0.76).
- **Pruned:**
  - STATE representativeness criterion rewritten to the calibrated gate.
  - S1 DONE.


### H5 — ATTEMPT — S2 allied teams, player caps, team metrics   <!-- PARTLY INVALIDATED by H6: S cap is 3, not 4 -->
- **When:** 2026-12-04
- **Step / branch:** S2 / main
- **Hypothesis / intent:**
  - `--allies 2:<AI team sizes>` maps onto the header (`teams`, `team_of`). Humans get
    `can_human=1`; AI slots get `can_human=0, can_ai=1`.
  - Team positions: in the 66 allied references, a human's nearest other town is an ally
    in only 59/199 cases, and the median normalised rank of the nearest ally is 0.5. That is
    no closer than random, so ring positions are shuffled relative to teams.
  - Player caps can rise towards the reference range (8 players exist at 36 and 72) as far
    as the zone pipeline can hold them.
  - `metrics --teams` adds team exposure (distance from each team to its nearest enemy start).
    Per-player fairness already bounds team-mean fairness.
- **Action:**
  - `mapgen/generate.py`: `--allies`, `parse_allies`, `assign_teams`, `team_header`, team
    text in the description, and AI slots made computer-only.
  - Player caps: `MAX_PLAYERS` raised to the measured capacity (S 4, S+underground 3, M and up 8).
  - `mapgen/metrics.py`: `teams` / `team_fairness`, and `d_enemy` now counts only other teams;
    `check(teams=True)`, `--teams`, `THRESHOLDS["team_fair"]`.
  - `mapgen/validate.py`: V8.
- **Check:**
  ```
  capacity probe (--allies, seed 1): S 4p ok; S 4p+ug, 6p, 8p fail ("no room for a town/gate");
    M and L 4/6/8 players, with and without underground: all generated, no balance warning
  python -m mapgen.metrics ../output/s2/al_*.h3m --check --teams   (seed 11)
    al_108 2:1x6  teams d_enemy=1.09 mines_near=1.29  OK
    al_108 2:3,2,1 teams d_enemy=1.09 mines_near=1.29  OK
    al_108 2:6    teams d_enemy=1.02 mines_near=1.16  OK
    al_72  2:1x6  teams d_enemy=1.27 mines_near=1.20  OK
    al_72  2:3,2,1 teams d_enemy=1.20 mines_near=1.06  OK
    al_72  2:6    teams d_enemy=1.03 mines_near=1.02  OK
  python -m mapgen.validate ../output/s2 --generated     -> V1-V8 PASS 19/19
  python -m mapgen.validate ../reference/maps           -> V8 PASS 105/105 (maps with teams)
  free-for-all regression: 3/3 M 4p seeds pass metrics --check
  tools/vcmi_load.py al_72_2_6, al_108_2_3_2_1          -> loaded, errors []
  bad input: "2..3 for size 36 with underground"; "bad --allies value '3,a'" (exit 2)
  ```
- **Outcome:** WORKED
- **Learned:**
  - The zone ring holds 8 players from M upward; S is limited by town and gate room. S3's
    geography rework may raise the S cap; the references reach 8 there.
  - Per-team balance comes almost for free from per-player balance on the ring.
- **Pruned:** S2 DONE; STATE criterion "player count up to 8 on every size" now reads M+ (S pending S3).


### H6 — ATTEMPT — S3 geography (sea, caves, patches, rivers, organic zones)
- **When:** 2026-12-04
- **Step / branch:** S3 / main
- **Hypothesis / intent:** reference targets from the design_gap cache:
  - surface water median 0.23–0.24 (p90 0.50; 239/349 maps above 10%);
  - underground rock median 0.58;
  - rivers median 0.019–0.022 of land;
  - terrain patches 2.5–4.1 per 1000 land tiles;
  - land masses median 1–2.

  A new `mapgen/geography.py` provides:
  - **sea** at the map edge and along zone borders (zone cores and corridors kept);
  - **caves**: rock outside a noisy core per underground zone, with corridors dug to the core;
  - **patches**: one secondary-terrain blob per ~350 zone tiles;
  - **rivers** from a zone's border to its water, never on border tiles, so walls stay closed.

  Also a low-frequency noise octave plus enclave removal for organic zone outlines, and river
  sprites learned like the roads (`tiles.json` "river": 64 keys). The default water becomes 0.22.
- **Action:**
  - New `mapgen/geography.py` (add_sea, carve_caves, add_patches, add_rivers, terrain_weights).
  - `generate.py`:
    - `shape_zones` gets a low-frequency octave plus `drop_enclaves`;
    - the pipeline calls GEO;
    - `add_lakes` removed (dead);
    - rivers written to tile bytes 2/3 and flags 2/3;
    - wall-hole checks skip water and rock (water borders are walls; before this they would
      have been turned to rock);
    - the defaults DEFAULT_WATER 0.22, MAX_WATER 0.45, DEFAULT_UG_ROCK 0.55, RIVER_SHARE 0.02;
    - water scaled by room per player (S*S/P < 600).
  - `tiles.py`: river sprite learning plus `paint_rivers`. `tiles.json` rebuilt; fine, coarse
    and road tables are byte-identical.
  - Tuning in two rounds:
    - patches: 1 per 350 tiles, then 450, then area/650 with random rounding, size 25–70;
    - caves: two noise octaves.
- **Check:**
  ```
  matrix (10 configs x 2 seeds, S..XL, +-underground, ffa + allied 2:6 / 2:1x6 / 2:3,2,1):
    all generated; validate --generated 22/22 V1-V8 PASS
    metrics --check: 18/18 OK after the S cap fix (S 4p failed: see below)
    design_gap geography features, 18 maps: water_share, river_share, ug_rock (8 ug maps),
      land_masses: 0 out of band. terr_window 6 above / terr_patches 3 above before the patch retune;
      after it: M/L/XL in band, S 1 of 3 above on each
    vcmi_load: S3ug, M8 allied, L8ug allied, XL6ug -> loaded, errors []
    river tiles e.g. 81 on M 8p
  S 4p: fails balance (fairness d_wood/d_ore, visitable density) with water 0.22, with water
    scaled down, AND before S3 (output/s2/cap_36_4: fairness d_gold 4.18, progression inverted).
  ```
- **Outcome:** WORKED
- **Learned:**
  - **H5 was wrong about S holding 4 players.** Its probe read only the last output line,
    but `generate` prints its warning before the JSON. Cap S = 3, as before S2. Always check
    generated maps with `metrics --check`, not the generator's printout.
  - Water placed at edges and borders gives continents with coasts. Land masses stay 1
    (refs median 1–2), so no boats are needed.
  - On S maps, 5 zones with their own terrains already saturate terrain variety.
- **Pruned:**
  - STATE: player-count line set to S 3.
  - README: `--players`, `--water`.
  - S3 DONE.


### H7 — ATTEMPT — S4 connected 4-way road network
- **When:** 2026-12-04
- **Step / branch:** S4 / main
- **Hypothesis / intent:** the disjointed roads have three causes:
  1. `bfs_path` takes 8-direction steps, and road sprites only join N/E/S/W, so every diagonal
     step is drawn as a gap;
  2. a passage road stops short of the guard on each side;
  3. zones without a town get no roads at all.

  The fix is a 4-connected Dijkstra road router that prefers existing roads, so routes
  merge into one network. It routes hub A → hub B through each passage, including the guard
  tile. Every zone hub joins, and each zone gets one road type from the reference mix.
  Expect road_ends to fall from about 10 to about 2–4 per 100 road tiles.
- **Action:** `generate.py`:
  - `road_route`: 4-connected Dijkstra; road cost 1, land 3, river 6; can pass through a
    passage's guard and mouth.
  - Every passage road goes hub to hub.
  - `bfs_path` removed (dead).
  - Road type per zone drawn from the reference mix (measured on 60 refs: dirt 22,508,
    gravel 6,628, cobble 5,785 tiles, with no town-proximity effect).
  - Mine spurs only to a town's wood/ore, and skipped when a road is within 3 tiles.
  - `prune_road_ends`.
  - Four iterations on how many passages carry roads (output/s4b..s4e):
    - all passages: road_ends 2.1–4.2 (in band), but road_link 1.0 and road_frag about 3
      (one network; refs keep regional nets);
    - P=0.5 and P=0.6 random passages: mixed;
    - **regional nets of at most 3 zones** (random order, no loops, ROAD_NET_ZONES=3): road_link
      0.17–0.75 and road_frag 12–29, both in band;
    - pruning leaves that do not end at a town/mine/gate: no change, because every remaining
      end is at a town or mine.
- **Check:** `output/s4e` (8 maps: S2, M4, L8 ug allied 2:3,2,1, XL6; 2 seeds each)
  ```
  validate --generated 8/8; metrics --check 8/8 OK
  road_ends 5.4 4.97 2.8 4.3 8.8 8.0 4.7 5.2  (bands p90: L 3.97, XL 5.3/5.7, S 6.5, M 5.5)
  road_link 0.18 0.17 0.23 0.23 0.75 0.60 0.38 0.33 (all in band)
  road_frag 17 18 12 14 29 23 16 13 (all in band); road_share in band
  S map dead-end audit (36_2_1): 6 ends, all next to a town (4) or mine (2)
  design_gap out of band per map: 7-10 (limit 4); classifier 0.844
  remaining: obst_cluster 8/8, mix_* 8/8, open_share 7/8, road_ends 4/8
  ```
- **Outcome:** PARTIAL
  - The disjointed roads are fixed: no diagonal gaps, no stubs at passages, and regional
    nets as in the references.
  - road_ends is in band on M and XL but above it on S and L. The remaining ends are
    legitimate (roads stop at towns and mines), and the references have more road tiles per end.
- **Learned:**
  - Hand-made maps do not join every town: regional nets of about 3 zones match them.
  - A town at the end of a regional tree is a dead end in the metric, which refs avoid by
    running roads *past* towns. Possible follow-up if S8 needs it: route a regional net
    through the town hub instead of ending there.
- **Pruned:** S4 DONE (PARTIAL noted); STATE next = S5.


### H8 — ATTEMPT — S5 obstacle families and clumps
- **When:** 2026-12-04
- **Step / branch:** S5 / main
- **Hypothesis / intent:**
  - Obstacles are scattered because each tile picks a random template.
  - **Walls:** prefer the obstacle family (object id) already used within 3 tiles, with
    p = 0.85, so ridges and forest belts form.
  - **Interior:** fill with clumps (seed tile, one family, 3–10 obstacles grown outward).
  - Raise the fill target so open land approaches the reference median (0.30); ours is 0.44.
  - Expect obst_cluster to rise from about 0.5 into the 0.65–0.88 band.
- **Action:** `generate.py`:
  - `families_for`, `nearby_family`, `pick_family`, `try_family`.
  - Walls keep the neighbouring family with p 0.85, then 0.7, then **0.55**.
  - Interior clumps of 3–10, then 2–7, then **2–6** obstacles, keeping the nearby family with
    p 0.7, then 0.4, then **0.3** (three tuning rounds: output/s5a, s5b, s5c).
  - Two balance fixes the denser obstacles exposed:
    - **every start zone gets exactly one road passage** (to its lowest-id neighbour); the
      random regional nets (S4) only use passages that do not touch a start zone;
    - treasure-zone **gold mines go 2–8 tiles from the hub** (was 3–14).
- **Check:**
  ```
  obst_cluster (refs p10-p90 ~0.65-0.89):
    round 1: 0.895-0.928 (4/4 above band); round 2: 0.85-0.88 (1/8 above); round 3: 0.78-0.87 (8/8 in band)
  open_share: 0.44 before -> 0.31-0.34 (8/8 in band; refs p50 ~0.30)
  balance before the road/gold fixes: L 8p ug allied 2:3,2,1 failed seeds 2 and 5 of 5 (d_town/d_ore
    fairness); 16 variants did not fix seed 2 -> after the start-road fix seeds 2, 3 pass
  output/s5d (15 maps: M4, L8ug allied, S2, XL6, M8 allied 2:6; 3 seeds): metrics 13/15 OK; the 2 misses
    were M 8p d_gold 3.09 / 2.75 -> after the gold fix M 8p seeds 1-4 all pass (attempts 5, 5, 6, 5)
  design_gap out of band per map: 5-9 (S4: 7-10); obst_cluster and open_share no longer out on any map
  remaining: mix_dwelling 15, mix_bank 15, mix_pickup 14, mix_utility 14, mix_transport 12,
    mix_town 9, road_ends 8, mix_mine 8, terr_window 5, mix_quest 3
  ```
- **Outcome:** WORKED
- **Learned:**
  - Clustering is very sensitive to the "keep the neighbour family" probability. The refs
    sit around 0.80, which a moderate stickiness reproduces.
  - Random road choices near the starts become a fairness problem once movement costs are
    uneven: road access must be equal per player.
  - M 8p allied still needs about 5 variants to pass; a candidate for S8 attention.
- **Pruned:** S5 DONE; STATE next = S6.


### H9 — ATTEMPT — S6 object mix learned from references
- **When:** 2026-12-04
- **Step / branch:** S6 / main
- **Hypothesis / intent:**
  - A new `mapgen/objmix.py` holds the categories (shared with design_gap) and per-type
    counts over 334 refs: dwelling 20,992, bank 19,963, utility 80,544, transport 11,058,
    quest 12,357.
  - Per zone, the visitable budget is land × 9.2/100 (ref median visitable density), split by
    the ref median shares: utility 0.22, dwelling 0.035, bank 0.028. Pickups are capped at 0.56.
  - Dwellings and banks go only in non-start zones (their levels are unknown, so start zones stay fair).
  - Two-way monolith pairs link treasure zones (transport ~0.02).
  - Expect mix_* to come into band and the classifier to fall towards ≤ 0.75.
- **Action:**
  - `mapgen/objmix.py` (categories, NOT_GENERATED, build/choices); `data/object_mix.json`.
  - `design_gap` now imports the categories from it.
  - `generate.py`:
    - per-zone visitable budget split by MIX_SHARE (utility 0.22, then **0.20**; dwelling and
      bank × 1.6, in non-start zones only);
    - pickup cap; `mix_body` (shrine spell 255, witch hut mask `bfefff1f`, bank guards_preset -1);
    - `place_monoliths`;
    - the old fixed UTILITY list removed.
  - Bugs fixed on the way:
    - `remove_object` leaves `None` in `w.objects`, which crashed the `connect_everything`
      loops (now skipped);
    - **`generate()` raised the last variant's GenError and discarded earlier valid variants**
      (a pre-existing bug). It now keeps the variant with the fewest violations.
- **Check:** `bash output/run_matrix.sh output/s6b 1` (12 configs, seed 1; log `output/s6b.log`)
  ```
  first try (3 maps): L6ug 3 out, S2 3 out, M4 1 out  (before S6: 5-9 out)
  matrix: generated 11/12 (S 3p ug: "no room for a town in zone 4" -> the generate() bug above;
          after the fix it delivers a valid map with a balance warning)
  validate --generated 11/11; metrics --check 11/11 OK; allied --teams 3/3 OK
  design_gap: 10/11 maps <= 4 out-of-band (limit = median reference map)
  out of band per map: 1-4 (one map 5); remaining: mix_transport 6, mix_town 5, road_ends 3,
          mix_quest 3, mix_mine 3, terr_window 3, mix_pickup/dwelling/bank 1 each
  classifier (balanced LOO 5-NN, 11 vs 11 refs x20): 0.566   (baseline 0.871; gate <= 0.75)
  S 3p underground seeds 1-4: 2 deliver with balance warnings (progression / d_gold); S 2p ug fine
  ```
- **Outcome:** WORKED (the representativeness gates pass on the dev matrix)
- **Learned:**
  - The object mix was the main thing giving our maps away: the classifier fell from 0.87 to 0.57.
  - S with 3 players and underground is the tightest configuration and warns on about half
    the seeds (the CLI exits 3). Known limitation.
- **Pruned:** S6 DONE.



### H10 — ATTEMPT — S7 scenario layer
- **When:** 2026-12-04
- **Step / branch:** S7 / main
- **Hypothesis / intent:** reference distributions (design_gap cache, 349 maps):
  - victory: default 225, capture town 36, artifact 14, defeat hero 14, defeat monster 14,
    grail 13, ...;
  - loss: default 297, time limit 28, lose hero 19, lose town 5;
  - events: median 2 (18% none);
  - rumors: 79% none;
  - description length: p10/p50/p90 = 108/218/295 characters.

  A new `mapgen/scenario.py` fills in:
  - a name and a 3–4 sentence story from phrase lists seeded by the map's towns, terrain,
    sea, underground and teams;
  - victory 12% "capture the central castle", 6% "defeat the centre's strongest guard",
    otherwise default (standard victory always allowed);
  - loss 8% time limit;
  - an intro event for the humans;
  - an "AI bonus" event in allied games (a pattern seen in references, e.g. Carpe Jugulum);
  - rumors on 30% of maps.
- **Action:**
  - `mapgen/scenario.py` (`apply`, `map_name`, `central_targets`, `_event`).
  - `generate_once` calls it after `build_map`; the description ends with `[mapgen seed N]`;
    `info["scenario"]` reports the choices.
- **Check:** `output/s7` (8 maps, M 2:3,3 allied, seeds 1-8)
  ```
  names: "The Sundered Tides", "The Emerald Coast", "Alliance of the Drowned Archipelago", ...
  victory: -1 x6, 7 (defeat guard, pos 42,41,0) x1, 6 (capture castle, pos 36,36,0) x1; loss: time 280 days x1
  events: Intro + AI bonus on all; rumors on 2/8; description 211-293 chars (refs p10-p90 108-295)
  validate --generated 8/8; h3m.check round-trip 8/8 HotA9; vcmi_load a_1, a_2 (victory 7 + time limit),
    a_5 (victory 6): loaded, errors []
  balance warnings on 2/8 (M with 8 players)
  ```
- **Outcome:** WORKED
- **Learned:** VCMI accepts capture-town and defeat-monster victories at our object positions,
  plus timed events built from scratch with the subrev-9 event fields.
- **Pruned:** S7 DONE; next S8 verify on untuned seeds.


### H11 — VERIFY — scenario-design on untuned seeds
- **When:** 2026-12-04
- **Step / branch:** S8 / main
- **Hypothesis / intent:** every STATE success criterion holds on seeds never used in
  tuning (101, 202) over the 12-config matrix (S–XL, ± underground, free-for-all and allied
  2:6 / 2:1,1,1,1 / 2:3,2,1 / 2:1,1,1,1,1,1). No tuning against these seeds: a miss is
  recorded, not fixed.
- **Action:** none on the generator (no tuning). Two cosmetic scenario changes before the
  samples: the text RNG is seeded by all settings, not only the seed (same-seed samples had
  repeated names), and the name word lists were widened. Map structure is unchanged.
- **Check:** `bash tools/run_matrix.sh ../output/s8 101 202` (log `output/s8.log`), then the
  must-not-break checks and 6 samples (seed 7) in `samples/`.
  ```
  matrix 24 maps: generated 24/24; validate --generated 24/24; metrics --check 23/24
    (FAIL m_72_8_allies26_s101: fairness d_ore 2.91 > 2.6); allied --teams 7/8 (same map)
  design_gap --check: 22/24 maps <= 4 out-of-band (both misses: M 8 players, 6-7 out:
    mix_town, mix_mine, road_ends ...)
  classifier (balanced LOO 5-NN, 24 vs 24 size-matched refs x20): 0.692   (gate <= 0.75; baseline 0.871)
  vcmi_load 24/24 loaded, errors []
  python -m h3m.check ../reference/maps -> TOTAL pass 334/334; git status reference: clean
  free-for-all without --allies still generates (8 of the 12 configs)
  samples (seed 7, 6 maps): validate 6/6, metrics --check 6/6 (+ --teams 3/3), design_gap 6/6,
    classifier 0.517, vcmi_load 6/6 errors []
  ```
- **Outcome:** PASSED, with known limitations:
  - M (72) with 8 players: both design-gate misses and the one balance miss. Advise L or larger
    for 8 players (README).
  - S with 3 players and underground warns on about half the seeds (H9).
  - road_ends stays above the band on some S and L maps; the remaining ends are at towns and mines.
- **Learned:** the gates hold on untuned seeds; the design gap moved from 0/6 to 22/24 and the
  classifier from 0.87 to 0.69.
- **Pruned:** S8 DONE; STATE phase FOLD-IN.

### FOLDIN — scenario-design
- **When:** 2026-12-04
- **Documented:** `codebase/README.md`: intro, "What a generated map looks like" rewritten for
  the scenario features (geography, road networks, obstacle families, object mix, scenario
  text, allied games, 8-player advice), new sections "How hand-made does it look?" and
  "Samples", `--teams`, V1-V8, `run_matrix.sh`, Layout rows for geography/objmix/scenario and
  the new data files. Module docstrings on geography, objmix, scenario, design_gap.
  `samples/` replaced with 6 new maps, minimaps (L0 and L1) and one `.h3t`.
- **Removed:** unused `tiles` import (and its `__all__` entry) in `mapgen/geography.py`.
  Removed during the work and confirmed gone: `add_lakes`, `bfs_path`, `PASSAGE_ROAD_P`, the
  fixed UTILITY list. `bfs_to_tree` is kept (still used to keep visitable objects reachable).
  No branches were opened, so there is no closed-branch code; no git branches.
- **Final checks:**
  ```
  after the removal, regenerated S_2p_cove_vs_factory and L_allied_2v6_underground (seed 7):
    decompressed content identical to samples/ (only the gzip timestamp differs)
  python -m h3m.check ../reference/maps -> TOTAL pass 334/334
  ```
- **Open for the user:** M2 (`.h3t` in the HotA template editor, low priority) and M5 (judge
  and play the samples), carried into the new live STATE.

