# Plan

> **APPROVED by the user on 2026-12-02.** Manual HotA checks in done-criteria are
> non-blocking: queue them in `STATE.md` and continue (PROTOCOL §3).
> Detailed steps to complete the feature. Steps use `templates/plan-step.md`.
> Statuses: `TODO` · `IN-PROGRESS` · `BLOCKED` · `DONE` · `DROPPED`.
> A `DROPPED` step keeps a one-line reason and the history entry that killed it.

## Approach

The goal is an **end product**: playable, balanced HotA 1.8 maps, not a demo.

Build a Python pipeline and CLI in `codebase/` with four layers, each usable on its own:

1. **Format layer** — read and write `.h3m` (RoE/AB/SoD/HotA) and `.h3t`. Use open-source
   code where it works; VCMI's C++ `.h3m` loader is the reference spec for the HotA format.
2. **Analysis layer** — turn reference maps into a *preference profile* (JSON), and measure
   playability/balance features of any map (reference or generated).
3. **Layout layer** — a zone graph (zones + connections), importable from / exportable to
   HotA `.h3t` templates. This is the "template stage": valuable on its own (HotA can
   generate from the `.h3t`) and it is the generator's internal plan.
4. **Generation layer** — zone graph + profile → tiles, towns, mines, guards, roads,
   obstacles, treasure → `.h3m` written in HotA format.

Checks (validity, load, balance) are built before the generator so every later step has
an automatic done-test.

## Steps

### S0 — Repo and environment setup
- **Status:** DONE (evidence: H1)
- **Goal:** working repo and Python environment.
- **Files:** `.gitignore`, `codebase/.venv`, `codebase/requirements.txt`, `reference/`
- **Work:** ignore the 3.2 GB `GOG Galaxy/` copy, `.venv`, and `output/`; copy the 334 maps
  and 34 templates (~19 MB) into `reference/`; first commit; create venv.
- **Done when:** `git status` clean after commit; venv Python runs.

### S1 — Establish the HotA 1.8 format coverage (agent-sourced, no user maps)
- **Status:** DONE (evidence: H2)
- **Rule (user, 2026-12-02):** do not ask the user to make sample maps unless absolutely
  necessary. Exhaust every source below first and record why each fell short.
- **Goal:** know the exact format HotA 1.8.0 writes, including Cove/Factory/Bulwark towns
  and heroes, Highlands/Wasteland terrain, and every map size.
- **Sources, in order:**
  1. The 75 HotA-format reference maps (find the newest subrevision; scan for new-faction
     towns/heroes and new terrains).
  2. VCMI 1.7.5 and its `hota` 1.8.005 mod data (object/faction/terrain ids, map sizes),
     and VCMI's open-source `.h3m` loader (field layout per HotA subrevision).
  3. HotA's own data in the install (`HotA_Data/`, `HotA.dat`, template columns).
  4. Public HotA 1.8 maps online — downloading needs the user's explicit OK per file/source.
  5. Last resort: ask the user for one specific map, naming exactly what is missing.
- **Done when:** `KNOWLEDGE.md` records the HotA 1.8 subrevision, size list, and ids for the
  new factions/terrains, each with its source; gaps (if any) are listed with the evidence
  that no other source covers them.

### S2 — Open-source survey (branch, 60-minute timebox)
- **Status:** DONE (evidence: H3, branch B1 merged)
- **Goal:** pick libraries for `.h3m` reading/writing and record the verdicts.
- **Candidates:** VCMI source (`lib/mapping/MapFormatH3M.cpp`, reference for HotA fields;
  VCMI also has an RMG whose zone/treasure/guard logic is a design reference); Python/JS
  `.h3m` parsers on GitHub/PyPI; existing `.h3t` tools.
- **Done when:** `TOOLS.md` has a row per candidate with a tested verdict (parses our maps?
  newest HotA subrevision from S1? can it write?).

### S3 — `.h3m` reader for every format
- **Status:** DONE (evidence: H4, H5 — 414/414 incl. scripted maps)
- **Depends on:** S1, S2
- **Goal:** fully parse header, players, victory/loss, heroes, terrain tiles (both levels),
  object definitions, and all object instances.
- **Done when:** 334/334 references parse **to the last byte**, including the newest HotA subrevision found in S1.

### S4 — `.h3m` writer (HotA 1.8 format)
- **Status:** DONE for byte-exact round-trip (H5; same codec writes). HotA load of a
  writer-made map is queued as manual check M1 and also covered by S5's VCMI check.
- **Depends on:** S3
- **Goal:** write maps in the format the installed HotA 1.8.0 saves.
- **Done when:** read→write→read is identical (and byte-identical) for all HotA references
  of the newest subrevision; a writer-made map passes S5 checks and loads in HotA.

