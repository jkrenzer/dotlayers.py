# Dotlayers

Use Dotlayers to assemble a project's `AGENTS.md` and `.agents/`
from an ordered catalog. The project setup guide covers installing an
existing catalog. The overlay guide covers writing and composing layers.

```{toctree}
:maxdepth: 2

catalog_setup
overlays
search
template_constraints
mailbox_waiting
api
```

## Development and verification

With Python 3.13 or 3.14 and Poetry installed, use `poetry sync --extras search` to install the
locked development environment. Run `poetry run poe check` to check the
lockfile, hook configuration, formatting, typing, docstrings, test coverage,
documentation, and security. Dependency auditing needs network access.

The local hooks run the quality checks before a commit and validate
Conventional Commit messages. Install them with `poetry run prek install`.
This also installs the pre-push hook. Run it again in existing clones to add
the new hook.
Use `poetry run poe docs` to build the documentation under `build/docs/`.
Commitizen reads and updates `project.version`. Preview a bump with
`poetry run cz bump --dry-run`. Maintain `CHANGELOG.md` separately from
version bumps.

The quality gate reports Radon's complexity, maintainability, and file size
metrics. Review larger routines when changing them. The current Ruff C901
review flags `render_composition` for catalog and context processing and
`_apply_changes` for recovery and conflict handling. Radon counts additional
branches and also flags some path and ownership-state validation routines.

The Prek commit hook selects tests from staged paths. Changes to rendering code
and bundled YAML or Jinja files run the catalog and rendering tests. Changes to
search query parsing run the search tests, and edits to standalone test files
run those files. Prose-only changes in the root README, changelog, or `doc/`
skip pytest. Other paths, deletions, and renames trigger the full suite with
branch coverage. CI runs the full coverage suite on every change.
When the local hook needs full coverage on a Linux 9p checkout, it runs pytest
from a temporary snapshot on a separate filesystem if one is available. The
coverage reports stay in the checkout. Smaller test selections run directly
in the checkout to avoid the copy cost.
Pytest runs with four workers by default. Use `poetry run pytest -n 0` for
a serial run, for example when debugging a test.

Pytest reports the ten slowest test phases after each run. These timings include
the effects of concurrent workers and help locate slow tests. For repeatable
workflow measurements, run `poetry run poe benchmark`. It runs serially and
reports medians for scaffold, catalog search, overlay rendering, plan, first
apply, unchanged apply, check, and overlay removal. Each workflow gets a warmup
and seven measured rounds. Project preparation runs outside the timed interval.
The CLI benchmarks call the entry point in-process.

To compare a change on the same machine, save a baseline and compare it with a
second run:

```sh
poetry run poe benchmark --benchmark-storage=build/benchmarks --benchmark-save=baseline
poetry run poe benchmark --benchmark-storage=build/benchmarks --benchmark-compare
```

Use `poetry run poe benchmark -k first-apply` to measure a single workflow.
Benchmarks run on demand and have no pass/fail timing thresholds.

For a checkout on a slow container bind mount, run `poetry run poe test-snapshot`.
It copies tracked files and unignored new files from the current working tree
to the OS temporary directory, including unstaged edits. Git metadata and
ignored files such as caches and local virtual environments are excluded.
Pytest runs from the copy and imports its source through `PYTHONPATH`. The
snapshot is deleted after pytest exits, so use absolute paths for reports you
want to keep. Pytest arguments can be passed directly, for example
`poetry run poe test-snapshot -n 0 tests/test_search.py`.

For source-tree walks that require regular files in deterministic order, use
`dotlayers._paths.directory_files`. Call it with a directory whose ancestors
have already been validated. It rejects symlinks, junctions, and special files.
On POSIX with Python 3.14 or newer it uses file types from the directory listing
and checks directories again before descending. Other runtimes explicitly
check each entry. The results
are paths observed during a walk and can become stale if the tree changes.
Use `dotlayers._paths.resolve_subtree` for overlay references relative to a
validated catalog. It checks each component before processing `..`, reuses the
checked path on POSIX, and retains strict canonicalization on Windows for
filesystem aliases.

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

Use Commitizen to update `project.version` and add a release section to
`CHANGELOG.md` in the same commit, then create the matching `v` tag. Start
with a clean index and working tree so
you can undo a failed local bump without affecting other changes. The default
bump infers the increment from Conventional Commits. You can also supply a
target PEP 440 version.

