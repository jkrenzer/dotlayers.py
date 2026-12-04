# Development container

Open this checkout in VS Code and run **Dev Containers: Reopen in Container**.
Docker Desktop must be running with Linux containers. The Dev Containers initializer
builds the agent tools from pinned sources using `.docker/agent-tools.Dockerfile`.
The first build compiles Rust tools and can take several minutes. The project image
uses `.docker/Dockerfile`, Python 3.14 and Poetry 2.2.1, and synchronizes
development tools from `poetry.lock`. The environment is checked during the build
and again after VS Code mounts the checkout.

The project venv is `/opt/venv`, owned by the non-root `vscode` user. Python and installed
tools are on PATH in terminals and `docker exec`; activation is unnecessary. The venv stays
inside the Linux container, avoiding Windows executable and filesystem incompatibilities.
A rebuild recreates it from the lockfile. Repository files are bind-mounted and persist.

```sh
python --version
poetry run poe tools
rg --files
python -m pip install <additional-tool>
```

For persistent project tooling, use `poetry add --group dev <tool>` instead of pip, and
review both pyproject.toml and poetry.lock. Rerun `bash .devcontainer/setup.sh` to sync.
Direct pip installations are temporary and will be removed by the next Poetry sync.

Headless startup with the official Dev Container CLI:

```sh
devcontainer up --workspace-folder .
devcontainer exec --workspace-folder . python --version
```

Container tools include Git, ripgrep, jq, Black, Ruff, mypy, pytest, coverage, Sphinx,
Poe, Radon, pip-audit, Bandit, Commitizen, Prek, interrogate, and uv. The image also
installs caut, mdq, Agentic Memory (CLI and MCP server), and MCP Agent Mail
(CLI and server). VS Code adds Python,
Pylance, Ruff and Black support. No Docker socket, host credentials or privileged mode
are configured by this repository.

This is an environment bootstrap: Poetry currently uses non-package mode until T01 adds
the installable source package. Source/test tasks require those directories from T01;
the complete quality gate, hooks and CI are T02. No release support is claimed yet.

References: [Dev Container configuration](https://containers.dev/implementors/json_reference/),
[Poetry environments](https://python-poetry.org/docs/managing-environments/).

## Background MCP servers

The container starts the servers automatically as `vscode`. Debian's small
`s6` package supervises and restarts each process; `tini` is PID 1 for signal
forwarding and orphan reaping. `overrideCommand: false` keeps VS Code from
replacing the service startup command. The MCP endpoints use Streamable HTTP.
Serena is installed at a pinned Git revision in `/opt/mcp`, separately from the
Poetry environment, so `poetry sync` cannot remove its dependencies.

| Server | Endpoint inside the container |
| --- | --- |
| Serena (Codex context) | `http://127.0.0.1:8765/mcp` |
| Agentic Memory | `http://127.0.0.1:8766/mcp` |
| Agent Mail | `http://127.0.0.1:8767/mcp/` |
| caut usage | `http://127.0.0.1:8768/mcp` |

The repository's `.mcp.json` and `.codex/config.toml` connect to these endpoints.
Run MCP clients inside the devcontainer. Listeners bind only to container
loopback; no host ports are published. Serena's dashboard is disabled.

The shared caut collector polls Codex allowance on `127.0.0.1:19485`. The
MCP endpoint reads its cached usage and health. Agents can query `codex_usage`
without starting a separate collector or making an additional provider request.
`caut query usage --port 19485` reads the same cache from a terminal.
The collector stores its runtime data under `$MCP_DATA_DIR/caut`.

Agent Mail's SQLite database and storage root, and Agentic Memory's `.amem`
file, live under `/home/vscode/.local/share/dot-agents`. The devcontainer mounts
the named volume `dot-agents-mcp-data` there, preserving data across rebuilds.
Serena's project configuration and memories stay in the mounted checkout.

When Agent Mail starts, its launcher writes the service's port to
`$XDG_CONFIG_HOME/mcp-agent-mail/config.env`, defaulting to
`~/.config/mcp-agent-mail/config.env` when `XDG_CONFIG_HOME` is unset. The `am`
CLI reads this setting, so inbox and other CLI commands use the same port as the
running service.

After changing the Docker setup, run **Dev Containers: Rebuild Container**.
Check HTTP initialization and tool discovery from a container terminal:

```sh
/opt/mcp/bin/python /usr/local/share/dot-agents/check-mcp.py
```

View service output with `docker logs <container>` on the host. Inspect or
restart a service inside the container using s6:

```sh
s6-svstat /tmp/dot-agents-services.*/serena
s6-svc -r /tmp/dot-agents-services.*/serena
```

To build and run without VS Code:

```sh
docker build -f .docker/agent-tools.Dockerfile -t dot-agents-agent-tools:local .docker
docker build -f .docker/Dockerfile -t dot-agents-dev:local .
docker run --rm --name dot-agents-dev \
  --mount type=bind,source="$(pwd)",target=/workspaces/dotlayers.py \
  --mount type=volume,source=dot-agents-mcp-data,target=/home/vscode/.local/share/dot-agents \
  dot-agents-dev:local
```

The package installation uses a read-only BuildKit mount for the `.deb` files.
Do not copy or delete that directory in the same build step: deleting mounted
files caused the original `Read-only file system` build failure. BuildKit removes
the mount automatically and the packages do not add an archive layer to the image.
