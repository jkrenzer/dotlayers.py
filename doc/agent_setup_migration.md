---
orphan: true
---

# Dotlayers project agent setup handoff

The project catalog entry is `overlays/dotlayers-project`. It composes
`builtin:base` with this repository's Agent Mail rules, watcher, script
documentation, and project-agent-setup skill. The local copies preserve the
current workflow. The bundled Agent Mail watcher was byte-identical, but its
module also adds context with different mailbox registration and credential
handling. Rule and script links are relative to the installed `.agents/`
directory.

The live migration completed on 2026-12-03. Dotlayers owns the five
existing assets, the new resource index, and the managed block in
`AGENTS.md`. The original instructions and asset contents were preserved.

## Resume

From the repository root, with the checkout's dotlayers installed, run:

```sh
dotlayers plan . --source-root overlays --entry dotlayers-project
dotlayers check . --source-root overlays --entry dotlayers-project
```

Edit the catalog and run plan, apply, and check with the same selection when
changing a managed file. Keep `.agents/.dotlayers-state.json` with the generated
files. For an interrupted apply, rerun it with the same selection.

## Coverage gaps

- Dotlayers leaves byte-identical existing assets unowned. The initial migration
  needs verified backups and temporary relocation before apply can record
  ownership. An explicit asset adoption command would avoid that step.
- The Agent Mail helper and guidance ship together. A helper-only layer or a
  way to select the project-specific guidance would allow reuse without
  changing mailbox policy.
- Dotlayers manages `AGENTS.md` and `.agents/`. Claude's `.mcp.json`, Codex's
  `.codex/config.toml`, Serena project settings, and devcontainer MCP services
  still use native configuration. Consider an ownership-aware MCP config adapter
  that merges server entries while preserving settings such as project trust.
- The checkout provides the dotlayers CLI and Python API. There is no dotlayers
  MCP entry point, bundled server, or server configuration here. The GitHub
  repository search found this Python project. Installing for all agents needs
  a confirmed MCP server source or endpoint and verified client registrations.
- Local client state, downloaded plugins, memories, and `.agents/tmp/` handoffs
  stay outside the catalog.

The local pre-migration backup is `tmp/agent-setup-before-dotlayers.b92SDe`.
The backup is in the ignored `tmp/` directory and is available in this checkout.

## Serena overlay

The project now selects `modules/serena` and `modules/serena-navigation`.
The module's capability and language tags follow [upstream Serena language
support](https://oraios.github.io/serena/01-about/020_programming-languages.html).
The current checkout's `.serena/project.yml` selects Bash. Python and Markdown
tags describe the overlay's upstream applicability. Activating those backends
here is a separate project configuration step.

## Agent Mail comparison

| Area | Dotlayers repository | Bundled Agent Mail module | Reconcile |
| --- | --- | --- | --- |
| Identity | Register when assigned a role or explicitly asked. Associate the inbox with that function so a successor can resume it. | Uses the runtime's generated adjective-and-noun identity, with role and scope in the description, and tells the successor to reuse that name. | Keep the local registration trigger and associate the role with the generated inbox name. Record the project key along with the name for handoff. |
| Credentials | The legacy inbox rule tells agents to save the inbox token in temporary memory or a handoff file. | Keeps credentials outside the checkout and records where they are managed. | Prefer the bundled rule. Record the credential location and transfer usable access through the configured credential mechanism when required. |
| Readiness and routing | The devcontainer launcher provisions the service and configures the CLI port. The mailbox guide assumes that the inbox tool and CLI address the same server. | Checks service health, makes the project key explicit across tools and CLI, and has a fallback when mail is unavailable. | Keep the devcontainer setup for this repo. Use the bundled checks and select a shared project key when clients see different checkout paths. |
| Waiting | The repository's shared guide and Copilot rule cover a bounded synchronous wait, short timeouts, silence on empty polls, cursor behavior, and session lifetime. The shared guide records a live Codex test. | Ships the same watcher and a portable procedure with a configurable timeout, exit handling, and instructions for Codex and Copilot. | Use the portable bounded-wait procedure and keep the repository-specific runtime setup and verification evidence here. |

The watcher is byte-identical across the two setups. The bundled guidance now
incorporates the local registration trigger, maps the role to the generated
inbox name, clarifies cursor initialization and transfer, and spells out when
synchronous Copilot monitoring can resume a turn. It retains the stronger
credential handling, readiness checks, explicit routing, and fallback.

To converge in a future migration, select the bundled Agent Mail and navigation
modules, remove the duplicate watcher source from the project overlay, and
replace the two local rules with the shared guidance and a short project-specific
note. Update references to the retired rules and run plan and check before apply.
Confirm the active service's registration and credential requirements before
transferring any live inbox. This change only updates the bundled guidance.

## Tool overview

The current composition renders `.agents/tools/README.md` and usage guides for
the three MCP services configured in the repository. Serena provides the
overview template. Tool modules add entries to `.agents/tools/README.md.yaml`;
the project also supplies an Agent Mail entry that links to its local workflow.
Agentic Memory uses the devcontainer's existing local store and server name.
The project's settings disable the bundled persistent-store instructions.

## Portable MCP definitions

`.agents/mcp.json` is the project source for exporting MCP server definitions.
It uses the Claude Code/Cursor-style `mcpServers` mapping for common fields
and optional `claude` and `codex` mappings for client-specific options keyed
by server name. This is a local format based on existing client conventions.
[SEP-2633](https://github.com/modelcontextprotocol/modelcontextprotocol/pull/2633)
proposes a standard client format. The MCP Registry's
[`server.json`](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/generic-server-json.md)
describes servers for publishing and discovery.

```sh
# Import an existing pair to review before updating the tracked catalog.
python .agents/scripts/mcp_config.py import .mcp.json .codex/config.toml > tmp/mcp-import.json

# Render client configuration for review.
python .agents/scripts/mcp_config.py render claude .agents/mcp.json > tmp/claude-mcp.json
python .agents/scripts/mcp_config.py render codex .agents/mcp.json > tmp/codex-mcp.toml
```

The Codex output contains only `mcp_servers` tables. Merge those tables into
the existing Codex config to preserve unrelated settings and comments. The
Claude output contains only the `mcpServers` map. The helper does not edit
either client's live config. It supports HTTP and stdio, rejects differing
common fields for a shared name, and keeps client-specific fields under their
respective client. Review imported values before tracking them and keep
literal credentials in native secret storage or untracked configuration.

The project selects `modules/mcp-config` for the installed helper and the
`configure-mcp` skill. The shared catalog is project-owned data.

## MCP transport selection

Each tool usage guide now links to setup instructions and a JSON file with
stdio and Streamable HTTP examples. The project keeps its three devcontainer
Streamable HTTP endpoints and Codex's Serena startup timeout. To change one
of those choices, edit `overlays/dotlayers-project/.agents/mcp.json`, apply the
project composition, and use `configure-mcp` to render and merge the client
settings. The existing devcontainer launchers provision the actual services.
All three stdio examples passed MCP initialization and tool discovery with
the installed binaries, using scratch storage for Agent Mail and Agentic
Memory.

## Repository configuration and search

The repository's root `dotlayers.yaml` now points to the same project overlay
as the explicit selection above. `dotlayers check .` therefore verifies this
checkout's managed resources. Its catalog lists the bundled template tree
and the project overlay tree for `dotlayers search`. See the
[search guide](search.md) for source selection and operator behavior.
