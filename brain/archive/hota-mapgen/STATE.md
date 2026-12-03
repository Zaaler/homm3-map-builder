# Feature State

> Always current. Overwrite stale lines; never leave an outdated status here.

| Field | Value |
|---|---|
| Feature | HotA custom map generator, guided by reference maps |
| Slug | `hota-mapgen` |
| Phase | `ARCHIVED` (FORMULATE / PLAN / EXECUTE / REFORMULATE / VERIFY / FOLD-IN / ARCHIVED) |
| Active step | none — archived in `brain/archive/hota-mapgen/` |
| Last result | VERIFY 20/21 untuned seeds pass all gates (H13); fold-in done |
| Last updated | 2026-12-02 |

## Goal

Build a custom map generator for Heroes of Might and Magic III: Horn of the Abyss
(installed version 1.8.0). Use the HoMM3 Complete maps (`GOG Galaxy/Games/HoMM 3 Complete/Maps/`)
as references for map structure and usability (copied byte-exact into `reference/`). End state: the user selects one map or
a collection of maps, and the generator uses them as preference input when generating.

## Requirements (agreed with user)

- Output works in HotA 1.8.0.
- Supports the HotA factions **Cove, Factory, and Bulwark** (plus the 9 classic factions).
- Supports **all map sizes** HotA offers: S 36, M 72, L 108, XL 144, H 180, XH 216, G 252
  (verified, H2), with and without underground.
- Prefer open-source libraries; implement missing functionality ourselves only after
  a library is shown to fail.
- All scripts live in `codebase/` and are registered in `brain/TOOLS.md`.
- Repo is private; game maps may be used and stored here.
- No budget limit.

## Success criteria

Primary (must pass):
- [x] Generated output is **valid**: parses with a strict reader, legal size/players/terrain,
      every player town and hero reachable. Command: `python -m mapgen validate <maps> --generated`
      (V1–V7). Evidence: H10 20/20, H11 16/16 matrix, H13 S12 run.
- [x] Generated output **loads in the game** (HotA editor and/or game, for each map size
      and for each of Cove, Factory, Bulwark). Command: `python tools/vcmi_load.py <maps>`
      (VCMI 1.7 map editor + HotA mod; automated). Evidence: every size × surface/underground
      and all three HotA towns load with 0 errors (H11). **HotA 1.8 itself: manual checks
      M1–M4 still pending** (user).

- [x] Generated maps are **reasonably playable and balanced** (user, 2026-12-02: the goal is
      an end product). Command: `python -m mapgen metrics <maps> --check` (H7 thresholds);
      AI playtest dropped (no headless VCMI client, B3); user playtest = M3/M4. Measured by the S6 metrics in `PLAN.md` (reachability, start
      fairness, start-zone resources, guard progression, densities within reference ranges,
      AI playtest), plus a manual playtest by the user.

Extension (after primary passes):
- [x] Generated maps measurably reflect the selected reference maps (H12, `tools/preference_check.py`) (features such as
      terrain mix, water share, object density, town count, guard strength).

## Must not break

- [x] The game install under `GOG Galaxy/` is never modified (H13: 0 files newer than the brain) (generated files go to a
      separate output folder; copy into the game's `Maps/` only for load tests).
- [x] Original reference maps are never modified. (H13: `git status reference` clean; codec reads 334/334)

## Development checks (allowed during work)

| Check | Command | Last result |
|---|---|---|
| Repo clean | `git status --short` | empty (H1) |
| Validator | `cd codebase; .venv/Scripts/python.exe -m mapgen.validate <maps> --generated` | refs 315/334 (H6) |
| Balance | `cd codebase; .venv/Scripts/python.exe -m mapgen.metrics <maps> --check` | 23/334 refs meet the strict gate (H7) |
| Templates | `cd codebase; .venv/Scripts/python.exe -m mapgen.template ../reference/templates` | 34/34 (H8) |
| Generator | `cd codebase; .venv/Scripts/python.exe tools/batch_check.py --seeds 1-20 --load` | 20/20 M 2p (H10) |
| Engine load | `cd codebase; .venv/Scripts/python.exe tools/vcmi_load.py <maps>` | refs 12/12 (H6) |
| Codec corpus | `cd codebase; .venv/Scripts/python.exe -m h3m.check ../reference/maps` | 334/334 byte-exact (H5) |

## Open branches

| ID | Parent step | Question | Started | Deadline (start+60m) |
|---|---|---|---|---|
| | | | | |

## Decisions (user, 2026-12-02)

- Final deliverable is a generated `.h3m`. Generating `.h3t` templates first is allowed as
  a stage if it moves toward that goal.
- Interface: CLI.
- Do not ask the user to make sample maps unless absolutely necessary (see PLAN S1).
- Manual HotA checks are **non-blocking**: the user may be away. Steps pass on their
  automatic checks; manual checks go into the queue below and work continues
  (PROTOCOL §3, "Manual checks").

## Environment

- Tooling verified 2026-12-02: git 2.56.1, Python 3.12.10 + pip, VCMI 1.7.5.
- VCMI mod preset `default` = vcmi, core, vcmi-extras, hota (WoG and Tides of War disabled
  by the user; confirmed in `modSettings.json`). Use this preset for load checks.

## Manual check queue (for the user, whenever available)

| ID | Step | File(s) | What to check | Result |
|---|---|---|---|---|
| M3 | S9 | `output/s9/final/g72_2p_s1.h3m`, `_s6`, `_s17` (regenerate: `tools/batch_check.py --seeds 1-20 --out-dir ../output/s9/final`) | Open in HotA 1.8, start a game, walk around a few days: no crash, start hero exists, towns/mines/guards look normal | pending |
| M4 | S10 | `samples/*.h3m` (committed; one per size class S/M/L/XL, HotA towns, underground, two `--from` maps) | Each opens in HotA 1.8 and a game starts | pending |
| M2 | S7 | `output/s7/gen_2p.h3t` (regenerate per H8) | Opens in `h3hota_tmpled.exe`; HotA random-map screen can generate from it | pending |
| M1 | S4 | `output/s5/writer_roundtrip.h3m` (not committed; regenerate per H6) | Opens in `h3hota_maped.exe` without errors (VCMI editor already loads it) | pending |

## Blockers / open questions

- _none_

## Next action

S12: run `output/s12_verify.sh` (untuned seeds 9001+, all sizes, --from selections) then fold-in.
