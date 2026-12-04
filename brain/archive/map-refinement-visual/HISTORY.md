# History

> Append-only. Newest entry at the bottom. Never delete an entry; if a later
> discovery shows it was wrong, add `INVALIDATED by H<id>` (or `SUPERSEDED by H<id>`)
> to its header line.
>
> Entry types: `ATTEMPT` · `DISCOVERY` · `BRANCH-OPENED` · `BRANCH-CLOSED` ·
> `REFORMULATE` · `VERIFY` · `FOLDIN`.
> Use `templates/history-entry.md`. IDs are sequential: H1, H2, ...
> Previous features' history: `archive/hota-mapgen/HISTORY.md` (H1–H13), `archive/scenario-design/HISTORY.md` (H1–H11).

---

### H1 — DISCOVERY — sprite renders show realism gaps the scenario-design gates missed
- **When:** 2026-12-04
- **Step / branch:** FORMULATE / main
- **Hypothesis / intent:** the coloured-dot minimaps hide what a player sees; render with the
  game's sprites and compare with a hand-made map of the same size.
- **Action:** new `codebase/tools/render_map.py` (DEF decoder; sprites from H3sprite/H3ab_spr.lod
  and the VCMI HotA mod zips, read-only; commit 69b62b4). Rendered
  `samples/XL_allied_2v3-2-1_underground.h3m` and the reference "2 Friends" (XL, underground).
- **Check:** `python tools/render_map.py <map> --out ../output/render/...` (0 missing sprites)
- **Outcome:** WORKED
- **Learned:**
  - Ours: obstacles that do not belong on the terrain (palms, swamp trees, dunes, lava pools,
    waterfalls on snow); hundreds of small mixed obstacles ("confetti") instead of a few large
    ranges with open ground; straight road runs and coastlines parallel to the map edge.
  - Cause of the wrong-terrain obstacles: `obstacles_for` accepted a sprite if it had *ever* been
    placed on the terrain in a reference and weighted it by its *total* use. Palms
    (`avlplm30.def`) have 1094 sand and 781 swamp placements but 25 on snow, and got their full
    weight on snow.
  - Cause of the straight coasts: `geography.add_sea` scores tiles with a linear distance to the
    map edge.
  - None of the 24 design_gap features measures sprite-terrain fit, obstacle size, local sprite
    variety or straightness, so the maps passed.
- **Pruned:** nothing (new feature).


### H2 — ATTEMPT — S1 realism metrics in design_gap
- **When:** 2026-12-04
- **Step / branch:** S1 / main
- **Hypothesis / intent:** the H1 problems are measurable from the map file; references and
  our samples will separate on them.
