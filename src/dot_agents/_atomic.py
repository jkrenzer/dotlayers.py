"""Provide advisory locking and staged file publication for destination changes."""

import os
import stat
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


@contextmanager
def exclusive_lock(path: Path) -> Generator[None]:
    """Hold a nonblocking cross-process advisory lock while the context is active.

    :param path: Lock file inside an existing directory.
    :raises OSError: If the lock file cannot be opened or the lock is unavailable.
    :raises ValueError: If the opened path is not a regular file.
    """
    open_flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    with _open_lock(path, open_flags) as descriptor:
        if sys.platform == "win32":
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            if sys.platform == "win32":
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)


@contextmanager
def _open_lock(path: Path, open_flags: int) -> Generator[int]:
    """Open and validate a lock descriptor, then close it on context exit."""
    descriptor = os.open(path, open_flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError(f"{path}: expected a regular lock file")
        yield descriptor
    finally:
        os.close(descriptor)


def atomic_write(path: Path, content: bytes, *, creating: bool = False) -> None:
    """Write bytes to a sibling temporary file before publishing them.

    :param path: Output within an existing directory.
    :param content: Complete bytes to publish.
    :param creating: Use an exclusive hard link so an existing path is
        preserved. Otherwise replace the existing file and preserve its mode.
    :raises FileExistsError: If exclusive creation finds an existing path.
    :raises OSError: If staging or publication fails.
    """
    mode = None if creating else stat.S_IMODE(path.stat(follow_symlinks=False).st_mode)
    with NamedTemporaryFile(dir=path.parent, prefix=".dot-agents-", delete=False) as staged:
        temporary = Path(staged.name)
        try:
            staged.write(content)
            staged.flush()
            os.fsync(staged.fileno())
        except BaseException:
            staged.close()
            temporary.unlink(missing_ok=True)
            raise

    try:
        if mode is not None:
            temporary.chmod(mode)
        if creating:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
