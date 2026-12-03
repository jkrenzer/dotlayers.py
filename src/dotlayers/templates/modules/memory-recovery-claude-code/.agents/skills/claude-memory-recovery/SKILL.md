---
name: claude-memory-recovery
description: Use when Claude Code auto memory for this project must survive a devcontainer rebuild, to snapshot and restore it safely and know which operations are explicit.
---

# Claude Code local memory recovery

This is local file recovery of Claude Code auto memory. It is not Agentic Memory
and does not satisfy the `memory` service requirement of other entries.

Selecting this overlay changes nothing outside `.agents/`. Snapshot and restore
are explicit, project-only operations that you invoke yourself.

## Where the data lives

Per https://code.claude.com/docs/en/memory (fetched 2026-12-02, not tested
against a live client): auto memory is machine-local at
`~/.claude/projects/<project>/memory/` (or under `CLAUDE_CONFIG_DIR`, or the
`autoMemoryDirectory` setting), holding `MEMORY.md` plus topic files. `<project>`
derives from the git repository, so worktrees share one directory.

## Contract

1. Name the project, the Claude memory directory and a private vault explicitly.
2. Preview first; nothing is written during preview.
3. Snapshots carry checksums that are verified before any restore.
4. Restore never overwrites an existing differing file; conflicts are kept and reported.
5. Mirror and symlink modes are mutually exclusive on one destination. Only mirror
   is planned; symlink mode is deferred.
6. Never capture sessions, transcripts, credentials or settings.

## Procedure (mirror mode)

Name every location; use a private vault outside the workspace repository
(for example a persistent mount). Snapshot before rebuilding, restore after.
Replace `my-project-key` with the directory name Claude Code uses for this project.

```bash
H=.agents/scripts/claude_memory_recovery.py
memory_dir="$HOME/.claude/projects/my-project-key/memory"
python "$H" snapshot --project-id myproject --source "$memory_dir" --vault /persist/vault          # preview
python "$H" snapshot --project-id myproject --source "$memory_dir" --vault /persist/vault --apply
# ... rebuild the container ...
python "$H" verify --project-id myproject --vault /persist/vault
mkdir -p "$memory_dir"
python "$H" restore --project-id myproject --destination "$memory_dir" --vault /persist/vault          # preview
python "$H" restore --project-id myproject --destination "$memory_dir" --vault /persist/vault --apply
```

Exit codes: 0 done or nothing to do, 1 conflicts preserved (resolve by hand,
then repeat), 2 refused (checksum mismatch, symlink, shared vault, bad id).
Only Markdown files are captured. A snapshot is named after its content, so
repeating it is a no-op, and an interrupted restore is finished by running it again.

Rollback: restore never overwrites or deletes, so rollback means deleting the
files it reported as `restore:`. Older snapshots stay in the vault and can be
named with `--snapshot`.
