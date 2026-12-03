# B3 — vcmi-load-check

| Field | Value |
|---|---|
| Status | MERGED |
| Parent step | S5 |
| Git branch | none (tooling added directly on main) |
| Started | 2026-12-02T22:24:00-07:00 |
| Deadline | 2026-12-02T23:24:00-07:00 |

## Question / goal

Find an automated way to check that a map loads in a real engine without a human.

## Exit criteria

- Success: a command that loads a reference map, reports success, and rejects broken maps.

## Clock checks

| Time | Elapsed | Attempt | New information? |
|---|---|---|---|
| 22:24 | 0 | `VCMI_client --testmap Maps/<name> --headless --onlyAI` | yes — crashes ("Disaster happened", null read in runNetwork) on a valid reference map |
| 22:25 | ~1 | `VCMI_mapeditor.exe <path>` + editor log | yes — loads map, logs "Making object rects" |
| 22:27 | ~3 | calibrate on 12 refs; broken maps; writer-made map | yes — 12/12 refs load, 2/2 broken rejected, writer map loads |

## Attempts

- H6 — editor-based load harness — WORKED

## Exit

- **Closed at:** 2026-12-02T22:35:12-07:00  **Elapsed:** ~5 min (clock)
- **Result:** MERGED
- **What was learned:** VCMI client test mode is a dead end (crashes on valid maps); the map editor is a usable loader check.
- **Code changes:** `codebase/tools/vcmi_load.py`
- **Follow-up:** none
