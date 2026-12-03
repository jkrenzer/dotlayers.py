---
name: project-agent-setup
description: Set up, update, or verify a project's AGENTS.md and .agents/ resources through the dot-agents CLI. Use when applying a bundled or custom composition, reviewing planned changes, or adopting an existing AGENTS.md.
---

# Project agent setup

1. **Inspect the target.** Identify the existing project directory and the requested catalog entry. Read its applicable instructions and inspect its existing `AGENTS.md`, `.agents/`, and working-tree changes before choosing what to install. The default entry is the bundled base. Use `--entry modules/skills` for the bundled base and orientation skill. For a custom catalog, use `--source-root /path/to/catalog --entry ENTRY`, with the entry relative to the catalog.
2. **Preview.** Run `dot-agents plan TARGET` with the selected flags. The plan is read-only. Review creates, updates, removals, and conflicts against the requested scope. A successful plan can still list changes. For a preview-only request, report the plan and stop here.
3. **Apply.** With the requested scope and conflicts resolved, run `dot-agents apply TARGET` with the same selection flags. Use the CLI to write managed assets. Put intended changes to generated content in the chosen catalog.
4. **Verify.** Run `dot-agents check TARGET` with the same source and entry. Status 1 can indicate pending changes, a conflict, or a structure issue such as a broken local Markdown link or an incorrectly cased `SKILL.md`. Status 2 indicates invalid input or an operational error. Report the selected entry, changes applied, and any unresolved diagnostics.

If the executable is unavailable and the project uses a checkout of this package, install it in that checkout's Python 3.14 Poetry environment with `poetry install`. Run `poetry run dot-agents` there with absolute target and catalog paths.

## Resolve conflicts and recover

- A differing pre-existing destination or an edited managed file can block apply. Preserve project changes and resolve the underlying catalog or ownership conflict before retrying.
- When the requested setup includes adopting an existing `AGENTS.md`, use `--adopt-agents-md` on both plan and apply to add a managed block while preserving the existing text. Omit the adoption flag on check. Keep handwritten project instructions outside the managed block.
- Keep the installer's metadata in `.agents/` intact. If apply reports a recoverable interrupted operation, rerun apply with the same target and selection, then check again.
