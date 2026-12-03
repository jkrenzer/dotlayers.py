---
name: devcontainer-setup
description: Create or adapt an agent-ready dev container (VS Code, Codespaces, CI) by surveying the repository, interviewing the user, planning the files and verifying with the user.
---

# Dev container setup

Use when asked to create, add, adapt or repair a dev container or `devcontainer.json`,
or a container for agents, Codespaces or CI, with or without an existing
`.devcontainer/`. This skill gives the workflow and rules. It ships no template files;
write the files for this repository's language and tools. For SSH access use the
`devcontainer-ssh` skill if it is installed.

## Hard rules

1. **Never stage, commit or push** without the user's clear consent for exactly that
   step. Show `git status` and the file list first. Consent for one commit is not
   consent for the next, or for a push.
2. **Secrets stop the work.** If a key, token, password or private key could reach git
   (a file, diff, commit message or log), stop, say what and where, and fix it together.
   Never publish it without the user's explicit order.
3. **Ask, do not guess**, where the answer changes the result: language, base image,
   which agents, authentication mode, what to keep from an existing setup.
4. **Do not overwrite** existing files (Dockerfile, `devcontainer.json`,
   `.gitignore`, workflows) without showing the change. Merge instead.
5. Software on the user's computer is theirs to install. Explain how, per OS, when
   asked; never run installers on their host.

## Workflow

1. **Survey:** language and package manager, existing `.devcontainer/`, `Dockerfile`,
   `.gitignore`, `.github/workflows/`, agent instructions, `git status`. Leave
   changes that are not yours alone.
2. **Interview** the user about the decisions in rule 3. Record the answers in the
   session notes.
3. **Host check:** what the user's machine needs (Docker or an equivalent engine, the
   Dev Containers extension or CLI). Note Windows-host pitfalls (line endings,
   symlinks, bind-mount permissions).
4. **Plan** the files and show the list before writing. A common layout: a
   Dockerfile with separate toolchain, agent and application stages; generic helper
   scripts; per-environment hooks for local, Codespaces and CI.
5. **Write** by adapting, not copying: toolchain, agent logins that survive rebuilds
   (named volumes, never baked into the image), MCP configuration, and a GitHub token
   supplied at runtime instead of stored.
6. **Check before anyone builds:** `.gitignore` and `.dockerignore` patterns, base
   image tags, and a scan of the diff for secrets.
7. **Verify with the user:** the user rebuilds; you check from inside. An agent in the
   container usually cannot rebuild it. Report what was verified and what was not.
8. **Hand over:** list the changes and the unverified parts, and propose a commit
   message. Commit only on an explicit yes.

## Limits

This guidance comes from proven setups but has not been exercised end to end by the
catalog here: no container build is part of its tests. Treat container behavior as
unverified until the user rebuilds and the checks above pass.
