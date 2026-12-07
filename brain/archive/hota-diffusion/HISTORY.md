# History

> Append-only. Never delete; tag entries INVALIDATED / SUPERSEDED with a pointer.
> `<D>` = `C:\Users\ZackA\homm3-data`.

### H1 — DECISION — load task v4; archive learned-terrain unverified
- **When:** 2026-12-05T11:25-07:00
- **Step / branch:** P0 / main
- **Decision (user):** task v4 (`docs/task_v4.md`) is the feature definition; unattended mode.
- **Action:** the previous feature `learned-terrain` (S1-S3 rule fixes done and committed, S4-S6
  diffusion reformulated, S7 verify never run) is replaced. Its brain moved to
  `archive/learned-terrain/` without fold-in (not verified); its rule fixes stay in the generator.
- **Defaults taken (task leaves open):** compute limit 72 GPU-h (task default); 2 seeds per
  configuration (compute cut rule 2; plan in STATE); Mamba not planned (cut rule 1). Data and runs
  under `<D>` (outside OneDrive). Commit locally at phase milestones; never push.
- **Prior compute:** smoke tests of the layout model, ~0.05 GPU-h.
- **Outcome:** WORKED

### H2 — DISCOVERY — 4 HotA random maps, not ~50,000
- **When:** 2026-12-05T11:25-07:00
- **Step / branch:** P0.0 / main
- **Check:** `find "GOG Galaxy/Games/HoMM 3 Complete/random_maps" -type f` -> 4 `.h3m` (208 KB);
  `HotA_RMGTemplates/` 34 `.h3t`; `Maps/` 334 `.h3m` (+ Tutorial.tut, readme.txt).
- **Learned:** under 1,000 random maps: the task opens a branch to automate HotA's RMG; if it closes
  unfruitful, VCMI's RMG run headless supplies the random maps, labelled "vcmi". 49,991 VCMI maps
  already exist (`<D>\rmg_pretrain\v1`, commit c772cdc).
- **Pruned:** P0.0 added; branch B1 opened.

### H3 — ATTEMPT — B1: drive HotA's random map generator from a script
- **When:** 2026-12-05T11:25-07:00
- **Step / branch:** P0.0 / B1
- **Hypothesis / intent:** HotA's generator can be scripted (CLI, or GUI automation of the map
  editor's random-map dialog), giving HotA-native random maps.
- **Action / check:** (a) looked for a generator: `HotA_settings.ini` has a [Map Editor] block with
  RMG Template, Player Count, Computer Count, Water, Monsters, so the editor has an RMG; the
  executables and DLLs are packed (no readable strings), no command line. (b) `pip install
  pywinauto` to drive the dialog: denied by the session's permission policy ("Undermining
  Oversight"). Not worked around.
- **Outcome:** FAILED
- **Learned:** HotA RMG maps need desktop GUI automation, not available in this session.

### H4 — BRANCH-CLOSED — B1 and B2 closed unfruitful (GUI automation not permitted)
- **When:** 2026-12-05T11:26-07:00
- **Step / branch:** P0.0, P0.1L / B1, B2
- **Result:** B1 CLOSED-UNFRUITFUL (premise invalidated by H3b). B2 (script the HotA editor as load
  check L3) needs the same GUI automation: closed without attempts.
- **Pruned:** P0.0: random maps = 49,991 VCMI maps, source "vcmi"; every report starts with that
  statement. Load check L3 dropped: delivered maps marked "not yet opened in HotA" with a one-line
  manual instruction. Dead end recorded in KNOWLEDGE.md. P0.0 DONE.

### H5 — ATTEMPT — P0.7 splits made first (needed before anything reads test maps)
- **When:** 2026-12-05
- **Step / branch:** P0.7 / main
- **Hypothesis / intent:** splits must exist before field defaults, object library or autotiler
  tables are harvested, so nothing is derived from classic test maps.
- **Action:** `codebase/tools/make_splits.py`: exact duplicates (md5 of decompressed bytes: none)
  and near-duplicates (same size, >= 0.75 of terrain tiles equal under one of 8 symmetries) grouped
  with union-find; threshold from the measured gap (derivatives >= 0.90, likely relatives
  0.75-0.81, unrelated <= 0.71). Stratified by size (S/M/L/XL/H+) x players (2/3-4/5-8), largest
  remainder per stratum, seeded group order. Random: 2,000 of 49,991 VCMI maps held out by md5 of
  the id.
- **Check:** `python tools/make_splits.py` then `--check`
  ```
  classic test 34 / val 30 / train 270; 48 multi-map groups (105 maps), none split across sets
  random_holdout 2000, random_train 47991   OK
  ```
- **Outcome:** WORKED
- **Learned:** the classic folder holds 68 HotA sub-9 maps (+4 sub-3, +3 sub-1): HotA's official
  maps; 65 of the 80 maps in the HotA mod's map zips are byte-identical to classic maps.

