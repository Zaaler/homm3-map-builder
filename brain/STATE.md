# Feature State

> Always current. Overwrite stale lines; never leave an outdated status here.

| Field | Value |
|---|---|
| Feature | Learned terrain (diffusion model) and hand-made placement: roads into entrances, guarded treasure piles |
| Slug | `learned-terrain` |
| Phase | `EXECUTE` |
| Active step | S1-S3 done; S4-S6 held by the user |
| Last result | H6: roads into entrances and guarded piles; dev seeds 1-2: placement in band 12/12, balance 12/12, gate 12/12, classifier 0.554 |
| Last updated | 2026-12-04 |

## Goal

The user judged the map-refinement-visual renders (2026-12-04): terrain construction is
"average and novice"; resources and artifacts guarded by monsters are mostly not grouped as on
hand-made maps, and monsters are sometimes in the wrong place relative to the items; roads stop
one tile short of castle and mine entrances. They asked for these fixes and pointed to a
diffusion model for terrain as the starting point, because hand-written rules have not captured
how hand-made terrain is composed.

The feature (1) fixes roads and guarded treasure with rules, measured by
`tools/placement_check.py` against the references, and (2) learns the terrain layer from the
349 reference maps with a conditional diffusion model: the generator still decides the zone
plan, towns, objects and balance; the model paints terrain, water, obstacle masses, rivers
inside that plan; the generator then legalises the result (sprites, passability, reserved
tiles) and runs every existing gate.

## Success criteria

All on the 12-config matrix, fresh seeds (chosen at VERIFY, never used in tuning), 24 maps:
`bash tools/run_matrix.sh <out> <s1> <s2>`, plus `python tools/placement_check.py <out> --refs 150`.

- [ ] **Roads into entrances:** road on the town entrance tile on >= 95% of towns with a road
      nearby (refs median 1.00, ours 0.00 at H1); `ent_road_mine` (wood and ore mines only,
      H2) median >= 0.5 (refs 0.62, ours 0.00). No new roads to the other mines (refs: a road
      at only ~15% of them, mostly roads passing by).
- [ ] **Guarded treasure:** `pick_cluster`, `pick_behind_guard`, `guard_useless` inside the
      reference p10-p90 band on >= 80% of maps; median `guard_useless` <= reference median (0.46).
- [ ] **Learned terrain:** a patch discriminator (small CNN, trained on reference vs generated
      64x64 terrain/obstacle patches, held-out maps) is measured on the current generator first;
      the new terrain must lower its held-out accuracy by >= 0.10 (absolute), and the
      design_gap classifier must stay <= 0.65 (0.649 at map-refinement-visual H8).
- [ ] **Design gate:** >= 90% of maps pass `design_gap --check` (<= 5 of 31 out of band).
- [ ] **Still valid and balanced:** validate 100%, `metrics --check` >= 90%, allied `--teams`
      >= 90%, `tools/vcmi_load.py` 100% with no errors.
- [ ] **Visual (manual, non-blocking):** the user judges renders of the new samples next to a
      reference render (M7).

## Must not break

- [ ] `python -m h3m.check ../reference/maps` stays at 334/334.
- [ ] `generate` CLI options unchanged; without `--allies` maps are free-for-all. Generation
      still works without PyTorch (the learned terrain is optional; rule terrain is the fallback).
- [ ] `reference/` and `GOG Galaxy/` are never modified (`git status reference` clean).

## Development checks (allowed during work)

| Check | Command | Last result |
|---|---|---|
| Placement | `python tools/placement_check.py <maps> --refs 150` | H6 (ltp/s3b, seeds 1-2): ent_road_town 1.00, ent_road_mine 1.00, pick_cluster 0.73, pick_behind_guard 0.50, guard_useless 0.30, all in band |
| Realism dev loop | `bash tools/realism_dev.sh <out> <seeds>` | carried over (map-refinement-visual H5) |
| Render | `python tools/render_map.py <map>` | carried over |

## Open branches

| ID | Parent step | Question | Started | Deadline (start+60m) |
|---|---|---|---|---|
| | | | | |

## Manual check queue (for the user)

| ID | File(s) | What to check | Result |
|---|---|---|---|
| M2 | `samples/M_2p_underground.h3t` | Opens in `h3hota_tmpled.exe`; the random-map screen generates from it | pending (low priority, carried over) |
| M7 | renders of the new samples | Terrain, guarded piles and roads look hand-made next to a reference render | after VERIFY |

## Blockers / open questions

- **For the user:** the diffusion steps S4-S6 are held (H3). They need PyTorch with CUDA
  (about 2.5 GB from download.pytorch.org): resume them, or verify and fold in the rule fixes
  without the learned-terrain criterion.

## Next action

Waiting on the user: resume S4 (PyTorch download), or re-scope to the rule fixes and run S7 verify on fresh seeds.
