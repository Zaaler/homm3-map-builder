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
