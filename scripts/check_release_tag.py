"""Check local release tags for project version increases in a push range."""

import os
import subprocess
import sys
import tomllib
from functools import cache

from packaging.version import Version


@cache
def version_at(commit: str) -> Version | None:
    """Read the PEP 621 version from a commit that may predate pyproject.toml."""
    manifest = subprocess.run(
        ["git", "show", f"{commit}:pyproject.toml"], capture_output=True, check=False
    )
    if manifest.returncode:
        return None
    document = tomllib.loads(manifest.stdout.decode("utf-8"))
    value = document.get("project", {}).get("version")
    return Version(value) if value is not None else None


def main() -> int:
    """Reject a push when a version increase has no matching local tag."""
    start = os.environ.get("PRE_COMMIT_FROM_REF")
    end = os.environ.get("PRE_COMMIT_TO_REF")
    if not end:
        print("The release tag check needs a push range from Prek.", file=sys.stderr)
        return 1
    push_range = f"{start}..{end}" if start else end
    revisions = subprocess.check_output(
        [
            "git",
            "log",
            "--full-history",
            "--format=%H %P",
            push_range,
            "--",
            "pyproject.toml",
        ],
        text=True,
    )
    checked: set[Version] = set()
    failed = False
    for row in revisions.splitlines():
        commit, *parents = row.split()
        version = version_at(commit)
        if version is None or version in checked:
            continue
        parent_versions = (version_at(parent) for parent in parents)
        if not any(previous is not None and previous < version for previous in parent_versions):
            continue
        checked.add(version)
        tag = f"v{version}"
        exists = subprocess.run(
            ["git", "show-ref", "--verify", "--quiet", f"refs/tags/{tag}"], check=False
        )
        if exists.returncode:
            print(
                f"{commit[:12]} increases project.version to {version}, "
                f"but local tag {tag} is missing.",
                file=sys.stderr,
            )
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
