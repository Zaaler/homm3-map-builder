# B2 — hota-editor-loadcheck

| Field | Value |
|---|---|
| Status | CLOSED-UNFRUITFUL |
| Parent step | P0.1L |
| Git branch | none |
| Started | 2026-12-05T11:26-07:00 |
| Deadline | 2026-12-05T12:26-07:00 |

## Question / goal

Script the HotA map editor (`h3hota_maped.exe`) to open a `.h3m` and report success or failure
(load-check level L3).

## Exit criteria

- Success: a script opens a known-good and a known-broken map and reports each correctly.
- Give up: past the deadline, 3 attempts with no new information, or premise invalidated.

## Attempts

- None run. The editor has no command line or log; telling success from an error dialog needs
  desktop GUI automation, which B1/H3b showed is refused by this session's permission policy.

## Exit

- **Closed at:** 2026-12-05T11:26-07:00  **Elapsed:** 0 min
- **Result:** CLOSED-UNFRUITFUL (premise invalidated by H3b)
- **What was learned:** see B1.
- **Why the route is dead:** needs GUI automation (not permitted in this session).
- **Code changes:** none
- **Follow-up:** delivered maps are marked "not yet opened in HotA"; the user gets a one-line manual
  check: open each `output/*.h3m` in `h3hota_maped.exe` (File > Open) or start it in the game.
