"""Exercise Claude memory recovery on synthetic data in disposable directories."""

import importlib.util
import json
import os
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="requires POSIX vault permissions")

SCRIPT = (
    Path(__file__).parents[1]
    / "src/dotlayers/templates/modules/memory-recovery-claude-code"
    / ".agents/scripts/claude_memory_recovery.py"
)


def _load() -> ModuleType:
    """Import the shipped helper by path."""
    spec = importlib.util.spec_from_file_location("claude_memory_recovery", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


recovery = _load()


@pytest.fixture
def places(tmp_path: Path) -> dict[str, Path]:
    """Create a source with synthetic memory, an empty destination and a vault."""
    source, destination, vault = tmp_path / "src", tmp_path / "dst", tmp_path / "vault"
    for folder in (source, destination):
        folder.mkdir()
    vault.mkdir(mode=0o700)
    (source / "MEMORY.md").write_text("- [topic](topic.md)\n", encoding="utf-8")
    (source / "topic.md").write_text("synthetic topic\n", encoding="utf-8")
    return {"source": source, "destination": destination, "vault": vault}


def _snapshot(p: dict[str, Path], *extra: str) -> int:
    """Run snapshot with the fixture locations."""
    return recovery.main(
        [
            "snapshot",
            "--project-id",
            "demo",
            "--source",
            str(p["source"]),
            "--vault",
            str(p["vault"]),
            *extra,
        ]
    )


def _restore(p: dict[str, Path], *extra: str) -> int:
    """Run restore with the fixture locations."""
    return recovery.main(
        [
            "restore",
            "--project-id",
            "demo",
            "--destination",
            str(p["destination"]),
            "--vault",
            str(p["vault"]),
            *extra,
        ]
    )


def test_preview_writes_nothing_then_roundtrip(places: dict[str, Path]) -> None:
    """Preview is read-only; apply snapshots and restores into an empty destination."""
    assert _snapshot(places) == 0
    assert list(places["vault"].iterdir()) == []
    assert _snapshot(places, "--apply") == 0
    assert _restore(places) == 0
    assert list(places["destination"].iterdir()) == []
    assert _restore(places, "--apply") == 0
    assert (places["destination"] / "topic.md").read_text(encoding="utf-8") == "synthetic topic\n"


def test_repeat_snapshot_and_restore_are_unchanged(
    places: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    """A repeat snapshot is content-addressed and a repeat restore changes nothing."""
    _snapshot(places, "--apply")
    _restore(places, "--apply")
    capsys.readouterr()
    before = {p: p.stat().st_mtime_ns for p in places["destination"].iterdir()}
    assert _snapshot(places, "--apply") == 0 and "already present" in capsys.readouterr().out
    assert _restore(places, "--apply") == 0 and "restore:" not in capsys.readouterr().out
    assert before == {p: p.stat().st_mtime_ns for p in places["destination"].iterdir()}


def test_disjoint_files_are_kept_and_conflict_is_preserved(places: dict[str, Path]) -> None:
    """Existing differing files are never overwritten; disjoint files stay."""
    _snapshot(places, "--apply")
    (places["destination"] / "local.md").write_text("local only\n", encoding="utf-8")
    (places["destination"] / "topic.md").write_text("edited locally\n", encoding="utf-8")
    assert _restore(places, "--apply") == 1
    assert (places["destination"] / "topic.md").read_text(encoding="utf-8") == "edited locally\n"
    assert (places["destination"] / "local.md").is_file()
    assert (places["destination"] / "MEMORY.md").is_file()


def test_sessions_settings_and_symlinks_are_not_captured(
    places: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    """Only Markdown regular files are captured."""
    source = places["source"]
    (source / "session.jsonl").write_text('{"secret": "x"}\n', encoding="utf-8")
    (source / "settings.json").write_text("{}", encoding="utf-8")
    (source / "link.md").symlink_to(source / "topic.md")
    assert _snapshot(places, "--apply") == 0
    out = capsys.readouterr().out
    assert "session.jsonl (not Markdown)" in out and "link.md (not a regular file)" in out
    names = {p.name for p in places["vault"].rglob("*") if p.is_file()}
    assert "session.jsonl" not in names and "settings.json" not in names and "link.md" not in names


def test_tampered_snapshot_refuses_whole_restore(places: dict[str, Path]) -> None:
    """A checksum mismatch aborts before anything is written."""
    _snapshot(places, "--apply")
    victim = next(places["vault"].rglob("topic.md"))
    victim.write_text("tampered\n", encoding="utf-8")
    assert _restore(places, "--apply") == 2
    assert list(places["destination"].iterdir()) == []
    assert recovery.main(["verify", "--project-id", "demo", "--vault", str(places["vault"])]) == 2


def test_unsafe_manifest_path_and_wrong_project_are_refused(places: dict[str, Path]) -> None:
    """Escaping paths and another project's snapshot are refused."""
    _snapshot(places, "--apply")
    manifest = next(places["vault"].rglob("manifest.json"))
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["files"]["../escape.md"] = "0" * 64
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert _restore(places, "--apply") == 2
    data["files"].pop("../escape.md")
    data["project"] = "other"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert _restore(places, "--apply") == 2


def test_symlinks_wide_vault_overlap_and_bad_project_are_refused(
    places: dict[str, Path], tmp_path: Path
) -> None:
    """Refuse symlink mode, shared vaults, nested locations and odd project ids."""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    assert _snapshot({**places, "source": link}, "--apply") == 2
    assert _restore({**places, "destination": link}) == 2
    places["vault"].chmod(0o755)
    assert _snapshot(places, "--apply") == 2
    places["vault"].chmod(0o700)
    assert _snapshot({**places, "vault": places["source"] / "v"}) == 2
    args = [
        "snapshot",
        "--project-id",
        "../x",
        "--source",
        str(places["source"]),
        "--vault",
        str(places["vault"]),
    ]
    assert recovery.main(args) == 2


def test_interrupted_restore_resumes(
    places: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash mid-restore leaves no partial file and the rerun completes."""
    _snapshot(places, "--apply")
    real = recovery.atomic_write
    calls = []

    def flaky(path: Path, data: bytes, mode: int) -> None:
        """Fail on the second write."""
        calls.append(path)
        if len(calls) == 2:
            raise OSError("interrupted")
        real(path, data, mode)

    monkeypatch.setattr(recovery, "atomic_write", flaky)
    with pytest.raises(OSError):
        _restore(places, "--apply")
    monkeypatch.setattr(recovery, "atomic_write", real)
    assert [p.name for p in places["destination"].iterdir()] == ["MEMORY.md"]
    assert _restore(places, "--apply") == 0
    assert sorted(p.name for p in places["destination"].iterdir()) == ["MEMORY.md", "topic.md"]