### H6 — ATTEMPT — P0.1 up-conversion to HotA 1.8.0 (sub 9) by an upgrade codec
- **When:** 2026-12-05
- **Step / branch:** P0.1 / main
- **Hypothesis / intent:** the codec describes the layout once, so re-encoding a parsed old map
  under sub-9 features while supplying fields the old format lacks gives a faithful up-conversion
  without a per-section converter.
- **Action:** `h3m/upgrade.py` (UpgradeCodec, defaults = most common value per field path and
  object class in 67 genuine HotA 1.8.0 maps from classic train/val + non-classic HotA mod maps;
  bitmask growth rules; RoE 0xFF ids -> 0xFFFF; semantic conversions for hero exp, AB hero spell,
  RoE seer quest), `h3m/canon.py` (canonical comparison). Target sub 9: every non-test sub-9 map
  carries version 1.8.0 (HotA_Setup.ini: 1.8.0).
- **Check:** upgrade -> encode -> decode -> compare(canonical(A), B) on classic train
  ```
  first: equal 80 of 270 (resources lists overwritten: `k not in d` on a list tests values;
         hero exp/spell and RoE quest structures differ)
  after fixes: equal 270 of 270
  ```
- **Outcome:** WORKED

### H7 — DISCOVERY — VCMI loads genuine HotA 1.8 maps headless (load level L2 kept)
- **When:** 2026-12-05
- **Step / branch:** P0.1L / main
- **Action:** `Vcmi.load_map` in `tools/vcmi_rmg.py`: CMapService::loadMap(buffer, size, name,
  mod "core", encoding "CP1252", callback) in the installed VCMI_lib.dll; `tools/load_check.py`
  (L1 strict re-parse incl. zero trailer, L2 in worker processes).
- **Check:** the 4 HotA random maps (sub 6/7) + 6 classic: all load; a truncated file is
  rejected ("Attempt to access invalid index 32 of type terrain"); garbage in the trailer is
  accepted by VCMI (so L1 checks the trailer). Mod name "" fails with "Failed to find mod".
- **Outcome:** WORKED
- **Learned:** L2 = VCMI headless load is available and fast; recorded in KNOWLEDGE.

### H8 — ATTEMPT — P0.1 single writer (object list -> HotA 1.8.0) and tables from non-test maps
- **When:** 2026-12-05
- **Step / branch:** P0.1 / main
- **Hypothesis / intent:** one writer serves converted VCMI maps and generated maps: library
  templates and default bodies (in-scope fields set), header from the towns.
- **Action:** `mapgen/writer.py` (Obj, autotile, build_h3m, default_body, make_template,
  classes_for_def); `tools/build_tables.py` rebuilt `library.json`/`header_defaults.json` (889
  object types, 3,171 templates, from up-converted classic train/val + HotA random + non-classic
  HotA mod maps) and `tiles.json` (304 maps; Highlands 586 / Wasteland 446 fine keys);
  `tools/roundtrip_check.py`.
- **Check:** `python tools/roundtrip_check.py --random 60`
  ```
  first: VCMI maps fail on highlandsWaterfalls/waterfalls (no h3m id in the vocabulary; its
         sprites AVLwtf0x are class 139/17 in h3m maps) and HotA random maps fail L1 (the game
         leaves non-zero trailer bytes, copied into B)
  after fixes (sprite -> class fallback; writer always emits the 124-byte zero trailer):
         hota 4/4, vcmi 56/56 equal + L1 + L2; Cove 29, Factory 23, Bulwark 24, Highlands 29, Wasteland 28 maps
  ```
- **Outcome:** WORKED (full run pending: H9)

### H9 — DECISION — P0.4 zone layer: kept as derived graph for evaluation/preference; conditioning uses the 1/8 sketch
- **When:** 2026-12-05
- **Step / branch:** P0.4 / main
- **Action:** `mapgen/zones.py` (walkable land minus permanent footprints and monster zones of
  control, 8-connected components >= 12 tiles; guard/teleport edges; start zones);
  `tools/zone_check.py --n 600 --render 20`.
- **Check:**
  ```
  600 VCMI maps vs their template (land zones merged along unguarded/wide links):
    major zones (>= 1% of level tiles): exact 0.335, within +-1 0.582, corr 0.719,
    mean ratio 1.164 (expected mean 10.98, ours 10.45); all zones ratio 2.118
  classic train/val: major mean 6.65, all-zones mean 39.89
  renders (reports/phase0_zones/): regions follow guards, water and obstacle walls; dense
    obstacle maps (War of the Mighty) give thin corridor-shaped zones, as walkable space really is
  ```
- **Outcome:** PARTIAL. The counts track the templates (corr 0.72), but they are not exact.
  Zone ids are arbitrary labels: a denoiser cannot predict them per tile, and they would need
  permutation-invariant losses.
- **Decision (default, unattended):** do not diffuse zone ids. Use the zone graph statistics
  (major-zone count, guard edges, start-zone sizes, reachability) in evaluation, the repair check
  and the preference feature vector. Layout conditioning gets the task's fallback, the 1/8
  terrain sketch.
  Alternatives considered: a per-tile zone-boundary channel (rejected: thin corridors make it
  noisy), and zone ids with Hungarian matching (rejected: cost, plus no evidence it helps).

