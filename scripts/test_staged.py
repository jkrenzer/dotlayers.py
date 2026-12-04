"""Run the tests relevant to the staged changes."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import gettempdir

from test_snapshot import run_snapshot

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "src/dotlayers/"
CATALOG_TESTS = (
    "test_catalog_clients.py",
    "test_catalog_coworking.py",
    "test_checker.py",
    "test_clients_integration.py",
    "test_composition_cli.py",
    "test_composition_config.py",
    "test_composition_sources.py",
    "test_resources.py",
    "test_scaffold.py",
    "test_search.py",
)
RENDER_INPUTS = {
    PACKAGE + "composition_render.py",
    PACKAGE + "composition_sources.py",
    PACKAGE + "project_config.py",
    PACKAGE + "resources.py",
}


def select_tests(paths: list[str]) -> list[str] | None:
    """Return test paths, or None when a change requires full coverage."""
    selected: set[str] = set()
    for path in paths:
        if path in RENDER_INPUTS or (
            path.startswith(PACKAGE + "templates/") and path.endswith((".yaml", ".yml", ".j2"))
        ):
            selected.update(f"tests/{name}" for name in CATALOG_TESTS)
        elif path == PACKAGE + "search_query.py":
            selected.add("tests/test_search.py")
        elif path.startswith("tests/test_") and path.count("/") == 1 and path.endswith(".py"):
            selected.add(path)
        elif path in {"README.md", "CHANGELOG.md"} or (
            path.startswith("doc/") and path.endswith((".md", ".rst"))
        ):
            continue
        else:
            return None
    return sorted(selected)


def should_snapshot() -> bool:
    """Detect a Linux 9p checkout with temporary storage on another filesystem."""
    if sys.platform != "linux":
        return False
    try:
        if ROOT.stat().st_dev == Path(gettempdir()).stat().st_dev:
            return False
        filesystem = subprocess.check_output(
            ["stat", "-f", "-c", "%T", str(ROOT)], text=True, stderr=subprocess.DEVNULL
        )
    except (OSError, subprocess.CalledProcessError):
        return False
    return filesystem.strip() in {"9p", "v9fs"}


def run_coverage(test_env: dict[str, str]) -> int:
    """Run the full coverage task, using a local snapshot when appropriate."""
    task = [sys.executable, "-m", "poethepoet"]
    if should_snapshot():
        snapshot_env = test_env.copy()
        snapshot_env["COVERAGE_FILE"] = str(ROOT / test_env.get("COVERAGE_FILE", ".coverage"))
        result = run_snapshot(
            [
                *task,
                "--executor",
                "simple",
                "coverage-tests",
                f"--cov-report=xml:{ROOT / 'coverage.xml'}",
            ],
            snapshot_env,
        )
        if result is not None:
            return result
        print("Running the coverage suite in the checkout.", flush=True)
    return subprocess.call([*task, "coverage-tests"], cwd=ROOT, env=test_env)


def main() -> int:
    """Read the Git index and invoke pytest or the complete coverage task."""
    # Treat a rename as a deletion and an addition so both paths affect selection.
    diff = subprocess.check_output(
        ["git", "diff", "--cached", "--name-status", "--no-renames", "-z"],
        cwd=ROOT,
    )
    fields = diff.split(b"\0")[:-1]
    statuses = fields[::2]
    paths = [os.fsdecode(path) for path in fields[1::2]]
    tests = select_tests(paths) if all(status in {b"A", b"M"} for status in statuses) else None
    test_env = os.environ.copy()
    # Git invoked by integration tests must use the index of its own repository.
    test_env.pop("GIT_INDEX_FILE", None)
    if tests is None:
        print("Staged changes require the full coverage suite.", flush=True)
        return run_coverage(test_env)
    if not tests:
        print("No staged changes require pytest.")
        return 0
    print("Selected tests for staged changes:", *tests, sep="\n", flush=True)
    return subprocess.call([sys.executable, "-m", "pytest", "-ra", *tests], cwd=ROOT, env=test_env)


if __name__ == "__main__":
    raise SystemExit(main())