```sh
poetry run cz bump --dry-run --increment MINOR --prerelease alpha
before=$(git rev-parse HEAD)
poetry run cz bump 0.2.0a0
```

Commitizen exits with code 7 if tag creation fails after the bump commit. Stop
the release and inspect `git log --oneline "$before"..HEAD` and
`git status --short`. If the only change is the unpublished bump commit, run
`git reset --keep "$before"` to undo it. Resolve the cause of the tag failure
before retrying the bump.

Prek rejects a push if a checked commit increases `project.version` and the
matching `v<version>` tag is missing locally. The hook reads committed versions
in the push range. Prek checks only the first eligible ref in a multi-ref push,
so push release branches and tags separately.

Prefer GitHub's **Create a merge commit** option, especially for release
branches. A merge commit preserves the commit ID that Commitizen tagged.
Use the PR's Conventional Commit title for the merge title and put GitHub's
merge reference in the body:

```text
feat(release): publish tags when they reach main (#3)

Merge pull request #3 from <owner>/<branch>
```

Push the tag separately, for example `git push origin refs/tags/v0.2.0a0`.
If its commit is already on `main`, the tag push starts publication. If the
tag arrives first, a push to `main` dispatches publication when the tagged
commit first becomes reachable. Keep the tag on the original release commit
and use a merge commit to bring it into `main`. Use `--devrelease 1` for a
development bump or enter a version directly, such as `0.2.0.dev1`,
`0.2.0rc1`, or `0.2.0.post1`.

Pushing the tag runs **Publish Python distributions**, which creates a GitHub
Release using the repository's built-in `GITHUB_TOKEN`. To start it manually,
go to **Actions**, select **Publish Python distributions**, and choose **Run
workflow** on `main`. Leave `tag` blank to select the highest version on `main`
by PEP 440 ordering, including prerelease and development tags, or enter an
existing tag. GitHub marks alpha, beta, release candidate, and development
versions as prereleases.

The release workflows verify that the tag matches `project.version` and
points to a commit on `main`. They run quality and distribution checks on
Linux and Windows and build the wheel and source distribution from that
commit.

Install the published wheel with Python 3.14, for example:

```sh
python3.14 -m pip install https://github.com/jkrenzer/dotlayers.py/releases/download/v0.1.0/dotlayers-0.1.0-py3-none-any.whl
```

### Publish to TestPyPI

Create a GitHub Actions environment named `testpypi`. In your TestPyPI
account's publishing settings, add a pending GitHub Trusted Publisher for
project `dotlayers`, owner `jkrenzer`, repository `dotlayers.py`, workflow
`testpypi.yml`, and environment `testpypi`. If the project already exists,
add the publisher in its project settings.
[TestPyPI publishing settings](https://test.pypi.org/manage/account/publishing/)
· [Trusted Publisher setup](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

Pushing a public version tag also starts **Publish to TestPyPI** for that tag.
If a tag push was missed, run **Publish to TestPyPI** manually from **Actions**
on `main` and enter the tag. A blank `tag` selects the highest public version
on `main`. Tags with a `+label` skip automatic TestPyPI publication and can
still be published to GitHub Releases. TestPyPI versions are immutable, so use
a new version and matching tag to upload changed distributions.

### Publish to PyPI

Create a GitHub Actions environment named `pypi` and restrict its deployment
branches to `main`. On production PyPI, add a pending GitHub Trusted
Publisher with these values. If the project already exists under your
account, add the publisher in its project settings instead.
[PyPI publishing settings](https://pypi.org/manage/account/publishing/)
· [Trusted Publisher setup](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

| Field | Value |
| --- | --- |
| PyPI project name | `dotlayers` |
| Repository owner | `jkrenzer` |
| Repository name | `dotlayers.py` |
| Workflow filename | `pypi.yml` |
| Environment name | `pypi` |

Once the workflow is on `main`, open **Actions**, select **Publish to PyPI**,
and choose **Run workflow** on `main`. Enter the exact public version tag
to publish. A tag push or a successful TestPyPI upload does not start the
production workflow. After a stable release is published, users can install
it with `python3.14 -m pip install dotlayers`. For an alpha release, use an
explicit version such as `dotlayers==0.1.0a3`.

Catalog templates generate files such as Markdown and YAML. Select a trusted
catalog, and review proposed outputs with `dotlayers plan` before applying.
