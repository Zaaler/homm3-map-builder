# B1 — library-survey

| Field | Value |
|---|---|
| Status | MERGED |
| Parent step | S2 |
| Git branch | none (read-only survey; results land in `brain/TOOLS.md`) |
| Started | 2026-12-02T22:08:36-07:00 |
| Deadline | 2026-12-02T23:08:36-07:00 |
| Worker | main thread (subagent launch was refused by the permission classifier) |

## Question / goal

Which open-source libraries can read and/or write `.h3m` maps (RoE/AB/SoD/HotA, ideally
HotA 1.8 with Cove/Factory/Bulwark), and which can read/write HotA `.h3t` templates?
Which one should the codebase build on?

## Exit criteria

- Success: each candidate has a verdict (reads our maps? which HotA subrevisions? writes?
  license? maintained?), and a recommendation is made.
- Give up: past the deadline, 3 attempts with no new information, or premise invalidated.

## Clock checks

| Time | Elapsed | Attempt | New information? |
|---|---|---|---|
| 22:08 | 0 | subagent launch refused | no |
| 22:09 | ~1 min | web search + repo metadata | yes |
| 22:11 | ~3 min | clone + read img2h3m, h3m-resize, h3m2json, homm3-parsers | yes |

## Attempts

- H3 — survey and source reading — WORKED

## Exit

- **Closed at:** 2026-12-02T22:12  **Elapsed:** ~4 min (clock)
- **Result:** MERGED
- **What was learned:** no off-the-shelf HotA subrev-9 reader+writer exists; see TOOLS.md verdicts.
- **Why the route is dead (if unfruitful):** n/a
- **Code changes:** none (survey)
- **Follow-up:** S3/S4 implement our own reader/writer; S9 ports img2h3m terrain logic.
