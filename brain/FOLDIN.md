# Fold-in Checklist

> Run only after the VERIFY phase passes (see `PROTOCOL.md` §6). Check every box,
> with evidence where a command applies. Record the run as a `FOLDIN` entry in
> `HISTORY.md`.

## 1. Document the new feature
- [ ] User-facing docs (README / usage docs) describe what the feature does and how to use it.
- [ ] Code-level docs (docstrings / comments) on new public functions, classes, and config.
- [ ] Changelog or release-notes entry, if the project has one.

## 2. Remove dead code
- [ ] Delete code left by abandoned attempts and closed branches (search for their
      function names, flags, and files listed in `HISTORY.md` and `branches/`).
- [ ] Delete debug prints, temporary scripts, commented-out blocks, and unused imports.
- [ ] Delete feature flags or shims that are no longer needed.
- [ ] Re-run the build and all development checks after removal; record output.

## 3. Update documentation and system state
- [ ] Every doc that mentions behavior the feature changed is updated.
- [ ] Build, config, and dependency files reflect what the feature actually needs
      (nothing added during experiments that is now unused).
- [ ] Project-level agent instructions (e.g. `CLAUDE.md` / `AGENTS.md`) mention the
      feature if future agents need to know about it.
- [ ] All git sub-feature branches for this feature are merged or deleted.

## 4. Update the brain
- [ ] `TOOLS.md`: every row matches what is in `codebase/` after cleanup (no deleted
      tools listed, every remaining tool listed with an accurate status). `TOOLS.md`
      is **not** archived; it carries over to the next feature.
- [ ] `KNOWLEDGE.md`: keep only facts still true after cleanup; move facts future
      features need into the project docs or a carry-over section.
- [ ] `HISTORY.md`: add the `FOLDIN` entry (what was documented, what was removed,
      final check output).
- [ ] `SESSIONS.md`: totals for time, tokens/cost, and human assistance.
- [ ] `STATE.md`: phase `ARCHIVED`, final result, link to the archive.

## 5. Archive and reset
- [ ] Move `STATE.md`, `PLAN.md`, `HISTORY.md`, `KNOWLEDGE.md`, `SESSIONS.md`, and
      `branches/*` into `archive/<feature-slug>/`.
- [ ] Recreate the live files from `templates/` so the brain is ready for the next
      feature (carry over any still-true `KNOWLEDGE.md` facts).
