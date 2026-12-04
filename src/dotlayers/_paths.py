"""Filesystem checks for walking source trees without following static links."""

import os
import stat
import sys
from collections.abc import Iterator
from pathlib import Path


def source_mode(path: Path) -> int:
    """Return the current mode of a path, rejecting symlinks and junctions."""
    mode = path.lstat().st_mode
    if stat.S_ISLNK(mode) or path.is_junction():
        raise ValueError(f"{path}: symbolic links and junctions are unsupported")
    return mode


def require_directory(path: Path) -> None:
    """Require a real source directory."""
    if not stat.S_ISDIR(source_mode(path)):
        raise ValueError(f"{path}: expected a source directory")


def resolve_subtree(root: Path, base: Path, reference: Path) -> Path:
    """Resolve a reference beneath an already validated absolute catalog root.

    Validate each component before processing the next one, including components
    later removed by ``..``. Once a normal POSIX path has been checked and
    normalized, its spelling can be reused. Windows still needs filesystem
    canonicalization for aliases such as DOS short names.
    """
    if not base.is_relative_to(root):
        raise ValueError(f"{reference}: subtree reference escapes source root {root}")
    if not reference.parts:
        require_directory(base)
    for part in reference.parts:
        base = base.parent if part == ".." else base / part
        if not base.is_relative_to(root):
            raise ValueError(f"{reference}: subtree reference escapes source root {root}")
        require_directory(base)
    if os.name == "posix" and base.anchor == "/":
        return base
    return base.resolve(strict=True)


def directory_files(directory: Path) -> Iterator[Path]:
    """Yield regular files in sorted, depth-first order.

    The root must be a real directory, and its ancestors must already be
    trusted or validated by the caller. Reject links and special files rather
    than following or opening them. On POSIX with Python 3.14 or newer, reuse
    type metadata from the directory listing for child files and recheck
    directories before descending. Other runtimes explicitly check each entry.

    A directory listing is a snapshot. Returned paths do not protect callers
    against concurrent replacement between checking and opening a file.
    """
    require_directory(directory)
    yield from _directory_files(directory)


def _directory_files(directory: Path) -> Iterator[Path]:
    """Walk children of a directory whose type has already been checked."""
    for child in sorted(directory.iterdir()):
        if sys.version_info < (3, 14) or os.name != "posix":
            mode = source_mode(child)
            is_directory = stat.S_ISDIR(mode)
            is_file = stat.S_ISREG(mode)
        else:
            info = child.info
            if info.is_symlink():
                raise ValueError(f"{child}: symbolic links and junctions are unsupported")
            is_directory = info.is_dir(follow_symlinks=False)
            is_file = info.is_file(follow_symlinks=False)
            if is_directory:
                require_directory(child)
        if is_directory:
            yield from _directory_files(child)
        elif is_file:
            yield child
        else:
            raise ValueError(f"{child}: expected a regular source file or directory")
