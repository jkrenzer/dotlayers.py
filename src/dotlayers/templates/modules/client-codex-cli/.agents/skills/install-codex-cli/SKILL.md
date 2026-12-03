---
name: install-codex-cli
description: Check for Codex CLI during first-time environment setup, offer to install it if missing, and verify an approved installation.
---

# Install Codex CLI

1. In the target environment, run `command -v codex` and `codex --version`.
   If a working binary is available, report its path and version. If the
   only binary belongs to an editor extension, mention that when the user
   needs a standalone CLI.
2. During first-time setup, ask whether the user wants Codex CLI installed
   if it is missing or they need a standalone copy. Wait for their answer
   unless they already authorized installation in this environment.
3. On Linux, run the official standalone installer as the target user.

   ```sh
   curl -fsSL https://chatgpt.com/codex/install.sh | sh
   ```

   For other platforms, use the [official Codex CLI instructions](https://learn.chatgpt.com/docs/codex/cli#install-codex).
4. Open a new shell if needed, then run `command -v codex` and
   `codex --version` again. If the old binary still takes precedence,
   check the installer output for the new path and verify it directly.
   Report the installed path and version. Sign in separately when the user
   is ready to use the CLI.
