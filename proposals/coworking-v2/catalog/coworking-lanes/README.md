# Coworking lanes

Parallel work in git worktrees: the sections *Lanes and worktrees* and *Integration* of the
protocol, the `integrator` role (held by the coordinator by default), and its roster and index
entries. Tag `lanes`, used by `coworking-checkpoints` for its lane variant. Requires `coworking`,
`agent-roles` and a layer with the tag `vcs: git` (`rules-core`).

## Placeholders

- `worktree_root`: where lane worktrees live (default: fast local storage outside the repository).
- `branch_pattern`: how lane branches are named.