### H10 — ATTEMPT — P0.2 autotiler test and P0.5 sizes above 144
- **When:** 2026-12-05
- **Step / branch:** P0.2, P0.5 / main
- **Action:**
  - `tools/retile_check.py --vcmi 40`: keep the terrain/road/river types, drop every sprite view
    and flip, recompute them with `mapgen.writer.autotile`, write the map and load-check it.
  - `tools/sizes_check.py`: 180/216/252 maps, each with and without underground. They are tiled
    from a 144 VCMI record, then go through autotiler, writer, re-read, zones and load check.
- **Check:**
  ```
  retile: 74/74 types unchanged + L2 (classic val 30, HotA 4, VCMI 40)
          exact sprite agreement 14-19% terrain, ~40% road/river: by design, sprites are sampled
          per neighbour pattern; the original sprite is one the tables allow for its pattern in
          86.7% (classic val), 88.4% (HotA), 80.0% (VCMI); unseen patterns 0-0.07%
  sizes:  180/216/252 x {1,2} levels: 6/6 re-read identical + L2 (up to 18,316 objects)
  a terrain-only map (no objects, no players) also loads at L2 (needed for the Phase 1 gate)
  ```
- **Outcome:** WORKED
- **Learned:** large sizes need nothing special in reader/writer/autotiler/zones. Training at
  sizes above 144 is left out: no classic data exists there, and memory and compute are better
  spent at 36-144. Large maps will be made by sliding-window sampling and labelled extrapolated.

### H11 — DECISION — Phase 1 model inputs, conditioning and backbones (defaults, unattended)
- **When:** 2026-12-05
- **Step / branch:** P1 / main
- **Decision:**
  - Channels are terrain, road and river only. The obstacle channel of the pre-task code moves
    to Phase 2 (obstacles are objects).
  - Levels are generated independently, with an underground flag.
  - Conditions, each dropped independently at 15%: source (vcmi / classic / hota), players,
    feature vector (`mapgen/features.py`, 21 values: terrain shares, rock, road, river, object
    and monster density, towns, players, guard strength, mines, underground), the 1/8 terrain
    sketch (per tile) and crop (crop side / map side). Always given: underground, size,
    per-tile map coordinates plus on-map flag (these give the crop position).
  - Batches mix crop 64 (40%), crop 96 (30%) and whole maps of one size bucket (30%; canvas 40,
    72, 112, 144). Batch size is scaled so memory stays flat.
  - Pretraining uses random maps only (VCMI train + 4 HotA). Fine-tuning uses 80% classic and
    20% random per batch.
  - Backbones: U-Net 27.9M params (~200 ms/step, batch 32 at crop 64) vs DiT on 4x4 patches,
    d=384, 12 blocks, 30.0M params (~110 ms/step). DiT position comes from the map coordinates
    (sin/cos), so it works at any size.
  - LoRA: rank 16 on every Linear/Conv in the blocks; condition embeddings and head trainable
    (2.7M / 2.2M trainable).
  - Validation loss: source, players and crop given; features and sketch dropped. Mask ratios
    0.25/0.5/0.75/1.0, crop 64 plus every whole-map size bucket. `classic_val` is the
    early-stopping and selection metric (classic val split only).
- **Alternatives considered:**
  - Joint two-level generation: rejected for now, it doubles the channels and memory.
  - Keeping obstacles in Phase 1: rejected, the task puts obstacles with objects.

### H12 — DISCOVERY — two pipeline bugs found while running in parallel
- **When:** 2026-12-05
- **Step / branch:** P0.1 / main
- **What:**
  - **Deadlock.** The full round-trip hung inside `load_check.vcmi_check`: 6 workers at ~10 CPU-s
    each, no progress for 30+ min. The parent wrote all ~220 paths to a worker's stdin before
    reading its stdout. Once the worker's stdout pipe filled, both sides blocked. Small runs (60
    maps) never fill the pipe. Fix: stdin is fed from a thread. The run restarted with 4 workers.
  - **Overwritten file.** My new `tools/build_vocab.py` wrote to `mapgen/data/object_vocab.json`,
    which is the existing VCMI<->h3m name vocabulary used by `h3m/layers.py`. The restarted
    round-trip failed with `KeyError: 'tokens'`. Fix: the template vocabulary moved to
    `mapgen/data/template_vocab.json` and the original was restored with `git checkout`. The VCMI
    dataset encode had finished before the overwrite, so no records were affected.
- **Learned:** before writing into `mapgen/data/`, check the name is free. Subprocess pipes must
  be read while writing.

### H13 — ATTEMPT — P2.R repair pass and its classic sanity baseline
- **When:** 2026-12-05
- **Step / branch:** P2.R / main
- **Action:** `mapgen/repair.py` (rules C1-C8, check + repair) and `tools/repair.py` (--check / --fix).
- **Check (classic val, 30 maps):**
  ```
  first version: C2 dropped 86-12,641 objects per map. Hand-made maps put decorations and overlays
    on any terrain and anchor them up to 8 tiles past the edge -> C2 now checks only objects with
    an entrance (anchor in the map, terrain allowed by the template)
  C6 failed on maps whose starts are joined by sea -> on a level with a boat or shipyard, water
    connects
  final: raw 5/30 pass (C2 18, C7 17, C6 5, C1/C3/C4/C5 1 each); after repair 27/30
    (left: C6 3 [teleport types not modelled], C4 1 [7 vs 6 gates], C5 1 [one-player map])
  ```
