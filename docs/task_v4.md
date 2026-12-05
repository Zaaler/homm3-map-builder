# Task: Learned HOMM3 map generator for Horn of the Abyss

## Goal
Build a custom map generator for the Horn of the Abyss (HotA) version of Heroes of Might and Magic III. It is a diffusion model that outputs valid .h3m maps that load in HotA, in the style of the hand-made maps shipped with HoMM3 Complete. It is pretrained on HotA random maps and fine-tuned on the hand-made maps. In the end I select a map or a collection of maps, and the generator uses them as preference input.

Success, in priority order:
1. Validity: generated maps pass a strict parser and the rule checks in this document.
2. They load in HotA 1.8.0.
3. Extension, only once 1 and 2 hold: generated maps measurably follow the selected reference maps.

Requirements:
- HotA 1.8.0 map format, including the Cove, Factory and Bulwark towns and the Highlands and Wasteland terrains.
- All map sizes the installed HotA offers. The classic maps stop at 144×144, so larger sizes are handled as described in 0.5.

## How this task uses the brain
This task runs under the existing `brain/` directory and its `PROTOCOL.md`. This document is the feature definition and plan source; the brain is the working memory. Where the two disagree on process, `PROTOCOL.md` wins. Where they disagree on what to build, this document wins.

- Before anything else, read `brain/README.md`, then load this document into the brain: goal, requirements, success criteria and gates into `STATE.md`; the phases below as numbered steps with runnable done-checks into `PLAN.md`.
- Check `brain/TOOLS.md` before writing any script. Parsing, rendering with the game's sprites and map scoring may already exist in `codebase/`; reuse and extend them. All new scripts go in `codebase/`, and `TOOLS.md` is updated in the same step.
- Write each attempt in `HISTORY.md` before trying it and close it with the result. When a discovery makes something stale, fix `STATE.md`, `PLAN.md`, `KNOWLEDGE.md` and open branches; tag wrong history entries as invalidated, never delete them.
- Sub-feature branches follow the brain's rules: one hour by the clock, or three attempts in a row with no new information, or a broken premise, and the branch is closed as unfruitful, its code discarded, the route recorded under "Dead ends", and the work returns to planning. A long training run is not an investigation: the hour counts time spent stuck, not time a planned run takes to finish.
- Keep `SESSIONS.md` current. A measurement that was not taken is written as "unknown", never estimated.
- When every phase is finished or closed, run the fold-in in `FOLDIN.md`.

## Operating mode: unattended
I will be away for the whole task. Work through every phase without waiting for me.

- Do not ask questions and do not wait for approval. Where this document leaves a choice open, take the default it names; where it names none, take the simplest reasonable option and record it in `HISTORY.md` with the alternatives and the reason.
- `STATE.md` must always say what is finished, what is running, what failed and what comes next. It is how I will catch up when I return.
- Each phase ends with a gate. If it passes, write the phase report and continue. If it fails, follow the fallback given. Only the hard stops below end the work early.
- Make everything resumable: checkpoint training runs, cache parsed data, and make every script safe to rerun.
- Prefer open-source libraries. If one fails, implement the missing part yourself.

Hard stops (record in `STATE.md`, finish anything that does not depend on the blocked step, then stop):
- the map folders are missing or unreadable
- fewer than 90% of the classic maps survive parsing and round-trip after the Phase 0 fallbacks
- the compute limit is reached

Limits:
- Treat the game install and the source map folders as read-only. Work on copies.
- You may install git, Python and Python packages, and download and build open-source code such as VCMI. Do not install anything else system-wide.
- Do not download maps or datasets from the internet.
- Keep the repo private. Do not publish, upload or push anything to a public location.
- Do not touch the final held-out check or the classic test maps (see 0.7).

