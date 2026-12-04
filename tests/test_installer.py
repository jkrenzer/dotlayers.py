"""Verify interrupted writes and conflict preflight."""

import subprocess
import sys
from pathlib import Path

import pytest

from dotlayers import installer
from dotlayers._atomic import exclusive_lock
from dotlayers._recovery import PendingMutation
from dotlayers.reconciliation import (
    LOCK_FILE,
    PENDING_FILE,
    STATE_FILE,
    parse_state,
    plan_composition,
)


def test_retry_after_managed_output_was_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recover ownership after output publication succeeds but state publication fails."""
    desired = {"AGENTS.md": b"Generated\n", ".agents/rule.md": b"Rule\n"}
    state = tmp_path / STATE_FILE
    real_write = installer.atomic_write

    def fail_state_once(
        path: Path, content: bytes, *, creating: bool = False, creation_mode: int | None = None
    ) -> None:
        """Fail only state publication during the first apply attempt."""
        if path == state:
            raise OSError("injected state failure")
        real_write(path, content, creating=creating, creation_mode=creation_mode)

    with monkeypatch.context() as patch:
        patch.setattr(installer, "atomic_write", fail_state_once)
        with pytest.raises(installer.ApplyError, match="injected state failure"):
            installer.apply_composition(tmp_path, desired)

    pending = PendingMutation.model_validate_json((tmp_path / PENDING_FILE).read_bytes())
    assert not state.exists()
    assert set(parse_state(pending.state_bytes())) == {pending.path}
    assert (tmp_path / pending.path).exists()

    installer.apply_composition(tmp_path, desired)
    assert not (tmp_path / PENDING_FILE).exists()
    assert {relative: (tmp_path / relative).read_bytes() for relative in desired} == desired
    assert not plan_composition(tmp_path, desired).changes


def test_preflight_conflict_preserves_all_unmanaged_files(tmp_path: Path) -> None:
    """Block all planned writes when an unmanaged output conflicts."""
    current = tmp_path / "AGENTS.md"
    current.write_bytes(b"Current\n")
    plan = installer.apply_composition(
        tmp_path, {"AGENTS.md": b"Generated\n", ".agents/rule.md": b"Rule\n"}
    )

    assert any(change.action == "conflict" for change in plan.changes)
    assert current.read_bytes() == b"Current\n"
    assert not (tmp_path / ".agents").exists()


def test_recovery_preserves_an_external_edit(tmp_path: Path) -> None:
    """Preserve an unrelated edit and the journal when recovery detects drift."""
    expected = b"Original\n"
    result = b"Generated\n"
    destination = tmp_path / "AGENTS.md"
    destination.write_bytes(b"New project edit\n")
    (tmp_path / ".agents").mkdir()
    state_bytes = b'{"owners": {}, "version": 1}\n'
    pending = PendingMutation.prepare("AGENTS.md", expected, result, None, state_bytes)
    pending.record(tmp_path / PENDING_FILE)

    with pytest.raises(ValueError, match="interrupted apply conflicts"):
        installer.apply_composition(tmp_path, {"AGENTS.md": result})

    assert destination.read_bytes() == b"New project edit\n"
    assert (tmp_path / PENDING_FILE).exists()
    assert not (tmp_path / STATE_FILE).exists()


def test_forget_stale_ownership_after_file_was_removed(tmp_path: Path) -> None:
    """Clear a retired ownership record when its output was already removed."""
    path = ".agents/retired.md"
    installer.apply_composition(tmp_path, {path: b"Retired\n"})
    (tmp_path / path).unlink()

    plan = installer.apply_composition(tmp_path, {})
    assert [(change.action, change.path) for change in plan.changes] == [("forget", path)]
    assert not parse_state((tmp_path / STATE_FILE).read_bytes())
    assert not installer.apply_composition(tmp_path, {}).changes


def test_apply_retries_after_another_process_releases_the_lock(tmp_path: Path) -> None:
    """Block a competing apply without writing outputs, then allow a successful retry."""
    lock = tmp_path / LOCK_FILE
    lock.parent.mkdir()
    command = [
        sys.executable,
        "-c",
        "from dotlayers.cli import main; raise SystemExit(main())",
        "apply",
        str(tmp_path),
    ]

    with exclusive_lock(lock):
        blocked = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
        assert blocked.returncode == 2, blocked.stderr
        assert not (tmp_path / "AGENTS.md").exists()
        assert list(lock.parent.iterdir()) == [lock]

    retried = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    assert retried.returncode == 0, retried.stderr
    assert (tmp_path / "AGENTS.md").is_file()
    assert (tmp_path / STATE_FILE).is_file()