- **Outcome:** WORKED (the rules are the Phase 2 validity checks; classic maps break them by design)

### H14 — RESULT — Phase 0 gate: PASS
- **When:** 2026-12-05
- **Step / branch:** P0-GATE / main
- **Check:** `python tools/roundtrip_check.py --classic --random 1000 --jobs 4` and `python tools/audit.py`
  ```
  classic 334/334 equal + L1 + L2 (100%); random 1000/1000 (996 VCMI + 4 HotA) equal + L1 + L2
  new content among passing maps: Cove 472, Factory 443, Bulwark 420, Highlands 483, Wasteland 479
  autotiler 74/74; sizes 180/216/252 6/6; audit reports/phase0_audit.md; no excluded maps
  ```
- **Outcome:** WORKED. Phase 0 gate passes, no fallbacks needed.
- **Found in the audit:**
  - 12 classic maps are larger than 144 (252: 9, 180: 2, 216: 1). The task says sizes above 144
    are trained only from random maps, and there are no random maps above 144. So
    `LayoutSet`/`ObjectSet` now cap training and validation levels at 144 (`max_size=144`).
  - The classic maps use random-monster objects (classes 71-75, 162-164: 37k instances) that VCMI
    maps never contain (VCMI resolves them to specific creatures). Magic clouds, kelp, holes,
    favourable winds and events are also absent from VCMI. Only fine-tuning can teach these.
  - 98.5% of classic maps use at least one out-of-scope feature (town customization 83%, timed
    events 81%, seer huts 67%, ...).

### H15 — DISCOVERY — P1a: data -> .h3m path works; samples collapse to one layout (joint condition dropout missing)
- **When:** 2026-12-05
- **Step / branch:** P1a / main
- **Action:**
  - Trained a U-Net on 72x72 surface VCMI maps, terrain+road only: 0.75 h, 9,150 steps.
    Throughput was reduced for ~15 min while two smoke tests shared the GPU.
  - `tools/eval_layout.py --sizes 72 --n 16 --source 0 --surface-only --fix-none river`.
- **Check:**
  ```
  16/16 samples -> autotiler -> writer -> L1 + L2 (VCMI loads them); no near-copy (max NN agreement 0.39)
  but: samples share ~56% of tiles pairwise across seeds (real VCMI 72x72 maps: 11.6%); same mix
  (snow top, swamp/grass middle, sand bottom); mirroring the x-coordinate input mirrors the output
  (0.585 vs 0.274), so layout follows absolute position, not the revealed tokens
  fully-masked marginals are near-flat -> the collapse comes from the conditioning the sampler uses
  ```
- **Outcome:** PARTIAL. The P1a done criterion (samples pass L1 + L2) is met, but sample quality
  is not acceptable.
- **Cause (hypothesis, tested in H16):** conditions were dropped independently at 15% each. The
  sampler's input (features, players and sketch all dropped) was therefore seen in ~0.2% of
  training items, and fully unconditional in 0.15^5.
- **Fix:** keep the task's independent 15% drops and add a joint drop of all conditions at 10%
  (`model.P_DROP_ALL`). The first P1b U-Net run (0.2 h) was stopped and restarts after the check.

### H16 — CHECK — P1a2: joint condition dropout reduces the sample collapse
- **When:** 2026-12-05
- **Step / branch:** P1a / main
- **Action:** same setup as H15 with `P_DROP_ALL = 0.10`: 0.30 h, 5,650 steps. `eval_layout --sizes 72
  --n 16 --source 0 --surface-only --steps 48 --fix-none river --no-load`.
- **Check:**
  ```
  pairwise terrain agreement between samples: 0.416  (H15: 0.56; classic val 72x72: 0.171; VCMI: 0.116)
  water share 0.278 (classic val 0.216); regions 2.62 (val 2.20); near-copies 0/16 (max NN 0.35, thr 0.97)
  ```
- **Outcome:** PARTIAL PASS. Layouts now differ in arrangement; shared water and sand corners keep
  agreement above the real-map level, and the output is speckled after only 0.3 h. Proceeding to P1b
  (2 h runs). The diversity metric is re-checked on the P1b models.

### H17 — DECISION — Faction reassignment: towns, dwellings, heroes
- **When:** 2026-12-05
- **Step / branch:** Phase 2 / main
- **Action:** `tools/build_dwellings.py` -> `mapgen/data/dwellings.json`, built from VCMI's dwelling
  config and the HotA mod's JSON: 99 creature-generator subclasses -> faction and level, including
  Cove 92-98, Factory 103-110 and Bulwark 111-117. Factory level 1 (Halfling) is overridden from
  neutral to factory. `Generator.reassign_factions` now also changes each faction dwelling within 30
  tiles (Chebyshev) of a fixed-faction town to that town's faction, keeping the same level.
