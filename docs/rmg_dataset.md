# Random-map pretraining set (VCMI RMG → categorical layers)

Section 3 of the diffusion plan: pretrain on many cheap random maps, then fine-tune on the 334
classic maps. Both sets are encoded into the same layers and the same object vocabulary.

```powershell
cd codebase
python tools/build_rmg_dataset.py --build-vocab        # once; writes mapgen/data/object_vocab.json
python tools/build_rmg_dataset.py --out C:/Users/ZackA/homm3-data/rmg_pretrain/pilot --n 400 --jobs 12 --keep-vmap
python tools/build_rmg_dataset.py --classic ../reference/maps --out C:/Users/ZackA/homm3-data/classic
python tools/build_rmg_dataset.py --out C:/Users/ZackA/homm3-data/rmg_pretrain/v1 --n 50000 --jobs 12 --keep-vmap
python tools/show_layers.py C:/Users/ZackA/homm3-data/rmg_pretrain/pilot/layers/rmg_100010.npz
```

Data lives outside OneDrive, in `C:\Users\ZackA\homm3-data\`: `rmg_pretrain\<run>\` for random
maps and `classic\` for the 334 references.

## Sampling grid

Map `k` gets seed `--seed + k` (default 100000). The seed fixes the settings below, which are
recorded per map. It does not fix the map itself: VCMI's generator gives a different map for the same
seed most of the time (see "Reproducibility" below), so the kept `.vmap` is the record:

* combo `k mod 8` of {36, 72, 108, 144} × {surface only, with underground}, so sizes and level
  counts are equally represented;
* the next template of that combo's list. The list holds every template VCMI 1.7.5 + HotA reports
  as valid for that size and level count (22–43 per combo, 106 distinct). Each list is shuffled
  once with the seed and then cycled, so a run of `8 × 43 ≈ 350` maps or more uses every template;
* player count, water amount and monster strength are left random within the template's limits,
  as in the game's dialog, and the actual values are recorded. Pilot player counts: 2 (229),
  3 (63), 4 (51), 5 (21), 6 (19), 7 (5), 8 (11);
* all three road types enabled. VCMI's options start with none, and without this the maps came
  out with no roads at all (fixed in `vcmi_rmg.py`).

`plan.json` stores the template lists used. Re-running with the same `--out` resumes and skips
finished seeds; `--start` extends a run.

## Layers (`h3m/layers.py`)

One `.npz` per map; arrays shaped `[levels, size, size]`:

| layer | dtype | meaning |
|---|---|---|
| `terrain` | uint8 | h3m terrain id 0–11 (incl. HotA highlands 10, wasteland 11) |
| `road` | uint8 | 0 none, 1 dirt, 2 gravel, 3 cobblestone |
| `river` | uint8 | 0 none, 1 clear, 2 icy, 3 mud, 4 lava |
| `obj` | uint16 | object token on its anchor tile (0 none, 1 unknown); a visitable object wins over a decoration sharing the tile |
| `owner` | uint8 | anchor tile: player 0–7, 255 none |
| `guard` | int32 | anchor tile of monsters: count × creature AI value; −1 when the file leaves it random |
| `blocked`, `visit` | uint8 | object footprints: blocked tiles and entrance tiles |
| `objects` | int32 N×7 | every object: x, y, z, token, owner, guard, template index |
| `templates` | str | sprite name per template index |

Terrain sprite variants (view/flip) are not stored; they follow from the terrain types.

**Vocabulary** (`mapgen/data/object_vocab.json`, 990 tokens): one token per VCMI object
`type/subtype`, each with its `.h3m` (class, subclass). The ids come from VCMI's own object table,
read from the loaded library. For HotA content, which VCMI renumbers, they come from the HotA mod's
`mapSupport` table: objects, plus the faction, creature, artifact and hero-class indices. A classic
map's (id, subid) and a random map's VCMI name land on the same token. VCMI variants that are a
single `.h3m` object (e.g. 8 cracked-ice variants = 141/0) share one token via `alias`.

Coverage:
* classic: all 334 maps encode; 219 of 1,671,556 objects are unknown (`1/0` ×214,
  `134/1` ×4, `8/8` ×1);
* random: 0 unknown in 400 maps;
* tokens used: 875 by the classic maps, 568 by 40 random maps, 547 shared. The 21 seen only in
  random maps are newer HotA content (Bulwark creatures, wasteland/highlands objects, extra
  monoliths) that the classic maps predate.

## Full run `v1` (2026-12-04/05, 50,000 maps, 12 workers)

* **49,991 / 50,000 ok** after one retry pass. The first pass took 6 h 13 min (134 maps/min) and
  failed 150 maps. Re-running the same command retries only the failures: 141 succeeded, so they
  were transient (57 "bad allocation", 35 worker crashes, 19 corrupt `.vmap` JSON at encode, 11
  "object outside the map", 4 "Unsupported map format"). They clustered early in the run, where the
  large maps were, in workers that had each run for thousands of maps. Workers now restart every 200
  maps (`RECYCLE_AFTER`), which costs ~1.3 s per restart.
* **9 failures repeat**, all VCMI generator errors for that template and size: "Empty zone after
  Penrose tiling" ×5, "Empty zone is generated, probably RMG template is inappropriate for map size"
  ×3 (36×36 maps), "Position of object -1 … outside the map" ×1.
* **Disk:** layers 1.43 GB, `.vmap` 4.26 GB, one of each per ok map. 641 GB still free.
* **Coverage:** every size × level combo has 6,197–6,245 maps; all 106 templates are used (148 to
  1,291 maps each, depending on how many combos a template fits); 118.7 M objects, 0 unknown to the
  vocabulary. Players: 2 (28,719), 3 (8,177), 4 (5,904), 5 (2,231), 6 (2,414), 7 (1,117),
  8 (1,429).
* `manifest.jsonl` keeps the failed first attempt and the retry as separate rows (50,150 rows):
  load the `ok` rows, one per seed.
* Spot renders: `output/rmg_v1_samples/`.

## Pilot (2026-12-04, 400 maps, 12 workers, 16-core machine)

* **399 / 400 ok.** The one failure is a VCMI generator error for that template and seed
  (`vcmi:Panic`, 108×108 + underground, seed 100269: "Empty zone after Penrose tiling"). It fails
  the same way on retry; it is logged and skipped.
* **Speed:** 137 maps/min over the whole run, including worker start-up (~150/min steady). Time
  per map grows with area: 0.3 s (36×36) to 15.7 s (144×144 + underground). Work is split by
  expected cost; an even split by seed got only 75 maps/min because some workers got all the
  large maps.
* **Disk per map** (average over the uniform grid): layers `.npz` 28 KB, raw `.vmap` 83 KB.
  Range 5.5 KB / 12 KB (36×1) to 68 KB / 216 KB (144×2).

| maps | time (12 workers) | layers | + raw .vmap |
|---|---|---|---|
| 10,000 | ~70–75 min | ~0.3 GB | +0.8 GB |
| 50,000 | ~6 h | ~1.4 GB | +4.2 GB |

The disk has 668 GB free. Keeping `.vmap` (`--keep-vmap`) lets `--reencode` rebuild the layers
after a format change without regenerating, so it is worth the space.

Samples (sprite render next to the layer view) are in `output/rmg_pilot_samples/`.

## Known differences between the two sets

* **Guard strength:** RMG maps always fix monster counts. In classic maps 77% of monsters leave
  the count random (`guard = -1`), so this layer is mostly unknown for classic maps. Options: an
  "unknown" class, or estimate it from the creature level and the game's random-count ranges.
* **Heroes:** RMG maps place no heroes (the game creates them at start); classic maps do.
* **Anchor overlaps:** 3% of random-map objects and 11% of classic ones share an anchor tile,
  mostly a pickup on a decoration's corner. `obj` keeps the visitable one, `objects` keeps all.
* **Reproducibility:** the same seed and settings do not give the same map. Checked 2026-12-05,
  single-thread mode forced: 13 of 16 seeds gave different maps in two fresh processes, and 48 of 48
  regenerated `v1` seeds differed from the run's maps (same template and player count; 0.1–79% of
  terrain tiles changed). The cause is inside VCMI, perhaps iteration order over pointer-keyed
  containers or an unseeded random source; it can't be fixed without rebuilding the DLL. This does
  not affect training. Keep `--keep-vmap` on: the `.vmap` is the only exact record of a map.
