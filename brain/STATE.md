# Feature State

> Always current. Overwrite stale lines; never leave an outdated status here.
> Feature definition: `docs/task_v4.md` (the user's task v4, copied into the repo). Where it
> disagrees with this brain on what to build, the task wins; on process, `PROTOCOL.md` wins.
> Operating mode: **unattended** (no questions; defaults recorded in HISTORY.md).

| Field | Value |
|---|---|
| Feature | Learned HoMM3 map generator for HotA 1.8.0 (masked discrete diffusion, pretrain on random maps, fine-tune on classic maps, preference input) |
| Slug | `hota-diffusion` |
| Phase | `EXECUTE` |
| Active step | Phase 3: prefgen with the real models, contrast check; then E1-E3, final evaluation, 20 maps |
| Last result | H27: Phase 2 gate PASS, 16/20 generated maps valid after repair, 20/20 load L1+L2; object fine-tunes tie the pretrain |
| Last updated | 2026-12-06 13:30 |

## Status for the user (finished / running / failed / next)

- **Finished:**
  - Phase 0, gate passed (H14). Up-conversion/writer, round-trip, L1/L2 load check, autotiler,
    sizes up to 252, zones (H9), splits, records for every map, template vocabulary,
    `reports/phase0_audit.md`.
  - Phase 1 code: pack (`<D>/pack/v2`, 75,513 levels), U-Net and DiT, 15% independent + 10% joint
    condition dropout, LoRA, eval tool. P1a (H15) and P1a2 (H16) small-scale checks.
  - Phase 2 code: object pack, grid and set models, repair pass (H13: classic val 24/30 valid after
    repair), generation pipeline, faction reassignment of towns + dwellings (H17).
- **Running:** nothing on GPU. Phase 1 done (`reports/phase1.md`), Phase 2 done (`reports/phase2.md`); default models in `codebase/mapgen/data/default_models.json`. Thor machine (user): waiting for SSH/Tailscale access details.
- **Compute:** 23.61 GPU-h logged (`<D>/runs/compute.jsonl`) of 72; reserve 15% -> about 37.6 h left for E1-E3 and final.
- **Failed / incidents:**
  - B1 and B2 (GUI automation not permitted, H4).
  - The first full round-trip deadlocked, and the name vocabulary was overwritten once (H12).
    Both are fixed and the round-trip has been re-run.
  - P1a sample collapse (H15), fixed by joint dropout (H16); first P1b run aborted (0.2 h).
- **Next:**
  - Phase 3: `prefgen` with the default models on classic val references; `contrast_check` on the
    test groups (allowed by the task); Phase 3 report section.
  - E1 (5 data tiers x 3 seeds), E2 (90/180/270 classic maps x seeds), E3 (guidance / remix / inpaint).
  - Final: `evaluate --ref test`, test loss once, 20 maps in `output/`, final_summary.md, fold-in.

## Goal

A diffusion model that outputs valid `.h3m` maps that load in HotA 1.8.0, in the style of the
334 hand-made maps shipped with HoMM3 Complete; pretrained on random maps, fine-tuned on the
classic maps; finally a tool that takes selected reference maps as preference input.

Requirements: HotA 1.8.0 format incl. Cove, Factory, Bulwark towns and Highlands, Wasteland
terrains; every map size the installed HotA offers (classic maps stop at 144; larger sizes per
task 0.5).

## Success criteria (priority order)

> **Random-map source: VCMI.** HotA's own generator could not be scripted (B1); every report states
> that pretraining used VCMI random maps.

- [ ] **1 Validity:** generated maps pass the strict parser (`h3m` re-parse) and every rule check
      of the repair section (`python tools/repair.py --check <maps>`, P2.R).
- [ ] **2 Loads in HotA 1.8.0:** load-check level recorded per delivered map (L1 strict re-parse
      always; L2 VCMI headless if VCMI accepts genuine HotA 1.8 maps; L3 HotA editor if branch B2
      works, else "not yet opened in HotA" + a one-line manual instruction).
- [ ] **3 Preference (only after 1 and 2):** maps generated from a reference group are closer to it
      than to a contrasting group on terrain mix, water share, object density, town count, guard
      strength (P3 check).
- [ ] Gates: Phase 0 (>= 98% classic and random sample round-trip + load check; new-content check;
      autotiler test; audit), Phase 1 (fine-tune beats pretrained on classic val loss; >= 90% terrain
      samples re-tile and load; no near-copy at default guidance), Phase 2 (>= 50% of generated maps
      pass every validity check after repair).
- [ ] Deliverables: `reports/` (phase0_audit, phase1-3, experiments, final_summary), 20 maps in
      `output/` with previews, repair logs, NN distances, load level, smoke test; `codebase/README.md`;
      brain folded in.

## Must not break

- [ ] `python -m h3m.check reference/maps` stays 334/334 (codec).
- [ ] Game install and source map folders are read-only (`git status reference` clean; never write
      under `GOG Galaxy/`). Work on copies.
- [ ] Never train on classic val/test maps; never select or stop on test maps.
- [ ] No downloads of maps/datasets; nothing pushed or published.

## Hard stops (task)

Map folders missing/unreadable; < 90% of classic maps round-trip after Phase 0 fallbacks; compute
limit reached.

## Compute plan (limit 72 GPU-hours of training, task default; RTX 2070 SUPER 8 GB)

Ledger: every training run appends its GPU-hours to `<D>/runs/compute.jsonl` (tools/train_*.py).
Smoke tests are listed there too and count against the limit.

No single run > 7.2 h (10%). Reserve 10.8 h (15%) for the final model and deliverable maps.
Seeds per configuration cut from 3 to 2 (cut rule 2) for the main comparisons and to 1 for
Experiment 1 tiers beyond the first seed (cut rule 2, H1); Mamba not planned (cut rule 1:
only if U-Net and DiT both fail at 144).

| Run | Estimate (GPU-h) | Spent |
|---|---|---|
| P1a small-scale check (72x72 surface, terrain+road) | 1.0 | 0.75 |
| P1b backbone comparison U-Net vs DiT (2 h pretrain + 0.5 h FT each) | 5.0 | 0 |
| P1b main pretrain (winner) | 7.0 | 0 |
| P1b fine-tune LoRA vs full (+ one fallback) | 2.1 | 0 |
| E1 random-map count, 5 tiers x 2 seeds x (1 h + 0.25 h) | 12.5 | 0 |
| E2 classic-map count, 3 sizes x 2 seeds x 0.4 h | 2.4 | 0 |
| P2 grid vs set comparison (< 3% each) | 4.2 | 0 |
| P2 main pretrain + fine-tune | 8.0 | 0 |
| E3 sampling modes (inference) | 1.0 | 0 |
| Reserve: final model + deliverables | 10.8 | 0 |
| **Total** | **54.0 of 72** | **0** |

Smoke tests before this task: ~0.05 h (not counted against the plan; recorded in H1).

## Development checks (allowed during work)

| Check | Command | Last result |
|---|---|---|
| Codec | `python -m h3m.check reference/maps` (from `codebase/`) | 334/334 (carried over) |
| Round-trip + load | `python tools/roundtrip_check.py --classic --random 1000` | 334/334, 1000/1000 (H14) |
| Repair rules | `python tools/repair.py --check <maps>` | classic val raw 5/30, repaired 27/30 (H13) |

## Open branches

| ID | Parent step | Question | Started | Deadline (start+60m) |
|---|---|---|---|---|
| | | | | |

## Manual check queue (for the user)

| ID | File(s) | What to check | Result |
|---|---|---|---|
| | | | |

## Blockers / open questions

- none

## Next action

Evaluate P1a (`python tools/eval_layout.py --ckpt <D>/runs/p1a_unet72/last.pt --sizes 72 ...`), then
start P1b pretraining (U-Net, then DiT; 2 h each).
