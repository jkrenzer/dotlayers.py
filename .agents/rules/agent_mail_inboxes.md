---
tags:
  - agent-mail
  - communication
kind: rule
scope: general
---

# Agent Mail inboxes

## Condition

- agent-mail or other agentic mail mcp available

## Directive

If the Agent Mail MCP service is available, register an inbox when you are assigned a role or explicitly told to register one.

Assign inboxes to roles or functions whenever possible so a later session taking over the work can read the relevant mail. Save the inbox token, inbox name, and role description in temporary memory. If temporary memory is unavailable, save them in a handoff file.

Check the inbox regularly or use a watcher that wakes you when mail arrives.
