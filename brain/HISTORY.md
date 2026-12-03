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
- **Action:** _in progress_
- **Check:** `git status --short` empty after commit; venv python prints its version.
- **Outcome:** PENDING
- **Learned:**
- **Pruned:**
