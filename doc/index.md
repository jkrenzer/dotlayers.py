# Dot Agents Directory

Use Dot Agents Directory to assemble a project's `AGENTS.md` and `.agents/`
from an ordered catalog. The project setup guide covers installing an
existing catalog. The overlay guide covers writing and composing layers.

```{toctree}
:maxdepth: 2

catalog_setup
overlays
template_constraints
mailbox_waiting
api
```

## Development and verification

With Python 3.14 and Poetry installed, use `poetry sync` to install the
locked development environment. Run `poetry run poe check` to check the
lockfile, hook configuration, formatting, typing, docstrings, test coverage,
documentation, and security. Dependency auditing needs network access.

The local hooks run the same gate before a commit and validate Conventional
Commit messages. Install them with `poetry run prek install`.
Use `poetry run poe docs` to build the documentation under `build/docs/`.
Commitizen reads the release version from `project.version` and updates
`CHANGELOG.md` on a bump. Preview with `poetry run cz bump --dry-run`.

The quality gate reports Radon's complexity, maintainability, and file size
metrics. Review larger routines when changing them. The current Ruff C901
review flags `render_composition` for catalog and context processing and
`_apply_changes` for recovery and conflict handling. Radon counts additional
branches and also flags some path and ownership-state validation routines.

Run `poetry run poe check-distribution` to build the wheel and source
distribution, rebuild a wheel from the source distribution, and install both
wheels in separate temporary environments. The smoke test invokes the
installed CLI from outside the checkout to verify packaged resources,
preview, apply, check, repeat apply, and overlay removal. The GitHub Actions
workflow runs on native Linux and Windows runners.

Catalog templates generate files such as Markdown and YAML. Select a trusted
catalog, and review proposed outputs with `dot-agents plan` before applying.
