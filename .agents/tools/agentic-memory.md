# Use Agentic Memory

1. Identify the configured server and store in the
   [Agentic Memory guidance](../context/agentic-memory.md).
2. Before substantial work, query memory for the task or a named decision.
   Verify relevant hits against the current source, documentation, or records.
3. Use the local store for reusable findings. Include a source path and
   revision or content hash so a later agent can verify the entry.
4. Use a persistent store only when the project has enabled it. Follow the
   project's approval rules and keep credentials and temporary task state out
   of both stores.

See [MCP connection setup](agentic-memory-mcp.md) to choose and configure a transport.
