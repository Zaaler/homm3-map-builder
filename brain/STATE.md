# Feature State

> Always current. Overwrite stale lines; never leave an outdated status here.

| Field | Value |
|---|---|
| Feature | Scenario-style map design, with an optional allied setup (refinement of the `hota-mapgen` generator) |
| Slug | `scenario-design` |
| Phase | `EXECUTE` (plan approved 2026-12-04) |
| Active step | S4 — one connected road network |
| Last result | H6: S3 done. Geography features in band on 18 maps; 18/18 balance OK; 4/4 load. S player cap back to 3 |
| Last updated | 2026-12-04 |

## Goal

Generated maps should look and play like the hand-made HoMM3 Complete and official HotA
**scenario** maps. The user and a friend often play a map as an allied team, sometimes
converting free-for-all maps to allied, so **teams are an option** (`--allies`), not the
only kind of map. A scenario-style map has:
- real geography (land masses, sea, mountain ranges, rivers, rock underground);
- one connected road network;
- forests and mountain ranges, not scattered obstacles;
- the reference mix of dwellings, banks, utilities, quests and treasure;
- scenario text and victory conditions.

The random-map structure we already have (zones, guards, balance) may be used as
scaffolding. It is not the target look.

**Reference set: all available maps** (user, 2026-12-04):
- the 334 maps in `reference/maps`;
- the official and famous HotA maps in the VCMI HotA mod (`officialMaps`, `famousMaps` `content.zip`, about 80 maps).

Exclude our own generated maps, which the user copied into the game `Maps/` folder.
`selections/allied.txt` (66 maps) is only an optional `--from` input for allied play.
Comparisons are made within the same size class and underground setting.

## Success criteria

Gate thresholds were chosen by the agent, as the user delegated it on 2026-12-04.

- [ ] **Optional allied setup:**
  - Without `--allies`, maps are free-for-all as today, and every slot is human-playable so
    teams can still be set in the game.
  - The allied setup is always **the two humans on one team**. The AI opponents can be any
    mix of allied and unallied (user, 2026-12-04).
    - `--allies 2:6` puts all 6 AIs on one team.
    - `--allies 2:1,1,1,1,1,1` makes 6 independent AIs.
    - `--allies 2:3,2,1` gives mixed AI teams.
    - `--allies` alone picks a random AI split.
  - The AI slots are computer-only; the header teams match the spec.
  - Player count: 8 from M upward (done, H5). S holds 3 (H6: 4 fails balance); the
    references reach 8 on S.
  - Team-level fairness passes: `python -m mapgen.metrics <map> --check --teams`.
- [ ] **Representativeness:**
  - `python tools/design_gap.py --check <maps>`: each map has no more features outside the
    p10–p90 band of same-size references than the **median reference map** (4 of ~24; H4).
  - The reference set is all 349 maps.
  - Run on a 12-map matrix: sizes S–XL, with and without underground, free-for-all and allied (`2:6`, `2:1,1,1,1,1,1`, `2:3,2,1`).
  - Features covered: road connectivity, road and river share, obstacle clustering,
    object mix, object-to-road distance, terrain patchiness, water/islands, underground
    rock, and scenario fields.
- [ ] **Indistinguishability:**
  - `python tools/design_gap.py --classify` gives a leave-one-out accuracy ≤ 0.75.
  - The test is a simple classifier on those features, telling generated maps from all reference maps.
  - Today it is about 1.0, estimated from the H1 gaps.
- [ ] **Still valid and balanced:** the matrix passes `mapgen.validate`, `mapgen.metrics --check` and `tools/vcmi_load.py`.
- [ ] **Manual, non-blocking:** play-test (M5). It happens only once the automatic quality gates pass; the user decides whether the maps are good enough to play.

## Must not break

- [ ] `python -m h3m.check ../reference/maps` stays at 334/334.
- [ ] Existing CLI calls keep working: `generate` without `--allies` still makes a free-for-all map.
- [ ] `reference/` and `GOG Galaxy/` are never modified (`git status reference` clean).

## Development checks (allowed during work)

| Check | Command | Last result |
|---|---|---|
| Design gap | `python tools/design_gap.py <maps> --check --classify` | samples: 0/6 pass (7–16 out, limit 4); classifier 0.871 (H4) |
| Structure | `python -m mapgen.validate <maps> --generated` | 6/6 samples OK (hota-mapgen) |
| Balance | `python -m mapgen.metrics <maps> --check` | 6/6 OK (hota-mapgen) |
| Engine load | `python tools/vcmi_load.py <maps>` | 6/6 (hota-mapgen) |

## Open branches

| ID | Parent step | Question | Started | Deadline (start+60m) |
|---|---|---|---|---|
| | | | | |

## Manual check queue (for the user)

| ID | File(s) | What to check | Result |
|---|---|---|---|
| M4 | `samples/*.h3m` | Opens in HotA 1.8 and a game starts | **done**: user confirmed 2026-12-04 ("load correctly in the editor and the game") |
| M1 | `samples/*.h3m` | Opens in `h3hota_maped.exe` | **done**: user confirmed 2026-12-04 |
| M2 | `samples/M_2p.h3t` | Opens in `h3hota_tmpled.exe`; the random-map screen generates from it | pending (low priority) |
| M5 | S8 sample maps | Depends on map quality: once the gates pass, the user and their friend judge the minimaps/maps and play one if it looks worth it | after S8 |

## Blockers / open questions

- None.

## Next action

S4: roads.
- Make road paths 4-connected; today's 8-direction BFS draws diagonal steps as gaps.
- Carry roads through passages, including under the guard.
- Connect every zone hub, not only zones that have a town.
- One road type per region, drawn from the reference mix: dirt 64%, gravel 19%, cobblestone 17%.
- Targets: road_ends ≈ 2–3 per 100 road tiles; road_link in band.
