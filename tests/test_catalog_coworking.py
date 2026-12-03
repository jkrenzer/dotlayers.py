"""Exercise the shipped coworking catalog entries through the public command."""

import shutil
from pathlib import Path

import pytest

from dot_agents.cli import main

TEMPLATES = Path(__file__).parents[1] / "src" / "dot_agents" / "templates"
SETTINGS_MANIFEST = (
    "schema:\n  version: 1\nname: Project settings\nid: coworking-settings\n"
    "uuid: 11111111-2222-4333-8444-555555555555\n"
)


def _apply(destination: Path, *args: str) -> int:
    """Apply the shipped catalog entries to a destination."""
    return main(["apply", str(destination), "--source-root", str(TEMPLATES), *args])


def test_base_readme_is_unchanged_without_coworking(tmp_path: Path) -> None:
    """Render the shared index exactly as the static file did before templating."""
    assert main(["apply", str(tmp_path)]) == 0
    text = (tmp_path / ".agents" / "README.md").read_text(encoding="utf-8")
    assert text.endswith("as they are adopted.\n")
    assert "## Guides" not in text


def test_coworking_recipe_links_protocol_and_is_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Link the protocol from the index and report no changes on a repeat apply."""
    assert _apply(tmp_path, "--entry", "recipes/coworking") == 0
    readme = (tmp_path / ".agents" / "README.md").read_text(encoding="utf-8")
    assert "- [Coworking protocol](context/coworking.md)" in readme
    protocol = tmp_path / ".agents" / "context" / "coworking.md"
    assert "\n\n\n" not in protocol.read_text(encoding="utf-8")
    for form in ("board", "brief", "handoff", "finding", "decision", "gate-report"):
        assert (tmp_path / ".agents" / "references" / "coworking" / f"{form}.md").is_file()
    capsys.readouterr()
    assert _apply(tmp_path, "--entry", "recipes/coworking") == 0
    assert "No changes." in capsys.readouterr().out


def test_standalone_coworking_has_no_stray_sidecars(tmp_path: Path) -> None:
    """Apply the module alone without payload sidecars or an index."""
    assert _apply(tmp_path, "--entry", "modules/coworking") == 0
    files = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert ".agents/context/coworking.md" in files
    assert not any(name.endswith(".yaml") and "state" not in name for name in files)
    assert ".agents/README.md" not in files


def test_navigation_requires_base_and_coworking(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reject the companion when what it links to is not selected."""
    assert _apply(tmp_path, "--entry", "modules/coworking-navigation") == 2
    assert "unmet requirement" in capsys.readouterr().err


def test_project_settings_entry_overrides_defaults(tmp_path: Path) -> None:
    """Let a later local entry change paths and gates without editing the module."""
    catalog = tmp_path / "catalog"
    shutil.copytree(TEMPLATES, catalog)
    settings = catalog / "settings"
    (settings / ".agents" / "context").mkdir(parents=True)
    (settings / "compose.yaml").write_text(SETTINGS_MANIFEST, encoding="utf-8")
    (settings / ".agents" / "context" / "coworking.md.yaml").write_text(
        "coworking:\n  paths:\n    board: docs/BOARD.md\n  gates:\n    commands: [make test]\n",
        encoding="utf-8",
    )
    target = tmp_path / "project"
    target.mkdir()
    code = main(
        ["apply", str(target), "--source-root", str(catalog)]
        + ["--entry", "recipes/coworking", "--entry", "settings"]
    )
    assert code == 0
    text = (target / ".agents" / "context" / "coworking.md").read_text(encoding="utf-8")
    assert "`docs/BOARD.md`" in text
    assert "- `make test`" in text


def test_adoption_preserves_handwritten_agents_and_live_state(tmp_path: Path) -> None:
    """Block overwriting a handwritten file unless adoption is requested, and keep live files."""
    (tmp_path / ".agents" / "state").mkdir(parents=True)
    (tmp_path / "AGENTS.md").write_text("# Hand written\n", encoding="utf-8")
    (tmp_path / "WORKBOARD.md").write_text("keep\n", encoding="utf-8")
    (tmp_path / ".agents" / "state" / "live.txt").write_text("live\n", encoding="utf-8")
    assert _apply(tmp_path, "--entry", "recipes/coworking") != 0
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "# Hand written\n"
    assert _apply(tmp_path, "--entry", "recipes/coworking", "--adopt-agents-md") == 0
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8").startswith("# Hand written\n")
    assert (tmp_path / "WORKBOARD.md").read_text(encoding="utf-8") == "keep\n"
    assert (tmp_path / ".agents" / "state" / "live.txt").read_text(encoding="utf-8") == "live\n"


def test_existing_workboard_is_left_untouched(tmp_path: Path) -> None:
    """Never create or modify live records in a project that already has a board."""
    (tmp_path / "WORKBOARD.md").write_text("# board\n", encoding="utf-8")
    assert _apply(tmp_path, "--entry", "recipes/coworking") == 0
    assert (tmp_path / "WORKBOARD.md").read_text(encoding="utf-8") == "# board\n"


