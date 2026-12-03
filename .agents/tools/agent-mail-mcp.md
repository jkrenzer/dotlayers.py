# Set up Agent Mail MCP

Use the [Agent Mail server documentation](https://github.com/Dicklesworthstone/mcp_agent_mail_rust#server-modes)
to install the Rust server and the `am` CLI and check the syntax for your version.

- **stdio.** Select the stdio entry in [the connection examples](agent-mail-mcp.json)
  for a client-owned server with its own mailbox storage. Set `STORAGE_ROOT`
  and `DATABASE_URL` using the local server configuration or the client's
  environment. Check that the installed build uses stdio when invoked without
  arguments. A single server process should own that storage.
- **Streamable HTTP.** Use one existing server if multiple agents need the same
  mailbox. Use its exact MCP endpoint, including its path. For a new local
  service on the example port, configure storage and start it with:

  ```sh
  mcp-agent-mail serve --host 127.0.0.1 --port 8767 --path /mcp/ --no-tui
  ```

  Configure the `am` CLI to reach the same server if you use the inbox watcher.

Confirm the storage owner, project key, and authentication method with the
operator if they are unclear. Verify readiness with the client's Agent Mail
`health_check` before using the mailbox.
