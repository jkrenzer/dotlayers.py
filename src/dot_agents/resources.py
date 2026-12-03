"""Locate the template catalog shipped as package resources."""

from collections.abc import Generator
from contextlib import contextmanager
from importlib.resources import as_file, files
from pathlib import Path

DEFAULT_ENTRY = Path("base")


@contextmanager
def builtin_source_root() -> Generator[Path]:
    """Yield the bundled catalog as a filesystem directory.

    Use the directory within the context manager because an extracted
    resource may be removed on exit. Select ``base`` for the standard catalog
    or ``modules/skills`` to include the example skill.

    :yields: Filesystem path to the catalog root.
    """
    with as_file(files("dot_agents").joinpath("templates")) as source_root:
        yield source_root
