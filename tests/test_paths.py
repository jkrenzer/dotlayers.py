"""Verify ordering and rejection of unsafe filesystem entries during traversal."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from dotlayers._paths import directory_files, resolve_subtree
from dotlayers.composition_render import render_composition


def _symlink(link: Path, target: Path, *, directory: bool = False) -> None:
    """Create a symlink or skip on platforms that restrict symlink creation."""
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"symlinks unavailable: {exc}")


def test_directory_files_are_ordered_and_regular(tmp_path: Path) -> None:
    """Yield regular files in depth-first name order, including hidden files."""
    (tmp_path / "z").touch()
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "b").touch()
    (tmp_path / "nested" / ".a").touch()
    assert [path.relative_to(tmp_path).as_posix() for path in directory_files(tmp_path)] == [
        "nested/.a",
        "nested/b",
        "z",
    ]
    with pytest.raises(ValueError, match="expected a source directory"):
        list(directory_files(tmp_path / "z"))


@pytest.mark.parametrize("kind", ["file", "directory", "dangling", "root"])
def test_directory_files_reject_links(tmp_path: Path, kind: str) -> None:
    """Reject file, directory, dangling, and root symlinks."""
    tree = tmp_path / "tree"
    tree.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "payload").touch()
    target = outside / {"file": "payload", "dangling": "missing"}.get(kind, "")
    link = tmp_path / "root-link" if kind == "root" else tree / "link"
    _symlink(link, target, directory=kind in {"root", "directory"})
    with pytest.raises(ValueError, match="symbolic links and junctions"):
        list(directory_files(link if kind == "root" else tree))


def test_directory_files_rechecks_child_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject a directory replaced with a link after the parent was listed."""
    tree = tmp_path / "tree"
    child = tree / "child"
    child.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "payload").touch()
    original = Path.iterdir

    def replace_after_listing(path: Path) -> Iterator[Path]:
        """Return the directory entries observed before changing the child."""
        entries = list(original(path))
        if path == tree:
            child.rmdir()
            _symlink(child, outside, directory=True)
        return iter(entries)

    monkeypatch.setattr(Path, "iterdir", replace_after_listing)
    with pytest.raises(ValueError, match="symbolic links and junctions"):
        next(directory_files(tree))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="requires POSIX FIFOs")
def test_directory_files_reject_special_files(tmp_path: Path) -> None:
    """Reject a FIFO before any caller can attempt to open it."""
    os.mkfifo(tmp_path / "pipe")
    with pytest.raises(ValueError, match="expected a regular source file or directory"):
        list(directory_files(tmp_path))


def test_render_rejects_linked_payload(tmp_path: Path) -> None:
    """Keep symlink rejection on the public rendering path."""
    catalog = tmp_path / "catalog"
    payload = catalog / ".agents"
    payload.mkdir(parents=True)
    (catalog / "compose.yaml").write_text(
        "schema: {version: 1}\nname: Test catalog\nid: test-catalog\n",
        encoding="utf-8",
    )
    outside = tmp_path / "outside.md"
    outside.write_text("outside the catalog\n", encoding="utf-8")
    _symlink(payload / "linked.md", outside)
    with pytest.raises(ValueError, match="symbolic links and junctions"):
        render_composition(catalog, Path("."))


def test_resolve_subtree_validates_before_normalizing(tmp_path: Path) -> None:
    """Keep legitimate aliases and reject invalid components before processing parents."""
    catalog = tmp_path.resolve() / "catalog"
    expected = catalog / "layer"
    expected.mkdir(parents=True)
    (catalog / "other").mkdir()
    (catalog / "file").touch()
    for reference in ("layer", "./layer", "other/../layer"):
        assert resolve_subtree(catalog, catalog, Path(reference)) == expected
    assert resolve_subtree(catalog, expected, Path(".")) == expected
    with pytest.raises(ValueError, match="escapes source root"):
        resolve_subtree(catalog, catalog, Path("../catalog/layer"))
    with pytest.raises(ValueError, match="expected a source directory"):
        resolve_subtree(catalog, catalog, Path("file/../layer"))
    with pytest.raises(FileNotFoundError):
        resolve_subtree(catalog, catalog / "missing", Path("."))


def test_resolve_subtree_rejects_symlink_before_parent(tmp_path: Path) -> None:
    """Reject a link even when a later parent component would remove it."""
    catalog = tmp_path.resolve() / "catalog"
    catalog.mkdir()
    (catalog / "layer").mkdir()
    _symlink(catalog / "linked", catalog / "layer", directory=True)
    with pytest.raises(ValueError, match="symbolic links and junctions"):
        resolve_subtree(catalog, catalog, Path("linked/../layer"))


@pytest.mark.parametrize("cycle", [False, True])
def test_render_detects_aliased_overlays(tmp_path: Path, cycle: bool) -> None:
    """Detect repeated and cyclic overlays reached through alternate spellings."""

    def write_layer(name: str, overlays: str) -> None:
        """Create a manifest with the given overlay references."""
        directory = tmp_path / name
        directory.mkdir()
        (directory / "compose.yaml").write_text(
            f"schema: {{version: 1}}\nname: Fixture\nid: {name}\noverlays: [{overlays}]\n",
            encoding="utf-8",
        )

    write_layer("entry", "../left, ../right")
    write_layer("left", "../child")
    write_layer("right", "../left/../child")
    write_layer("child", "../entry/../entry" if cycle else "")
    with pytest.raises(ValueError, match="overlay cycle" if cycle else "visited more than once"):
        render_composition(tmp_path, "entry")


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows junctions")
def test_directory_files_reject_junctions(tmp_path: Path) -> None:
    """Reject junctions both as the root and as a child of a real directory."""
    tree = tmp_path / "tree"
    tree.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    junction = tree / "junction"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
        check=True,
        capture_output=True,
    )
    assert junction.is_junction()
    for path in (tree, junction):
        with pytest.raises(ValueError, match="symbolic links and junctions"):
            list(directory_files(path))
    with pytest.raises(ValueError, match="symbolic links and junctions"):
        resolve_subtree(tree, tree, Path("junction"))
