---
name: reminder
description: Set a self-reminder to prompt an agent session later, using the scheduling facility of the agent runtime.
---

# Reminder

Use for delayed follow-ups, progress checks or resuming pending work.

1. Write a self-contained prompt with the task context and a concrete next action.
2. Choose a delay or a future time with an explicit timezone.
3. Schedule it with the scheduling facility your runtime exposes in the current
   session (a scheduling tool, built-in command or equivalent). Inspect its schema or
   help; do not guess arguments or session identity. Prefer one-shot scheduling; if
   only recurring scheduling exists, remove the schedule after the first delivery.
4. Keep the identifier it returns for inspection or cancellation.
5. Confirm activation from the scheduler's own success result before telling anyone
   the reminder is set.

If no scheduling capability exists, say so. Do not claim a reminder was scheduled, and
do not substitute a background shell loop: it ends with the session and cannot wake an
agent. Record the follow-up in the project's handoff notes instead.

Delivery is not proof the prompt was processed; surface any warning the scheduler
reports.

## Limits

No reminder helper ships in this catalog entry. The source project's Codex helper
queues reminders through the Codex CLI, has no restart recovery and could not be
verified against a live Codex session here, so it is not promoted.
