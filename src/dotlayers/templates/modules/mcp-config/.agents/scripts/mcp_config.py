"""Import shared project MCP definitions and render client-specific configuration."""

import argparse
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

SHARED_FIELDS = {"command", "args", "env", "url"}
CODEX_FIELDS = SHARED_FIELDS | {"headers"}


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def import_configs(claude: Path, codex: Path) -> dict[str, Any]:
    """Merge matching connections and retain client-specific server options."""
    claude_servers = read_json(claude).get("mcpServers", {})
    codex_servers = tomllib.loads(codex.read_text(encoding="utf-8")).get("mcp_servers", {})
    if not isinstance(claude_servers, dict) or not isinstance(codex_servers, dict):
        raise ValueError("expected MCP server mappings")
    common = {}
    overrides: dict[str, dict[str, Any]] = {"claude": {}, "codex": {}}

    for name in sorted(claude_servers.keys() | codex_servers.keys()):
        claude_entry = claude_servers.get(name, {})
        codex_entry = codex_servers.get(name, {})
        if not isinstance(claude_entry, dict) or not isinstance(codex_entry, dict):
            raise ValueError(f"{name}: expected server objects")
        claude_shared = {key: claude_entry[key] for key in claude_entry.keys() & SHARED_FIELDS}
        codex_shared = {key: codex_entry[key] for key in codex_entry.keys() & SHARED_FIELDS}
        if name in claude_servers and name in codex_servers and claude_shared != codex_shared:
            raise ValueError(f"{name}: connection settings differ between Claude and Codex")
        connection = claude_shared or codex_shared
        kind = claude_entry.get("type", "stdio" if "command" in connection else "http")
        if kind not in {"stdio", "http"}:
            raise ValueError(f"{name}: unsupported transport for Claude/Codex transfer")
        common[name] = {"type": kind, **connection}
        for client, entry in (("claude", claude_entry), ("codex", codex_entry)):
            options = {key: value for key, value in entry.items() if key not in SHARED_FIELDS}
            if client == "claude":
                options.pop("type", None)
            if options:
                overrides[client][name] = options
    return {"mcpServers": common, **{key: value for key, value in overrides.items() if value}}


def render_servers(catalog: dict[str, Any], client: str) -> dict[str, Any]:
    """Translate the common server entries and merge options for one client."""
    servers = catalog["mcpServers"]
    overrides = catalog.get(client, {})
    if not isinstance(servers, dict) or not isinstance(overrides, dict):
        raise ValueError("expected server and option mappings")
    if overrides.keys() - servers.keys():
        raise ValueError(f"{client}: options refer to an unknown server")

    result = {}
    for name, server in servers.items():
        options = overrides.get(name, {})
        if not isinstance(server, dict) or not isinstance(options, dict):
            raise ValueError(f"{name}: expected server and option objects")
        if server.keys() - (CODEX_FIELDS | {"type"}):
            raise ValueError(f"{name}: unknown common field; use a client options section")
        kind = server.get("type")
        endpoint = server.get("url")
        command = server.get("command")
        if not (
            (kind == "http" and isinstance(endpoint, str) and endpoint and command is None)
            or (kind == "stdio" and isinstance(command, str) and command and endpoint is None)
        ):
            raise ValueError(f"{name}: expected an HTTP URL or stdio command")
        if options.keys() & (SHARED_FIELDS | {"type"}):
            raise ValueError(f"{name}: client options cannot override the common connection")

        entry = server | options
        if client == "codex":
            entry.pop("type")
            if "headers" in entry:
                if "http_headers" in entry:
                    raise ValueError(f"{name}: both headers and http_headers are set")
                entry["http_headers"] = entry.pop("headers")
        result[name] = entry
    return result


def toml_key(key: str) -> str:
    """Quote a TOML key or string value."""
    return json.dumps(key, ensure_ascii=False).replace("\x7f", "\\u007f")


def toml_value(value: Any) -> str:
    """Serialize a JSON value that TOML can represent."""
    if isinstance(value, str):
        return toml_key(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        return (
            "{ "
            + ", ".join(
                f"{toml_key(key)} = {toml_value(item)}" for key, item in sorted(value.items())
            )
            + " }"
        )
    raise ValueError("unsupported TOML value in Codex server options")


def render_codex(servers: dict[str, Any]) -> str:
    """Render a TOML fragment containing only MCP server tables."""
    tables = []
    for name, entry in sorted(servers.items()):
        lines = [f"[mcp_servers.{toml_key(name)}]"]
        lines.extend(
            f"{toml_key(key)} = {toml_value(value)}" for key, value in sorted(entry.items())
        )
        tables.append("\n".join(lines))
    return "\n\n".join(tables) + ("\n" if tables else "")


def main() -> int:
    """Run the import or render command and emit configuration on stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    importer = commands.add_parser("import", help="combine Claude JSON and Codex TOML")
    importer.add_argument("claude", type=Path)
    importer.add_argument("codex", type=Path)
    renderer = commands.add_parser("render", help="generate one client's server configuration")
    renderer.add_argument("client", choices=("claude", "codex"))
    renderer.add_argument("catalog", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "import":
            catalog = import_configs(args.claude, args.codex)
            render_servers(catalog, "claude")
            render_codex(render_servers(catalog, "codex"))
            print(json.dumps(catalog, indent=2, sort_keys=True, allow_nan=False))
        else:
            servers = render_servers(read_json(args.catalog), args.client)
            if args.client == "claude":
                print(
                    json.dumps({"mcpServers": servers}, indent=2, sort_keys=True, allow_nan=False)
                )
            else:
                sys.stdout.write(render_codex(servers))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
