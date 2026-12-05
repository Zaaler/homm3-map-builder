# History

> Append-only. Newest entry at the bottom. Never delete an entry; if a later
> discovery shows it was wrong, add `INVALIDATED by H<id>` (or `SUPERSEDED by H<id>`)
> to its header line.
>
> Entry types: `ATTEMPT` · `DISCOVERY` · `BRANCH-OPENED` · `BRANCH-CLOSED` ·
> `REFORMULATE` · `VERIFY` · `FOLDIN`.
> Use `templates/history-entry.md`. IDs are sequential: H1, H2, ...

---

_No entries yet._

### H1 — DISCOVERY — the user's render judgement, measured
- **When:** 2026-12-04
- **Step / branch:** FORMULATE / main
- **Hypothesis / intent:** the three problems the user saw (roads short of entrances, guards not
  with the treasure, novice terrain) are measurable from the map files.
- **Action:** new `codebase/tools/placement_check.py`; read the road and guard code in
  `mapgen/generate.py`.
- **Check:** `python tools/placement_check.py ../samples --refs 150`
  ```
  (median)            ent_road_town ent_road_mine pick_cluster pick_guard_near pick_behind_guard guard_useless
  refs (150)          1.00          0.42          0.74         0.42            0.40              0.46
  ours (6 samples)    0.00          0.00          0.57         0.34            0.36              0.58
  refs p10-p90        0.71-1.00     0.00-0.89     0.48-0.88    0.25-0.64       0.19-0.67         0.20-0.75
  ```
- **Outcome:** WORKED
- **Learned:** roads end on the tile in front of every entrance and never on the entrance
  itself (the road tree targets the approach tile y+1); mine spurs are skipped when any road
  is within 3 tiles. `guard_object` puts the guard beside the approach tile, which blocks
  nothing for pickups visitable from several sides; treasure is single items scattered with
  `place_near`, so piles are rarer than on hand-made maps. Terrain needs a learned model (user).
- **Pruned:** nothing (new feature).

### H2 — DECISION — roads go to wood and ore mines, not every mine
- **When:** 2026-12-04
- **Step / branch:** FORMULATE / main
- **Hypothesis / intent:** user: "The roads to mines are mostly just for wood and ore not
  every mine." Checked on the references before changing the plan.
- **Action:** probe by mine resource (scratch script) over all 334 `reference/maps`; then
  `placement_check.ent_road_mine` restricted to sawmills and ore pits (mine subid 0 and 2).
- **Check:** probe, then `python tools/placement_check.py ../samples --refs 150`
  ```
  road at/in front of entrance:  refs wood 0.36  ore 0.37 | mercury, sulfur, crystal, gems, gold 0.14-0.16
                                 ours wood 0.76  ore 0.81 | others 0.02-0.07 (spurs already wood/ore only)
  ent_road_mine (wood/ore, road ON the entrance, among those with a road within 4):
                                 refs p10/p50/p90 0.00/0.62/1.00   ours 0.00
  ```
- **Outcome:** WORKED (the user is right; the generator already limits spurs to wood/ore)
- **Learned:** the mine bug is only the missing entrance tile on wood/ore spurs, not missing roads.
- **Pruned:** STATE criterion and PLAN S2 now cover wood/ore only; no new roads to other mines.

### H3 — DECISION — rule fixes only for now
- **When:** 2026-12-04
- **Decision (user):** option 2: do S1-S3 (rules) now; hold the diffusion model (S4-S6) and the
  PyTorch download.
- **Pruned:** S4-S6 BLOCKED (held by the user); STATE phase EXECUTE.

### H4 — ATTEMPT — S1 placement metrics in the dev loop
- **When:** 2026-12-04
- **Step / branch:** S1 / main
- **Hypothesis / intent:** the dev loop shows the placement features next to the reference bands.
- **Action:** `tools/realism_dev.sh` runs `placement_check.py <out> --refs 80` at the end.
- **Check:** `bash tools/realism_dev.sh ../output/ltp/base 1` (baseline, generator at 46883be)
  ```
  ours: ent_road_town 0.00  ent_road_mine 0.00  pick_cluster 0.58  pick_guard_near 0.34
        pick_behind_guard 0.40  guard_useless 0.60      (balance 6/6, gate 6/6, classifier 0.512)
  ```
