# Agent roles

Vendor-neutral role profiles live in `agents/<role>/agent.md`. A role is a set of
responsibilities and write boundaries, not a product feature; use whatever mechanism
the client offers (subagent, teammate, separate session) to run it.

## Roster

| Role | Profile | Writes |
| --- | --- | --- |
| Coordinator | [coordinator](../agents/coordinator/agent.md) | Briefs, board and handoffs only |
| Implementer | [implementer](../agents/implementer/agent.md) | The files its brief names |
| Reviewer | [reviewer](../agents/reviewer/agent.md) | Its review report only |

Projects may spell the implementer role `implementor`. Keep one spelling per project
and use it in briefs, file names and the board.

## Composing and splitting roles

- Prefer the smallest team that fits. One agent may hold several roles when the whole
  task fits its context window, effort and usage limit.
- Estimate source volume, intermediate results and expected output against the chosen
  model's context and the remaining usage before composing. Put the estimate, model
  and effort in the brief.
- Announce every role you take on beyond your own, with the reason, so the coordinator
  or the user can object. When objected to, a separate agent takes that role.
- When scope grows beyond what fits, save progress to a handoff and send a split
  request instead of widening silently.
- Composed roles keep every authority and write boundary of each role they hold.
- Never combine the implementer and reviewer roles for the same work. Review is
  independent: the reviewer never reviews its own output and never edits reviewed files.

## Shared edits

- Give each agent its own files, or its own keyed section or row in a shared file.
- Re-read a file before editing it. Leave files you did not change alone and report
  anything that looks wrong instead of fixing it.
- Edit shared files with targeted, atomic changes where the client or a verified helper
  supports them. Without such support, one writer owns the shared file and others send
  their changes to that writer.
- Never stage, commit, stash or push unless the project owner says so.

## Questions and decisions

- Only the coordinator talks to the project owner. Other roles write open questions,
  each with the reason and a recommended default, and tell the coordinator.
- Relay each owner decision verbatim to every affected role in its next brief.
- Ask before irreversible actions: deleting, overwriting, pushing, publishing, or
  spending beyond the plan.

## Restarting with scoped handoffs

Replace a role whose context has grown large. Before stopping it, have it write what
the successor needs into a handoff. The successor starts from its brief and that
handoff only, and loads further files on demand.
