"""Exercise the explicit native client adapter on disposable projects."""

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

MODULES = Path(__file__).parents[1] / "src" / "dot_agents" / "templates" / "modules"
SCRIPT = MODULES / "client-claude-code" / ".agents" / "scripts" / "native_adapter.py"
CLAUDE, CODEX = "claude-code", "codex-cli"


def _role(project: Path, ident: str, enabled: str, body: str = "Body.\n", extra: str = "") -> Path:
    """Write a role definition."""
    path = project / ".agents" / "agents" / ident / "agent.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nid: {ident}\ndescription: Role {ident}.\nrole: x\n"
        f"enabled: {enabled}\n{extra}---\n\n{body}",
        encoding="utf-8",
    )
    return path


def _run(project: Path, command: str, client: str) -> subprocess.CompletedProcess[str]:
    """Run the adapter in a subprocess."""
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT), command, "--client", client, "--project", str(project)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_module_copies_are_identical() -> None:
    """Both client entries ship the same helper."""
    other = MODULES / "client-codex-cli" / ".agents" / "scripts" / "native_adapter.py"
    assert SCRIPT.read_bytes() == other.read_bytes()


def test_only_enabled_roles_and_both_clients(tmp_path: Path) -> None:
    """Render enabled roles for each client and report unsupported fields."""
    _role(tmp_path, "alpha", "true", 'Say "hi" \\ """ ok\n', "model: fast\n")
    _role(tmp_path, "beta", "false")
    result = _run(tmp_path, "apply", CLAUDE)
    assert result.returncode == 0
    assert "unsupported: .agents/agents/alpha/agent.md fields not rendered: model" in result.stdout
    assert (tmp_path / ".claude/agents/alpha.md").is_file()
    assert not (tmp_path / ".claude/agents/beta.md").exists()
    assert not (tmp_path / ".codex").exists()
    assert _run(tmp_path, "apply", CODEX).returncode == 0
    data = tomllib.loads((tmp_path / ".codex/agents/alpha.toml").read_text(encoding="utf-8"))
    assert data["name"] == "alpha"
    assert data["developer_instructions"].strip() == 'Say "hi" \\ """ ok'


def test_repeat_apply_and_check_are_clean(tmp_path: Path) -> None:
    """A second apply changes nothing and check passes."""
    _role(tmp_path, "alpha", "true")
    _run(tmp_path, "apply", CLAUDE)
    again = _run(tmp_path, "apply", CLAUDE)
    assert "No changes." in again.stdout
    assert _run(tmp_path, "check", CLAUDE).returncode == 0


def test_unowned_collision_is_preserved(tmp_path: Path) -> None:
    """A preexisting file is reported and never overwritten."""
    _role(tmp_path, "alpha", "true")
    target = tmp_path / ".claude/agents/alpha.md"
    target.parent.mkdir(parents=True)
    target.write_text("mine\n", encoding="utf-8")
    result = _run(tmp_path, "apply", CLAUDE)
    assert result.returncode == 1
    assert "conflict-unowned: .claude/agents/alpha.md" in result.stdout
    assert target.read_text(encoding="utf-8") == "mine\n"
    assert _run(tmp_path, "check", CLAUDE).returncode == 1


def test_modified_owned_file_is_preserved_and_update_applies(tmp_path: Path) -> None:
    """Source changes update clean files; hand edits are preserved."""
    source = _role(tmp_path, "alpha", "true", "One.\n")
    _run(tmp_path, "apply", CLAUDE)
    _role(tmp_path, "alpha", "true", "Two.\n")
    assert "update: .claude/agents/alpha.md" in _run(tmp_path, "plan", CLAUDE).stdout
    assert _run(tmp_path, "apply", CLAUDE).returncode == 0
    assert "Two." in (tmp_path / ".claude/agents/alpha.md").read_text(encoding="utf-8")
    target = tmp_path / ".claude/agents/alpha.md"
    target.write_text("edited\n", encoding="utf-8")
    _role(tmp_path, "alpha", "true", "Three.\n")
    result = _run(tmp_path, "apply", CLAUDE)
    assert result.returncode == 1 and "conflict-modified" in result.stdout
    assert target.read_text(encoding="utf-8") == "edited\n"
    assert source.exists()


def test_stale_stays_until_retire_and_other_client_untouched(tmp_path: Path) -> None:
    """Disabled roles stay until explicit retirement; modified files survive it."""
    _role(tmp_path, "alpha", "true")
    _role(tmp_path, "beta", "true")
    for client in (CLAUDE, CODEX):
        _run(tmp_path, "apply", client)
    _role(tmp_path, "beta", "false")
    assert "stale: .claude/agents/beta.md" in _run(tmp_path, "apply", CLAUDE).stdout
    assert (tmp_path / ".claude/agents/beta.md").exists()
    (tmp_path / ".claude/agents/alpha.md").write_text("edited\n", encoding="utf-8")
    result = _run(tmp_path, "retire", CLAUDE)
    assert result.returncode == 1
    assert "retired: .claude/agents/beta.md" in result.stdout
    assert (tmp_path / ".claude/agents/alpha.md").read_text(encoding="utf-8") == "edited\n"
    assert not (tmp_path / ".claude/agents/beta.md").exists()
    assert (tmp_path / ".codex/agents/alpha.toml").is_file()
    assert (tmp_path / ".codex/agents/beta.toml").is_file()
    assert _run(tmp_path, "retire", CODEX).returncode == 0
    assert not (tmp_path / ".codex/agents").exists()


def test_symlinked_folder_and_bad_manifest_are_refused(tmp_path: Path) -> None:
    """Refuse a symlinked native folder and a malformed ownership manifest."""
    _role(tmp_path, "alpha", "true")
    (tmp_path / ".claude").mkdir()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / ".claude/agents").symlink_to(tmp_path / "elsewhere")
    result = _run(tmp_path, "apply", CLAUDE)
    assert result.returncode != 0 and "symlink" in result.stderr
    (tmp_path / ".claude/agents").unlink()
    (tmp_path / ".claude/agents").mkdir()
    (tmp_path / ".claude/agents/.dot-agents-native.json").write_text("[]", encoding="utf-8")
    assert "malformed" in _run(tmp_path, "apply", CLAUDE).stderr


@pytest.mark.parametrize("command", ["plan", "check"])
def test_read_only_commands_write_nothing(tmp_path: Path, command: str) -> None:
    """Plan and check never create native files."""
    _role(tmp_path, "alpha", "true")
    _run(tmp_path, command, CODEX)
    assert not (tmp_path / ".codex").exists()
