# Dotlayers project overlay

Use this composition when working on the dotlayers repository. It installs the
project’s Agent Mail rules, watcher, Serena and Agentic Memory guidance, and
the MCP configuration skill. It also reproduces the project’s three
Streamable HTTP client connections from the selected settings.

## Related overlays

The project combines [Serena](../../src/dotlayers/templates/modules/serena/README.md),
[Agentic Memory](../../src/dotlayers/templates/modules/agentic-memory/README.md),
[Agent Mail MCP setup](../../src/dotlayers/templates/modules/agent-mail-mcp/README.md),
and [project MCP configuration](../../src/dotlayers/templates/modules/mcp-config/README.md).
The full [Agent Mail module](../../src/dotlayers/templates/modules/agent-mail/README.md)
also supplies inbox workflow rules. Review the differences before layering it
over this repository’s rules. See the [migration handoff](../../doc/agent_setup_migration.md)
for configuration, verification, and recovery.