### S5 — Validity and load-check harness
- **Status:** DONE (evidence: H6; branch B3)
- **Depends on:** S3
- **Parts:**
  - Structural validator: legal size/levels/players, object ids valid for HotA 1.8,
    objects on legal tiles, terrain transitions legal.
  - VCMI headless load: `VCMI_client.exe --testmap <map> --headless` (mod preset is
    vcmi + core + vcmi-extras + hota), run N AI days, scan the log for errors.
  - Manual HotA check: written procedure for `h3hota_maped.exe` and the game; results
    recorded in `HISTORY.md`.
- **Done when:** validator passes all references; VCMI headless loads a reference HotA map
 and exits cleanly; a deliberately broken map is rejected.

### S6 — Playability and balance metrics
- **Status:** DONE (evidence: H7; AI playtest dropped — no headless client, B3)
- **Depends on:** S3
- **Goal:** measure, for any map, whether it is playable and fair. Metrics (thresholds
  calibrated on the hand-made references, recorded in `KNOWLEDGE.md`):
  - Reachability: every player can reach every other (land, guards, gates, water+shipyard).
  - Start fairness: per-player movement-cost distance from start town to nearest gold
    mine, wood, ore, and second town; max/min ratio within threshold.
  - Start-zone resources: mines and guarded treasure value per player within ±threshold.
  - Guard progression: guards near starts weaker than guards toward the centre; no
    start zone sealed by an unbeatable early guard.
  - Density: object, treasure, and guard-strength per tile within the range seen in
    reference maps of the same size.
  - AI playtest (signal, not gate at first): VCMI AI-only for N days without errors; gap
    between players' resources/towns.
- **Done when:** metrics run on all references; 3 maps hand-checked; thresholds written down.

### S7 — Template stage: `.h3t` read/write and zone graph
- **Status:** DONE (evidence: H8; manual M2 pending)
- **Depends on:** S0
- **Goal:** parse all 34 `.h3t` into a zone-graph model and write them back.
- **Done when:** 34/34 round-trip with identical cell values; a generated `.h3t` opens in
  `h3hota_tmpled.exe` and HotA's random-map screen produces a map from it (manual).

### S8 — Reference analysis → preference profile
- **Status:** DONE (evidence: H9)
- **Depends on:** S3, S6
- **Goal:** per-map features (size, levels, players, factions, terrain mix, water share,
  town/mine counts, guard strength, treasure density, region graph) aggregated into a
  profile JSON for one map, a folder, or a list.
- **Done when:** profile builds for 1 map, a folder, and all 334; spot-checked on 3 maps.

### S9 — Generator MVP (size M, surface only)
- **Status:** DONE (evidence: H10; 20/20 seeds; manual M3 pending)
- **Depends on:** S4, S5, S6, S7
- **Goal:** zone graph → zone placement → terrain with correct transition tiles → towns
  and mines → connections with guards → roads → treasure → obstacles → `.h3m`.
- **Done when:** 20 seeds pass validator, VCMI headless, and S6 balance thresholds;
  3 load in HotA manually.

### S10 — All sizes, underground, HotA factions and terrains
- **Status:** DONE (evidence: H11; 16/16 matrix; manual one-per-size check = M3/M4)
- **Depends on:** S9
- **Goal:** every HotA size (list from S1); with/without underground; Cove, Factory, Bulwark
  towns and heroes; Highlands and Wasteland; water maps; airships if applicable.
- **Done when:** the full matrix (sizes × level options × new factions) passes validator,
  VCMI headless, and S6 thresholds; one map per size loads in HotA manually.

### S11 — Preference input and CLI
- **Status:** DONE (evidence: H12)
- **Depends on:** S8, S10
- **Goal:** `mapgen generate --from <map|folder|list> [--size] [--players] [--underground]
  [--seed] [--out]` uses the profile to choose zone graph, terrain, factions, densities.
- **Done when:** two very different selections produce maps whose measured features move
  toward their selections, while still passing all S5/S6 checks.

### S12 — Verify
- **Status:** DONE (evidence: H13; 20/21, one known limitation)
- **Goal:** full check on fixed seeds the agent did not tune on (PROTOCOL §6), plus a
  manual HotA playtest of a few maps by the user.

## Final step (always last)

### S-FOLDIN — Fold-in
- **Status:** DONE (evidence: FOLDIN entry in HISTORY)
- **Status:** TODO
- **Goal:** Run `FOLDIN.md` after VERIFY passes.
- **Done when:** every box in `FOLDIN.md` is checked and the brain is archived.