- **Defaults:** `DWELLING_RADIUS = 30`. Neutral, multi-creature and unmapped dwellings (subs 53,
  73-76, 79, 91, 99) are left as they are. Heroes: the writer sets `generate_hero=1` at each player's
  main town, so the game creates a start hero of the town's faction. The vocab has no class-34 map
  heroes, so there is nothing else to reassign. Prisons are kept.
- **Check:** unit test: a Castle town reassigned to Factory turns a nearby Rampart level-3 dwelling
  into factoryLevel3; a dwelling 50 tiles away keeps its faction.

### H18 — INCIDENT — P1b U-Net run stalled (~10x slow) when launched detached
- **When:** 2026-12-05
- **Step / branch:** P1b / main
- **Action:** the P1b chain launched with `nohup ... &` logged no step in ~10 min, with the GPU at
  6-18% and the trainer blocked in `backward()` (py-spy). Stopped; profiled each batch mode:
  ```
  U-Net B=32 (cudnn benchmark): crop64 199 ms 4.5 GB peak | crop96 233 ms 5.3 GB | full36 133 ms
  full72 145 ms 3.9 GB | full108 184 ms 4.5 GB | full144 186 ms 6.2 GB      (8 GB card, ~1.9 GB used by the desktop)
  foreground trainer: 4.9-5.0 it/s after a ~150 s cudnn warm-up, torch max reserved 6.74 GB
  ```
- **Cause (likely):** caching allocator plus desktop use exceeded 8 GB, so Windows spilled into
  shared system memory.
- **Fix:** `train_layout.py` caps the allocator at 80% of VRAM (`MAPGEN_GPU_FRACTION`), and the
  chain runs as a tracked background task. Wasted: 0.17 h (stalled run) + 0.1 h profiling, both
  logged in the ledger.

