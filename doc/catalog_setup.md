# Set up a project from an overlay catalog

Use `dotlayers` to install a catalog's `AGENTS.md` and `.agents/` resources
in an existing project directory. If you're running from a Dotlayers
checkout, install with Python 3.13 or 3.14 and `poetry install`. Use
`poetry run dotlayers` from that checkout if the executable is outside your
current environment. Use absolute paths for the target and catalog if the
checkout is in another directory.

## Choose a catalog entry

Obtain a local copy of a catalog you trust. Use the entry recommended by its
maintainer. For example, if your catalog is named `catalog` and the entry's
manifest is `catalog/team-project/compose.yaml`, pass
`--source-root catalog --entry team-project`. Use the manifest's directory
relative to the catalog root, without the `compose.yaml` filename. An entry
can be nested, such as `modules/skills`. Its manifest selects overlays in
order, so choosing the entry selects the composition as a whole.

If the catalog provides separate entries for the layers you want, repeat
`--entry`, for example `--entry base --entry team`. The command composes
them in the order given, so later layers can override earlier values under
the usual merge rules. A layer shared by multiple entries is included once,
where it is first reached. Use the same ordered list for plan, apply, and
check.

To combine bundled and remote sources in one manifest, see
[Compose bundled, HTTP, and Git sources](overlays.md#compose-bundled-http-and-git-sources).

The package ships with its own catalog. To use its base entry, omit both
`--source-root` and `--entry`. To add the bundled project-orientation skill,
omit `--source-root` and use `--entry modules/skills`.

### Bundled recipes and settings examples

Pick one recipe, then add optional modules and a settings entry last so its
values override the defaults.

| Entry | Purpose |
| --- | --- |
| `recipes/coworking` | Workboard, briefs, handoffs and decisions for one agent. |
| `recipes/team` | Coworking plus coordinator, implementer and reviewer roles, session start and repository practices. |
| `recipes/connected` | The team recipe plus Agent Mail and Agentic Memory. |
| `recipes/clients` | The team recipe plus the Claude Code and Codex CLI adapters and local memory recovery. |
| `modules/client-claude-code`, `modules/client-codex-cli` | Native role adapter (`native_adapter.py plan/apply/check/retire`) that renders enabled roles into `.claude/agents/` or `.codex/agents/` with an ownership manifest. Unowned or edited files are preserved. |
| `modules/client-copilot-cli` | Skill for checking, installing, and verifying GitHub Copilot CLI. |
| `modules/memory-recovery-claude-code` | Snapshot and restore of Claude auto memory around a devcontainer rebuild (preview unless `--apply`; restore only creates missing files). Not Agentic Memory. |
| `modules/memory-recovery-codex-cli` | Read-only Codex store preflight. No snapshot or restore ships because the store schema is unverified. |
| `modules/briefs`, `modules/durable-decisions` (with `modules/durable-decisions-navigation`) | Brief skeletons and decision guidance. |
| `modules/agent-mail-mcp` | Agent Mail connection examples and setup guidance without the mailbox workflow. Included by `modules/agent-mail`. |
| `modules/mcp-config` | MCP config helper and skill for importing and rendering Claude Code and Codex server settings from the project's `.agents/mcp.json`. |
| `modules/serena` (with `modules/serena-navigation`) | Guidance for Serena source navigation, symbolic editing, and project memory. Requires a configured Serena MCP server for tool use. |
| `modules/devcontainer-ssh`, `modules/devcontainer-setup` | Independent operational skills that ship setup guidance. |
| `modules/reminder` | A runtime-neutral reminder skill and a one-shot helper for environments with `codex queue`. |
| `examples/workboard-only`, `examples/multi-role` | Project settings for a solo workboard and for a team with Agent Mail. Add them after a recipe. |
| `examples/skills-only` | Skills without the coworking protocol. |

Run the installed native adapter with `uv run .agents/scripts/native_adapter.py`
to install its declared PyYAML dependency in an isolated environment, or invoke
it with a Python interpreter that already has PyYAML installed.

Copy an example's directory into your own catalog and edit its `.yaml` files
to make your own settings. For example, to run a team with the shipped
settings: `--entry recipes/connected --entry examples/multi-role`.

## Preview, install, and verify

These commands assume your working directory contains a local `catalog/`
with an entry at `team-project/compose.yaml` and a separate, existing
`project/` directory where the files will be installed. The
[overlay authoring guide](overlays.md) shows a catalog with that layout.
Substitute your own paths and entry.

1. Inspect the target's existing `AGENTS.md` and `.agents/`, then preview.
   Review the paths the plan would create, update, or remove. Resolve any
   reported conflicts before applying.

   ```sh
   dotlayers plan project --source-root catalog --entry team-project
   ```

2. Apply the reviewed selection.

   ```sh
   dotlayers apply project --source-root catalog --entry team-project
   ```

3. Check the result using the same catalog revision and entry. Check also
   looks for structural issues such as broken local Markdown links and
   incorrectly cased `SKILL.md` filenames. In a Git worktree it ignores
   scratch files excluded by Git while still checking tracked and currently
   composed guidance.

   ```sh
   dotlayers check project --source-root catalog --entry team-project
   ```

| Exit status | Meaning |
| --- | --- |
| `0` | Plan or apply succeeded, or check found the project matches. A successful plan can still list changes. |
| `1` | Destination conflict, or check found pending changes or structure issues. |
| `2` | Invalid input, an operational error, or a blocking catalog requirement or conflict. |

### Handle existing files and catalog constraints

- To preserve an existing handwritten `AGENTS.md` and add a managed section,
  add `--adopt-agents-md` to both plan and apply. Use the ordinary check
  command. Keep handwritten instructions outside the managed section.
- If a target file differs from the catalog and is unowned or was edited
  after installation, apply reports a destination conflict. Review the
  differences, keep any project-specific content you need, and resolve the
  conflict before retrying. Make lasting changes to generated content in the
  catalog.
- For an unmet requirement or a declared overlay conflict, read the selector
  and any explanation in the diagnostic. Choose a compatible entry or work
  with the catalog maintainer. If you plan to handle the issue yourself,
  use `--manual-requirements` or `--manual-conflicts` on plan, apply, and
  check as appropriate. The CLI lists the issues for you to resolve. These
  flags apply to catalog constraints. Destination conflicts still block apply.

## Update or rerun

If you used a checkout from before the rename, update explicit manifest kinds
to `schema.krenzer.space/dotlayers/compose/v1` and use `dotlayers` for the
generated Jinja context. Existing ownership records and managed sections
require migration because the managed section digest includes its markers.
Keep the old records until you have reconciled the project with the old
checkout and reviewed the files you want to carry forward.

To update the installation, preview the new catalog revision or entry, then
apply and check it. Apply updates or removes previously generated files when
they still match the last installation. A repeat apply with the same
composition and an unchanged target reports `No changes.`

Keep `.agents/.dotlayers-state.json` in the target. The composer uses it to
track which outputs it can update or remove. If an apply was interrupted,
rerun it with the same target and catalog selection, then check the result.
