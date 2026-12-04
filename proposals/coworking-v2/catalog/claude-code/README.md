# Claude Code

Claude Code specifics of a vendor-neutral setup: `scripts/claude-memory-link.sh`, which keeps
Claude's auto-memory in `.agents/tmp/claude/memory/` and links its default location there; the
restore procedure for the `.claude/agents` and `.claude/skills` symbolic links in
`.agents/README.md`; and their index entries.

Generic. Requires `skeleton`. dotlayers does not create `CLAUDE.md` or the `.claude/` links; they
stay hand-kept files of the project.
