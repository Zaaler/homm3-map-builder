# History

> Append-only. Newest entry at the bottom. Never delete an entry; if a later
> discovery shows it was wrong, add `INVALIDATED by H<id>` (or `SUPERSEDED by H<id>`)
> to its header line.
>
> Entry types: `ATTEMPT` · `DISCOVERY` · `BRANCH-OPENED` · `BRANCH-CLOSED` ·
> `REFORMULATE` · `VERIFY` · `FOLDIN`.
> Use `templates/history-entry.md`. IDs are sequential: H1, H2, ...

---

### H1 — ATTEMPT — S0 repo and environment setup
- **When:** 2026-12-02
- **Step / branch:** S0 / main
- **Hypothesis / intent:** Ignore the 3.2 GB game copy, copy the 334 reference maps and 34
  templates (~19 MB) into `reference/`, create `codebase/.venv`, and make the first commit.
- **Action:** added `.gitignore` (game copy, venv, output) and `.gitattributes`
  (`reference/**` stored byte-exact, no CRLF conversion); copied maps to `reference/maps/`
  and `HotA_RMGTemplates/` to `reference/templates/`; created `codebase/.venv` (Python 3.12.10);
  first commit `f5822ad`.
- **Check:** `git status --short` empty after commit; venv python prints its version.
- **Check output:** `git status --short` → empty; venv → `Python 3.12.10`; md5 of all
  334 maps and all template files match the originals ("maps identical", "templates identical").
- **Outcome:** WORKED
- **Learned:** git autocrlf would have rewritten `.h3t` line endings (breaking byte-exact
  round-trips) — fixed with `.gitattributes`. Template folder holds 32 `.h3t` + 2 `RMG.txt`
  (not 34 `.h3t`); 6 templates have mixed CRLF/LF line endings.
- **Pruned:** KNOWLEDGE fact "34 `.h3t` templates" corrected; STATE blocker about the
  uncommitted repo removed.

### H2 — DISCOVERY — S1 HotA 1.8 format coverage established without user maps
- **When:** 2026-12-02T22:08–22:11
- **Step / branch:** S1 / main
- **Hypothesis / intent:** existing sources (reference maps, VCMI source, VCMI `hota` mod)
  are enough to pin down the HotA 1.8 format, so the user need not make sample maps.
- **Action:** scanned HotA subrevisions in `reference/maps` and in the VCMI `hota` maps mod
  (79 more HotA maps: 64 official subrev 9, 15 famous maps subrev 1–9); sparse-cloned VCMI
  source `scratchpad/ext/vcmi` (sparse clone of github.com/vcmi/vcmi @ b55cc47, 2026-12-02); read `lib/mapping/MapFeaturesH3M.cpp`, `MapFormatH3M.cpp`, `CMapHeader.h`;
  read `My Games/vcmi/Mods/hota/mods/mapSupport/mod.json` → `settings.mapFormat.hornOfTheAbyss`; grepped town def names in HotA reference maps.
- **Check:** facts below, each with its source, now in `KNOWLEDGE.md`.
- **Outcome:** WORKED
- **Learned:** VCMI accepts HotA subrevisions 0–10. Cove from subrev 0, Factory from 5,
  Bulwark from 7; subrev 9 adds shared campaign variables in the header; subrev 10 only adds
  seer-hut names and quest-timeout texts. Newest subrev in any map we have is 9, and the HotA
  1.8.0 install ships 68 subrev-9 maps, so **writer target = subrev 9**. Sizes 36/72/108/144/
  180/216/252. Full HotA id table (factions, creatures, terrains, objects, buildings) is in the
  VCMI `mapSupport` mod. Town defs `avccovf0`, `avcfacf0`, `avcbulf0` occur in reference maps.
- **Remaining gap:** whether HotA 1.8.0 itself saves subrev 9 or 10 (irrelevant for loading:
  it ships and loads subrev 9). Checked later only if a load check fails.
- **Pruned:** STATE requirement "confirm size list in the HotA editor" replaced by the
  verified list; PLAN S1 marked DONE.
