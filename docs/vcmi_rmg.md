# Running VCMI's random map generator from a script

Step 1 of the diffusion plan: a cheap, unlimited source of random maps to pretrain on, before
fine-tuning on the 334 classic maps.

**Result:** working, and nothing had to be built. `codebase/tools/vcmi_rmg.py` drives the RMG
inside the installed VCMI 1.7.5 (`C:\Program Files\VCMI\VCMI_lib.dll`) through Python `ctypes`
and writes `.vmap` files. `codebase/h3m/vmap.py` reads them into the same dict shape our tools
use, so `render_map.py` renders them with the game's sprites.

```powershell
cd codebase
python tools/vcmi_rmg.py --list-templates --size 72 --levels 2
python tools/vcmi_rmg.py --out ../output/vcmi_rmg/batch1 --n 5 --size 72 --seed 1000
python tools/vcmi_rmg.py --out ../output/vcmi_rmg/mixed --n 40 --size 0 --levels random --seed 2000 --jobs 4
```

Options: `--size 36|72|108|144` (0 = random per map), `--levels 1|2|random`, `--players N`,
`--water none|normal|islands|random`, `--monsters weak|normal|strong|random`,
`--template NAME` (default: a random template that fits), `--jobs N` worker processes,
`--threaded` (VCMI's thread pool: faster per map; maps are not reproducible from the seed in either mode). Anything not given
stays random, like the game's random-map dialog. Each map is `<prefix>_<seed>.vmap`, with one line
per map in `manifest.jsonl` (seed, size, levels, template, time, or the error).

## What was checked (2026-12-04)

| Check | Result |
|---|---|
| 5 maps, 72x72, seeds 1000-1004 | 5/5 OK, 0.5-0.7 s each, 5 different templates |
| 40 maps, random size 36-144, random underground, `--jobs 4` | 40/40 OK in 52 s (34 templates); 144x144 with underground ~14 s single-threaded |
| VCMI editor load (`tools/vcmi_load.py`) on a 144x144 and a 72x72+underground map | both loaded, no errors |
| Rendered with `tools/render_map.py` sprites via `read_vmap` | surface and underground look right, footprints line up, no missing sprites |
| Same seed twice | first thought identical for most templates once single-thread mode is forced. **Re-checked 2026-12-05: not reproducible.** Most seeds give a different map on each run, even in fresh processes; see `docs/rmg_dataset.md` → Reproducibility |

Rough throughput: ~1.3 s per map on average over mixed sizes with 4 workers, so ~65k maps a day.
Most of the time goes to 144x144 maps.

## How it works

### Where the RMG lives in VCMI

* `lib/rmg/`: `CMapGenOptions` (size, levels, player/team counts, water, monster strength,
  template), `CMapGenerator(options, IGameInfoCallback*, seed).generate() -> unique_ptr<CMap>`,
  `CRmgTemplateStorage` and the zone/modificator code.
* Templates: `config/randomMap.json` holds the global RMG settings. Templates come from the core
  `vcmi` mod and from mods; with the HotA mod enabled, ~40 templates fit a 72x72 map, e.g.
  `Jebus Cross`, `2SM4d`, `[HotA] Skirmish(M)`.
* Existing entry points: the map editor ("New map" → "Random map", `mapeditor/windownewmap.cpp`)
  and the game lobby (`CGameState` generates the map when a random-map game starts, and saves it
  only if `general.saveRandomMaps` is on). Neither has a command-line mode. VCMI has no RMG CLI,
  and the client's `--testmap` crashes here (see `brain/KNOWLEDGE.md`).

### Why ctypes instead of building VCMI

There is no C++ toolchain on this machine (no MSVC, CMake, Conan or vcpkg). A source build of
VCMI on Windows needs Visual Studio 2022 Build Tools, CMake and the Conan-built dependency
packages (Boost, Qt5, SDL2, TBB, minizip...): several GB of downloads and probably 1-2 hours. But
`VCMI_lib.dll` already exports everything the editor uses, as MSVC C++ symbols: `GameLibrary`,
`CMapGenOptions` setters, `CMapGenerator` constructor/`generate`, `EditorCallback`,
`CMapService::saveMap`. Python can call them directly:

1. `chdir` to the VCMI folder (VCMI's Windows data path is `.`), load `VCMI_lib.dll`.
2. Construct `GameLibrary`, store it in the exported global `LIBRARY`, call
   `initializeFilesystem(false)` and `initializeLibrary()`. This is the editor's start-up from
   `mapeditor/mainwindow.cpp`. It reads the user's VCMI settings and enabled mods (HotA) and takes
   ~1.3 s, once per worker.
3. For each map: `CMapGenOptions()` → setters (including `setRoadEnabled` for dirt, gravel
   and cobblestone: the options start with no road types and the RMG then lays no roads at all;
   the editor's dialog enables all three by default) → `CMapGenerator(opts, EditorCallback(nullptr), seed)`
   → force `config.singleThread = true` → `generate()` → `EditorCallback::setMap(map)` (saving
   fails with "EditorCallback: map pointer is null" without it, as the editor also does this) →
   `CMapService::saveMap(map, path)` → delete the map.

What this approach relies on, and how the script guards it:

* **Tied to the exact DLL.** Mangled names and object layouts are those of VCMI 1.7.5 built with
  MSVC x64. The script checks the version string in the DLL. After a VCMI update, re-check the
  exports (`pe_exports.py`-style dump) and the offsets below.
* `std::string` and `boost::filesystem::path` arguments are built by hand in the MSVC release
  layout. The path is passed by value, so the callee frees its buffer; it is allocated with the
  shared UCRT `malloc`.
* `singleThread` is set at its offset in `CMapGenerator::Config`, worked out from the header
  (284). Before writing, the script checks that the fields around it (min guard strength,
  treasure limit, seer hut value, default road) match `config/randomMap.json`, and refuses
  otherwise. VCMI itself offers this mode through `randomMap.json`; we do not edit the install.
* C++ exceptions (e.g. no template fits the options) arrive as `OSError 0xE06D7363`. A
  vectored exception handler reads the message, the seed is logged as failed, and the worker
  process restarts. A hard crash also only costs that one seed. None happened in 45 maps.

### Output format: `.vmap`, not `.h3m`

VCMI can read `.h3m` but writes only `.vmap`: a zip of `header.json`,
`<surface|underground>_terrain.json` and `objects.json`, all JSON with `// game` comment lines.

* Terrain: one string per tile, `<ter><view><flip>[<road><dir><flip>][<river><dir><flip>]`, e.g.
  `hl108_rw12_`. Codes: `dt sa gr sn sw rg sb lv wt rc` plus HotA `hl` (highlands) and `ws`
  (wasteland); roads `pd pg pc`; rivers `rw ri rm rl`. Flips `_ - | +` pack into the same flag
  byte as in `.h3m`.
* Objects: VCMI type/subtype names (`mine/crystalCavern`, `monster/...`, `town/...`), anchor
  `x, y, l`, the sprite template (`animation`, `mask` rows of `V/B/A/T/H`, `visitableFrom`) and
  type-specific `options` (owner, guard count, rewards...).

**Decision: read `.vmap` directly (`h3m/vmap.py`). No `.vmap` to `.h3m` writer.**
* Everything the training layers need is in the `.vmap`: terrain, road and river per tile, and each
  object's type, anchor, footprint, entrance and owner. `read_vmap` already turns this into the
  `.h3m`-shaped dict (`terrain.tiles` 7 bytes per tile, `templates[block/visit]`, `objects[pos]`),
  so the layer extraction can serve both sources with one code path. The `.h3m` id tables only
  matter for the object-type layer, where VCMI names have to be mapped to our ids.
* A full `.vmap` to `.h3m` writer would mean converting every object's properties (towns, heroes,
  guards, seer huts, events) back to binary h3m. That is a lot of work, and the classic maps never
  need it. Only build it if the generated maps must be played in the original game.

Known gaps in `read_vmap`: object properties stay as VCMI JSON in `object["vcmi"]`, with no h3m
class/subclass ids yet. `group` (obstacle vs. object, used for draw order) comes from a hand-made
list of obstacle types. One object in the first test had an empty `animation`, and `render_map`
drew a placeholder for it.

## Pretraining dataset

`tools/build_rmg_dataset.py` turns RMG maps into training layers; see `docs/rmg_dataset.md`.

## Next steps for the pretraining set (as of the first write-up)

1. Decide the mix of settings (sizes, underground share, water, templates). All 1.7.5 templates
   with HotA are available; `--list-templates` per size shows which fit.
2. Map VCMI object names to the object-type vocabulary shared with the classic maps. Both
   VCMI's HotA `mapSupport` table and our `h3m` objects already link h3m ids to VCMI names.
3. Write the layer extractor (terrain / road / river / object anchor / owner / guard strength)
   on top of `read_map` and `read_vmap`, then generate the first ~10k maps with `--jobs` set to
   the core count.
