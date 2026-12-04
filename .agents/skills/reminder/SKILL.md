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

## Codex CLI helper

From the project root, check that `codex queue --help` works and that
`CODEX_THREAD_ID` identifies this session. If the variable is missing, pass the
confirmed session UUID with `--thread`. If Codex CLI is missing, use the
`install-codex-cli` skill from the `client-codex-cli` overlay when available.
Run the
[helper](../../scripts/codex_reminder.py) as a managed background job that can
stay alive until delivery:

```sh
python .agents/scripts/codex_reminder.py --after 300 \
  --message 'Review the verification results and continue the pending task.' \
  --resume &
echo "$!"
```

Use `--at '2030-01-01T09:00:00+00:00'` instead of `--after` for an
absolute time. Use `--codex` if the executable is outside `PATH`. Wait for
`Reminder activated successfully` and keep the PID for cancellation with
`kill <pid>`. Activation and abort notices include the prompt, so keep
credentials out of it.

`--resume` asks Codex to wake an inactive session when the prompt is queued.
Queue success confirms submission, and any resume warning still matters.
A process or container restart cancels this appointment. If neither a native
scheduler nor a working `codex queue` is available, record the follow-up in
the project's handoff notes.
