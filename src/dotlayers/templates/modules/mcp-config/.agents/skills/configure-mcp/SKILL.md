---
name: configure-mcp
description: Import, render, or update project MCP server settings from .agents/mcp.json for Claude Code and Codex. Use when setting up a client, changing MCP server definitions, or checking for drift.
---

# Configure project MCP servers

Run commands from the project root using Python 3.11 or later. The
[helper](../../scripts/mcp_config.py) reads and writes configuration without
starting a server.

## Choose a server and transport

Consult the installed tool's usage guide in `.agents/tools/` and its MCP
connection guide when available. The connection example files contain
alternatives. Copy only the selected entry for each server into the
`mcpServers` mapping of the active catalog, using the intended server name.

Reuse the project's existing choices when they meet the request. When a
decision is still open, ask the user only for the information you need:

- Which clients and execution environments should receive the setup? Use project
  scope unless the user requests installation across projects.
- Is there an existing Streamable HTTP service to reuse from that environment?
  Confirm its exact endpoint and authentication method. Ask how access is
  provisioned without asking the user to paste a credential into chat.
- If the client should launch a local stdio process, confirm the approved
  installation or executable and the project or data path it should use.
  For shared state, prefer a single Streamable HTTP service that owns the store.
- If no service exists, confirm where it should run and who owns its lifecycle.
  Follow the tool's connection guide for installation and launch instructions.

Treat `type: "http"` in the catalog as Streamable HTTP. For stdio, verify the
executable and arguments in the same environment that launches the client.

## Import existing settings

If the shared catalog is missing, import both project client configurations
into a temporary file for review:

```sh
python .agents/scripts/mcp_config.py import .mcp.json .codex/config.toml
```

The output is the candidate for `.agents/mcp.json`. Resolve conflicting
connection settings from the source files and review the imported settings
before saving them. Keep literal credentials in the client's credential store
or local configuration. Use the existing catalog when it is already present.
If dotlayers owns the file, update the project overlay's source and run
`dotlayers plan`, `apply`, and `check` with the project's selection.

## Render and apply

Run the command for the requested client:

```sh
python .agents/scripts/mcp_config.py render claude .agents/mcp.json
python .agents/scripts/mcp_config.py render codex .agents/mcp.json
```

1. Compare the rendered server entries with those in the project client file.
   Claude Code uses `.mcp.json` and Codex uses `.codex/config.toml`.
2. When asked to apply the settings, merge the relevant entries from the
   rendered `mcpServers` object or `mcp_servers` tables. Preserve unrelated
   servers, settings, and comments. Resolve intentional client-specific
   differences in the catalog before overwriting an existing definition.
3. Parse the updated file and compare the affected entries with the rendered
   ones. If the client is available, check that it lists the expected
   servers. Follow the client's normal trust and authorization flow.