## Inputs
- Classic maps: the 334 .h3m files in `GOG Galaxy/Games/HoMM 3 Complete/Maps/`.
- Random maps: HotA random-generator .h3m files in `random_maps\`. I expect about 50,000; count what is there.
- HotA templates: the 34 .h3t files in `HotA_RMGTemplates/` (tab-separated text).
- Compute limit: `<total GPU-hours, or wall-clock days>`. If I left this blank, use 72 hours of total training time on whatever hardware is present.

Work out yourself:
- Format revision of every input, read from the file headers. The classic maps are older formats (RoE/AB/SoD); the random maps are HotA format. The reader must accept every revision present.
- Hardware: detect GPU, memory and disk, and size models to fit.

### If there are too few random maps
The HotA generator runs only through the game's interface, so more maps cannot simply be scripted.
- 10,000 or more: proceed as written.
- 1,000 to 10,000: proceed, drop the larger tiers of Experiment 1, and rely more on crops.
- Under 1,000: open a branch to automate HotA's random-map screen or the editor's generator. If it closes unfruitful, generate maps with VCMI's random map generator run headless, label them as a third source ("vcmi"), and state at the top of every report that pretraining used VCMI maps. Features VCMI's generator does not cover (possibly Bulwark) then come only from whatever HotA maps exist.

## Load checking
The real target is HotA 1.8.0, which has no headless mode, so load checking has three levels. Record for every delivered map which level it reached.
1. Strict re-parse: your own reader rejects anything malformed. Always required.
2. VCMI headless load: required if VCMI accepts HotA 1.8 maps. Test this first on the HotA random maps; if VCMI rejects genuine HotA 1.8 files, record that in `KNOWLEDGE.md` and drop this level.
3. HotA itself: open a branch to script the HotA map editor into opening a file and reporting success or failure. If it works, run it on every delivered map. If the branch closes unfruitful, mark the delivered maps "not yet opened in HotA" and leave me a one-line instruction for checking them by hand.

## Compute rules
- Before Phase 1, write a compute plan in `STATE.md`: estimated cost of each planned run and the total.
- No single run may use more than 10% of the limit. Shrink a run that would.
- Reserve 15% for the final model and the deliverable maps.
- If the plan does not fit, cut in this order: (1) the Mamba backbone, (2) seeds per configuration from 3 to 2, then 1, (3) the smallest tiers of Experiment 1, (4) the U-Net vs transformer comparison (keep the U-Net), (5) training at 144×144 (train on 36–108 and say so). Record every cut.

## Scope
In scope:
- Tile content: terrain, roads, rivers, and placed objects with their type, subtype, sprite template, owner and guard size. Towns of all HotA factions.
- A templated map header: player slots, main towns and allowed factions derived from the generated towns; standard victory and loss conditions.

Out of scope (write defaults, do not model):
- Special victory/loss conditions, teams, rumors, timed events, custom heroes, quest text, seer hut and quest guard contents, town building customization, event and Pandora's box contents.
- An out-of-scope object that gets generated (e.g. a seer hut) is written with a simple default payload; list the defaults in the README.

## Phase 0: Parse, write and audit

### 0.1 Reader and writer
- First check `TOOLS.md`, then existing open-source parsers (VCMI's map loader, h3m libraries on GitHub). Reuse or wrap one if it handles HotA 1.8; otherwise extend it or write the missing parts.
- The writer emits HotA 1.8 format only. Classic maps are up-converted when read.
- Round-trip test, on all classic maps and a sample of 1,000 random maps (or all, if fewer):
  1. read A → write B → read B: the parsed structures of A and B are equal after canonicalization (compare parsed data, not compressed bytes);
  2. B passes the load check at the highest level available.
- Hand-check the new content specifically: at least one map each containing Cove, Factory and Bulwark towns and Highlands and Wasteland terrain must round-trip.
- Fallback for maps that fail: fix the parser if the failure is a pattern; otherwise exclude the map and list it in the audit with the reason.

### 0.2 Tile representation
For each level (surface and underground), store categorical layers: terrain type, road type, river type.

Do not store sprite variants or flip flags. Recompute them when writing, using the editor's transition rules (VCMI's terrain view patterns are a reference; the HotA terrains may need their own rules, learned from the random maps). Treat this autotiler as its own tested component: re-tiling a real map must give a map that loads and whose terrain types are unchanged.
- Fallback: if rule-based re-tiling is unreliable, learn a lookup from each tile's 3×3 terrain neighbourhood to the sprite variant, from the real maps.

### 0.3 Object representation
- Store objects as a list per map: (level, x, y, class, subclass, template ID, owner, guard-size bucket). Rasterize to tile layers from this list when a grid is needed.
- Vocabulary is at the template level, because footprints differ between templates of the same class. Build a lookup table keyed by template ID holding: class, subclass, footprint mask, entrance mask, allowed terrains. Build it from the templates found in the maps themselves and the game's object lists.
- Anchor collisions (e.g. a hero in a town entrance): measure them. Default handling: heroes in a separate list from static objects; any other collision keeps both objects and adds a second anchor layer when rasterizing.
- Guard-size bucket: creature count × AI value; "random count" is its own bucket.
- Blocked/passable and visitable masks are computed from the object list and lookup table. They may be model inputs but are never generated.

### 0.4 Zone layer (derived)
- .h3m files do not store zones, so derive them: segment each level into regions connected by free movement and separated by obstacles, water and guarded passages. Store a zone-ID layer and a small graph (zones as nodes, guarded or open links as edges, starting zones marked).
- Check the segmentation against random maps whose template is known (the .h3t files define the true zones and connections) and on a rendered sample of 20 classic maps.
- Fallback: if it is unstable on classic maps, drop the zone layer and use the low-resolution terrain sketch for layout conditioning.

### 0.5 Map sizes
- Train at native size for 36/72/108/144 with size-bucketed batches, size passed as a condition.
- Sizes above 144 (HotA's larger sizes): the reader, writer, autotiler and repair pass must support them. Train on them only from random maps and only if memory allows. Otherwise generate them with sliding-window sampling from the model trained at smaller sizes, and label such maps as extrapolated.
- Missing underground: a mask plus the underground on/off condition.

### 0.6 Audit report
Write `reports/phase0_audit.md`:
- counts by format revision, size, underground, player count, faction and RMG template (parsed from the map description where recorded)
- exact and near-duplicates in both sets
- vocabulary coverage in both directions: templates in the classic maps that are rare or missing in the random maps, and HotA-only content (new towns, terrains, objects) that never appears in the classic maps
- share of classic maps that use out-of-scope features
- anchor-collision rate, zone statistics, and every excluded map with its reason

### 0.7 Splits
- Deduplicate first. Keep every variant of the same scenario in the same split.
- Classic maps: test 34, validation 30, train the rest (about 270), stratified by size and player count as far as counts allow. Scale in proportion if maps were excluded.
- Random maps: hold out 2,000, or 5% if there are fewer than 40,000.
- Test maps are for final reported numbers only. Validation maps are for early stopping and model selection.
- Save the split as files and never regenerate it. If a final held-out check already exists outside the repo, leave it alone and do not read it.

### Phase 0 gate
Pass: at least 98% of classic maps and 98% of the random sample round-trip and pass the load check, the new-content check in 0.1 passes, the autotiler test passes, and the audit is written.
If 90–98% of classic maps pass after fallbacks, continue with those and say so at the top of the audit. Below 90% is a hard stop.

## Phase 1: Terrain, roads and rivers

### Milestone 1a: small-scale check
Before any large run, train the U-Net baseline on 72×72 surface-only random maps, terrain and roads only, for a short run (under 2% of the limit). Render a sample grid with the existing renderer and write the samples to .h3m through the autotiler. This proves the path from data to loadable file. Fix what breaks before scaling up.

### Milestone 1b: full Phase 1
- Model: masked (absorbing-state) discrete diffusion over the categorical layers. Change to D3PM-style or continuous diffusion over tile embeddings only if masked diffusion clearly fails in 1a; record why.
- Layers generated: terrain, road, river, and the zone-ID layer if Phase 0 kept it.
- Network: U-Net baseline, compared against a transformer on 4×4 tile patches (DiT-style). Keep the one with lower classic validation loss. Try a Mamba/state-space backbone only if both are too slow or run out of memory at 144×144.
- Conditioning, each dropped at random during training (rate 15%) so classifier-free guidance works:
  - source label: classic or random (or vcmi)
  - map size, underground on/off, player count
  - feature vector over the whole map: share of each terrain type, share of water, road density
  - for a crop: its position and size within the map
  - a 1/8-scale terrain sketch
  - No per-map ID embeddings; with one example per ID they lead to memorization.
- Augmentation: full maps plus random crops (64×64 and 96×96, on maps large enough). All flips and 90° rotations are allowed in this phase.
- Pretraining: all random training maps.
- Fine-tuning on the classic training maps: LoRA/adapters by default, low-learning-rate full fine-tuning as the comparison. Keep 20% random maps in each batch. Stop early on classic validation loss.

### Phase 1 gate
Pass: fine-tuning lowers classic validation loss below the pretrained model's, at least 90% of terrain samples re-tile and pass the load check, and no sample at the default guidance scale is flagged as a near-copy. Write `reports/phase1.md` with loss curves and sample grids.
Fallbacks: if fine-tuning does not help, lower the learning rate and raise the random share to 30%, once; if near-copies appear, stop earlier and fine-tune on crops only. If the gate still fails, continue with the best checkpoint and state the failure at the top of the report.

## Phase 2: Objects
- Generate the object list conditioned on the Phase 1 terrain. Run a short comparison (under 3% of the limit each) and keep the better by classic validation loss and pre-repair validity:
  - grid: masked diffusion over a rasterized anchor layer (about 95% or more "empty"; handle the imbalance explicitly);
  - set/sequence: a model over (template, x, y, attributes) tokens conditioned on the terrain.
  If inconclusive, use the grid model.
- No flips or rotations. Footprints are anchored at the bottom-right and mostly asymmetric, so a mirrored object matches no real template.
- Same pretrain-then-fine-tune recipe and conditioning as Phase 1, with object density and guard-strength level added to the feature vector.
- Factions: the classic maps contain no Cove, Factory or Bulwark. Generate towns with a faction attribute, and add a post-step that can reassign town factions (with matching dwellings and heroes) to a requested set, so classic-style maps can use the new towns.
- Report per-class accuracy and frequency calibration for rare object types.

### Phase 2 gate
Pass: at least 50% of generated maps pass every validity check after repair. Write `reports/phase2.md`.
Fallback: restrict the vocabulary to templates seen at least 50 times in training, retrain once, note it. Continue either way.

## Repair and validity checking (required before any map is written)
Reachability rules, documented in the README: standard movement; a path through a neutral guard counts and the guard is recorded; border guards need a reachable matching keymaster tent; quest guards count as blocked; water needs a reachable shipyard or boat (and HotA's airship equivalents where present); monoliths and subterranean gates connect their pairs.

A rule-based pass must:
- fix illegal terrain layouts so the autotiler can render every tile
- move or remove objects on terrain their template does not allow; water-dependent objects need valid water access
- remove or resolve overlapping footprints
- pair subterranean gates and two-way monoliths; give every one-way entrance an exit
- make every object entrance reachable
- connect roads without dead ends, unless a dead end ends at an object or map edge
- check that every starting town/player can reach the others
- build the header: player slots, main towns, allowed factions
- report fairness per player: resources, mines and towns within 2 days of movement of each start

Then write the .h3m and run the load check. Log every repair, per map. A map that cannot be repaired is rejected and counted, not delivered.

## Phase 3: Preference input (the extension)
Start only when the Phase 2 gate has passed or its fallback is done.
- Command-line tool in `codebase/`: given one or more reference .h3m files plus size, underground, player count, factions and a count, write that many maps.
- Default mode: feature conditioning. Compute the feature vector, sketch statistics and zone-graph statistics of each reference; average them for a collection (or sample one reference per output map); generate with the "classic" label.
- Remix mode: partial noising of a single reference at a chosen noise level (default 0.5), and inpainting that keeps starting areas fixed.
- Check: pick two contrasting groups from the classic test maps (e.g. water-heavy and landlocked). Generate from each. Maps generated from a group should be closer to it than to the other on terrain mix, water share, object density, town count and guard strength. Report the result either way.

## Fallback deliverable: template generator
If the Phase 2 gate fails even after its fallback, also build the low-risk route: derive a HotA template (.h3t) from the selected reference maps (players, size, zones, terrain mix, factions, treasure and monster levels, connections) so HotA's own generator builds the map. Validate each template by parsing it back and comparing its fields against the 34 shipped templates' structure. Leave me one line on how to try it in the game.

## Experiments
Run each configuration with 3 seeds (subject to the compute rules); report mean and spread. Same noise schedule and loss weighting everywhere; loss in bits per tile.

1. Random-map count: pretrain on 2k / 5k / 10k / 20k / 50k random maps (the tiers that exist), fine-tune each the same way, plot classic validation loss.
2. Classic-map count: fine-tune on 90 / 180 / 270 classic training maps (nested subsets), plot the same loss.
3. Sampling modes, each on training and test classic maps:
   - unconditional with the "classic" label at guidance scales 1, 2, 4 and 7
   - feature-conditioned on a given map's features
   - partial noising at 0.25 / 0.5 / 0.75
   - inpainting with starting areas fixed

Experiments 1 and 2 may use the Phase 1 layers only if compute is tight. Report test-set loss once, for the final model.

## Evaluation
- Validity: pass rate before and after repair, and repairs per map.
- Load: how many delivered maps reached each load-check level.
- Statistics, generated vs classic: terrain histograms, object frequencies, guard-to-treasure distances, road shape and zone-graph statistics. Reuse the existing scoring scripts where they fit.
- Baselines on the same statistics: (a) HotA random maps, (b) classic test maps vs classic training maps. These are the floor and the ceiling.
- Classifier test: a small classifier telling classic from generated maps; report accuracy (closer to 50% is better) beside the same test for random vs classic.
- Memorization: nearest training map for each generated map by a shift-tolerant tile-level similarity. Near-copy threshold: the 1st percentile of distances between classic test and classic training maps. Report partial noising and inpainting separately, with distance to the source shown on its own.
- Generalization: quality of maps conditioned on test classic maps vs training classic maps.
- Playability smoke test: if VCMI loads the maps, run a headless AI-vs-AI game per delivered map with a turn cap; report whether it runs, who wins and the turn count. Otherwise write "unknown".
- Preview PNGs of a sample grid for each sampling mode, rendered with the game's sprites.

## Deliverables
- Everything in `codebase/`, listed in `brain/TOOLS.md` with what each script does and when to use it
- `codebase/README.md`: how to run everything, and every default chosen
- `reports/`: the Phase 0 audit, the Phase 1–3 reports, and one report per experiment with plots and renders
- `reports/final_summary.md`: one page on what worked, what failed, which gates passed, which fallbacks, branches and compute cuts were taken, and the three changes most likely to improve results
- 20 generated HotA-format .h3m maps in `output/`, passing the validity checks, with previews, repair logs, nearest-neighbor distances, load-check level and smoke-test result. Spread them across sizes, factions (including Cove, Factory and Bulwark) and sampling modes; none flagged as a near-copy. If fewer than 20 qualify, deliver those and give the count.
- The brain, folded in per `FOLDIN.md`

## Standing rules
- Never train on the classic validation or test maps. Never tune, select models or stop early against the test maps.
- Report results as they are. A failed gate, a closed branch, a skipped experiment or a weak result is stated plainly in its report and in the final summary.
