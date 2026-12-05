# B1 — hota-rmg-automation

| Field | Value |
|---|---|
| Status | CLOSED-UNFRUITFUL |
| Parent step | P0.0 |
| Git branch | none (scratch scripts only) |
| Started | 2026-12-05T11:25:13-07:00 |
| Deadline | 2026-12-05T12:25:13-07:00 |

## Question / goal

Can HotA 1.8's random map generator (the game's random-map screen, or the HotA map editor if it
has one) be driven by a script to produce thousands of `.h3m` random maps unattended?

## Exit criteria

- Success: a script produces >= 3 random `.h3m` files in a row with no human input, at a rate that
  makes >= 1,000 maps feasible (< ~30 s/map).
- Give up: past the deadline, 3 attempts with no new information, or premise invalidated.

## Clock checks

| Time | Elapsed | Attempt | New information? |
|---|---|---|---|
| 11:25 | 0 min | H3a: look for a generator in HotA's tools | yes: the HotA map editor has an RMG (`HotA_settings.ini` [Map Editor]: RMG Template, Player Count, Water, Monsters); binaries are packed, no CLI |
| 11:26 | 1 min | H3b: drive the editor's random-map dialog with pywinauto | yes: installing a GUI-automation package was denied by this session's permission policy ("Undermining Oversight") |

## Attempts

- H3a: WORKED (the editor has a generator; GUI only).
- H3b: FAILED (GUI automation not permitted in this session; not worked around).

## Exit

- **Closed at:** 2026-12-05T11:26-07:00  **Elapsed:** ~1 min
- **Result:** CLOSED-UNFRUITFUL (premise invalidated: the only route is desktop GUI automation,
  which this session's permission policy blocks)
- **What was learned:** HotA 1.8 generates random maps in the game's random-map screen and in the
  map editor (settings kept in `HotA_settings.ini` [Map Editor]); neither has a command line. The
  game saves the maps it generates in `random_maps\` (the 4 existing files).
- **Why the route is dead:** desktop automation (pywinauto or equivalent) is refused by the
  permission policy of this unattended session. The user can allow it later (a Bash permission
  rule); then this branch can be reopened.
- **Code changes:** none
- **Follow-up:** P0.0 uses the 49,991 VCMI random maps, source label "vcmi" (task fallback).