- **Action:** `tools/design_gap.py`: `realism()` adds obst_native, obst_big, obst_variety,
  obst_range, coast_straight, road_straight (and, after H5, river_straight); all gated and used
  by the classifier. `build_native()` learns `mapgen/data/obstacle_terrain.json` (983 sprites:
  terrain under most of each sprite's blocked tiles, over all 349 references). Rebuilt
  `design_ref.json` (~2 min).
- **Check:** `python tools/design_gap.py ../samples/*.h3m`
  ```
  refs p10/p50/p90: obst_native 0.648/0.843/0.947  obst_big 0.065/0.181/0.331
                    coast_straight 0.000/0.063/0.181  road_straight 0.000/0.140/0.377
  old samples:      obst_native 0.12-0.18 (all OUT)  obst_big 0.05-0.06 (4/6 OUT)
                    coast_straight 0.18-0.29 (5/6 OUT)  road_straight 0.21-0.57 (4/6 OUT)
  ```
- **Outcome:** WORKED (references and samples separate on four features)
- **Learned:** obst_variety does not separate as expected (ours is *lower*, because many small
  pieces of one family per window); kept as a guard. With 30 features the median reference map
  has 5 features out of band, so the gate limit moves from 4 to 5.
- **Pruned:** S1 DONE.

### H3 — ATTEMPT — S2 terrain-native obstacles
- **When:** 2026-12-04
- **Step / branch:** S2 / main
- **Hypothesis / intent:** weighting each sprite by its placements *on this terrain* fixes the
  wrong-terrain obstacles.
- **Action:** `generate.py` `obstacles_for`: weight = reference placements on this terrain;
  sprites under NATIVE_FLOOR (5%) of their placements there are excluded; `obstacle_fits` checks
  the terrain under most of the sprite. First version used the 15% "native" rule as a hard
  cutoff: obst_native 1.00 (above the band: hand-made maps keep ~15% off-terrain sprites), so it
  became proportional sampling with the 5% floor.
- **Check:** `bash tools/realism_dev.sh ../output/mrv/d1 1` (6 configs)
  ```
  obst_native 0.805-0.907, 6/6 in band (was 0.12-0.18); balance 6/6
  ```
- **Outcome:** WORKED
- **Learned:** palms on snow came from `uses` (all terrains) being the weight.
- **Pruned:** S2 DONE.

### H4 — ATTEMPT — S3 ranges, not confetti
- **When:** 2026-12-04
- **Step / branch:** S3 / main
- **Hypothesis / intent:** a size bias in sprite choice gives the reference share of big sprites.
- **Action:** size bias (SIZE_BIAS 1, 2, 3): obst_big stayed 0.04 regardless. Instrumented
  `obstacle_fits` (scratch script): on M 4p seed 1 only 7 big sprites were placed; most big tries
  were on zone walls, which are mostly coast since scenario-design S3, so they hit water.
  New `place_ranges`: before walls and clumps, chains of 2-5 big (>= 8 tiles) native sprites,
  same object family 70% of the time, walking in a slowly turning direction, until BIG_SHARE
  (0.22, then 0.20) of the expected obstacle tiles are big.
- **Check:** M 4p seed 1, then the dev loop
  ```
  bias 2.0 / 3.0: obst_big 0.044 / 0.042 (OUT)
  place_ranges:   obst_big 0.251 (band 0.061-0.265), obst_range 2.42, open_share 0.321, balance OK
  ```
- **Outcome:** WORKED
- **Learned:** placement opportunity, not choice, limited big sprites.
- **Pruned:** S3 DONE (SIZE_BIAS kept at 1.0 for wall/clump choice).

### H5 — ATTEMPT — S4 natural coastlines, roads and rivers
- **When:** 2026-12-04
- **Step / branch:** S4 / main
- **Hypothesis / intent:** coast and road straightness come from smooth fields and
  shortest paths; noise and a straight-run cost fix them.
- **Action:**
  - `value_noise`: smoothstep instead of bilinear interpolation (bilinear thresholds give
    straight segments along the grid lines; affects every noise user).
  - `geography.add_sea`: edge distance warped by noise (COAST_WARP 0.07) + fine noise;
    `roughen_coast` (5 passes of shoreline erosion/accretion, zone cores and corridors kept).
  - `road_route`: smooth cost noise (ROAD_WANDER 3, cell 4) and the search state carries the
    current straight run; tile k past RUN_FREE costs k x RUN_PENALTY x min(1, 72/size)
    (RUN_FREE 5, XL+: size // 24). Flat penalties were bimodal on XL (0.05 <-> 0.53).
  - Renders showed rivers running straight along zone walls: `geography.meander_path` (noise,
    straight-run penalty, cost next to borders) replaces the BFS; new feature river_straight;
    cache rebuilt.
- **Check:** `bash tools/realism_dev.sh ../output/mrv/d10 1 2` (12 maps)
  ```
  balance 12/12; design gate 12/12 (<= 5 out); classifier 0.569
  realism out of band: obst_native 0, obst_big 0, obst_variety 0, obst_range 0,
                       coast_straight 1, road_straight 0, river_straight 1   (of 12)
  ```
- **Outcome:** WORKED
- **Learned:** large-scale coast shape still follows zone borders (blocky bays on XL renders);
  the tile-level metrics are in band, so this is left as a known limitation.
- **Pruned:** S4 DONE.

### H6 — VERIFY — map-refinement-visual on untuned seeds 303/404
- **When:** 2026-12-04
- **Step / branch:** S5 / main
- **Hypothesis / intent:** every STATE success criterion holds on seeds 303/404 over the
  12-config matrix; no tuning against these seeds.
- **Check:** `bash tools/run_matrix.sh ../output/mrv_verify 303 404` (log `output/mrv_verify.log`)
  ```
  validate 24/24; metrics --check 23/24 (FAIL m_36_3_underground_s404: guard progression)
  design gate 23/24 (<= 5 out of 30); classifier 0.672
  realism out of band: coast_straight 10/24 (!), obst_range 1, river_straight 1, others 0
  coast_straight: S 0.18-0.27, S underground 0.16-0.27 (band p90 0.015), L underground
    0.10-0.16 (band p90 0.095); M/L/XL without underground mostly in band
  h3m.check 334/334; git status reference clean
  ```
- **Outcome:** FAILED (coast_straight in band on 14/24 = 58% < 80%); S4 reopened
- **Learned:** the dev seeds hid it. Two causes, seen in the water masks: 1-tile roughening
  bumps are erased by `smooth_terrain` (the tile set cannot draw them), and 1-tile-wide water
  strips along the map edge make perfectly straight coasts. Seeds 303/404 are no longer
  untuned; the re-verify uses 505/606.
- **Pruned:** PLAN S4 back to IN-PROGRESS, then DONE after H7.

### H7 — ATTEMPT — S4 coasts: 2x2 roughening and no thin water strips
- **When:** 2026-12-04
- **Step / branch:** S4 / main
- **Hypothesis / intent:** roughening in 2x2 blocks survives smoothing; removing water
  narrower than 3 tiles removes the straight edge slivers.
- **Action:** `geography.roughen_coast` flips 2x2 blocks (COAST_ROUGH 0.18 / 0.14 per shore
  tile and pass); new `geography.open_water` (3x3 morphological opening, outside the map counts
  as water) runs before it.
- **Check:** 5 configs x seeds 1, 2 (`output/mrv/c5`)
  ```
  coast_straight: L ug 0.054-0.088, XL ug 0.061-0.070, S 0.000-0.054, M 0.094-0.127 (all in band)
                  S 3p ug 0.115-0.133 (band p90 0.015: OUT)
  balance 8/10 (both misses S 3p underground: guard progression, the known limitation)
  ```
- **Outcome:** WORKED (except S 3p underground, whose references have almost no straight coast)
- **Learned:** S 3p underground stays the weakest configuration (balance and coast).
- **Pruned:** S4 DONE again.

### H8 — VERIFY — map-refinement-visual on fresh seeds 505/606
- **When:** 2026-12-04
- **Step / branch:** S5 / main
- **Hypothesis / intent:** every STATE success criterion holds on seeds 505/606 (never looked
  at) over the 12-config matrix.
- **Check:** `bash tools/run_matrix.sh ../output/mrv_verify2 505 606` (log `output/mrv_verify2.log`)
  ```
  validate 24/24
  design gate 22/24 (<= 5 of 30 out)            [>= 90%: PASS]
  classifier 0.649                               [<= 0.75: PASS]
  realism out of band (of 24): obst_native 0, obst_big 0, obst_variety 0, obst_range 2,
    coast_straight 2, road_straight 2, river_straight 3   [each >= 80% in band: PASS]
  metrics --check 21/24                          [>= 90%: MISSED by one map]
    m_36_3_underground_s505/s606: guard progression inverted (near 6432/6552 > far 4450/4310)
    m_72_8_allies26_s505: fairness d_gold 3.34 > 2.5
  samples (seed 7, output/mrv_samples2): validate 6/6, balance 6/6, design gate 6/6,
    classifier 0.508, vcmi_load 6/6 errors []
  h3m.check 334/334; git status reference clean (checked after H5)
  ```
  Regression check, S 3p underground seeds 1-6, committed generator (git worktree of HEAD) vs
  current: old 2/6 pass, new 1/6 pass (within noise; this configuration was already the weakest,
  scenario-design H9/H11). M 8p allied missed balance in scenario-design H11 too (d_ore).
- **Outcome:** PARTIAL. All realism, design and engine criteria pass; balance misses its 90%
  bar by one map, only in the two configurations already documented as weak. Not folded in:
  the user decides whether to accept this or fix S 3p underground balance first.
- **Learned:** metrics' "near" radius (2 days from any start) covers most of a 36x36 map, so on
  S with 3 players the strong passage guards count as "near" and progression inverts. This is
  a balance-design issue on tiny maps, not a visual one.
- **Pruned:** STATE blocker added (decision for the user).

### DECISION — user accepts H8 and asks for fold-in
- **When:** 2026-12-04
- **Decision (user):** "Let's fold in this work. The results are still subpar." The balance
  miss of H8 (21/24, S 3p underground x2, M 8p allied) is accepted as a known limitation.
- **User's judgement of the renders (M6):** terrain construction is "average and novice";
  guarded resource/artifact collocation is mostly absent and monsters are sometimes in the wrong
  place relative to the items; roads stop one tile short of castle and mine entrances. These
  become the next feature, with a learned (diffusion) terrain model as the suggested start.

### FOLDIN — map-refinement-visual
- **When:** 2026-12-04
- **Documented:** `codebase/README.md`: dependency line (Pillow and numpy for render_map),
  31 features with a table of the seven realism features, gate limit 5, H8 numbers on seeds
  505/606 and the known limitations (S 3p underground and M 8p balance, 2x2 coast steps, bays
  along zone borders), samples section now lists the sprite renders, `render_map` and
  `realism_dev` in the command list; a corrupted `render_map` command line removed.
  `codebase/requirements.txt` notes the optional render dependencies.
  `samples/`: the six seed-7 maps from `output/mrv_samples2` (same configurations as before)
  with minimaps and `.render.jpg` sprite renders (1600 px); `.h3t` unchanged.
- **Removed:** nothing left over. Checked: every tuning constant and new function
  (SIZE_BIAS, BIG_SHARE, COAST_ROUGH, COAST_WARP, ROAD_WANDER, RUN_FREE, RIVER_BORDER_COST,
  open_water, roughen_coast, meander_path, _native_table) is used; the H4 instrumentation
  script lived only in the scratchpad; no unused imports in generate, geography, design_gap,
  render_map (AST scan); no debug prints; no branches opened, no git branches.
- **Final checks:** no generator code changed after H8, so the H8 results stand
  (samples validate 6/6, balance 6/6, design gate 6/6, classifier 0.508, vcmi_load 6/6;
  h3m.check 334/334; reference clean).
- **Open for the user:** M2 (`.h3t` in the HotA template editor). M5 and M6 answered in part by
  the user's judgement above; carried into the next feature as its starting problem.
