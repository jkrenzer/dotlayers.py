# Session start

The skill `session-start`, based on dotlayers' `session-start` module: memory link, progressive
loading of `AGENTS.md` files, a setup check, `git status`, pickup of hand-offs and briefs with a
short report to the user, and a check of the available coordination and code tools. Generic;
requires `skeleton`.

## Placeholders

- `memory_link`: the command that links agent memory (default: the script the rules name).
- `setup_check`: the command that checks the agent setup (default: `dotlayers check`).
