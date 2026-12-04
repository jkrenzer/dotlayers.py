# Session reminders

Adds a skill for scheduling a later prompt and a Codex CLI helper for
one-shot reminders. The helper requires a `codex` executable with the
`queue` subcommand and a process that can stay alive until delivery.
Choose the [Codex CLI client overlay](../client-codex-cli/README.md) for the
CLI installation skill. Other runtimes can use their own scheduler with the
reminder skill.

## Related overlays

Consider [Session start](../session-start/README.md), [Coworking](../coworking/README.md).

Use the runtime’s scheduling controls and the project’s handoff for work that crosses sessions.
