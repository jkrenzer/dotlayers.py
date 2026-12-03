---
name: install-claude-code
description: Check for Claude Code during first-time environment setup, offer to install it if missing, and verify an approved installation.
---

# Install Claude Code

1. In the target environment, run `command -v claude` and `claude --version`.
   If a working binary is available, report its path and version.
2. During first-time setup, ask whether the user wants Claude Code installed
   if it is missing. Wait for their answer unless they already authorized
   installation in this environment.
3. On Linux, run the official native installer as the target user.

   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```

   For other platforms, use the [official Claude Code setup instructions](https://code.claude.com/docs/en/setup).
4. Open a new shell if needed, then run `command -v claude` and
   `claude --version` again. If the shell still cannot find it, check the
   installer output for its path and verify the binary directly. Report
   the installed path and version. Sign in separately when the user is
   ready to use the CLI.
