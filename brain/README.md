# Brain

The brain is the agent's persistent working memory for **one feature at a time**.
It is the harness intervention for this project: the baseline condition runs
without this directory; the treatment condition runs with it.

## Read order (every session, before doing anything else)

1. `PROTOCOL.md` — the rules. Follow them exactly.
2. `STATE.md` — where the feature is right now.
3. `PLAN.md` — what to do next.
4. `HISTORY.md` — what has already been tried (do not repeat a dead end).
5. `KNOWLEDGE.md` — verified facts about the codebase.
6. `TOOLS.md` — which scripts/libraries exist and when to use each.
7. `branches/` — any open sub-feature branch named in `STATE.md`.

## Layout

```
brain/
  README.md          this file: entry point and map
  PROTOCOL.md        lifecycle rules: plan, attempt, record, branch, timebox, prune, fold-in
  STATE.md           current status of the feature (overwritten, always current)
  PLAN.md            detailed step plan with IDs, status, and done-criteria
  HISTORY.md         append-only log of attempts and discoveries
  KNOWLEDGE.md       verified, still-true facts about the codebase (pruned when stale)
  TOOLS.md           registry of scripts in codebase/ and third-party libs: what, when, status
  SESSIONS.md        per-session record: time, tokens/cost, human assistance
  FOLDIN.md          checklist run once the whole feature is complete
  branches/          one file per sub-feature branch (open, merged, or closed)
  templates/         copy-from templates for entries, branches, and plan steps
  archive/           brains of finished features, moved here after fold-in
```

## Invariants

- `STATE.md`, `PLAN.md`, and `KNOWLEDGE.md` describe the **present**. If something
  in them is no longer true, fix or delete it. Never leave stale statuses.
- `HISTORY.md` describes the **past**. Never delete an entry; mark it `SUPERSEDED`
  or `INVALIDATED` with a pointer to the entry that replaced it.
- The agent's own claim of success is not evidence. A step is `DONE` only when its
  done-criterion has been checked by a command whose output is recorded.
- The final evaluation check (held-out tests/benchmark) is **off-limits**: do not
  read, run, edit, or tune against it. Use only the development checks named in `PLAN.md`.
