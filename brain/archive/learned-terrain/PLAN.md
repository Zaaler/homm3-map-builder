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

### S4 — Layout dataset (random + classic) and patch discriminator
- **Status:** IN-PROGRESS (data done; discriminator TODO)
- **Goal:** stage-1 layout layers (terrain, road, river, obstacle) for 49,991 VCMI random maps and
  the 334 classic maps in one packed format (`tools/pack_layout.py`, `mapgen/learned/data.py`),
  fixed train/val split; `tools/patch_disc.py` trains the reference-vs-generated discriminator
  and measures the current generator (baseline for the success criterion).
- **Depends on:** none (data part); PyTorch for the discriminator
- **Files likely touched:** `codebase/h3m/layers.py` (obstacle layer), `codebase/tools/pack_layout.py`,
  `codebase/mapgen/learned/data.py`, new `codebase/tools/patch_disc.py`; data in `C:\Users\ZackA\homm3-data\`
- **Done when:** both sets packed with an exact roundtrip; discriminator baseline accuracy recorded
- **Evidence:** H7

### S5 — Pretrain and fine-tune the layout diffusion model
- **Status:** TODO
- **Goal:** masked discrete diffusion U-Net (`mapgen/learned/model.py`, `tools/train_layout.py`)
  on 64x64 crops: pretrain on random maps with a source label (random / classic / none), then
  fine-tune on classic maps; sampled with classifier-free guidance toward "classic". Samples at
  72/144 look like reference terrain and respect inpainted constraints.
- **Depends on:** S4
- **Files likely touched:** `codebase/mapgen/learned/`, `codebase/tools/train_layout.py`; runs in
  `C:\Users\ZackA\homm3-data\runs\`; weights in `codebase/mapgen/data/` only if < 50 MB
- **Done when:** classic held-out loss lower with pretraining than training on classic only (same
  steps); sampled classic-label maps score lower on the discriminator than the current generator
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
