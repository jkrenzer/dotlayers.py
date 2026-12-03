"""Test read-only reconciliation, ownership, and destination path validation."""

import subprocess
import sys
from pathlib import Path

import pytest

from dot_agents.reconciliation import (
    PENDING_FILE,
    STATE_FILE,
    Plan,
    encode_state,
    parse_state,
    plan_composition,
    project_root,
    read_target,
)


def _write(project: Path, relative: str, content: bytes) -> None:
    """Create a test destination file, making its parent directories as needed."""
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _apply(plan: Plan) -> None:
    """Publish a plan's operations directly to build planner fixtures."""
    owners = plan.owners.copy()
    for change in plan.changes:
        if change.action in {"create", "update"}:
            assert change.content is not None
            _write(plan.root, change.path, change.content)
        elif change.action == "remove":
            (plan.root / change.path).unlink()
        else:
            assert change.action == "forget"
        if change.owner is None:
            owners.pop(change.path, None)
        else:
            owners[change.path] = change.owner
    _write(plan.root, STATE_FILE, encode_state(owners))


def test_plan_is_read_only_and_reuses_unowned_equal_file(tmp_path: Path) -> None:
    """Verify planning leaves the target untouched and identical files stay unowned."""
    desired = {".agents/reuse.md": b"sameness", "AGENTS.md": b"want"}
    _write(tmp_path, ".agents/reuse.md", b"sameness")
    plan = plan_composition(tmp_path, desired)
    assert [(change.path, change.action) for change in plan.changes] == [("AGENTS.md", "create")]
    assert plan.owners == {}
    assert plan.changes[0].owner is not None
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / STATE_FILE).exists()

    _apply(plan)
    unchanged = plan_composition(tmp_path, desired)
    assert not unchanged.changes
    assert unchanged.original_state == encode_state(unchanged.owners)
    assert set(parse_state(unchanged.original_state)) == {"AGENTS.md"}

    removal = plan_composition(tmp_path, {})
    assert [(change.path, change.action) for change in removal.changes] == [("AGENTS.md", "remove")]
    assert (tmp_path / ".agents/reuse.md").read_bytes() == b"sameness"


def test_edits_conflict_even_when_they_match_newly_desired_bytes(tmp_path: Path) -> None:
    """Check ownership drift against the installed digest rather than the new desired bytes."""
    desired = {".agents/conflict": b"before", ".agents/update": b"before"}
    _apply(plan_composition(tmp_path, desired))
    _write(tmp_path, ".agents/conflict", b"edit")
    plan = plan_composition(tmp_path, {".agents/conflict": b"edit", ".agents/update": b"after"})
    assert [change.action for change in plan.changes] == ["conflict", "update"]
    stale = plan_composition(tmp_path, {})
    assert [change.action for change in stale.changes] == ["conflict", "remove"]
    assert (tmp_path / ".agents/conflict").read_bytes() == b"edit"


def test_missing_active_files_recreate_and_missing_stale_files_forget(tmp_path: Path) -> None:
    """Distinguish a missing selected output from a missing retired output."""
    desired = {".agents/active": b"a", ".agents/stale": b"b"}
    _apply(plan_composition(tmp_path, desired))
    for path in desired:
        (tmp_path / path).unlink()

    plan = plan_composition(tmp_path, {".agents/active": b"c"})
    assert [(change.path, change.action) for change in plan.changes] == [
        (".agents/active", "create"),
        (".agents/stale", "forget"),
    ]
    assert set(plan.owners) == {".agents/active", ".agents/stale"}


@pytest.mark.parametrize("original", [b"\xffinput", b"first\r\nlast", b"CRLF\r\n", b""])
def test_adoption_removal_round_trips_user_bytes(tmp_path: Path, original: bytes) -> None:
    """Remove an adopted block and recover exact bytes across line ending and separator cases."""
    desired = {"AGENTS.md": b"managed"}
    index = tmp_path / "AGENTS.md"
    index.write_bytes(original)
    assert plan_composition(tmp_path, desired).changes[0].action == "conflict"
    adoption = plan_composition(tmp_path, desired, adopt_agents_md=True)
    _apply(adoption)
    assert index.read_bytes().startswith(original)
    assert plan_composition(tmp_path, desired).changes == ()

    suffix = b"\r\nadditional user text"
    prefix = b"user prefix\n"
    outside_edit = prefix + index.read_bytes()
    index.write_bytes(outside_edit + suffix)
    _apply(plan_composition(tmp_path, {"AGENTS.md": b"replacement"}))
    assert index.read_bytes().startswith(prefix + original)
    assert index.read_bytes().endswith(suffix)
    _apply(plan_composition(tmp_path, {}))
    assert index.read_bytes() == prefix + original + suffix


