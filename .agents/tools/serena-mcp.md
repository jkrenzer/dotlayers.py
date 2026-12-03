# Set up Serena MCP

Install Serena in the environment where the client or server will run. Use the
[installation guide](https://oraios.github.io/serena/02-usage/010_installation.html)
for language prerequisites and the
[client guide](https://oraios.github.io/serena/02-usage/030_clients.html) for
client-specific flags.

- **stdio.** Select the stdio entry in [the connection examples](serena-mcp.json).
  Set the project path as seen by the client and use the installed executable
  path if `serena` is absent from the client's PATH. Select a Serena context
  such as `codex` if the intended client needs it.
- **Streamable HTTP.** Use the exact MCP URL of an existing Serena service, or
  launch Serena in the environment that holds the checkout:

  ```sh
  serena start-mcp-server --project /path/to/project --transport streamable-http --host 127.0.0.1 --port 8765
  ```

  The example client URL uses `/mcp`. Loopback works when the client can reach
  that listener in its own network environment.

Verify that Serena reports the intended active project and language backends.
