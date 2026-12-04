"""Expose read-only MCP tools backed by the shared caut usage collector."""

import json
from urllib.request import ProxyHandler, build_opener

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

server = MCPServer("caut-usage", instructions="Read cached Codex allowance and reset times.")
collector = build_opener(ProxyHandler({}))
read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


def _query(endpoint: str) -> dict[str, object]:
    """Read an endpoint on the loopback collector without an HTTP proxy."""
    try:
        with collector.open(f"http://127.0.0.1:19485/{endpoint}", timeout=5) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise RuntimeError(f"caut collector could not return {endpoint}: {error}") from error
    if not isinstance(data, dict):
        raise RuntimeError("caut collector returned an unexpected response")
    return data


@server.tool(annotations=read_only)
def codex_usage() -> dict[str, object]:
    """Read the latest cached Codex usage measurement and reset times."""
    response = _query("usage")
    entries = response.get("data")
    observations: list[dict[str, object]] = []
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("provider") != "codex":
                continue
            usage = entry.get("usage")
            if isinstance(usage, dict):
                observations.append(
                    {
                        key: usage[key]
                        for key in ("primary", "secondary", "updatedAt")
                        if key in usage
                    }
                )
    errors = response.get("errors")
    return {
        "observations": observations,
        "cachedAt": response.get("generatedAt"),
        "errorCount": len(errors) if isinstance(errors, list) else 0,
    }


@server.tool(annotations=read_only)
def collector_health() -> dict[str, object]:
    """Check whether the shared caut collector is running."""
    return _query("health")


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=8768, stateless_http=True)
