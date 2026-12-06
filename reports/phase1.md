# Phase 1: terrain, roads and rivers

Pretraining used VCMI random maps (VCMI 1.7.5 random map generator, 47,991 training maps). It did
not use HotA random maps, because the HotA generator cannot be scripted (H4). The model was then
fine-tuned on the 270 classic training maps. All numbers below are on classic **validation** maps.
Test maps were not used in this phase.

**Gate: PASS.** The fine-tuned model has a lower validation loss than the pretrained model. All
sampled maps re-tile and load. No sample is a near-copy of a training map.

## Result

| | Value |
|---|---|
| Default layout model | DiT, d=512, depth 12, 8 heads, patch 4, 49.4M parameters (`~/homm3-data/runs/p1_main_ft_full/best.pt`) |
| Pretraining | 6.5 h, 143,015 steps, batch 32, cosine learning-rate decay to 10%; best checkpoint (step 128,000) chosen on random-map validation loss |
| Fine-tuning | full fine-tune, lr 5e-5, 80% classic / 20% random maps per batch, early stop after 8 evaluations without gain (best at step 13,000) |
| Classic val loss, pretrained | **1.957 bits per tile** (terrain 1.500, road 0.379, river 0.078) |
| Classic val loss, fine-tuned | **0.319 bits per tile** (terrain 0.215, road 0.056, river 0.048) |
| Samples that re-tile and load (strict re-parse) | 32 / 32 |
| Near-copies (task rule: 1st percentile of val-to-train distance, 0.312) | 0 / 32 |

**Loss unit:** the masked-diffusion negative log-likelihood bound, estimated at 16 midpoint mask
rates and summed over the three channels. Whole levels are used, the classic source label is
given, and features and sketch are dropped (`tools/loss_eval.py`). The validation curves in the
figures use the cheaper training metric: 4 mask rates, crops plus whole maps. That metric is
higher (it weights high mask rates more) and is plotted in bits for comparison.

The VCMI playability smoke test is "unknown": VCMI 1.7.5's headless test-map mode crashes, even on
an unmodified classic map (H19).

## Backbone: transformer (DiT) vs U-Net

Same data, same 2 h pretraining budget, then the same 0.5 h LoRA rank-16 fine-tune. Training
metric in nats per tile.

| | U-Net (30.3M) | DiT (30.0M) |
|---|---|---|
| Random-map val loss at end of pretraining | 0.705 | 0.620 |
| Speed / peak GPU memory (RTX 2070 Super) | ~5 steps/s, 6.3 GB | ~8 steps/s, 3.0 GB |
| Classic val loss, best after fine-tuning | 0.826 (hit its time limit) | 0.721 (stopped early) |

The DiT is better on both measures and 1.6 times faster, so it was chosen (H21). One seed each.

![Pretraining, random-map validation](fig/p1_pretrain_random.png)

**Classic val loss rises during random-map pretraining** (H20, figure below). Pretraining contains
no classic-labelled maps, so the model drifts toward random-map structure even when asked for a
classic map. A checkpoint chosen on classic val would therefore be an early, undertrained one. The
main pretrain chooses its checkpoint on random-map val instead, and fine-tuning starts from it.

![Pretraining, classic validation](fig/p1_pretrain_classic.png)

## Main pretrain

The wider DiT (49.4M) trained for 6.5 h. It improves random-map val loss only slightly over the
30M DiT trained for 2 h: 0.602 vs 0.620 nats per tile, training metric. The curve is nearly flat
after about 4 h.

![Main pretrain](fig/p1_main_pretrain.png)

## LoRA vs full fine-tuning

| | LoRA rank 16 | Full fine-tune |
|---|---|---|
| Trainable parameters | 2.77M | 49.4M |
| Learning rate | 5e-4 | 5e-5 |
| Stopped | early, step 16,000 (0.82 h) | early, step 17,000 (0.81 h) |
| Classic val, bits per tile (16-point) | 0.322 | **0.319** |
| Sample regions per level (val 7.69) | 3.75 | 5.91 |
| Water share (val 0.249) | 0.273 | 0.327 |
| Road share (val 0.036) | 0.045 | 0.049 |
| River share (val 0.028) | 0.017 | 0.015 |
| Terrain-mix L1 to val | 0.209 | 0.237 |
| Neighbour-pair KL to val | 0.076 | 0.145 |

Validation loss differs by 1%, which is within what one seed can resolve, so the two methods are
**tied**. The sample statistics split: LoRA matches the terrain and water mix better, while the
full fine-tune makes more separate land regions, closer to real maps. The default is the full
fine-tune, by the criterion fixed in advance (lowest classic val loss). One seed each.

![Fine-tuning](fig/p1_main_ft.png)

## Sampling settings (chosen on val, H22)

Layout sampling uses 256 steps, with temperature 0.8 for terrain and 1.0 for roads and rivers. At
temperature 1.0 the terrain is speckled into small patches. Lowering the temperature on every
channel makes coherent land masses but nearly removes roads and rivers (roads 0.9% vs 3.6% in
real maps). The per-channel setting keeps both.

Samples from the default model, size 144. Rows 1–2 are surface levels, row 3 underground:

![Samples 144](fig/p1_samples_full_144.png)

Size 72:

![Samples 72](fig/p1_samples_full_72.png)

## Known gaps

- Too much water: 0.31 in samples vs 0.22–0.25 in real maps (both statistics tools).
- Fewer separate land regions than real maps (5.9 vs 7.7 per level).
- Rivers are too rare (1.5% vs 2.8%).
- One seed per comparison. With 3 seeds, the LoRA vs full tie might resolve.

## Compute

14.76 GPU-hours logged so far (`<D>/runs/compute.jsonl`), including the aborted runs and profiling.

| Run | GPU-h |
|---|---|
| P1a experiments, smoke tests, profiling, two aborted starts | 1.60 |
| U-Net and DiT pretrains, 2 h each | 4.00 |
| Their LoRA fine-tunes | 0.95 |
| Main pretrain (+ 0.07 h profile) | 6.57 |
| Main LoRA and full fine-tunes | 1.63 |
