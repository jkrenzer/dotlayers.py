"""Run the composed client recipe end to end with its shipped helpers."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from dotlayers.cli import main

TEMPLATES = Path(__file__).parents[1] / "src" / "dotlayers" / "templates"


def _run(project: Path, script: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Run an installed helper from the composed project."""
    return subprocess.run(  # nosec B603 - test runs its own interpreter on installed helpers
        [sys.executable, str(project / ".agents" / "scripts" / script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _compose(project: Path) -> None:
    """Apply the clients recipe."""
    args = ["apply", str(project), "--source-root", str(TEMPLATES), "--entry", "recipes/clients"]
    assert main(args) == 0


def test_recipe_installs_all_helpers_and_repeat_is_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The recipe ships both adapters and both recovery skills and is idempotent."""
    _compose(tmp_path)
    capsys.readouterr()
    _compose(tmp_path)
    assert "No changes." in capsys.readouterr().out
    scripts = {p.name for p in (tmp_path / ".agents" / "scripts").iterdir()}
    assert {
        "native_adapter.py",
        "claude_memory_recovery.py",
        "codex_memory_preflight.py",
    } <= scripts


def test_native_adapters_apply_check_and_retire_per_client(tmp_path: Path) -> None:
    """Both clients render, verify and retire independently with separate manifests."""
    _compose(tmp_path)
    for client, folder in (("claude-code", ".claude"), ("codex-cli", ".codex")):
        common = ("--client", client, "--project", str(tmp_path))
        assert _run(tmp_path, "native_adapter.py", "apply", *common).returncode == 0
        assert _run(tmp_path, "native_adapter.py", "check", *common).returncode == 0
        assert (tmp_path / folder / "agents" / ".dotlayers-native.json").is_file()
    victim = next((tmp_path / ".claude" / "agents").glob("*.md"))
    victim.write_text("hand edited\n", encoding="utf-8")
    common = ("--client", "claude-code", "--project", str(tmp_path))
    assert _run(tmp_path, "native_adapter.py", "check", *common).returncode == 1
    assert _run(tmp_path, "native_adapter.py", "retire", *common).returncode == 1
    assert victim.read_text(encoding="utf-8") == "hand edited\n"
    codex = ("--client", "codex-cli", "--project", str(tmp_path))
    assert _run(tmp_path, "native_adapter.py", "retire", *codex).returncode == 0
    assert not list((tmp_path / ".codex" / "agents").glob("*.toml"))


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX vault permissions")
def test_rebuild_simulation_restores_memory_without_secrets(tmp_path: Path) -> None:
    """Snapshot before a rebuild, restore after, keep edits and capture only Markdown."""
    project = tmp_path / "project"
    project.mkdir()
    _compose(project)
    memory, vault = tmp_path / "memory", tmp_path / "vault"
    memory.mkdir()
    vault.mkdir(mode=0o700)
    (memory / "MEMORY.md").write_text("- synthetic\n", encoding="utf-8")
    (memory / "credentials.json").write_text('{"token": "synthetic"}', encoding="utf-8")
    loc = ("--project-id", "demo", "--vault", str(vault))
    snap = _run(
        project, "claude_memory_recovery.py", "snapshot", "--source", str(memory), *loc, "--apply"
    )
    assert snap.returncode == 0, snap.stderr
    assert not list(vault.rglob("credentials.json"))
    rebuilt = tmp_path / "rebuilt"
    rebuilt.mkdir()
    restore = ("restore", "--destination", str(rebuilt), *loc, "--apply")
    assert _run(project, "claude_memory_recovery.py", *restore).returncode == 0
    assert (rebuilt / "MEMORY.md").read_text(encoding="utf-8") == "- synthetic\n"
    assert _run(project, "claude_memory_recovery.py", *restore).returncode == 0
    (rebuilt / "MEMORY.md").write_text("new local\n", encoding="utf-8")
    assert _run(project, "claude_memory_recovery.py", *restore).returncode == 1
    assert (rebuilt / "MEMORY.md").read_text(encoding="utf-8") == "new local\n"
