# Phase 2: objects

Pretraining used VCMI random maps (VCMI 1.7.5 random map generator, the same 47,991 training maps
as Phase 1), with 20% classic training maps mixed into each batch. The object model was then
fine-tuned on the classic training maps. All model numbers
are on classic **validation** maps. Test maps were not used in this phase.

**Gate: PASS.** 16 of 20 generated maps (80%) are valid after repair (bar: 50%). All 20 load at
L1 (strict re-parse) and L2 (VCMI headless). None is valid before repair.

## Result

| | Value |
|---|---|
| Object representation | **grid**: per tile, 2 template-token layers (interactive objects first) + owner + guard bucket; 2,526 templates + empty |
| Default object model | grid U-Net with attention at the two coarsest levels, 32.9M parameters, `~/homm3-data/runs/p2_grid_ft/best.pt` |
| Pretraining | 1.5 h comparison run continued 4.5 h (85,323 steps in all), cosine decay to 10%, 20% classic maps per batch; checkpoint chosen on random-map val |
| Fine-tuning | full, lr 5e-5, 80% classic / 20% random maps per batch, early stop after 8 evaluations without gain (best at step 3,000) |
| Gate: generated maps valid after repair | **16 / 20 (80%)** |
| Gate: valid before repair | 0 / 20 |
| Gate: load L1 / L2 | 20 / 20, 20 / 20 |
| Smoke test (playability) | unknown: VCMI 1.7.5's headless test-map mode crashes, even on an unmodified classic map (H19) |

## Grid vs set (H25)

Both models are about 32M parameters and trained 1.5 h each (2.1% of the 72 h budget, under the
3% rule), one seed each. They were evaluated on the same 128 classic val crops of 32x32 tiles
(36,009 real objects), with the layout given and the classic label set.

| | grid | set (768 slots) |
|---|---|---|
| Bits per object (NLL bound, 16 mask rates) | **12.76** | 14.10 |
| Generated / real object count | **0.82** | 1.75 |
| Class-mix Jensen-Shannon divergence vs real | **0.092** | 0.097 |
| C2 terrain not allowed, per 100 objects (before repair) | **1.4** | 7.1 |
| C3 blocked entrances, per 100 objects (before repair) | **5.0** | 17.8 |

The grid wins on every measure. The set model also lost 56 objects that did not fit in its 768
slots by the end of training.

## Pretraining and fine-tuning (H26, H27)

The 4.5 h continuation lowered random-map val loss from 2.80 to 2.67 nats (training metric). Classic val
loss stayed flat at 5.72–5.76 throughout, although 20% of each batch was classic maps: the
model had already learned what the 446 classic training levels can teach it in the first 1.5 h.

![Object pretrain](fig/p2_pre.png)

Neither fine-tune helped. Both early-stopped near their start: the full fine-tune's best classic
val was 5.740 at step 3,000 and 5.850 at the stop (step 11,000), and LoRA rank 16 (lr 2e-4) was
best at step 500. With 446 classic training levels and a 2,527-way output per tile, the model
overfits quickly.

![Object fine-tuning](fig/p2_ft.png)

Evaluation of the three candidates (same 128 crops; per-class numbers on all 31 classic val maps,
whole levels, 140,295 real objects):

| | pretrained | full fine-tune | LoRA fine-tune |
|---|---|---|---|
| Bits per object | 12.585 | **12.580** | 12.599 |
| Generated / real count | 0.821 | 0.824 | 0.820 |
| Class-mix JS divergence | 0.101 | 0.102 | 0.100 |
| C2 / C3 per 100 objects | 1.70 / 3.48 | 1.66 / 3.33 | 1.74 / 3.50 |
| Anchor-tile class accuracy at 50% masking | 0.024 | 0.024 | 0.024 |
| Rare classes (< 1% of objects): median generated / real | 1.43 | 1.51 | 1.44 |

The three differ by less than 0.2%, so they are **tied**. The default is the full fine-tune, by
the criterion fixed in advance (lowest classic val loss). One seed each.

## Per-class behaviour (default model)

Anchor-tile accuracy is low overall (2.4%) because it asks for the exact template at the exact
tile, and most obstacles have many equally good placements. It is highest for objects with fixed
roles: monsters (0.30) and mines (0.26).

Generated / real counts on whole val levels (1.0 = calibrated):

| Too many | ratio | Too few | ratio |
|---|---|---|---|
| specific monsters (class 54) | 4.49 | magic clouds (HotA terrain patch) | 0.01 |
| creature banks | 2.72 | favorable winds (HotA) | 0.16 |
| resources | 2.33 | mermaids | 0.16 |
| artifacts | 2.30 | fiery fields | 0.17 |
| treasure chests | 1.97 | lucid pools | 0.28 |

Decorative obstacles (mountains, trees, rocks) are at 0.7–0.96. Of the 162 rare classes, the
median ratio is 1.5: rare objects are produced, somewhat too often. The scarce ones are mostly
HotA-only terrain patches and water objects, which VCMI random maps rarely or never contain.
Pretraining could not teach them, and the fine-tune data is too small to.

## Phase 2 gate (20 maps)

`tools/generate.py --out <D>/eval/p2_gate --n 20`, default models, seed 0. Sizes cycle 36, 72, 108,
144. Underground share 0.5; 2–8 players by size; random factions from all 12. On average 2,833
objects per map. About 10 s per map on the GPU.

| Check | maps failing before repair | after repair |
|---|---|---|
| C1 header / terrain | 11 | 0 |
| C2 terrain not allowed | 19 | 0 |
| C3 blocked entrances / overlaps | 20 | 0 |
| C4 unpaired monoliths / gates | 20 | 0 |
| C5 players own a town | 20 | **3** |
| C6 starts connected | 11 | **4** |
| C7 reachability | 20 | 0 |
| C9 road dead ends | 16 | 0 |
| C10 border guards need a keymaster | 20 | 0 |

The four failures are three of the five 36x36 maps and one 72x72 map with an underground level.
In the small maps, repair drops or cuts off a start town (C3 and C7 drop objects that cover
entrances or cannot be reached), leaving one player with a town. In the 72x72 map, two starts are
separated by water. Repair does not build bridges or add towns. Before repair no map is valid: the
model alone does not produce consistent ownership, monolith pairs or keymasters.

Samples from the gate run, rendered with the game's sprites (surface levels). Coloured markers are
random objects (MON = random monster, RES = random resource, ART = random artifact, DWELLING =
random dwelling), which the game resolves when the map starts.

108x108 (`gen_108_02`, 4 players):

![108](fig/p2_gen_108_02.png)

144x144 (`gen_144_07`, 8 players):

![144](fig/p2_gen_144_07.png)

72x72 with an underground level (`gen_72u_01`, 4 players, surface):

![72](fig/p2_gen_72u_01.png)

## Known gaps

- Monsters, creature banks, resources and treasure are generated 2–4.5 times too often, so maps
  are busier than classic maps.
- HotA-only terrain patches and some water objects are almost never generated.
- Fine-tuning on the classic maps does not improve the object model (tie with the pretrained one).
- Small maps fail repair more often (3 of 5 at 36x36).
- One seed per comparison.

## Compute

23.61 GPU-hours logged in total (`<D>/runs/compute.jsonl`), 8.85 of them in Phase 2:

| Run | GPU-h |
|---|---|
| Grid comparison run (out of memory at step ~1,000), memory stress test | 0.15 |
| Grid and set comparison, 1.5 h each | 3.00 |
| Grid pretrain continuation | 4.50 |
| Full and LoRA fine-tunes | 1.20 |
