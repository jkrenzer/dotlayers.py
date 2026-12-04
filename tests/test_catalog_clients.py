"""Exercise the client and local memory recovery catalog entries."""

from pathlib import Path

import pytest

from dotlayers.cli import main

TEMPLATES = Path(__file__).parents[1] / "src" / "dotlayers" / "templates"
ENTRIES = {
    "client-claude-code": "claude-code-adapter",
    "client-codex-cli": "codex-cli-adapter",
    "client-copilot-cli": "install-copilot-cli",
    "memory-recovery-claude-code": "claude-memory-recovery",
    "memory-recovery-codex-cli": "codex-memory-recovery",
}


def _apply(destination: Path, *args: str) -> int:
    """Apply the shipped catalog entries to a destination."""
    return main(["apply", str(destination), "--source-root", str(TEMPLATES), *args])


@pytest.mark.parametrize("entry", sorted(ENTRIES))
def test_entry_applies_alone_and_writes_only_agents(tmp_path: Path, entry: str) -> None:
    """Each entry installs independently and only writes under .agents."""
    assert _apply(tmp_path, "--entry", f"modules/{entry}") == 0
    assert (tmp_path / ".agents" / "skills" / ENTRIES[entry] / "SKILL.md").is_file()
    assert sorted(p.name for p in tmp_path.iterdir() if p.name != ".agents") == []


def test_all_entries_coinstall_and_repeat_is_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The entries coexist and a repeat apply reports no changes."""
    args = [a for e in sorted(ENTRIES) for a in ("--entry", f"modules/{e}")]
    assert _apply(tmp_path, *args) == 0
    capsys.readouterr()
    assert _apply(tmp_path, *args) == 0
    assert "No changes." in capsys.readouterr().out
    names = sorted(p.name for p in (tmp_path / ".agents" / "skills").iterdir())
    assert names == sorted([*ENTRIES.values(), "install-claude-code", "install-codex-cli"])


def test_recovery_does_not_satisfy_coworking_memory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Local recovery is not Agentic Memory, so the soft memory requirement stays open."""
    assert _apply(
        tmp_path,
        "--entry", "recipes/coworking",
        "--entry", "modules/memory-recovery-claude-code",
        "--entry", "modules/memory-recovery-codex-cli",
    ) == 0  # fmt: skip
    assert "No memory provider is selected" in capsys.readouterr().err
