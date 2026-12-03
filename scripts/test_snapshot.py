"""Run pytest against a disposable copy of the current Git working tree."""

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def check_parent(path: Path, checked: set[Path]) -> None:
    """Validate each source directory once and reject links within the worktree."""
    if path in checked:
        return
    check_parent(path.parent, checked)
    if not stat.S_ISDIR(path.lstat().st_mode) or path.is_junction():
        raise ValueError(f"{path}: snapshot requires a real parent directory")
    checked.add(path)


def copy_worktree(source: Path, destination: Path) -> int:
    """Copy tracked and unignored files without following source links."""
    entries = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--deduplicate", "-z"],
        cwd=source,
    )
    checked = {source}
    copied = 0
    for entry in filter(None, entries.split(b"\0")):
        relative = Path(os.fsdecode(entry))
        original = source / relative
        try:
            check_parent(original.parent, checked)
            mode = original.lstat().st_mode
        except FileNotFoundError:
            # The index can still contain files removed from the working tree.
            continue
        if stat.S_ISLNK(mode):
            target = Path(os.readlink(original))
            if target.anchor or not (original.parent / target).resolve().is_relative_to(source):
                raise ValueError(f"{relative}: symlink target must stay inside the snapshot")
        elif not stat.S_ISREG(mode):
            raise ValueError(f"{relative}: snapshot requires a regular file or relative symlink")
        copy = destination / relative
        copy.parent.mkdir(parents=True, exist_ok=True)
        if stat.S_ISLNK(mode):
            shutil.copyfile(original, copy, follow_symlinks=False)
        else:
            with original.open("rb") as reader, copy.open("wb") as writer:
                shutil.copyfileobj(reader, writer)
            copy.chmod(stat.S_IMODE(mode))
        copied += 1
    return copied


def run_snapshot(command: list[str], env: dict[str, str]) -> int | None:
    """Run a test command from a snapshot, returning None if the copy failed."""
    try:
        temporary = TemporaryDirectory(prefix="dotlayers-tests-")
    except OSError as error:
        print(f"Cannot create test snapshot: {error}", file=sys.stderr)
        return None
    with temporary as directory:
        snapshot = Path(directory).resolve()
        try:
            copied = copy_worktree(ROOT, snapshot)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"Cannot create test snapshot: {error}", file=sys.stderr)
            return None
        print(f"Copied {copied} files to {snapshot}", flush=True)
        env = env.copy()
        env["PYTHONPATH"] = str(snapshot / "src")
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(key, None)
        return subprocess.call(command, cwd=snapshot, env=env)


def main() -> int:
    """Create the snapshot, run pytest in it, and remove it afterward."""
    result = run_snapshot([sys.executable, "-m", "pytest", *sys.argv[1:]], os.environ.copy())
    return 1 if result is None else result


if __name__ == "__main__":
    raise SystemExit(main())
