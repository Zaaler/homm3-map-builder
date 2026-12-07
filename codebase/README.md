# mapgen: Horn of the Abyss random map generator

Generates playable `.h3m` maps for **Heroes of Might and Magic III: Horn of the Abyss 1.8**
(HotA map format subrevision 9). It supports every HotA map size (S 36 to G 252), maps with or
without an underground level, all 12 towns including **Cove, Factory and Bulwark**, the HotA
terrains (Highlands, Wasteland), sea, rivers and allied team setups. You can steer it with **reference maps**: pick
one map, a folder or a list, and the generator copies their size, player count, underground
use, terrain mix, water share, town factions, obstacle density and treasure level.

Pure Python 3.12 standard library. No packages to install, except Pillow and numpy for
`tools/render_map.py` (`pip install pillow numpy`).

## Quick start

```powershell
cd codebase
python -m mapgen generate --out ..\output\my_map.h3m                       # M, 2 players
python -m mapgen generate --size 144 --players 6 --underground --seed 7 --out ..\output\xl.h3m
python -m mapgen generate --factions cove,factory,bulwark --players 3 --size 108 --out ..\output\hota.h3m
python -m mapgen generate --from "..\reference\maps\[HotA] Carpe Jugulum.h3m" --out ..\output\like_carpe.h3m
python -m mapgen generate --from ..\reference\maps --out ..\output\like_everything.h3m   # a folder
python -m mapgen generate --from selections\sea.txt --out ..\output\sea.h3m             # a list file
```

