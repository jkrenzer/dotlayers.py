---
name: install-copilot-cli
description: Check for the standalone GitHub Copilot CLI during environment setup, install it when authorized, and verify its path and version.
---

# Install GitHub Copilot CLI

1. In the target environment, run `command -v copilot` (or
   `Get-Command copilot` in PowerShell) and `copilot --version`. Report the
   path and version if the standalone CLI already works.
2. If the CLI is missing, offer to install it. Proceed if the user
   already authorized installation in the target environment.
3. On Linux and macOS, run GitHub's installer as the user who will use the CLI.

   ```bash
   set -o pipefail
   curl -fsSL https://gh.io/copilot-install | bash
   ```

   For a regular user the installer defaults to `$HOME/.local/bin`.
   If that location is unwritable, choose an appropriate writable prefix and
   pass `PREFIX=/path/to/prefix` to the installer Bash process. It writes
   `copilot` under `$PREFIX/bin`. For Windows, use
   `winget install GitHub.Copilot` in PowerShell when WinGet is available.
   See the [official installation guide](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli)
   for other installation methods.
4. Verify the resolved path and run `copilot --version` from the shell that
   will use the CLI. If necessary, open a fresh shell and ensure the
   installer's bin directory is on its `PATH`. Report the verified path and
   version. Authentication can be completed separately when the user is
   ready to use the CLI.
