# Coworking

The core of the coworking protocol: `.agents/context/coworking.md` (composed from keyed sections),
the forms in `.agents/context/coworking/forms/` (brief, board, hand-off, gate report, decision row,
questions), the skill `write-brief`, and their index entries. Generic; requires `skeleton`. Soft
requirements on the tags `communication` and `memory`: without a provider, the protocol renders the
file-based fallback and still tells every session to check for such tools.

Roles come from `agent-roles`; add-on layers (tag `coworking-addon` or role layers) add sections and
items. Session state is gitignored, in the state folder (`state_dir`).

## Section orders in `coworking.md`

| Order      | Section                               | Layer                   |
| ---------- | ------------------------------------- | ----------------------- |
| 50, 60, 80 | Title, project settings, coord. tools | coworking               |
| 100 - 1200 | Route ... pausing and resuming        | coworking               |
| 1500, 1550 | Lanes and worktrees, integration      | coworking-lanes         |
| 1600       | Usage budget and planning             | coworking-budget        |
| 1700       | Checkpoints and pause milestones      | coworking-checkpoints   |
| 1800       | Defect findings and gap classes       | coworking-defects       |
| 1900, 1950 | Run modes, messaging in Claude Code   | coworking-claude-code   |
| 2000       | Tool-generated records                | roles-records (project) |
| 2100       | Releases                              | roles-release           |

## Placeholders

- `project` (default: the project), `state_dir` (`.agents/tmp/coworking`).
- `gates`, `baseline`: gate commands and what counts as a stable baseline.
- `maintainer_decides`, `approval`: the maintainer's authority and what needs a go each time.
- `commit_check`: how commit messages are checked.
