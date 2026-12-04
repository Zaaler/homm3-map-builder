# Feature State

> Always current. Overwrite stale lines; never leave an outdated status here.

| Field | Value |
|---|---|
| Feature | Visual realism of generated maps, scored by new realism metrics (continues the scenario-style goal) |
| Slug | `map-refinement-visual` |
| Phase | `VERIFY` |
| Active step | S5 — verify on untuned seeds |
| Last result | H8 PARTIAL: realism/design/classifier/engine pass on fresh seeds; balance 21/24 (bar 90%) |
| Last updated | 2026-12-04 |

## Goal

Rendered with the game's own sprites (`tools/render_map.py`), our maps do not look like the
hand-made maps even though they pass the scenario-design gates (user, 2026-12-04: "Using the
realism as new metrics to score, please continue our initial task"). Side by side with the
XL reference "2 Friends" (H1):
- obstacles that do not belong to the terrain under them (palms, swamp trees, dunes, lava
  pools and waterfalls on snow);
- confetti: hundreds of small mixed obstacles instead of a few large mountain ranges and
  forests with open ground between them;
- straight lines: straight road runs and rectangular water channels.

The feature turns these into metrics in `tools/design_gap.py`, then changes the generator
until the metrics, the existing gates and the renders agree that our maps look hand-made.
The neural-network idea (layouts learned from rendered references) is a later feature.

## Success criteria

Thresholds chosen by the agent (the user delegated gate thresholds in scenario-design).
All on the 12-config matrix, fresh seeds 505 and 606 (24 maps): `bash tools/run_matrix.sh <out> 505 606`
(seeds 303/404 failed coast_straight in H6 and were then looked at, so they no longer count).

- [x] **Realism:** each of the 7 realism features (obst_native, obst_big, obst_variety,
  obst_range, coast_straight, road_straight, river_straight) is inside the reference p10-p90
  band on >= 80% of the maps that have it (`python tools/design_gap.py <maps>`).
- [x] **Design gate:** >= 90% of maps have no more out-of-band features (of 30) than the median
  reference map (5) (`design_gap --check`).
- [x] **Indistinguishability:** classifier accuracy <= 0.75 (`design_gap --classify`).
- [ ] **Still valid and balanced** (H8: validate 24/24, vcmi samples 6/6; balance **21/24 = 87.5%**, misses on S 3p underground x2 and M 8p allied): validate 100%, `metrics --check` >= 90%, allied `--teams`
  >= 90%, `tools/vcmi_load.py` 100% loaded with no errors.
- [ ] **Visual (manual, non-blocking):** sprite renders of the new samples next to a
  reference (M6).

## Must not break

- [x] `python -m h3m.check ../reference/maps` stays at 334/334.
- [x] `generate` CLI options unchanged; without `--allies` maps are free-for-all.
- [x] `reference/` and `GOG Galaxy/` are never modified (`git status reference` clean).

## Development checks (allowed during work)

| Check | Command | Last result |
|---|---|---|
| Realism dev loop | `bash tools/realism_dev.sh <out> <seeds>` | d10 (seeds 1,2): gate 12/12, classifier 0.569, balance 12/12 (H5) |
| Render | `python tools/render_map.py <map>` | XL renders: native obstacles, ranges, meandering rivers (H5) |

## Open branches

| ID | Parent step | Question | Started | Deadline (start+60m) |
|---|---|---|---|---|
| | | | | |

## Manual check queue (for the user, carried over)

| ID | File(s) | What to check | Result |
|---|---|---|---|
| M2 | `samples/M_2p_underground.h3t` | Opens in `h3hota_tmpled.exe`; the random-map screen generates from it | pending (low priority) |
| M5 | `samples/*.h3m` | The user and their friend judge the minimaps/maps and play one if it looks worth it | pending (gates passed, scenario-design H11) |
| M6 | renders of the new samples | Do they look hand-made next to a reference render? | after S5 |

## Blockers / open questions

- **For the user:** balance misses its 90% bar by one map (H8), only on S 3-player underground and M 8-player allied, both weak before this feature. Accept as a known limitation and fold in, or fix S 3p underground balance first?

## Next action

Waiting on the user's decision (Blockers). If accepted: fold-in (samples from `output/mrv_samples2`, README numbers, archive). If not: a step to fix guard progression on S 3p underground, then re-verify on new seeds.