Copy the `.h3m` into `<HoMM3 folder>\Maps\` to play it.

`generate` options:

| Option | Meaning | Default |
|---|---|---|
| `--out FILE` | output `.h3m` | required |
| `--from PATH...` | preference input: `.h3m` files, folders, or `.txt` lists (one path per line) | none |
| `--size N` | 36, 72, 108, 144, 180, 216, 252 | from `--from`, else 72 |
| `--players N` | 2 to 3 (S), 8 (M and up) | from `--from`, else 2 |
| `--underground` / `--no-underground` | second level, joined by subterranean gates | from `--from`, else off |
| `--water F` | share of the surface that is sea, lakes and coast (0 to 0.45) | from `--from`, else 0.22 (reference median) |
| `--factions a,b,...` | player towns (castle, rampart, tower, inferno, necropolis, dungeon, stronghold, fortress, conflux, cove, factory, bulwark) | weighted by `--from`, every town possible |
| `--seed N` | same seed and options give the same map | 1 |
| `--template-out FILE` | also write the map's zone graph as a HotA `.h3t` template | off |
| `--allies [2:A,B,..]` | allied game: the 2 human slots on one team against computer-only AI teams of sizes A, B, ... (`2:6` one AI team, `2:1,1,1,1,1,1` all unallied, no value = random split) | free-for-all |

## What a generated map looks like

Maps are built to look like the hand-made HoMM3 Complete and HotA **scenario** maps, not
like the game's random maps. `tools/design_gap.py` measures how close they are (see below).

* **Geography.** Sea around the edges and between regions (about a fifth of the surface by
  default) with ragged, hand-drawn-looking coasts, rivers that meander through a zone to the
  sea, terrain patches inside each zone, organic zone shapes. Underground levels are mostly
  solid rock with winding caves.
* **Roads.** Each region has its own road network of up to three zones, joined through
  guarded passages, as on hand-made maps. Roads only join north/east/south/west, so they never
  break into disconnected sprites; they wander and step diagonally instead of running in long
  straight lines. Road type (dirt, gravel, cobblestone) changes by zone.
* **Obstacles.** Every obstacle belongs to the ground it stands on: sprites are drawn as often
  as the hand-made maps put them on that terrain (dunes and palms on sand, snowy pines on
  snow, lava rocks on lava). Big mountains and forests form ranges with open ground between
  them; smaller pieces fill in as clumps of one family.
* **Objects.** The mix of pickups, utilities, dwellings, creature banks, mines, quests and
  monoliths follows the counts over the reference maps.
* **Starts and balance.** Each player starts in their own zone with a town of their faction
  on its native terrain, wood and ore nearby on a road, and exactly one road out. Treasure
  zones hold neutral towns, gold and rare mines; the centre holds a neutral castle behind the
  strongest guards.
* **Scenario.** A name, a short story, and victory/loss conditions drawn from the reference
  distribution: usually "defeat all enemies", sometimes "capture the central castle" or
  "defeat the central guardian", rarely a time limit. An intro event, and in allied games a
  small resource bonus for the AI. The description ends with `[mapgen seed N]`.
* **Allied games** (`--allies`). The two human slots form one team. The AI slots are
  computer-only and split into the teams you ask for. Team fairness is checked as well.
  Without `--allies` every slot is human-playable, so teams can still be set in the game.

Player counts: S takes up to 3 players, M and larger up to 8. For 8 players use L or larger:
on M the 8-player maps are crowded and fail the design gate or balance more often.

Each map is checked before it is written. The generator tries up to 8 variants of the seed
and keeps the first one that passes:

1. **Structure** (`mapgen.validate`): HotA subrev 9, legal size and terrain, objects inside
   the map, every player has a main town, every start can reach every other start.
2. **Balance** (`mapgen.metrics --check`, plus `--teams` for allied maps): thresholds calibrated on the 334 reference maps.
   Per-player distance to wood, ore, gold and the next town is at least as fair as a typical
   hand-made map. Guards get stronger away from the starts. Object, guard, visitable-object
   and open-ground densities stay inside the reference 10th to 90th percentile.
3. **Engine load** (optional, `tools/vcmi_load.py`): opens the map in the VCMI map editor
   (VCMI 1.7 with the HotA mod) and fails on any error in its log.

## How hand-made does it look?

`python tools\design_gap.py <maps> --check --classify` compares a map with the reference maps
of the same size and underground setting (334 maps in `../reference/maps` plus the HotA
official and famous maps, 349 in all) on 31 features: roads, rivers, obstacle clustering,
open ground, guards, terrain patches, water, underground rock, the object mix, and seven
**realism** features taken from what the sprite renders showed:

| Feature | Measures |
|---|---|
| `obst_native` | share of obstacle tiles whose sprite belongs to the terrain under it |
| `obst_big` | share of obstacle tiles in big sprites (8+ blocked tiles: mountains, forests) |
| `obst_variety` | distinct sprites per obstacle in 8x8 windows |
| `obst_range` | typical size of connected obstacle masses (ranges vs. confetti) |
| `coast_straight` | land/water edges in straight runs of 6+ tiles |
| `road_straight`, `river_straight` | road / river tiles in straight runs of 8+ / 6+ tiles |

* `--check`: a map passes if no more of its features fall outside the reference 10th-90th
  percentile than for the median reference map (5).
* `--classify`: a nearest-neighbour classifier tries to tell our maps from reference maps.
  0.5 means it cannot; the gate is 0.75 or less.

On 24 maps from seeds never used in tuning (505, 606): 22/24 pass `--check`, classifier 0.65
(the first generator scored 0.87 and passed 0/6). Each realism feature is inside the reference
band on at least 21 of 24 maps. Known limitations: S maps with 3 players and underground miss
the balance check (guard progression) on about half the seeds, and M maps with 8 players miss
it more often than larger maps; coasts still step in small 2x2 blocks, and large bays follow
zone borders.

## Samples

`../samples/` holds six maps with minimaps (`.L0.png` surface, `.L1.png` underground) and
S 2 players, M 4 players, M 2 players with underground (and its `.h3t` template), and three
allied maps: L 2 vs 6, L 2 vs six single AIs, XL 2 vs AI teams of 3, 2 and 1 (underground).

## Other commands

```powershell
python -m mapgen profile  <maps|folders|lists> --out profile.json   # preference profile of a selection
python -m mapgen validate <maps> [--generated]                       # structure checks V1-V8
python -m mapgen metrics  <maps> [--check] [--teams]                 # balance numbers / thresholds (--teams: allied setup)
python tools\design_gap.py <maps> [--check] [--classify]            # how hand-made does a map look?
python -m mapgen template <file.h3t> --show                          # read HotA templates
python tools\batch_check.py --seeds 1-20 --size 72 --players 2 --load  # acceptance run
python tools\minimap.py <map.h3m> [--level 1]                        # PNG minimap
python tools\render_map.py <map.h3m> [--level 1] [--half]           # full-detail image with the game sprites (needs Pillow, numpy)
bash tools/realism_dev.sh <outdir> <seeds...>                        # 6-config realism dev loop (balance, realism features, gate)
bash tools/run_matrix.sh <outdir> <seeds...>                         # 12-config acceptance matrix (all gates)
python tools\preference_check.py selections\sea.txt selections\land_underground.txt
python -m h3m.check <maps>                                           # codec byte-exact round trip
```

## Learned generator (masked discrete diffusion)

A second, learned generator (task v4, `../docs/task_v4.md`): masked discrete diffusion over the
map's categorical layers, **pretrained on VCMI random maps** (HotA's own generator could not be
scripted) and fine-tuned on the classic HoMM3 Complete maps. Needs Python 3.12 with PyTorch
(CUDA), numpy, scipy, Pillow and scikit-learn. Data and runs live outside the repo in
`%USERPROFILE%\homm3-data` (`<D>`).

```powershell
cd codebase
# data (once): records -> packs
python tools\pack_layout.py ; python tools\pack_objects.py ; python tools\build_vocab.py ; python tools\build_dwellings.py
# Phase 1 (terrain, roads, rivers): the default recipe (H21-H23)
python tools\train_layout.py --run <D>\runs\p1_main_pre --kind dit --arch "{\"d\":512,\"heads\":8}" --hours 6.5 --cosine 0.1 --select random_val
python tools\train_layout.py --run <D>\runs\p1_main_ft_full --kind dit --init <D>\runs\p1_main_pre\best.pt --classic-share 0.8 --lr 5e-5 --warmup 200 --eval-every 500 --early-stop 8 --hours 1
python tools\loss_eval.py --ckpt <D>\runs\p1_main_ft_full\best.pt          # classic val, bits per tile
# Phase 2 (objects): grid model (H25-H27)
python tools\train_objects.py --run <D>\runs\p2_grid_pre --kind grid --classic-share 0.2 --hours 6 --cosine 0.1 --select random_val
python tools\train_objects.py --run <D>\runs\p2_grid_ft --kind grid --init <D>\runs\p2_grid_pre\best.pt --classic-share 0.8 --lr 5e-5 --warmup 200 --eval-every 500 --early-stop 8 --hours 1
python tools\eval_objects.py --ckpt <D>\runs\p2_grid_ft\best.pt --out <D>\eval\objects.json --full
# whole maps with the default models (mapgen\data\default_models.json); Phase 2 gate statistics
python tools\generate.py --out ..\output\generated --n 20
# generation from reference maps (Phase 3)
python tools\prefgen.py "<Maps>\Ascension.h3m" --out ..\output\like_ascension --n 4 --factions 9,10,11
python tools\prefgen.py "<Maps>\Ascension.h3m" --mode remix --noise 0.5 --out ..\output\remix
python tools\prefgen.py "<Maps>\Ascension.h3m" --mode inpaint --radius 12 --out ..\output\inpaint
# checks
python tools\repair.py --check <maps> ; python tools\load_check.py <maps>
python tools\evaluate.py --gen ..\output\like_ascension --ref val --out ..\reports\eval_dev.json
python tools\contrast_check.py --out <D>\eval\contrast
# experiments and deliverables
bash tools/run_experiments.sh e2 ; bash tools/run_experiments.sh e1
python tools\run_e3.py --out <D>\eval\e3
python tools\select_deliverables.py --cand <D>\eval\pool=unconditional --threshold 0.3217 --out ..\output\diffusion
```

### Defaults chosen (all recorded in `../brain/HISTORY.md`)

| Area | Default | Why / where |
|---|---|---|
| Random-map source | VCMI 1.7.5 RMG, 49,991 maps (47,991 train / 2,000 held out) | HotA RMG not scriptable (H4) |
| Splits | classic 270 train / 30 val / 34 test, near-duplicate groups never split | `splits/`, `tools/make_splits.py` |
| Training size cap | levels up to 144 (12 classic maps above 144 excluded) | `LayoutSet(max_size=144)` |
| Layers | terrain (12 classes), road (4), river (5); zone layer not generated | `mapgen/learned/data.py` |
| Diffusion | masked (absorbing), linear mask rate, loss in bits per masked item | `mapgen/learned/model.py` |
| Condition dropout | 15% per condition independently + 10% all conditions jointly | H15, H16 |
| Conditions | source, players, 21-dim features, 1/8 sketch, crop (droppable); size, underground, coords (always) | `model.py` |
| Batches | crop64 0.4 / crop96 0.3 / full map by size bucket 0.3; base batch 32 at 64x64 | `train_layout.py --modes` |
| Augmentation | 8 symmetries for layers; none for objects (anchors are asymmetric) | task |
| Optimiser | AdamW lr 2e-4, betas (0.9, 0.99), wd 0.01, warmup 1000, EMA 0.999, fp16 autocast, grad clip 1 | `train_layout.py` |
| Fine-tuning | LoRA rank 16, lr 5e-4, 80% classic / 20% random per batch, early stop after 6 evals without val gain | task |
| GPU memory | allocator capped at 80% of VRAM (`MAPGEN_GPU_FRACTION`) | H18 |
| Backbone | DiT (transformer), d=512, depth 12, 8 heads, patch 4 (49.4M); chosen over the U-Net | H21 |
| Pretraining | 6.5 h, cosine lr decay to 10%, best checkpoint on random-map val (classic val rises during random-map pretraining) | H20, H21 |
| Sampling | layout 256 steps, temperature terrain 0.8 / road 1.0 / river 1.0; objects 48 steps, temperature 1.0; guidance 1.0 | H22, `pipeline.py` |
| Sizes > 144 | sliding window 144, overlap 48, inpainting; labelled "extrapolated" | `pipeline.py` |
| Object vocab | (def, class, subclass) templates, 2,526 + none | `tools/build_vocab.py` |
| Object grid | 2 token layers (interactive first) + owner + guard bucket (9); empty class loss weight 0.1, sampler adds log 10 | `objmodel.py` |
| Object model | grid (chosen over set, H25), U-Net 32.9M; pretrain 6 h on VCMI random maps + 20% classic, cosine to 10%, best on random val; full fine-tune lr 5e-5, 80% classic, early stop 8 (`p2_grid_ft/best.pt`; tied with pretrain and LoRA) | H25-H27 |
| Default models | `mapgen/data/default_models.json` (layout `p1_main_ft_full/best.pt`, objects `p2_grid_ft/best.pt`) | H23, H27 |
| Whole-map generation | `tools/generate.py`: sizes cycle 36/72/108/144, underground share 0.5, 2-4 / 2-6 / 2-8 / 2-8 players, random factions from all 12 | H27 |
| Guidance | 1.0 (no guidance); 2, 4, 7 lower validity and move terrain away from classic maps (E3) | `reports/e3.md` |
| Delivered maps | `output/diffusion/` (git-ignored): 20 maps chosen by `tools/select_deliverables.py` from unconditional (guidance 1 and 2), feature without sketch, and inpainting candidates; valid after repair, not near-copies (threshold 0.3217) | `output/diffusion/MANIFEST.md` |
| Experiments | E1/E2 layout only, 3 seeds; E2 fine-tunes capped at 0.75 h; E1 30M DiT pretrains 0.75 h + 0.5 h fine-tunes on the Thor | `tools/run_experiments.sh`, H28-H30 |
| Repair | C1-C10, up to 3 passes; 2 days = 2 x 15 tiles for fairness | `mapgen/repair.py` |
| Factions | requested factions per player town; dwellings within 30 tiles follow the nearest town (same level); start heroes generated by the game for the town's faction | H17 |
| Phase 3 | feature mode averages reference features (or one reference per map with `--per-map`), sketch from a drawn reference; remix noise 0.5; inpaint radius 12 | `tools/prefgen.py` |
| Near-copy | shift-tolerant (+-3 tiles, 8 symmetries) terrain agreement; threshold = 1st percentile of classic test-to-train distance (val during development) | `tools/evaluate.py` |
| Smoke test | "unknown": VCMI 1.7.5 headless test-map mode crashes | H19 |

## Layout

| Path | What |
|---|---|
| `h3m/` | Byte-exact `.h3m` codec for RoE, AB, SoD and HotA 0–10, including HotA event scripts. Every section is described once and read/written by the same code. |
| `mapgen/generate.py` | The generator pipeline: zone graph, zone shapes, terrain and geography, passages, objects, road networks, obstacle families, scenario, encode. |
| `mapgen/geography.py` | Sea and coasts, underground caves, terrain patches, rivers. |
| `mapgen/objmix.py` | Object categories and the object mix learned from the reference maps. |
| `mapgen/scenario.py` | Map name, story, victory/loss conditions, events, rumors. |
| `mapgen/validate.py`, `metrics.py`, `strength.py`, `grid.py` | Structure checks, balance metrics, guard and treasure values, spatial model. |
| `mapgen/profile.py` | Turns reference maps into a preference profile. |
| `mapgen/template.py` | HotA `.h3t` template reader/writer and zone-graph model. |
| `mapgen/library.py`, `tiles.py` | Object templates/bodies and terrain/road sprite rules **learned from the reference maps** (rebuild with `--build`). |
| `mapgen/data/` | Built data: `library.json`, `tiles.json`, `header_defaults.json`, `creatures.json`, `object_mix.json`, `design_ref.json`. |
| `tools/` | Engine load check, design-gap yardstick, batch and matrix acceptance runners, minimap, preference check, LOD reader, creature table builder. |
| `selections/` | Example `--from` list files. |

The full tool registry (status, evidence, when to use each) is `../brain/TOOLS.md`.

## Data and credits

* Reference maps (`../reference/maps`, 334 HoMM3 Complete + HotA maps) and templates are the
  game's own files, used to learn map structure. Never modified.
* The format layout follows VCMI's open-source map loader (GPL, used as a specification;
  no code copied). Creature AI values come from the game's `CRTRAITS.TXT` and the VCMI HotA
  mod's creature configs. HotA id tables come from the VCMI HotA mod's `mapSupport`.
* No third-party code is vendored. Every `.h3m` library we surveyed failed on HotA
  subrev 9 (see `../brain/KNOWLEDGE.md`, dead ends), so the codec was written here.