def test_user_edits_to_managed_block_conflict_for_updates_and_removal(tmp_path: Path) -> None:
    """Protect an edited managed region from both replacement and deletion."""
    _write(tmp_path, "AGENTS.md", b"authored\n")
    _apply(plan_composition(tmp_path, {"AGENTS.md": b"managed"}, adopt_agents_md=True))
    index = tmp_path / "AGENTS.md"
    index.write_bytes(index.read_bytes().replace(b"\nmanaged\n", b"\nmodified\n"))
    assert plan_composition(tmp_path, {}).changes[0].action == "conflict"
    assert plan_composition(tmp_path, {"AGENTS.md": b"modified"}).changes[0].action == "conflict"


@pytest.mark.parametrize(
    "paths",
    [
        [".agents/Tools/run", ".agents/tools/other"],
        [".agents/café", ".agents/cafe\u0301"],
        [".agents/foo", ".agents/foo/child"],
        [".agents/./file"],
        [".agents/../AGENTS.md"],
        ["AGENTS.md/child"],
        [".agents/CON.txt"],
        [".agents/trailing."],
        [r".agents/\rooted"],
        [r".agents/..\..\escape"],
        [r".agents/nested\child"],
        [".agents/.DOT-AGENTS-STATE.JSON"],
        [".agents/.dot-agents.lock/child"],
    ],
)
def test_rejects_invalid_or_aliasing_destination_paths(tmp_path: Path, paths: list[str]) -> None:
    """Reject unsafe or colliding POSIX-relative output paths before planning."""
    with pytest.raises(ValueError):
        plan_composition(tmp_path, dict.fromkeys(paths, b"bytes"))
    assert not list(tmp_path.iterdir())


def test_rejects_aliases_with_existing_files(tmp_path: Path) -> None:
    """Reject an output that aliases an existing destination's spelling."""
    _write(tmp_path, ".agents/tools/existing", b"existing")
    with pytest.raises(ValueError, match="aliases existing destination"):
        plan_composition(tmp_path, {".agents/Tools/new": b"bytes"})
    with pytest.raises(ValueError, match="directory"):
        read_target(tmp_path, ".agents/tools/existing/child")


def test_rejects_symlink_ancestors_and_output_leaves(tmp_path: Path) -> None:
    """Reject symlinked ancestors and leaves rather than inspect their targets."""
    target = tmp_path / "project"
    outside = tmp_path / "outside"
    outside.mkdir()
    target.mkdir()
    try:
        (tmp_path / "alias").symlink_to(target, target_is_directory=True)
        (target / ".agents").symlink_to(outside, target_is_directory=True)
        (target / "AGENTS.md").symlink_to(outside / "nonexistent")
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    with pytest.raises(ValueError, match="symlinks or junctions"):
        project_root(tmp_path / "alias")
    with pytest.raises(ValueError, match="symlinks or junctions"):
        project_root(tmp_path / "alias" / ".." / "outside")
    with pytest.raises(ValueError, match="symlinks or junctions"):
        plan_composition(target, {})
    with pytest.raises(ValueError, match="symlinks or junctions"):
        read_target(target, "AGENTS.md")


@pytest.mark.parametrize(
    "raw",
    [
        b'{"version":true,"owners":{}}',
        b'{"version":1,"version":1,"owners":{}}',
        b'{"version":1,"owners":{"../AGENTS.md":{"kind":"file","digest":"","separator":""}}}',
        b"\xff",
    ],
)
def test_invalid_state_is_rejected(raw: bytes) -> None:
    """Reject malformed state before trusting its ownership records."""
    with pytest.raises(ValueError, match="dot-agents-state.json"):
        parse_state(raw)


def test_pending_journal_requires_recovery(tmp_path: Path) -> None:
    """Require apply to recover an interrupted mutation before previewing again."""
    _write(tmp_path, PENDING_FILE, b"pending")
    with pytest.raises(ValueError, match="requires recovery"):
        plan_composition(tmp_path, {})
    assert read_target(tmp_path, PENDING_FILE) == b"pending"


@pytest.mark.skipif(sys.platform != "win32", reason="requires native Windows directory junctions")
def test_junction_ancestors_are_rejected(tmp_path: Path) -> None:
    """Reject a junction both as the project root and inside a real project."""
    outside = tmp_path / "outside"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    # These fixed relative names avoid passing temporary path text through cmd parsing.
    subprocess.run(
        ["cmd.exe", "/d", "/c", r"mklink /J .agents ..\outside"],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    junction = project / ".agents"
    assert junction.is_junction()
    assert junction.resolve() == outside.resolve()

    with pytest.raises(ValueError, match="symlinks or junctions"):
        project_root(junction)
    with pytest.raises(ValueError, match="symlinks or junctions"):
        plan_composition(project, {".agents/example.md": b"Example\n"})
    assert not list(outside.iterdir())
