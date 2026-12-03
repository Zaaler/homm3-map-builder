# B2 — hota-scripts

| Field | Value |
|---|---|
| Status | MERGED |
| Parent step | S3 |
| Git branch | brain/hota-mapgen/B2-hota-scripts |
| Started | 2026-12-02T22:18:16-07:00 |
| Deadline | 2026-12-02T23:18:16-07:00 |

## Question / goal

Parse the HotA 1.7+ event-script block (`events_active`) byte-exactly, so the 7 scripted maps (incl. the only Bulwark examples) pass `h3m.check`.

## Exit criteria

- Success: `h3m.check` passes 334/334 refs and 80/80 VCMI HotA maps.
- Give up: past the deadline, 3 attempts with no new information, or premise invalidated.

## Clock checks

| Time | Elapsed | Attempt | New information? |
|---|---|---|---|
| 22:18 | 0 | read VCMI HotaScriptConverter grammar | yes |
| 22:19 | ~1 min | wrote scripts.py, ran h3m.check | yes — 414/414 |

## Attempts

- H5 — scripts.py — WORKED

## Exit

- **Closed at:** 2026-12-02T22:20:23-07:00  **Elapsed:** ~2 min (clock)
- **Result:** MERGED
- **What was learned:** see H5
- **Why the route is dead (if unfruitful):**
- **Code changes:** merged into main
- **Follow-up:** none
