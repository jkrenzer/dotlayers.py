# Dotlayers

Use Dotlayers to assemble a project's `AGENTS.md` and `.agents/`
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

## Publish a release

GitHub Releases hosts the wheel and source distribution for this project.
GitHub Packages has registries for other package formats and does not offer
a Python package index. [Supported GitHub Packages formats](https://docs.github.com/en/packages/learn-github-packages/introduction-to-github-packages#supported-clients-and-formats)

Update `project.version` and `CHANGELOG.md`, then merge the release commit
to `main`. Commitizen can prepare these changes. Push a stable tag matching
`project.version`, for example `v0.1.0`, on that commit.

```sh
git switch main
git pull --ff-only origin main
git tag -a v0.1.0 -m 'Release v0.1.0'
git push origin refs/tags/v0.1.0
```

The release workflow verifies the tag and main ancestry, runs quality and
distribution checks on Linux and Windows, then creates a GitHub Release
with both artifacts. It uses the repository's built-in `GITHUB_TOKEN`.
Install the published wheel with Python 3.14, for example:

```sh
python3.14 -m pip install https://github.com/jkrenzer/dotlayers.py/releases/download/v0.1.0/dotlayers-0.1.0-py3-none-any.whl
```

To also publish on PyPI, download the wheel and source distribution from that
GitHub Release and upload those files with Twine using your PyPI account. Once
published, users can install with `python3.14 -m pip install dotlayers`.
[PyPA publishing guide](https://packaging.python.org/en/latest/tutorials/packaging-projects/#uploading-the-distribution-archives)

Catalog templates generate files such as Markdown and YAML. Select a trusted
catalog, and review proposed outputs with `dotlayers plan` before applying.
