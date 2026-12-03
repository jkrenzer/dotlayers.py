# Use Agent Mail

1. Check service readiness and use the same project key in the MCP client and
   the `am` CLI. Follow the project rules for when to register an inbox.
2. Register a generated inbox identity or reuse the registered identity for a
   role you are taking over. Fetch unread messages and acknowledge requests
   that require acknowledgment.
3. For an idle turn, use the [bounded wait helper](../scripts/inbox_nudge.py)
   as described in the [Agent Mail guidance](../context/agent-mail.md). Keep
   one waiter per inbox and resume from its saved cursor.
4. When handing off, record the project key, inbox name, role, and open
   threads. Use the configured credential mechanism for access.

See [MCP connection setup](agent-mail-mcp.md) to choose and configure a transport.
