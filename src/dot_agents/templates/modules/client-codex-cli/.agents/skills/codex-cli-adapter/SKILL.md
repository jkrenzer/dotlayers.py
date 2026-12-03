---
name: codex-cli-adapter
description: Use when a repository using `.agents/` must work with Codex CLI, to know how Codex reads project instructions and what the adapter does and does not change.
---

# Codex CLI adapter

Selecting this overlay only adds this guidance under `.agents/`. It never writes
`.codex/` or `~/.codex/`. Native files need a separate, explicit
plan/apply/check run with its own ownership manifest (below).

## Status

Codex CLI `0.169.0-alpha.11.1` on Linux discovered a synthetic `AGENTS.md`
and `.agents/skills/` skill in an offline `codex debug prompt-input` check.
Codex CLI `0.173.0` on Linux discovered and ran an adapter-generated role
in a trusted disposable project with `--enable multi_agent_v2`.
Record `codex --version` when verifying a different build.

## Rules

- `.agents/` stays the source of truth; never edit generated native files.
- Codex reads `AGENTS.md` as project instructions; keep that file the entry point.
- Custom agent definitions, if rendered, are TOML and must come from explicitly
  enabled roles only; report unsupported fields instead of dropping them silently.

## Native role files (explicit operation)

```bash
python .agents/scripts/native_adapter.py plan   --client codex-cli
python .agents/scripts/native_adapter.py apply  --client codex-cli
python .agents/scripts/native_adapter.py check  --client codex-cli
python .agents/scripts/native_adapter.py retire --client codex-cli
```

Renders only roles with `enabled: true` into `.codex/agents/<id>.toml`, tracked by
`.dot-agents-native.json` beside them. Existing or hand-edited files are preserved
and reported; roles you disable stay until `retire`, which deletes clean owned
files only. Frontmatter fields beyond name and description are reported as
unsupported. Relative links inside role bodies are not rewritten.
