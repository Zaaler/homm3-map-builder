# Layout diffusion model: pretraining on random maps, fine-tuning on classic maps

Stage 1 of the generation plan (layout → objects → rule repair). The model paints the map layout
per tile: **terrain, road, river, obstacle**. Objects (towns, mines, treasure, guards) are stage 2.
Data: `docs/rmg_dataset.md`.

```powershell
cd codebase
python tools/pack_layout.py C:/Users/ZackA/homm3-data/rmg_pretrain/v1 --source random
python tools/pack_layout.py C:/Users/ZackA/homm3-data/classic --source classic
python tools/train_layout.py --run C:/Users/ZackA/homm3-data/runs/layout_pre --data C:/Users/ZackA/homm3-data/rmg_pretrain/v1 C:/Users/ZackA/homm3-data/classic --classic-share 0.1 --steps 60000
```

## Data

* **Layers:** `terrain` (12 h3m terrains), `road` (4), `river` (5) and `obstacle` (2): tiles
  blocked by an object with no entrance (trees, mountains, lakes). `obstacle` was added to
  `h3m/layers.py` for this: `blocked` also covers the footprints of towns, mines and pickups, which
  belong to stage 2. Obstacles cover 40% of a classic map and ~58% of a large random map.
* **Packing** (`tools/pack_layout.py`): every map level as `S×S` uint16 tiles (10 bits used) in one
  memory-mapped file per dataset, plus `layout_index.json`. Random set ~1.5 GB, classic 10 MB.
* **Split, fixed:** `val` = random seeds with `seed % 50 == 0` (2%) and every 10th classic map by
  name (62 of 581 levels); the rest is `train`.
* **Crops** (`mapgen/learned/data.py`): 64×64 windows with the 8 rotations/mirrors. Maps smaller
  than the crop (36×36) sit on a padded canvas. Levels are sampled in proportion to map side, so
  36×36 maps are not drowned out by 144×144 ones. Each tile also gets its map coordinates
  (x/S, y/S) and an on-map flag, so the model knows where the map edges are.

## Model (`mapgen/learned/model.py`)

**Masked discrete diffusion** (absorbing state, as in MDLM / MaskGIT). The layers are categories,
not intensities, so instead of adding Gaussian noise the model hides items behind a MASK token:
each on-map (channel, tile) is hidden with probability t ~ U(0,1), and the network predicts the
hidden values (cross-entropy on hidden items). Sampling starts fully hidden and reveals items over
48–64 steps. Channels are hidden independently, so the same model completes any subset given the
rest: fixed town sites, a given land/water plan, or terrain given and obstacles to fill. That is
how the generator will steer it (S6) and how stage 3 can repair regions.

* **Network:** U-Net, channels 64-128-256-256, 2 residual blocks per level, attention at 16×16
  and 8×8, 27.8 M parameters. Fully convolutional: any side divisible by 8 (36 → padded to 40).
* **Conditioning:** source label (random / classic / none), underground, map size (S/144), and
  the mask ratio. The source is dropped to "none" 10% of the time, so sampling can use
  classifier-free guidance toward "classic".
* **Training:** AdamW 2e-4, warmup 1k, batch 32, fp16 autocast, EMA 0.999 for eval and samples.

## Plan

1. **Pretrain** on random maps, with 10% classic crops in every batch so the classic label is
   seen from the start (`--classic-share 0.1`).
2. **Fine-tune** from the EMA weights on mostly classic crops (`--init`, `--classic-share 0.8`,
   lower learning rate). The 20% random crops limit forgetting.
3. **Baseline:** the same fine-tune steps from scratch on classic only. Pretraining has to beat
   it on classic held-out loss (S5 done criterion).
4. Measure samples against the patch discriminator (S4) and look at renders.

## Measurements (RTX 2070 SUPER 8 GB, Ryzen 7 3700X)

* 2026-12-05 smoke test, 300 steps on classic: runs end to end, 4.9 GB peak GPU memory.
* Speed: ~5 steps/s (GPU-bound: building a batch takes 10 ms on the CPU; channels-last gave
  nothing). 60k pretraining steps ≈ 3.5 h; 10k fine-tune steps ≈ 35 min.
