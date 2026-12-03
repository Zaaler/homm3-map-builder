# Knowledge

> Verified facts that are **still true**. Each fact cites its source (file:line or
> command) and the history entry that established it. When a fact stops being true,
> delete it (the history entry keeps the record). Re-check file/function references
> during every prune.

## Codebase map

- Game install: `GOG Galaxy/Games/HoMM 3 Complete/` (inside the repo).
- Our tools: `codebase/` (registered in `brain/TOOLS.md`); Python venv `codebase/.venv`.
- References (byte-exact copies, use these, not the game folder): `reference/maps/` (334 `.h3m`), `reference/templates/`.
- `.gitattributes` keeps `reference/**` byte-exact; never let git convert line endings there.

## Facts

| Fact | Source | From |
|---|---|---|
| Installed HotA version is 1.8.0 | `HoMM 3 Complete/HotA_Setup.ini` `[Version] Main Version=1.8.0` | pre-H1 survey |
| `Maps/` holds 334 `.h3m` reference maps | directory listing | pre-H1 survey |
| Templates: 32 `.h3t` + `Duel/RMG.txt` + `Jebus Outcast/RMG.txt`, copied to `reference/templates/`; 6 `.h3t` have mixed CRLF/LF line endings (LF inside quoted multi-line cells) | `find`, `git ls-files --eol` | H1 |
| `.h3t` templates are **tab-separated text**, not binary. Row 1 = sections (Pack, Map, Zone, Connections); rows 2–3 = column headers; data rows follow | first lines of `HotA_RMGTemplates/1deaL.h3t` | pre-H1 survey |
| `.h3t` columns include per-faction town flags for **Cove, Factory, Bulwark**, terrains incl. Highlands and Wasteland, and airship shipyard settings | header row 3 of `1deaL.h3t` | pre-H1 survey |
| HotA ships its own editors: `h3hota_maped.exe` (maps), `h3hota_tmpled.exe` (templates), `h3hota_cmped.exe` (campaigns) | install listing | pre-H1 survey |
| `random_maps/` is empty | directory listing | pre-H1 survey |
| Reference `.h3m` formats (first uint32 after gunzip): RoE 0x0E ×51, AB 0x15 ×56, SoD 0x1C ×152, HotA 0x20 ×75 (HotA subrevision: 9 ×68, 3 ×4, 1 ×3) | gzip header scan of `Maps/*.h3m` | pre-H1 survey |
| `GOG Galaxy/` in the repo is a real 3.2 GB copy (not a link); `Maps/` is ~19 MB | `Get-Item`, size sum | pre-H1 survey |
| VCMI 1.7.5 installed at `C:\Program Files\VCMI`; user data at `OneDrive\Documents\My Games\vcmi` | `VCMI_Client_log.txt` | pre-H1 survey |
| VCMI mods installed: `hota` 1.8.005 (has `cove`, `factory`, `bulwark`, `highlandsTerrain` submods), `wake-of-gods` 9.1.82, `tides-of-war` 1.0.49, `vcmi-extras` 3.9.4 | `My Games/vcmi/Mods/*/mod.json` | pre-H1 survey |
| `VCMI_client.exe` supports `--testmap <map>`, `--headless`, `--onlyAI`, `--autoSkip` | `VCMI_client.exe --help` | pre-H1 survey |

## Dead ends

> Routes proven unfruitful. Do not retry without new evidence that changes the premise.

| Route | Why it failed | Branch / entry |
|---|---|---|
| | | |
