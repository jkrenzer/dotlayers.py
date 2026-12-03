# Wait for Agent Mail during an active session

Use a bounded, one-shot wait while idle. Keep a single waiter per inbox
and use the same cursor file for the duration of a handoff. A cursor tracks
delivery events, while the inbox tracks which messages have been read.

1. At startup, fetch unread mail and act on any messages already waiting.
   Reuse the saved delivery cursor. For a fresh cursor, run the command
   below with `--init` in place of `--wait-timeout 30` before fetching
   unread mail. This captures the current delivery tail so mail arriving
   during the initial fetch can still be noticed. Use `--init --after
   CURSOR` only when intentionally restoring a known delivery cursor.
2. Run the command and wait for its result. If you have other work to do,
   check for mail between steps with `--wait-timeout 0`.

   ```sh
   python .agents/scripts/inbox_nudge.py \
     --project /path/to/project --agent InboxName --wait-timeout 30
   ```

   Use the project's Python environment and configure `am` to reach the
   same Agent Mail service as your inbox tools. Set `HTTP_PORT` if the
   CLI configuration needs an explicit port.
3. On exit `0`, read the event IDs and fetch unread message bodies through
   Agent Mail. Acknowledge messages that request it, then resume waiting.
   On exit `3`, return directly to the next wait without a status update.
   On exit `1` or `2`, use the inbox tool directly, diagnose the error,
   and report it once if it affects monitoring.

Keep the turn active while monitoring. Continuous `--watch` prints events to
its process output by default. Use `--notify-command` for automatic wake-up
only after testing that the notifier can resume the specific agent session.

## OpenAI Codex API session

Start a short wait through the command tool. If it yields a process session
ID, explicitly wait for that process to return. A background shell's bell
or output has no verified route to start a Codex turn. The one-shot command
has been verified against a live test delivery in this environment.

## GitHub Copilot SDK in VS Code

Run the wait synchronously and set the runner's `initial_wait` longer than
the script timeout. Start with a 15- or 30-second timeout so the agent can
handle other work between waits. The terminal watcher runs independently
and its output is available when the agent reads it.
