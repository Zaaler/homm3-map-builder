# Tools Registry

> Every script in `codebase/` and every third-party library we depend on.
> Consult this before writing a new script: reuse or extend an existing tool first.
> Keep it current: when a tool is added, renamed, changed in capability, or deleted,
> update this file in the same step (stale rows are pruned like any other brain state).

## Our scripts (`codebase/`)

| Tool | Path | What it does | Use it when | Inputs → outputs | Status | Verified by |
|---|---|---|---|---|---|---|
| | | | | | | |

Status: `WORKING` · `PARTIAL` (state the gap) · `BROKEN` · `DEPRECATED` (name the replacement).

## Third-party libraries

| Library | Source / version | License | What we use it for | Known gaps (e.g. HotA support) | Status |
|---|---|---|---|---|---|
| VCMI source (C++) | github.com/vcmi/vcmi @ b55cc47 (sparse clone in scratchpad `ext/vcmi`; re-clone if gone) | GPL-2.0 | **Spec reference** for `.h3m` layout per format/HotA subrev (`lib/mapping/MapFormatH3M.cpp`, `MapFeaturesH3M.cpp`) and RMG design (`lib/rmg/`) | Reads only; writes `.vmap`, not `.h3m`. Do not copy code into our MIT/own code without honoring GPL | SPEC-REFERENCE |
| VCMI `hota` mod data | `My Games/vcmi/Mods/hota` 1.8.005 | VCMI mod (HotA Crew assets) | HotA id table (`mods/mapSupport/mod.json`), object configs, 79 extra HotA test maps | — | DATA-REFERENCE |

Policy: prefer an open-source library. If it fails for our needs (e.g. no HotA 1.8
support), record the failure in `HISTORY.md`, then implement the missing piece
ourselves in `codebase/` and register it here.

## Game tools (installed, not ours)

| Tool | Path | Use it when |
|---|---|---|
| HotA map editor | `GOG Galaxy/Games/HoMM 3 Complete/h3hota_maped.exe` | Manual load check of a generated `.h3m` |
| HotA template editor | `GOG Galaxy/Games/HoMM 3 Complete/h3hota_tmpled.exe` | Manual load check of a generated `.h3t` |
| HotA game (HD) | `GOG Galaxy/Games/HoMM 3 Complete/h3hota HD.exe` | In-game load check |
| VCMI 1.7.5 client | `C:\Program Files\VCMI\VCMI_client.exe` | Automated load check: `--testmap <map> --headless` (untested yet) |
| VCMI map editor | `C:\Program Files\VCMI\VCMI_mapeditor.exe` | Second manual load check; saves `.vmap`, not `.h3m` |