ROLE_FILES = (
    ".agents/agents/coordinator/agent.md",
    ".agents/agents/implementer/agent.md",
    ".agents/agents/reviewer/agent.md",
    ".agents/agents/cartographer/agent.md",
    ".agents/context/agent-roles.md",
    ".agents/skills/session-start/SKILL.md",
)


def test_team_recipe_installs_roles_startup_and_practices(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Compose a multi-role target whose index links every guide and that checks clean."""
    assert _apply(tmp_path, "--entry", "recipes/team") == 0
    for name in ROLE_FILES:
        assert (tmp_path / name).is_file()
    readme = (tmp_path / ".agents" / "README.md").read_text(encoding="utf-8")
    for guide in ("coworking", "agent-roles", "repository-practices"):
        assert f"(context/{guide}.md)" in readme
    capsys.readouterr()
    assert (
        main(
            ["check", str(tmp_path), "--source-root", str(TEMPLATES)] + ["--entry", "recipes/team"]
        )
        == 0
    )


@pytest.mark.parametrize(
    "entry", ["modules/agent-roles", "modules/session-start", "modules/repository-practices"]
)
def test_stage_two_modules_apply_standalone(tmp_path: Path, entry: str) -> None:
    """Install each module alone without a stray sidecar or index."""
    assert _apply(tmp_path, "--entry", entry) == 0
    names = {p.name for p in tmp_path.rglob("*") if p.is_file()}
    assert not any(name.endswith(".yaml") and "state" not in name for name in names)
    assert "README.md" not in names


@pytest.mark.parametrize(
    "entry",
    [
        "modules/agent-roles-cartographer",
        "modules/agent-roles-navigation",
        "modules/repository-practices-navigation",
    ],
)
def test_companions_require_their_prerequisites(tmp_path: Path, entry: str) -> None:
    """Reject a role or navigation companion selected without what it extends."""
    assert _apply(tmp_path, "--entry", entry) == 2


def test_practices_follow_project_settings(tmp_path: Path) -> None:
    """Render configured checks and permitted commits from a later settings entry."""
    catalog = tmp_path / "catalog"
    shutil.copytree(TEMPLATES, catalog)
    settings = catalog / "settings"
    (settings / ".agents" / "context").mkdir(parents=True)
    (settings / "compose.yaml").write_text(SETTINGS_MANIFEST, encoding="utf-8")
    (settings / ".agents" / "context" / "repository-practices.md.yaml").write_text(
        "practices:\n  checks:\n    commands: [make check]\n  commits:\n    allowed: true\n"
        "    style: Conventional Commits\n",
        encoding="utf-8",
    )
    target = tmp_path / "project"
    target.mkdir()
    args = ["--entry", "recipes/team", "--entry", "settings"]
    assert main(["apply", str(target), "--source-root", str(catalog), *args]) == 0
    text = (target / ".agents" / "context" / "repository-practices.md").read_text(encoding="utf-8")
    assert "- `make check`" in text
    assert "Message style: Conventional Commits." in text
    assert "Do not stage, commit" not in text


def _read(root: Path, relative: str) -> str:
    """Read a generated file."""
    return (root / relative).read_text(encoding="utf-8")


def test_providers_satisfy_coworking_and_ship_the_wait_helper(tmp_path: Path) -> None:
    """Install both providers with coworking and keep the helper byte-identical."""
    entries = ("recipes/connected",)
    assert _apply(tmp_path, *[a for e in entries for a in ("--entry", e)]) == 0
    mail = _read(tmp_path, ".agents/context/agent-mail.md")
    assert "{{" not in mail and "{%" not in mail
    assert "\n\n\n" not in mail
    memory = _read(tmp_path, ".agents/context/agentic-memory.md")
    assert "agentic-memory-persistent" in memory
    assert "\n\n\n" not in memory
    helper = tmp_path / ".agents" / "scripts" / "inbox_nudge.py"
    shipped = TEMPLATES / "modules" / "agent-mail" / ".agents" / "scripts" / "inbox_nudge.py"
    assert helper.read_bytes() == shipped.read_bytes()
    readme = _read(tmp_path, ".agents/README.md")
    assert "(context/agent-mail.md)" in readme and "(context/agentic-memory.md)" in readme


def test_providers_are_independent_and_companions_need_them(tmp_path: Path) -> None:
    """Allow each provider alone and reject a companion without its provider."""
    for name in "abc":
        (tmp_path / name).mkdir()
    assert _apply(tmp_path / "a", "--entry", "modules/agent-mail") == 0
    assert not (tmp_path / "a" / ".agents" / "context" / "agentic-memory.md").exists()
    assert _apply(tmp_path / "b", "--entry", "modules/agentic-memory") == 0
    assert not (tmp_path / "b" / ".agents" / "scripts").exists()
    assert (
        _apply(tmp_path / "c", "--entry", "base", "--entry", "modules/agent-mail-navigation") != 0
    )


def test_payload_has_no_credentials_or_absolute_paths(tmp_path: Path) -> None:
    """Keep cursors, tokens and machine paths out of the composed provider files."""
    assert _apply(tmp_path, "--entry", "recipes/connected") == 0
    for relative in (
        ".agents/context/agent-mail.md",
        ".agents/context/agentic-memory.md",
        ".agents/scripts/inbox_nudge.py",
    ):
        text = _read(tmp_path, relative)
        assert "/workspaces/" not in text
        assert ".cursor\n" not in text
        assert "Bearer " not in text


def test_project_settings_change_provider_guidance(tmp_path: Path) -> None:
    """Let a project set its key, wait period and persistent store."""
    catalog = tmp_path / "catalog"
    shutil.copytree(TEMPLATES, catalog)
    settings = catalog / "settings"
    (settings / ".agents" / "context").mkdir(parents=True)
    (settings / "compose.yaml").write_text(SETTINGS_MANIFEST, encoding="utf-8")
    (settings / ".agents" / "context" / "agent-mail.md.yaml").write_text(
        "agent_mail:\n  project_key: /srv/shared\n  wait_timeout_seconds: 15\n",
        encoding="utf-8",
    )
    (settings / ".agents" / "context" / "agentic-memory.md.yaml").write_text(
        "agentic_memory:\n  persistent:\n    enabled: false\n", encoding="utf-8"
    )
    destination = tmp_path / "out"
    destination.mkdir()
    code = main(
        ["apply", str(destination), "--source-root", str(catalog)]
        + ["--entry", "modules/agent-mail", "--entry", "modules/agentic-memory"]
        + ["--entry", "settings"]
    )
    assert code == 0
    assert "`/srv/shared`" in _read(destination, ".agents/context/agent-mail.md")
    assert "--wait-timeout 15" in _read(destination, ".agents/context/agent-mail.md")
    assert "Persistent" not in _read(destination, ".agents/context/agentic-memory.md")


@pytest.mark.parametrize("skill", ["devcontainer-ssh", "devcontainer-setup", "reminder"])
def test_operational_skills_install_alone_and_ship_no_helpers(tmp_path: Path, skill: str) -> None:
    """Install each operational skill independently with no executable payload."""
    assert _apply(tmp_path, "--entry", f"modules/{skill}") == 0
    installed = tmp_path / ".agents" / "skills" / skill
    assert (installed / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: ")
    assert [p for p in installed.rglob("*") if p.is_file()] == [installed / "SKILL.md"]
    assert _apply(tmp_path) == 0


def test_operational_skills_are_co_installable(tmp_path: Path) -> None:
    """Install all three skills together without collisions."""
    entries = [
        a
        for s in ("devcontainer-ssh", "devcontainer-setup", "reminder")
        for a in ("--entry", f"modules/{s}")
    ]
    assert _apply(tmp_path, *entries) == 0
    names = sorted(p.name for p in (tmp_path / ".agents" / "skills").iterdir())
    assert names == ["devcontainer-setup", "devcontainer-ssh", "reminder"]


def test_briefs_and_durable_decisions(tmp_path: Path) -> None:
    """Install brief skeletons and decision guidance, linked from the index."""
    entries = (
        "modules/briefs",
        "modules/durable-decisions",
        "modules/durable-decisions-navigation",
    )
    assert _apply(tmp_path, "--entry", "base", *[a for e in entries for a in ("--entry", e)]) == 0
    skill = tmp_path / ".agents" / "skills" / "write-brief"
    for form in ("implementation", "research", "review", "report"):
        assert (skill / "references" / f"{form}.md").is_file()
    text = _read(tmp_path, ".agents/context/durable-decisions.md")
    assert "{{" not in text and "{%" not in text and "\n\n\n" not in text
    assert "- **measured:**" in text and "docs/decisions/" in text
    assert "(context/durable-decisions.md)" in _read(tmp_path, ".agents/README.md")
    assert _apply(tmp_path / "x", "--entry", "modules/durable-decisions-navigation") != 0


def test_project_settings_examples(tmp_path: Path) -> None:
    """Apply the shipped settings examples for three project shapes."""
    solo = tmp_path / "solo"
    solo.mkdir()
    assert _apply(solo, "--entry", "recipes/coworking", "--entry", "examples/workboard-only") == 0
    protocol = _read(solo, ".agents/context/coworking.md")
    assert "docs/WORKBOARD.md" in protocol and "pytest -q" in protocol
    assert not (solo / ".agents" / "agents").exists()

    team = tmp_path / "team"
    team.mkdir()
    assert _apply(team, "--entry", "recipes/connected", "--entry", "examples/multi-role") == 0
    assert (team / ".agents" / "agents" / "coordinator" / "agent.md").is_file()
    assert "ruff check ." in _read(team, ".agents/context/coworking.md")
    assert "--wait-timeout 15" in _read(team, ".agents/context/agent-mail.md")

    skills = tmp_path / "skills"
    skills.mkdir()
    assert _apply(skills, "--entry", "examples/skills-only") == 0
    names = sorted(p.name for p in (skills / ".agents" / "skills").iterdir())
    assert names == ["devcontainer-ssh", "reminder", "write-brief"]
    assert not (skills / ".agents" / "context" / "coworking.md").exists()
