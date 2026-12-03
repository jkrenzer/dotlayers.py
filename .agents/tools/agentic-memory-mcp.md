# Set up Agentic Memory MCP

Use the [Agentra Agentic Memory MCP server instructions](https://github.com/agentralabs/agentic-memory#mcp-server)
to install `agentic-memory-mcp`. Confirm which `.amem` file the user wants
and check the installed binary's help for available transports.

- **stdio.** Select the stdio entry in [the connection examples](agentic-memory-mcp.json)
  and set the path to the intended memory file. Use a separate store for each
  independently launched writer unless the installed version documents support
  for concurrent access.
- **Streamable HTTP.** Reuse the endpoint of the process that owns a shared
  store. With a build exposing `serve-http`, start a new local service with:

  ```sh
  agentic-memory-mcp serve-http --addr 127.0.0.1:8766 --memory /path/to/memory.amem
  ```

  Set the exact URL in the client. A remote service may require authentication
  configured by its operator.

Verify tool discovery and run a read-only query against the intended store.
