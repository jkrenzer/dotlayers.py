---
name: codex-memory-recovery
description: Use when Codex CLI local memory for this project must survive a devcontainer rebuild, to run the read-only preflight and know why writes are gated.
---

# Codex CLI local memory recovery

This is local recovery of Codex state. It is not Agentic Memory and does not
satisfy the `memory` service requirement of other entries.

Selecting this overlay changes nothing outside `.agents/`.

## Status

Two authenticated synthetic runs in separate Git projects on Linux with
Codex CLI `0.173.0` and `--enable memories` created `memories_1.sqlite` and
`memories_v2_1.sqlite` in the same disposable client home. The memory tables
had no project column. A separate state database associated thread IDs with
working directories, but there were no generated memory rows to verify a
project-level mapping. The first operation is a read-only preflight.

## Contract

1. Select the store directory explicitly. The preflight checks SQLite schema
   fingerprints and reports possible project columns. Verify what those
   columns mean separately before approving any project-scoped recovery.
2. Refuse open or uncertain stores (a process holding the database, or a
   WAL/SHM pair that is not quiescent). Never move or delete live WAL/SHM files.
3. Do not copy or modify the database in place. Writes are added only if the
   preflight proves them safe; otherwise this entry stays guidance plus the
   recorded blocker.
4. Never capture sessions, transcripts or credentials.

## Preflight

```bash
python3 .agents/scripts/codex_memory_preflight.py --codex-home "$CODEX_HOME" [--sqlite-home DIR] [--json]
```

Read-only and Linux only (needs `/proc`). For every `memories*.sqlite` it
refuses symlinks, non-regular files, a non-empty `-wal`, any `-shm`, a store
open or locked by any process, a running `codex` process, unreadable SQLite and
any schema whose fingerprint is not allow-listed. It opens the database with
`mode=ro&immutable=1`, so nothing is created or changed.

Exit codes: 0 all stores ready, 1 any store refused or none found, 2 usage error.

## Recording evidence

No schema fingerprints ship. With a quiescent store and a known Codex version,
run the preflight, record `codex --version`, the printed fingerprint and the
project-hint columns in the repository's decision log, then pass
`--allow-fingerprint <sha256>` on later runs. Treat the fingerprint as valid for
that Codex version only.

## Blocker

Snapshot and restore require evidence of a supported schema, project scope,
and a quiescent store. Until then, preserve durable project knowledge in the
project's handoff or decision records. A full client home can also contain
credentials and unrelated sessions and falls outside project recovery scope.
