"""Inspect the filesystem links and skill filenames in project guidance."""

import os
import shutil

# Git is invoked directly with fixed arguments.
import subprocess  # nosec B404
from collections.abc import Iterable, Iterator
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt


def _guidance_files(root: Path) -> Iterator[Path]:
    """Yield the root instructions and regular files in the agent resource tree."""
    index = root / "AGENTS.md"
    if not index.is_symlink() and index.is_file():
        yield index
    resources = root / ".agents"
    if resources.is_symlink() or resources.is_junction():
        return
    for directory, subdirs, files in resources.walk():
        subdirs[:] = sorted(name for name in subdirs if not (directory / name).is_junction())
        for name in sorted(files):
            path = directory / name
            if not path.is_symlink() and path.is_file():
                yield path


def _local_links(parser: MarkdownIt, document: Path) -> Iterator[tuple[int, str]]:
    """Yield each local CommonMark link or image with its starting block line.

    Anchor-only and external links have no local file path to check.
    """
    for block in parser.parse(document.read_text(encoding="utf-8")):
        if block.map is None:
            continue
        for token in block.children or ():
            if token.type == "link_open":
                url = token.attrGet("href")
            elif token.type == "image":
                url = token.attrGet("src")
            else:
                continue
            if not isinstance(url, str):
                continue
            destination = urlsplit(url)
            if destination.path and not (destination.scheme or destination.netloc):
                yield block.map[0] + 1, unquote(destination.path)


def _link_exists(root: Path, document: Path, destination: str) -> bool:
    """Check a document-relative or project-root-relative URL path."""
    if destination.startswith("/"):
        candidate = root / destination.lstrip("/")
    else:
        candidate = document.parent / destination
    try:
        return candidate.resolve(strict=True).is_relative_to(root)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return False


def _git_guidance(root: Path) -> set[str] | None:
    """List tracked and unignored guidance in a Git worktree when available."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        worktree = subprocess.run(  # nosec B603
            [git, "rev-parse", "--is-inside-work-tree"],
            cwd=root,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    if worktree.returncode or worktree.stdout.strip() != b"true":
        return None
    try:
        files = subprocess.check_output(  # nosec B603
            [
                git,
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
                "--",
                "AGENTS.md",
                ".agents",
            ],
            cwd=root,
        )
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{root}: Git could not enumerate project guidance") from error
    return {os.fsdecode(path) for path in files.split(b"\0") if path}


def check_structure(root: Path, *, composed: Iterable[str] = ()) -> tuple[str, ...]:
    """Collect human-readable structural problems without changing the project.

    :param root: Absolute, validated project directory from reconciliation.
    :param composed: Paths from the active composition, checked even if Git ignores them.
    :returns: Diagnostics for broken local Markdown paths and miscased skill
        entry files. Valid paths and canonical skill filenames produce no output.
    :raises OSError: If a Markdown document cannot be read.
    :raises UnicodeError: If a Markdown document cannot be decoded as UTF-8.
    """
    parser = MarkdownIt()
    issues: list[str] = []
    selected = _git_guidance(root)
    if selected is not None:
        selected.update(composed)
    for document in _guidance_files(root):
        relative = document.relative_to(root)
        if selected is not None and relative.as_posix() not in selected:
            continue
        if (
            relative.parts[:2] == (".agents", "skills")
            and document.name.casefold() == "skill.md"
            and document.name != "SKILL.md"
        ):
            issues.append(f"{relative.as_posix()}: rename {document.name} to SKILL.md")
        if document.suffix.casefold() in {".md", ".markdown"}:
            for line, destination in _local_links(parser, document):
                if not _link_exists(root, document, destination):
                    issues.append(
                        f"{relative.as_posix()}:{line}: broken local link to {destination!r}"
                    )
    return tuple(issues)
