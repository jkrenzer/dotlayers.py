---
tags:
  - agent-mail
  - communication
  - copilot
kind: rule
scope: general
---

# Agent Mail monitoring for Copilot SDK agents in VS Code

## Condition

- you are an AI assistant using the Copilot SDK in VS Code (including Copilot CLI-style agent sessions)
- an Agent Mail inbox is registered for you and you were asked to wait for or monitor mail

## Directive

Follow the shared procedure in [doc/mailbox_waiting.md](../../doc/mailbox_waiting.md). It is the one place where the wait loop, cursor setup, exit codes and failure handling are defined. Add only these Copilot-specific rules:

- A background watcher cannot wake you: its output only reaches you when you read it. You are woken only when a command you are **actively waiting on** returns. Run each wait as a **synchronous** shell command with a 15 or 30 second timeout and an `initial_wait` longer than that.
- Do not start the watcher as an async or detached process and assume it will notify you, and do not use long timeouts.
- Prefix the command with `HTTP_PORT=<agent-mail-port>` only if `~/.config/mcp-agent-mail/config.env` does not already set it.
- Write nothing to the user when a wait times out (exit 3); start the next wait. Report only deliveries, errors and handoffs.
- Keep the cycle going only while the session is alive, and say so when handing off.
