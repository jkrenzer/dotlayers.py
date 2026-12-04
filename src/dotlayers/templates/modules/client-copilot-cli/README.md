# GitHub Copilot CLI setup

Adds the `install-copilot-cli` skill for checking, installing, and verifying
GitHub Copilot CLI in the target environment. Apply it with
`dotlayers apply . --entry modules/client-copilot-cli` from the target project's
root. The overlay adds the
skill to `.agents/skills/`. Run the skill when you're ready to install the CLI.
