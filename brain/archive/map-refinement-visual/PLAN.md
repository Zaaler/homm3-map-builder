# Plan

> Detailed steps to complete the feature. Steps use `templates/plan-step.md`.
> Statuses: `TODO` · `IN-PROGRESS` · `BLOCKED` · `DONE` · `DROPPED`.
> A `DROPPED` step keeps a one-line reason and the history entry that killed it.

## Approach

Measure first, then fix, one visual problem at a time (H1):
1. Add six realism features to `tools/design_gap.py` (learned from all 349 references) so the
   gate and the classifier see what the renders show.
2. Fix the generator where each feature points: terrain-native obstacles, ranges instead of
   confetti, natural coastlines and roads.
3. Score with the extended design gap, the classifier and side-by-side renders; verify on
   untuned seeds. The scenario-design gates (validate, balance, VCMI load) must keep passing.

## Steps

### S1 — Realism metrics
- **Status:** DONE
- **Goal:** obst_native, obst_big, obst_variety, obst_range, coast_straight, road_straight in
  design_gap (gated, used by the classifier); baseline on the 6 samples.
- **Depends on:** none
- **Files likely touched:** `codebase/tools/design_gap.py`, `codebase/mapgen/data/obstacle_terrain.json`, `design_ref.json`
- **Done when:** `python tools/design_gap.py ../samples/*.h3m` prints the six features and the
  references separate from our samples on at least three of them.
- **Evidence:** H2

### S2 — Terrain-native obstacles
- **Status:** DONE
- **Goal:** obstacles chosen by how often references put that sprite on that terrain; a sprite
  is placed only where most of its tiles are on a native terrain.
- **Depends on:** S1
- **Files likely touched:** `codebase/mapgen/generate.py` (obstacles_for, obstacle_fits)
- **Done when:** obst_native inside the reference p10–p90 band on >= 80% of a dev matrix.
- **Evidence:** H3

### S3 — Ranges, not confetti
- **Status:** DONE
- **Goal:** larger sprites, few sprites per clump, mountain/forest ranges with open ground between.
- **Depends on:** S2
- **Files likely touched:** `codebase/mapgen/generate.py` (place_obstacles, try_family)
- **Done when:** obst_big, obst_variety and obst_range in band on >= 80% of a dev matrix; balance still passes.
- **Evidence:** H4

### S4 — Natural coastlines, roads and rivers
- **Status:** DONE
- **Goal:** coasts without straight runs parallel to the map edge; roads that wander.
- **Depends on:** S1
- **Files likely touched:** `codebase/mapgen/geography.py` (add_sea), `codebase/mapgen/generate.py` (road_route)
- **Done when:** coast_straight and road_straight in band on >= 80% of a dev matrix.
- **Evidence:** H5

### S5 — Verify on untuned seeds
- **Status:** DONE
- **Goal:** all success criteria on seeds 303/404 over the 12-config matrix; renders of new
  samples next to references for the user (M6).
- **Depends on:** S2–S4
- **Files likely touched:** `samples/`, `brain/`
- **Done when:** STATE success criteria all checked with evidence.
- **Evidence:** H6 (failed), H7, H8 (partial, accepted by the user)

## Final step (always last)

### S-FOLDIN — Fold-in
- **Status:** TODO
- **Goal:** Run `FOLDIN.md` after VERIFY passes.
- **Done when:** every box in `FOLDIN.md` is checked and the brain is archived.
