# Knowledge

> Verified facts that are **still true**. Each fact cites its source (file:line or
> command) and the history entry that established it. When a fact stops being true,
> delete it (the history entry keeps the record). Re-check file/function references
> during every prune.

## Codebase map

_Key files, entry points, build and test commands._

## Facts

| Fact | Source | From |
|---|---|---|
| | | |

## Dead ends

> Routes proven unfruitful. Do not retry without new evidence that changes the premise.

| Route | Why it failed | Branch / entry |
|---|---|---|
| | | |

## Carried over from `hota-mapgen` (still true; full list in `archive/hota-mapgen/KNOWLEDGE.md`)

- `.h3m` = gzip; HotA version 0x20 + subrev; write subrev 9; 124 zero-byte trailer. Codec: `codebase/h3m`.
- Header `main_town_pos` = town anchor − (2,0,0). Object footprint: mask byte i bit j → anchor − (7−j, 5−i).
- HotA ids: factions cove 9 / factory 10 / bulwark 11; terrains highlands 10 / wasteland 11; creatures 150–199.
- Automated engine check = VCMI map editor (`tools/vcmi_load.py`); VCMI client `--testmap` crashes (dead end).
- Balance thresholds and reference densities: `codebase/mapgen/metrics.py` THRESHOLDS (calibrated on 330 refs).
- Known limitation: water only as lakes (≤0.35); lake-heavy maps can miss guard progression (CLI warns, exit 3).