- **Outcome:** WORKED
- **Pruned:** S1 DONE.

### H5 — ATTEMPT — S2 roads into entrances
- **When:** 2026-12-04
- **Step / branch:** S2 / main
- **Hypothesis / intent:** drawing the road onto the entrance tile when it reaches the tile in
  front closes the one-tile gap; joining a sawmill/ore pit to a road passing within 3 tiles
  (instead of skipping it) connects the remaining ones.
- **Action:** `generate.py`: new `road_into_entrances` (towns, sawmills, ore pits: road copied
  from the front tile onto the visit tile), called in `connect_everything` after the mine spurs;
  the spur is skipped only when the road already passes the entrance.
- **Check:** `bash tools/realism_dev.sh ../output/ltp/s2a 1`, render crops of M 4p entrances
  ```
  ent_road_town 1.00  ent_road_mine 1.00 (band 0.00-1.00)   balance 6/6, gate 6/6, classifier 0.525
  renders: dirt road runs under each castle gate
  ```
- **Outcome:** WORKED
- **Pruned:** S2 DONE.

### H6 — ATTEMPT — S3 guarded treasure piles in walled nooks
- **When:** 2026-12-04
- **Step / branch:** S3 / main
- **Hypothesis / intent:** a guard only guards pickups (visitable from every side) when every
  tile next to them is in its 3x3 zone of control or blocked; building that shape on purpose
  gives hand-made guarded piles.
- **Action:** `generate.py`: `place_pile` / `_pile_site` (PILE_SLOTS, PILE_FRONT, PILE_WALL):
  guard tile g, 2-4 pickups on the 5 tiles behind and beside it, the 11-tile U around them
  marked as zone border (filled by the existing wall pass), the 3 front tiles reserved; sites
  that lean on existing walls (water, rock, zone border) score better. `populate`: each
  valuable item (>= 2000, x1.5 in start zones) becomes a pile topped up with 1-3 cheap pickups,
  guarded by value x zone strength; fallback to the old single item + `guard_object` when no
  nook fits; cheap pickups are placed in groups of 1-3. First run: V6 warned on 10/12 maps, an
  item on the second tile of a 2-tile monster template; fixed by skipping slots the guard covers.
- **Check:** `bash tools/realism_dev.sh ../output/ltp/s3b 1 2` (12 maps), validate, vcmi_load
  ```
  (median, refs in brackets)  pick_cluster 0.73 (0.74)  pick_guard_near 0.46 (0.42)
    pick_behind_guard 0.50 (0.38)  guard_useless 0.30 (0.42)   all inside p10-p90 on 12/12
  ent_road_town 1.00  ent_road_mine 1.00
  balance 12/12; design gate 12/12; classifier 0.554; validate 12/12 (V6 PASS 12); vcmi 12/12 errors []
  S 3p underground seeds 1-6: balance 1/6 (same as before this feature: known limitation)
  ```
- **Outcome:** WORKED
- **Learned:** monster templates can cover the tile left of the monster as well.
- **Pruned:** S3 DONE.

### H7 — DECISION — resume the diffusion track with random-map pretraining
- **When:** 2026-12-05
- **Step / branch:** S4, S5 / main
- **Decision (user):** begin the diffusion model (H3 hold lifted), PyTorch with CUDA installed.
  New data plan from the user: train on categorical layers parsed from maps, generate in stages
  (layout, then objects, then rule repair), pretrain on tens of thousands of VCMI random maps and
  fine-tune on the classic maps with a source label for classifier-free guidance. Done so far
  (side session, commits 0668f4e, c772cdc): headless VCMI RMG (`tools/vcmi_rmg.py`), 49,991
  random maps + 334 classic encoded with one vocabulary (`docs/rmg_dataset.md`).
  First model: stage 1 (layout: terrain, road, river, obstacle); the user skipped the
  layout-vs-joint question, so this follows their staged plan.
- **Pruned:** S4, S5 reformulated in PLAN.md (S4 data, S5 pretrain + fine-tune); S6 unchanged.
- **Discovery:** VCMI RMG maps are not reproducible from the seed (docs/rmg_dataset.md);
  the kept `.vmap` files are the record.
