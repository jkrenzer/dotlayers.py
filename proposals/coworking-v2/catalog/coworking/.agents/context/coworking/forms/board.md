# Board (form)

Copy to `<state folder>/board.md`. The coordinator keeps it; other roles send changes.

## Roles in play

| Instance                 | Roles held  | Mode    | Brief | State folder |
| ------------------------ | ----------- | ------- | ----- | ------------ |
| coordinator (main agent) | coordinator | session | none  | `.`          |

## Claims

| Owner (role, instance) | Paths or worktree | Brief                     | Status      | Exits  |
| ---------------------- | ----------------- | ------------------------- | ----------- | ------ |
| implementer-a          | worktree `<path>` | `briefs/implementer-a.md` | in progress | `DONE` |

## Queue

| Item         | Owner      | State | Notes                               |
| ------------ | ---------- | ----- | ----------------------------------- |
| Example task | unassigned | ready | Needs a brief before it is claimed. |

## Blockers and questions

- None.

## Role changes

- `role change: <who> <merge|split> <roles> because <trigger>; until <exit>`
