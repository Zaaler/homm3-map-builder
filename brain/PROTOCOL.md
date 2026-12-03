# Protocol

The feature moves through these phases. `STATE.md` always names the current phase.

```
FORMULATE -> PLAN -> EXECUTE <-> (BRANCH) -> VERIFY -> FOLD-IN -> ARCHIVED
     ^                  |
     +---- REFORMULATE --+   (when a route is closed as unfruitful)
```

## 1. Formulate

- Restate the feature goal, what counts as success, and what must not break.
- Write these into `STATE.md` (Goal / Success criteria / Must-not-break).
- Read `HISTORY.md` and `KNOWLEDGE.md` first so a new formulation does not repeat a
  route already closed.

## 2. Plan

- Break the feature into steps in `PLAN.md` using `templates/plan-step.md`.
- Every step has: ID (`S1`, `S2`, ... ; sub-steps `S2.1`), goal, files likely touched,
  a **done-criterion that a command can check**, and status.
- Statuses: `TODO`, `IN-PROGRESS`, `BLOCKED`, `DONE`, `DROPPED`.
- Only one step is `IN-PROGRESS` at a time on the main line (branches have their own).

## 3. Execute — the attempt loop

For each attempt at a step:

1. Write the hypothesis/approach **before** changing code (a new `HISTORY.md` entry
   from `templates/history-entry.md`, outcome `PENDING`).
2. Make the change.
3. Run the step's development check. Paste the command and the relevant output.
4. Close the entry with an outcome: `WORKED`, `PARTIAL`, `FAILED`, or `ABANDONED`,
   plus *why* and *what was learned*.
5. Update `PLAN.md` step status and `STATE.md` (phase, active step, last result).

Never start a second attempt on the same step without recording the first.

**Manual checks:** a done-criterion that needs a person (opening a map in HotA, a
playtest) never blocks work. Mark the step `DONE` once its automatic checks pass, add
the manual check to the *Manual check queue* in `STATE.md`, and continue. When a queued
check comes back failed, record it in `HISTORY.md`, reopen the step, and prune any
later work built on the wrong assumption.

**Tools rule:** all scripts go in `codebase/`. Before writing one, check `TOOLS.md`
for an existing tool to reuse or extend. Prefer open-source libraries; implement
our own only after the library is shown to fail (recorded in `HISTORY.md`).
Any tool created, changed, or deleted is updated in `TOOLS.md` in the same step.

## 4. Discoveries and pruning

When an attempt reveals something new about the codebase or the problem:

1. Add a `DISCOVERY` entry to `HISTORY.md`.
2. If it is a durable fact, add it to `KNOWLEDGE.md` with its source (file:line or
   command) and the history entry ID.
3. **Prune** — in the same session, search the brain for anything the discovery makes
   false or obsolete:
   - `STATE.md` / `PLAN.md`: fix wrong statuses, delete steps that no longer make
     sense (mark `DROPPED` with a one-line reason), add newly required steps.
   - `KNOWLEDGE.md`: delete facts that are no longer true; fix references to files,
     functions, or flags that were renamed or removed.
   - `HISTORY.md`: do not delete; tag invalidated entries `INVALIDATED by H<id>`.
   - `branches/`: close any open branch whose premise is now false.
4. Verify every file/function reference you kept still exists (search for it).

## 5. Sub-feature branches

Open a branch when a step needs a self-contained investigation or sub-task whose
outcome is uncertain (e.g., "find where map templates are parsed", "prototype
approach B").

1. Copy `templates/branch.md` to `branches/B<n>-<slug>.md`.
2. Record: parent step, question/goal, exit criteria, **start time** (from the clock,
   e.g. `Get-Date -Format o`), and **deadline = start + 60 minutes**.
3. If using git, create `brain/<feature-slug>/B<n>-<slug>` off the current work.
4. Add the branch to the Open Branches table in `STATE.md`.
5. Work inside the branch using the same attempt loop; history entries carry the
   branch ID.

### Timebox and closing rule

Before every attempt inside a branch, check the clock against the deadline.
Close the branch as **UNFRUITFUL** if any of these is true:

- More than 60 minutes of investigation have elapsed since the branch started.
- Three consecutive attempts produced no new information.
- Its premise was invalidated by a discovery.

Closing as unfruitful:

1. Fill in the branch file's Exit section: status `CLOSED-UNFRUITFUL`, elapsed time,
   what was learned, and why the route is dead.
2. Add a `BRANCH-CLOSED` entry to `HISTORY.md`. Record the dead route in
   `KNOWLEDGE.md` under *Dead ends* so it is not retried.
3. Discard the branch's code changes (do not merge them).
4. Remove it from Open Branches in `STATE.md`; set phase to `REFORMULATE`.
5. **Reformulate**: return to step 1 for the affected parent step with the new
   knowledge, and write a revised approach in `PLAN.md`.

Closing as successful: status `MERGED`, merge the change, record the result, update
the parent step, and remove it from Open Branches.

Branches may nest (B3 opened from inside B2) but each has its own 60-minute clock,
and closing a parent closes all its children.

## 6. Verify

When every step in `PLAN.md` is `DONE` or `DROPPED`:

- Re-run all development checks together and record the output in `HISTORY.md`.
- Confirm each Success criterion and Must-not-break item in `STATE.md`, with evidence.
- If anything fails, reopen the relevant step; do not fold in.

## 7. Fold-in

Only after Verify passes. Follow `FOLDIN.md` exactly. Fold-in documents the new
feature, removes dead code, updates all documentation and brain state, then
archives this brain to `archive/<feature-slug>/` and resets the live files from
`templates/`.

## 8. Every session

- Start: read the brain (see `README.md`), add a row to `SESSIONS.md`.
- End: make sure `STATE.md` says exactly what to do next, close the `SESSIONS.md`
  row (end time, tokens/cost if available, human assistance — write "unknown" rather
  than guessing).
