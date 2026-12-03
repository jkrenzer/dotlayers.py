# Serena source navigation, editing, and project memory

Use Serena when the MCP server is available. Read its initial instructions,
confirm the active project, and check which language servers and tools are
available. Activate the checkout if the client exposes project activation.
Follow the server's onboarding instructions if this project needs onboarding.

## Source navigation and editing

- Start with a symbol overview or lookup. Search references before changing a
  shared symbol. Narrow searches by path and read the bodies you need.
- Use symbolic editing or a supported refactor when the change follows symbol
  boundaries. Use file reads, text search, and targeted edits for prose,
  configuration, or code the active backend cannot resolve.
- Check the resulting diff and run relevant project verification.

Language tags describe upstream support. Availability depends on the installed
Serena version, backend, project settings, and language server prerequisites.
With the LSP backend, enable Markdown explicitly when you need Markdown
navigation. JavaScript normally uses the TypeScript server.
See [Serena language support](https://oraios.github.io/serena/01-about/020_programming-languages.html)
and the [project workflow](https://oraios.github.io/serena/02-usage/040_workflow.html).

## Project memory

Use Serena's project memories for brief, reusable project context and pointers
to authoritative files. Read relevant existing memories before repeating
discovery. Verify recalled details against the checkout and keep credentials
out of memory. Follow the project's own handoff and documentation conventions.
If Serena is unavailable, use the project's ordinary file tools and records.
