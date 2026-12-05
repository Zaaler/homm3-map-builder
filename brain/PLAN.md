# Plan

> Steps from `docs/task_v4.md`. Statuses: `TODO` · `IN-PROGRESS` · `BLOCKED` · `DONE` · `DROPPED`.
> Commands run from `codebase/` unless noted. Data and runs live outside OneDrive in
> `C:\Users\ZackA\homm3-data\` (`<D>` below).

## Approach

Reuse the existing codebase (byte-exact `.h3m` codec, learned autotiler `mapgen.tiles`, object
library, validator, metrics, VCMI load check, sprite renderer, headless VCMI RMG) and add the
learned parts: masked (absorbing-state) discrete diffusion over categorical layers, Phase 1 for
terrain/road/river, Phase 2 for objects, a rule-based repair pass before any map is written.

## Phase 0 — parse, write, audit

### P0.0 — Random-map source
- **Status:** DONE (H4: B1 closed unfruitful; source = 49,991 VCMI maps, label "vcmi")
- **Goal:** only 4 HotA random maps exist (H2). Task: branch to automate HotA's RMG; if unfruitful,
  use VCMI's RMG headless (49,991 maps already built), labelled source "vcmi", stated at the top of
  every report.
- **Done when:** B1 closed; the random source recorded in STATE and KNOWLEDGE.

### P0.1 — Reader/writer: HotA 1.8 writer, up-conversion, round-trip
- **Status:** DONE (H6, H8, H12: classic 334/334, random 1000/1000 equal + L1 + L2)
- **Goal:** read every revision; write HotA 1.8 (subrev 9) only; classic maps up-converted on read;
  object-list → `.h3m` writer for generated maps (also turns VCMI `.vmap` into `.h3m`).
- **Files:** `codebase/h3m/` (upconvert), new `codebase/tools/roundtrip_check.py`
- **Done when:** `python tools/roundtrip_check.py --classic --random 1000` shows >= 98% of each set
  equal after canonicalisation and passing the load check; Cove, Factory, Bulwark, Highlands,
  Wasteland each round-trip in at least one map.

### P0.1L — Load-check levels
- **Status:** DONE (H7: L1 + L2; L3 manual)
- **Goal:** L1 strict re-parse; L2 VCMI headless load (test on the 4 genuine HotA random maps
  first; drop L2 if VCMI rejects them); L3 branch B2: script the HotA map editor (B2 closed unfruitful, H4: L3 = manual instruction).
- **Done when:** `python tools/load_check.py <maps>` reports the level reached per map.

### P0.2 — Autotiler
- **Status:** DONE (H10: 74/74 types unchanged + L2)
- **Goal:** sprite variants/flips recomputed from terrain/road/river types (existing `mapgen.tiles`,
  incl. Highlands/Wasteland). Re-tiling a real map keeps types and loads. Fallback: 3x3 lookup.
- **Done when:** `python tools/retile_check.py` on classic + random sample: types unchanged 100%,
  load check >= 98%.

### P0.3 — Object representation
- **Status:** DONE (records in `<D>/ds`; `mapgen/data/template_vocab.json` 2,526 tokens; collisions 20.6% classic / 6.8% VCMI; layer B 3.5%, dropped 0.04%)
- **Goal:** object list per map (level, x, y, class, subclass, template id, owner, guard bucket);
  template-level vocabulary (class, subclass, footprint, entrance, allowed terrains); heroes in a
  separate list; anchor-collision rate measured; second anchor layer for collisions.
- **Done when:** template table built from all maps; every object of every map maps to a template id.

### P0.4 — Zone layer
- **Status:** DONE (H9: zone graph for evaluation/preference; 1/8 sketch for conditioning)
- **Goal:** zone segmentation (free movement, split by obstacles, water, guarded passages) + zone
  graph; checked against random maps with known templates and 20 rendered classic maps.
- **Done when:** zone count vs template zone count reported; fallback (drop zones, use 1/8 sketch)
  decided and recorded.

### P0.5 — Map sizes
- **Status:** DONE (H10: 180/216/252 x 1/2 levels, L2)
- **Goal:** reader, writer, autotiler, repair handle every HotA size (36-252); training at
  36/72/108/144; larger sizes from random maps or sliding-window sampling (labelled extrapolated).
- **Done when:** a generated 180+ map round-trips and passes the load check.

### P0.6 — Audit report
- **Status:** DONE (`reports/phase0_audit.md`)
- **Done when:** `reports/phase0_audit.md` has every item of task 0.6.

### P0.7 — Splits
- **Status:** DONE (H5)
- **Goal:** dedupe; classic test 34 / val 30 / train rest, stratified by size and players; random
  hold-out 2,000. Saved as files, never regenerated.
- **Done when:** `codebase/splits/*.txt` exist; a check script confirms no overlap and no duplicate
  group split across sets.

### P0-GATE
- **Status:** DONE — PASS (H14)
- **Done when:** gate numbers recorded in `reports/phase0_audit.md`.

## Phase 1 — terrain, roads, rivers

### P1a — Small-scale check
- **Status:** IN-PROGRESS
- **Goal:** U-Net, 72x72 surface random maps, terrain+road, < 1.4 GPU-h; sample grid rendered;
  samples written to `.h3m` through the autotiler and load-checked.
- **Done when:** sample `.h3m` files pass L1 (+L2 if available).

### P1b — Full Phase 1
- **Status:** TODO
- **Goal:** masked diffusion over terrain/road/river (+ zone layer if kept); U-Net vs DiT (4x4
  patches); conditioning dropped at 15%: source, size, underground, players, feature vector,
  crop position/size, 1/8 sketch; crops 64/96 + full maps; pretrain on all random train maps;
  fine-tune LoRA (default) vs full low-LR, 20% random per batch, early stop on classic val.
- **Done when:** P1 gate measured; `reports/phase1.md` written.

## Phase 2 — objects, repair

### P2.R — Repair and validity pass
- **Status:** IN-PROGRESS (H13: rules + classic baseline 5/30 raw, 27/30 repaired)
- **Goal:** rule-based repair per task (terrain legality, object terrain rules, overlaps, gate and
  monolith pairs, reachability, roads, start connectivity, header, fairness report); per-map
  repair log; load check.
- **Done when:** `python tools/repair.py --check` passes on classic maps (as a sanity baseline) and
  repairs generated maps.

### P2 — Object model
- **Status:** TODO
- **Goal:** grid vs set comparison (< 3% each), then pretrain + fine-tune the better; faction
  reassignment post-step; per-class accuracy and calibration.
- **Done when:** P2 gate measured; `reports/phase2.md`.

## Phase 3 — preference input

### P3
- **Status:** TODO
- **Goal:** CLI: references + size/underground/players/factions/count → maps; feature-conditioning
  default; remix (partial noising 0.5, inpainting starts); contrast check on classic test groups.
- **Done when:** `reports/phase3.md` with the contrast result.

## Experiments and evaluation

### E1 / E2 / E3
- **Status:** TODO
- **Done when:** one report each in `reports/`, loss in bits per tile, mean and spread.

### EV — Evaluation and deliverables
- **Status:** TODO
- **Goal:** validity, load levels, statistics vs classic, baselines, classifier test,
  memorisation (near-copy threshold = 1st percentile of classic test-train distances),
  generalisation, playability smoke test, previews; 20 maps in `output/`; `reports/final_summary.md`;
  `codebase/README.md`.
- **Done when:** every deliverable of the task exists.

## Final step (always last)

### S-FOLDIN — Fold-in
- **Status:** TODO
- **Done when:** every box in `FOLDIN.md` is checked and the brain is archived.
