---
name: devcontainer-ssh
description: Add or repair key-based SSH access to an existing VS Code devcontainer or Docker development environment, with repository-local authorized keys that are copied into the login user's home.
---

# Add SSH to a development container

Extend the existing environment. Keep its user, toolchain, entrypoint, features and
lifecycle commands unless SSH needs them changed. SSH access does not install agent
CLIs or attach an existing agent conversation.

## Prerequisites

- The container has, or may install, OpenSSH `sshd` and `ssh-keygen`.
- A person with the host's Docker or editor access rebuilds the container. An agent
  inside the container usually has no Docker access and cannot rebuild itself or
  touch the host; hand those steps over.
- No script ships with this skill. Write the key-synchronization step with whatever
  runtime the container already has (a shell script is enough) and keep it in the
  repository so an installed container does not depend on this skill.

## Steps

1. Inspect the repository instructions, Git status, container configuration and any
   existing SSH service. Reuse existing authorization and stated preferences. Ask only
   for what is still material: intended network exposure, and which account receives
   access.
2. List the intended changes briefly, then merge them into the existing setup. Do not
   add unrelated agent, MCP, firewall or CI infrastructure.
3. Add Git ignores and build-context exclusions **before** any key file exists.
4. Configure sshd, the key synchronization and the environment as below.
5. Verify, then report what passed and what the user still has to do.

## Invariants

- Track only `.ssh/README.md`. Public keys go in an ignored `.ssh/authorized_keys`.
  Private keys stay outside the repository and the image. Only public-key lines
  (`ssh-`, `ecdsa-`, `sk-`) are used; strip BOM and CRLF, which make sshd ignore a key.
  Exempt `.ssh/**` from `eol=crlf` rules.
- Synchronize as the login user with the right `HOME`. **Copy** keys into the user's
  private `~/.ssh` (directory mode 700, file mode 600, owned by the user). A bind
  mount, especially from Windows or macOS, cannot satisfy sshd `StrictModes`, so never
  symlink to the workspace.
- Enable public-key login. Disable password, keyboard-interactive and root login.
  Check the effective settings with `sshd -T`: the first matching directive wins, so
  drop-ins and `Match` blocks can override yours.
- Rebuild the managed key set on every run instead of appending, so removed keys lose
  access. State whether keys that were already in the container are kept; do not
  silently revoke unrelated access.
- Bind to loopback by default. Do not publish the port with `-p` or `appPort` on a
  shared network without explicit user intent. In a devcontainer, `forwardPorts` is an
  editor tunnel that lasts only while the editor is attached. Use `127.0.0.1`, not
  `localhost`, from Windows clients.
- Never mount the host's whole `~/.ssh`. Use agent forwarding.
- sshd sessions do not inherit the image's `ENV`, and Debian's `/etc/profile` resets
  `PATH`. Pass only the non-secret variables that commands need, in each mechanism
  that applies (`/etc/environment` with `UsePAM yes`, `/etc/profile.d`, an sshd
  allowlist). Settings injected by an editor (`remoteEnv`) are not visible over SSH.
- sshd needs `/run/sshd`, host keys (`ssh-keygen -A`) and a user with a usable shell.
  It reads `authorized_keys` on each login; configuration changes need
  `pkill -HUP -x sshd`. Alpine has busybox tools, no bash and no PAM by default.
- Never print key contents or environment dumps in diagnostics.

## Verification

Test with disposable keys and a disposable container outside the repository; never
replace the user's running container or edit their host SSH files. Check observable
behavior, not syntax:

- Key login succeeds, and a one-shot command (`ssh host env`) sees the expected
  `PATH`.
- Password and root login are refused.
- Removing a key from `.ssh/authorized_keys` and re-running the synchronization
  revokes it; an unrelated pre-existing key is retained or removed as documented.
- A fresh clone ignores `.ssh/authorized_keys` and keeps `.ssh/README.md`.
- A live `apt` install of sshd vanishes on rebuild; mirror it in the Dockerfile and
  say if you could not rebuild.

Do not claim success because a command returned 0. Report failures verbatim. Do not
stage, commit or push unless explicitly asked.

## Failure and recovery

If login fails, inspect from inside the container: `sshd -T`, permissions on `~/.ssh`,
the key line format, and the sshd log (`sshd -D -e -d -p <spare port>`). If a change
locked access out, `docker exec` into the container as the login user and restore the
previous configuration.