### H19 — DISCOVERY — Playability smoke test: VCMI 1.7.5 headless AI game crashes -> "unknown"
- **When:** 2026-12-05
- **Step / branch:** Evaluation / main
- **Action:** `VCMI_client.exe --headless --testmap "Maps/A Warm and Familiar Place"` (a classic map,
  unmodified copy in VCMI's user Maps folder), once with the built-in server and once against a
  separately started `VCMI_server.exe --port 3031` with `-d --serverport 3031`.
- **Check:** both crash ~0.1 s after "Starting debug test with file": "Disaster happened. Attempt
  to read from 0x30" in the MainGUI thread (and 0x98 in runNetwork). This happens on an original
  classic map, so the crash is in VCMI's headless test-map path, not in our maps.
- **Decision:** the task allows "unknown" when the headless game cannot run. Running without
  `--headless` would open game windows on the desktop (too close to the GUI-automation ban, H4),
  so it is not done. Building a patched VCMI is possible but costly; revisit only if time remains.
  The smoke-test column says "unknown (VCMI headless test-map mode crashes, H19)".

### H20 — DISCOVERY — Classic val rises during random-map pretraining; fine-tunes start from last.pt
- **When:** 2026-12-05
- **Step / branch:** P1b / main
- **Action:** U-Net pretrain on VCMI random maps, 2 h, 33,663 steps (`<D>/runs/p1_unet_pre`).
- **Check:** random_val (nats/tile) falls 0.885 (step 2k) -> 0.705 (end); classic_val rises
  1.455 (step 2k) -> 2.138 (end). Pretraining has no classic-labelled levels, so the classic label
  is unseen and the model increasingly predicts random-map structure. The rise is mostly in the
  72 and 144 buckets (full72 1.94 -> 3.38).
- **Decision:** `best.pt` (selected on classic_val) is the undertrained step-2k checkpoint. That
  makes it a poor starting point for fine-tuning. The P1b chain was paused after the DiT pretrain
  and the LoRA fine-tunes were restarted from `last.pt` (`runs_p1b_ft.log`). Backbones are
  compared on random_val at equal hours (pretraining quality) and on classic_val after the
  fine-tune (the target). The main pretrain uses random_val for checkpoint choice.

### H21 — DECISION — Backbone: DiT (transformer) over U-Net
- **When:** 2026-12-05
- **Step / branch:** P1b / main
- **Action:** each backbone had a 2 h pretrain on VCMI random maps, then a 0.5 h LoRA rank-16
  fine-tune (80% classic / 20% random per batch, lr 5e-4, early stop 6 evals), started from `last.pt` (H20).
- **Check (nats/tile):**

  | | U-Net (30.3M) | DiT (30.0M) |
  |---|---|---|
  | pretrain random_val, end | 0.705 | 0.62 |
  | pretrain speed / memory | ~5 it/s, 6.3 GB | ~8 it/s, 3.0 GB |
  | fine-tune best classic_val | 0.826 (budget end) | 0.721 (early stop) |

- **Decision:** DiT. It is better on both metrics and 1.6x faster. The main pretrain is a wider
  DiT (d=512, 8 heads, 49.4M; 6.1 it/s, 4.1 GB), 6.5 h, cosine decay to 10%, best.pt on
  random_val (`<D>/runs/p1_main_pre`). It is a new model, so it starts from scratch rather than
  from the 2 h DiT. Ledger: U-Net pre 2.00, DiT pre 2.00, FTs 0.50 + 0.45, profile 0.07 GPU-h.

### H22 — DECISION — Layout sampling: 256 steps, temperature terrain 0.8 / road 1.0 / river 1.0
- **When:** 2026-12-05
- **Step / branch:** P1b / main
- **Action:** `eval_layout` on the DiT LoRA fine-tune (classic val reference, 8 samples per size
  and level) with six settings.
- **Check:**

  | steps / T (terrain,road,river) | regions | water | road | river | agreement@72 |
  |---|---|---|---|---|---|
  | val maps | 7.69 | 0.249 | 0.036 | 0.028 | 0.171 |
  | 64 / 1.0 | 2.47 | 0.237 | 0.061 | 0.026 | 0.147 |
  | 256 / 1.0 | 3.25 | 0.234 | 0.052 | 0.023 | 0.171 |
  | 256 / 0.8 | 5.09 | 0.296 | 0.009 | 0.003 | 0.216 |
  | 256 / 0.8,1.0,1.0 | 4.59 | 0.274 | 0.049 | 0.021 | 0.221 |

  At T=1 the terrain is speckled into many small patches. T=0.8 gives coherent land masses but
  nearly removes roads and rivers.
- **Decision:** 256 steps with temperature (0.8, 1.0, 1.0). This is the default in `pipeline.py`
  (`LAYOUT_TEMPERATURE`), `prefgen.py` and `eval_layout.py`. Chosen on val only.

### H23 — DECISION — Phase 1 gate PASS; LoRA vs full tied, full fine-tune is the default layout model
- **When:** 2026-12-06
- **Step / branch:** P1b / main
- **Action:** LoRA rank 16 (lr 5e-4) and full fine-tune (lr 5e-5) of the main pretrain
  (`p1_main_pre/best.pt`, step 128k), 80/20 classic/random, early stop 8 evals. Then `loss_eval`,
  `eval_layout` and `evaluate --ref val`.
- **Check:** classic val 0.322 (LoRA) vs 0.319 (full) bits per tile; pretrained 1.957. Loading
  32/32 for both. Near-copies 0/32 (task threshold 0.312 from val->train; max tile agreement 0.65).
  Samples: full has more regions (5.9 vs 3.8, val 7.7) but more water (0.33 vs 0.27, val 0.25).
- **Decision:** gate passes. A 1% loss difference is a tie at one seed. The default is the full
  fine-tune, by the pre-stated criterion (classic val loss), set in
  `mapgen/data/default_models.json` (path under `~`, expanded by prefgen). Report: `reports/phase1.md`.
  Known gaps: too much water, too few regions, too few rivers.

### H24 — INCIDENT — Grid object model out of GPU memory at step ~1,000 (fixed, rerun)
- **When:** 2026-12-06
- **Step / branch:** Phase 2 grid vs set / main
- **Action:** `train_objects.py --kind grid --hours 1.5` (first comparison run).
- **Check:** CUDA OOM in `grid_loss`, which allocated a 788 MB fp32 copy of the full 2,527-class
  logit map. Peak was 6.55 GB against the 6.4 GiB cap. Full-map batches also overshot the tile
  budget: batch size was scaled by map size, not by the padded canvas (size 36 -> 51 levels of 40x40).
- **Decision:** select the masked tiles before the fp32 cast, and scale whole-map batches by the
  padded canvas (`objdata.ObjectSet.batch`). A full-map-only stress test peaks at 6.01 GB. Rerun of
  the comparison; the failed run is kept as `p2_grid_cmp_oom` (0.11 GPU-h in the ledger under
  `p2_grid_cmp`; the stress test is `tmp_p2_stress`, 0.04 h).

### H25 — DECISION — Object representation: grid over set
- **When:** 2026-12-06
- **Step / branch:** Phase 2 / main
- **Action:** grid (32.9M) and set (31.8M, 768 slots, 32x32 crops) models, each trained 1.5 h
  (2.1% of the 72 h limit) with 20% classic maps per batch. Both `last.pt` evaluated by
  `eval_objects.py` on the same 128 classic val 32x32 crops (36,009 real objects).
- **Check:**

  | | grid | set |
  |---|---|---|
  | bits per object (NLL bound) | 12.76 | 14.10 |
  | generated / real objects | 0.82 | 1.75 |
  | class-mix JS divergence vs real | 0.092 | 0.097 |
  | C2 (terrain not allowed) per 100 objects | 1.4 | 7.1 |
  | C3 (blocked entrances) per 100 objects | 5.0 | 17.8 |

  The set trainer reported slots_lost = 56 (objects that did not fit in 768 slots) at the end.
- **Decision:** grid, which wins on every measure. The object pretrain continues the grid run for
  4.5 h (cosine to 10%, best on random_val), then a full fine-tune (lr 5e-5, 80% classic, early
  stop 8), then `eval_objects --full` (`<D>/runs_p2main.log`). One seed each.

### H26 — DISCOVERY — Object fine-tune overfits; whole-map pipeline fixes (padding token, partial templates)
- **When:** 2026-12-06
- **Step / branch:** Phase 2 / main
- **Action:** grid object pretrain 4.5 h more (`p2_grid_pre`, from the comparison run, cosine to
  10%), then a full fine-tune (lr 5e-5, 80% classic, early stop 8). Then the first whole-map runs.
- **Check:** pretrain random_val 2.795 -> 2.667 nats; classic_val flat at 5.72-5.76 throughout.
  The full fine-tune never improved classic_val (best 5.740 at step 3k, 5.850 at the early stop,
  step 11k): it overfits the 446 classic levels at once. Whole-map generation failed twice:
  (1) `grid_sample` returned padding tokens (id 2527) on padded canvases, so `eval_objects --full`
  crashed; (2) vocab templates are partial (`parse_tkey`: no terrain_menu/group/pad16), so the
  writer crashed on the first map with objects. `add_lora` also did not know the object model's
  `heads`.
- **Decision:** padding -> empty in `grid_sample`; `spec_to_h3m` completes partial templates via
  `writer.make_template` (library template when known); `add_lora` finds `heads`. A LoRA rank-16
  fine-tune (lr 2e-4) is tried as the less overfitting option. New `tools/generate.py`
  (unconditional whole maps, gate statistics, load check). Smoke test, one 36x36 map on the CPU:
  invalid before repair (C2-C5, C7, C10), valid after, L1 + L2 load (`reports/fig/p2_smoke_36.png`).

### H27 — RESULT — Object model chosen (tie), Phase 2 gate PASS (16/20 valid after repair)
- **When:** 2026-12-06
- **Step / branch:** Phase 2 gate / main
- **Action:** LoRA rank-16 fine-tune of `p2_grid_pre` (lr 2e-4, 80% classic, early stop 8), then
  `eval_objects --full` on pretrain, full FT and LoRA FT (`<D>/eval/p2_final.json`). Default object
  model set in `default_models.json`. Gate: `tools/generate.py --out <D>/eval/p2_gate --n 20`.
- **Check:** LoRA best at step 500, early stop at 4,500 (classic_val 5.770). Bits per object 12.585
  (pre) / 12.580 (full FT) / 12.599 (LoRA); count ratio, JS, C2/C3, accuracy all equal within noise.
  Specific monsters x4.5, creature banks x2.7, resources x2.3 too often; HotA terrain patches
  (magic clouds x0.01, favorable winds x0.16) almost never. Gate: 0/20 valid before repair, 16/20
  (0.80) after; failures C5 x3, C6 x4, in three 36x36 maps and one 72u map; load L1 20/20, L2 20/20.
- **Decision:** default objects = full FT (`p2_grid_ft/best.pt`), lowest bits per object, the
  criterion fixed in advance, reported as a tie. Gate passed; the repair is not changed after
  seeing the gate (small-map town loss is a known gap). `reports/phase2.md` written.

### H28 — RESULT — Phase 3 contrast check 8/10 on test (7/10 on val); experiment id-file bug fixed
- **When:** 2026-12-06
- **Step / branch:** Phase 3 / main
- **Action:** `contrast_check.py --split val` (pipeline check), then `--split test` once with the
  default models. Prepared `tools/run_experiments.sh` (E2: 90/180/270 classic maps x 3 seeds, full FT
  of p1_main_pre capped 0.75 h; E1: 30M DiT 0.75 h pretrain per random tier x 3 seeds + 0.5 h FT).
- **Check:** test: terrain mix, water, objects pass for both groups; towns fail for water-heavy (0.121
  vs 0.120), guard fails for landlocked. 8/16 test-reference maps valid after repair. While preparing
  E2, `train_layout.py` read `--classic-ids` with `.split()`, but classic names contain spaces: every
  subset would have matched almost nothing.
- **Decision:** report as is (`reports/phase3.md`). Id files are now read line by line (90 -> 88 maps,
  180 -> 175, 270 -> 259; the rest exceed the 144 size cap). E2 then E1 started (`<D>/runs_e2.log`,
  `<D>/runs_e1.log`), about 22 GPU-h.

### H29 — DECISION — Second machine (Thor) runs Experiment 1
- **When:** 2026-12-06
- **Step / branch:** Experiments / main
- **Action:** the user gave SSH access to `thorman@100.93.101.6` (NVIDIA Thor, aarch64, 122 GB
  unified memory; keys installed and data copied by the user). Code synced from this checkout (tar
  over ssh); data moved to `~/homm3-data/pack/v2`. New venv `~/homm-venv` that reads the existing
  `act-venv` site-packages through a .pth file (torch 2.13.0+cu132), so the user's venv is not
  modified. Smoke test: 30M DiT at 8.5-9 steps/s, 3.0 GB, the same speed as the RTX 2070 Super.
- **Decision:** all of E1 (15 pretrains + 15 fine-tunes) runs on the Thor, so the comparison stays on
  one machine (`~/homm3-data/runs_e1.log`); E2 stays on the desktop. A marker file
  `<D>/e1_elsewhere` makes the desktop's E1 call a no-op. The Thor writes its own
  `~/homm3-data/runs/compute.jsonl`; its GPU-hours are added to the same 72 h ledger.

### H30 — RESULT — Experiment 2 done; E1 scoring fixed on the Thor (scipy)
- **When:** 2026-12-06
- **Step / branch:** Experiments / main
- **Action:** E2 on the desktop: 9 full fine-tunes of p1_main_pre (90/180/270 classic maps x seeds
  0-2), each scored with `loss_eval` (classic val, 16 points). On the Thor, `loss_eval` failed for the
  first three E1 runs: `~/homm-venv` lacked scipy (needed by `eval_layout`).
- **Check:** classic val bits per tile, mean (range) over 3 seeds: 90 maps 0.347 (0.346-0.348),
  180 maps 0.328 (0.327-0.329), 270 maps 0.324 (0.318-0.329). E1 seed 0 so far: 2k 0.363, 5k 0.368,
  10k 0.374.
- **Decision:** scipy installed in `~/homm-venv` (pip, user venv only); the three runs scored by hand,
  the rest score in the loop. Compute: desktop 29.76 + Thor 4.33 = 34.09 GPU-h.

### H31 — RESULT — E3, final evaluation (test, once), test loss, 20 delivered maps
- **When:** 2026-12-06
- **Step / branch:** Experiments / Evaluation / main
- **Action:** `tools/run_e3.py` (140 maps: guidance 1/2/4/7, feature, remix 0.25/0.5/0.75, inpaint on 8
  train + 8 test references <= 144). Candidate pool: `generate.py --n 24 --seed 1`, and feature mode
  without sketch from the train references (12). `evaluate.py --ref test` once over all folders;
  `loss_eval --split test` once on `p1_main_ft_full`. `select_deliverables.py` -> `output/diffusion`.
- **Check:** test loss 0.300 bits per tile. Near-copy threshold 0.3217. Guidance > 1: validity 10 -> 8
  -> 5 -> 2 of 12, terrain/water drift. Remix keeps 96-99% of terrain even at 0.75; feature mode
  with sketch: all 12 maps from train references are near-copies (agreement 0.77); test refs 0.87.
  Feature without sketch: median distance 0.58, 1/12 near-copy. Unconditional: classifier 0.82-0.85
  vs ceiling 0.49-0.62; 1/12 and 2/24 near-copies (36x36). 20/20 delivered maps valid, not
  near-copies, L2, all 12 factions, 4 modes.
- **Decision:** reports `e2.md`, `e3.md`, draft `final_summary.md` (E1 pending on the Thor).
  Sketch-conditioned feature maps and remix maps are not delivered (near-copies by construction).
  Eval/generation GPU time logged as an estimate (1.65 h).

### H32 — RESULT — Experiment 1 done on the Thor
- **When:** 2026-12-07
- **Step / branch:** Experiments / main
- **Action:** 15 pretrains (DiT d384, 0.75 h, VCMI random subsets 2k/5k/10k/20k/all, seeds 0-2) and
  15 fine-tunes (Phase 1 recipe, 0.5 h cap) on the Thor; each scored with `loss_eval` (classic val).
  Scores and ledger copied to `<D>/eval/e1/` and `<D>/runs_thor/`.
- **Check:** classic val bits per tile, mean (range): 2k 0.370 (0.363-0.376), 5k 0.366
  (0.362-0.368), 10k 0.365 (0.358-0.374), 20k 0.359 (0.353-0.363), all 0.369 (0.368-0.371). Every
  pretrain hit the time cap; random val 0.632-0.649 nats across tiers.
- **Decision:** reported as no clear effect at a fixed short budget (`reports/e1.md`). Final compute:
  desktop 31.41 + Thor 18.09 = 49.50 GPU-h of 72; reserve untouched; longest run 6.5 h.

### H33 — FOLDIN — hota-diffusion folded in and archived
- **When:** 2026-12-07
- **Step / branch:** FOLD-IN / main
- **Action:** Docs: `codebase/README.md` (commands and every default), module docstrings on every new
  tool, `reports/` complete (phase0_audit, phase1-3, e1-e3, final_summary). Dead code: none left in
  the repo from this feature (one-off scripts lived in the session scratchpad); closed branches B1/B2
  had no code. `default_models.json` note corrected (object model is a grid U-Net). `TOOLS.md`:
  statuses updated, `eval_objects` and `plot_runs` added, every listed path exists. No CLAUDE.md /
  AGENTS.md in the repo; no git sub-branches (all work on main, local commits only).
- **Check:** `python -m compileall tools mapgen h3m` OK; `python -m h3m.check ../reference/maps`
  (from `codebase/`) TOTAL 334/334, trailer 124 x 334; `git status reference` clean.
- **Decision:** STATE, PLAN, HISTORY, KNOWLEDGE, SESSIONS, branches moved to
  `brain/archive/hota-diffusion/`; live files recreated from `templates/`, still-true facts carried
  over in `KNOWLEDGE.md`.
