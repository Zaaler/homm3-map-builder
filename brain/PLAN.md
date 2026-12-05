# Plan

> Detailed steps to complete the feature. Steps use `templates/plan-step.md`.
> Statuses: `TODO` · `IN-PROGRESS` · `BLOCKED` · `DONE` · `DROPPED`.
> A `DROPPED` step keeps a one-line reason and the history entry that killed it.

## Approach

Two tracks. Rules where the problem is a rule (roads, guards); learning where rules failed
(terrain composition). The diffusion model is a *conditional* painter: the generator's zone plan
is its input, so playability and balance stay with the generator ("network for the layout, the
generator for the rules"). Fully convolutional, so one model serves every map size (trained on
crops, sampled at the map's size). Rule terrain stays as the fallback when PyTorch is missing.

Data: 349 reference maps, ~500 levels; 64x64 crops with the 8 dihedral symmetries give tens of
thousands of training samples. Model: small U-Net DDPM (~5-10 M parameters), fits the RTX 2070
SUPER (8 GB); training budget about 1-2 hours.

## Steps

### S1 — Placement metrics
- **Status:** DONE
- **Goal:** `tools/placement_check.py` (H1) reports the six placement features with reference
  bands; `realism_dev.sh` prints them.
- **Depends on:** none
- **Files likely touched:** `codebase/tools/placement_check.py`, `codebase/tools/realism_dev.sh`
- **Done when:** `bash tools/realism_dev.sh <out> 1` prints placement features next to the bands
- **Evidence:** H4

### S2 — Roads into entrances
- **Status:** DONE
- **Goal:** the road runs onto the town gate tile, and the spurs to the start zone's sawmill
  and ore pit run onto their entrance tiles; a sawmill/ore pit with a road within 3 tiles is
  joined to it instead of skipped. Other mines get no new roads (user, H2: roads to mines are
  mostly for wood and ore). `prune_road_ends` keeps these tiles.
- **Depends on:** S1
- **Files likely touched:** `codebase/mapgen/generate.py` (road tree, mine spurs, prune_road_ends)
- **Done when:** dev seeds: ent_road_town >= 0.95, ent_road_mine (wood/ore) >= 0.5; balance unchanged
- **Evidence:** H5

### S3 — Guarded treasure piles
- **Status:** DONE
- **Goal:** treasure is placed as composed piles (2-5 pickups packed together, often in a nook
  of obstacles) with the guard on the only way in, its zone of control covering every access
  tile; checked with the same reachability test as `pick_behind_guard`, else the guard is moved
  or the pile re-placed. Cheap single pickups stay free, as on hand-made maps.
- **Depends on:** S1
- **Files likely touched:** `codebase/mapgen/generate.py` (populate, guard_object, new place_pile)
- **Done when:** dev seeds: pick_cluster, pick_behind_guard, guard_useless in band on >= 80%;
  balance >= 90%
- **Evidence:** H6

### S4 — Terrain dataset and patch discriminator
- **Status:** BLOCKED (held by the user, H3: rule fixes first; needs PyTorch)
- **Goal:** `tools/terrain_data.py` extracts per-level arrays from the references (terrain class,
  obstacle mask, road, river) plus the conditioning plan derived from each map (coarse
  land/water/rock, town and mine anchors, passable skeleton); `tools/patch_disc.py` trains the
  discriminator and measures the current generator (baseline for the success criterion).
- **Depends on:** none (data part); PyTorch for the discriminator
- **Files likely touched:** new `codebase/tools/terrain_data.py`, `codebase/tools/patch_disc.py`,
  data cache under `output/` (not committed)
- **Done when:** dataset built; discriminator baseline accuracy recorded on held-out maps
- **Evidence:**

### S5 — Train the conditional diffusion model
- **Status:** BLOCKED (held by the user, H3: rule fixes first; needs PyTorch)
- **Goal:** U-Net DDPM on 64x64 crops conditioned on the plan; samples at 72/144 look like
  reference terrain (renders) and respect the plan (water where the plan says water, open cores).
- **Depends on:** S4
- **Files likely touched:** new `codebase/mapgen/learned/` (model, sampler), `codebase/tools/train_terrain.py`;
  weights in `codebase/mapgen/data/` if small (< 50 MB), else `output/`
- **Done when:** held-out loss stable; sampled patches score low on the discriminator
- **Evidence:**

### S6 — Generator integration
- **Status:** BLOCKED (held by the user, H3: rule fixes first; needs PyTorch)
- **Goal:** `generate` builds the plan from its zones, samples the model, then legalises: zone
  cores, corridors, reserved and object tiles forced open; terrain classes to tile sprites with
  the learned tile rules; obstacle mask filled with native obstacles; rivers/roads as before.
  `--terrain rule|learned` (default learned when PyTorch is present).
- **Depends on:** S5, S2, S3
- **Files likely touched:** `codebase/mapgen/generate.py`, `codebase/mapgen/geography.py`, `codebase/mapgen/learned/`
- **Done when:** dev matrix: design gate, balance, placement and the discriminator criterion hold
- **Evidence:**

### S7 — Verify on untuned seeds
- **Status:** TODO
- **Goal:** every STATE criterion on fresh seeds; new samples with renders for M7.
- **Depends on:** S6
- **Done when:** all STATE boxes checked
- **Evidence:**

## Final step (always last)

### S-FOLDIN — Fold-in
- **Status:** TODO
- **Goal:** Run `FOLDIN.md` after VERIFY passes.
- **Done when:** every box in `FOLDIN.md` is checked and the brain is archived.
