# Agentic Memory

Agentic Memory keeps learned facts across sessions. It is an aid for recall, not a
source of truth: project records, code and decisions stay authoritative, and memory
points back to them.

## Stores

| Store | Server | File | Tracked in git |
| --- | --- | --- | --- |
| Local | `agentic-memory-local` | `.agents/tmp/memory/local_memory.amem` | no |
| Persistent | `agentic-memory-persistent` | `.agents/memories/persistent_memory.amem` | yes |

Keep the local store out of version control. Use only the configured servers' tools;
never edit a store file directly.

## Rules

1. **Recall first.** Before substantial work, query memory for the topic and read what
   it returns. Treat a hit as a lead and confirm it against the repository.
2. **Default to local.** Write session findings to the local store.
3. **Persist only what lasts.** Store a fact only if it is significant, stable and
   not already recorded in the repository: a decision with its reason, a recurring
   pitfall, a convention. Do not store secrets, credentials, personal data,
   transient task state or whole documents.
4. **Persistent store.** It is shared through git, so propose the entry to the project
   owner and write it only after approval. Keep it consistent with the local store: update or retire an entry
   instead of adding a contradicting one.
5. **Cite sources.** Name the file path and a content hash or commit for the source of
   each stored fact so it can be rechecked.
6. **Hand over candidates.** If you cannot write the store, or a role such as an
   archivist owns it, hand a candidate with its source to that role by mail or in the
   handoff notes.

## Without a memory provider

If the memory tools are not available, say so once, skip recall and record durable
facts in the project's documentation or decision records instead.
