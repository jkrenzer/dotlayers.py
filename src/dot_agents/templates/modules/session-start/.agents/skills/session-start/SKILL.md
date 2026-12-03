---
name: session-start
description: Orient in this repository before working on a task. Use at the start of a session or when moving to a part of the repository not yet worked in. Loads only the AGENTS.md files and context that apply to the task and checks the agent setup with the dot-agents check command.
---

# Start a session

Load context progressively: know where to look and read only what the task needs.

1. Check the agent setup with `dot-agents check .` using the source and entry the
   project was installed from. If it reports pending changes or a conflict, tell the
   user instead of changing managed files by hand. To change setup, use the
   `project-agent-setup` skill if it is installed.
2. Read the root `AGENTS.md` unless it is already in context.
3. Find the folders the task touches. For each, read the `AGENTS.md` files from the
   root down to that folder and skip folders the task does not touch.
4. Follow links to `.agents/context` files and records only where they apply. Read a
   `README.md` only when the purpose of a folder is unclear.
5. Note rules that a nested `AGENTS.md` overrides. An override counts only when it is
   stated explicitly with a justification. Report contradictions to the user instead
   of resolving them.
6. Run `git status --short` to see uncommitted work that the task must leave alone.
7. If a board, handoff or brief addresses you, read it now.
8. Tell the user in one line that the repository agent rules were read.

When the task moves to another folder, repeat steps 3 to 5 for that folder only.

When setting up this environment for the first time, follow any selected
`install-codex-cli` or `install-claude-code` skill. Check whether each CLI is
available and ask before installing a missing CLI.
