"""Exercise composition and adoption through the public command."""

import os
import stat
from pathlib import Path
from uuid import uuid4

import pytest

from dotlayers.cli import main

BASE_MANIFEST = "schema:\n  version: 1\nname: Base\nid: base\n"


def test_opt_in_adopts_identical_outputs_without_rewriting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Preview and adopt byte-identical files, then permit a normal managed update."""
    catalog = tmp_path / "catalog"
    _create_source(catalog)
    target = tmp_path / "target"
    target.mkdir()
    args = [str(target), "--source-root", str(catalog), "--entry", "base"]
    assert main(["apply", *args]) == 0
    (target / ".agents/.dotlayers-state.json").unlink()
    previous = (target / "AGENTS.md").stat().st_mtime_ns
    capsys.readouterr()
    assert main(["plan", *args, "--adopt-identical"]) == 0
    assert "adopt: AGENTS.md" in capsys.readouterr().out
    assert not (target / ".agents/.dotlayers-state.json").exists()
    assert main(["apply", *args, "--adopt-identical"]) == 0
    assert (target / "AGENTS.md").stat().st_mtime_ns == previous
    (catalog / "base/AGENTS.md.yaml").write_text("sections: {}\n", encoding="utf-8")
    assert main(["apply", *args]) == 0
    assert (target / "AGENTS.md").read_bytes() == b""


def test_unsupported_payload_warns_or_blocks_strict_apply(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Warn about omitted client files and reject them before writes in strict mode."""
    catalog = tmp_path / "catalog"
    _create_source(catalog)
    (catalog / "base/.claude").mkdir()
    (catalog / "base/.claude/settings.json").write_text("{}", encoding="utf-8")
    (catalog / "base/CLAUDE.md").write_text("Native guidance", encoding="utf-8")
    (catalog / "base/README.md").write_text("Catalog documentation", encoding="utf-8")
    target = tmp_path / "target"
    target.mkdir()
    args = [str(target), "--source-root", str(catalog), "--entry", "base"]
    assert main(["apply", *args, "--strict-payload"]) == 2
    assert not list(target.iterdir())
    assert "CLAUDE.md" in capsys.readouterr().err
    assert main(["apply", *args]) == 0
    diagnostic = capsys.readouterr().err
    assert "warning:" in diagnostic and ".claude" in diagnostic and "README.md" not in diagnostic
    assert not (target / ".claude").exists()
    assert main(["check", *args]) == 0
    assert "CLAUDE.md" in capsys.readouterr().err


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX modes")
@pytest.mark.parametrize("mask", [0o022, 0o077])
def test_output_modes_follow_source_metadata_and_umask(tmp_path: Path, mask: int) -> None:
    """Preserve executable bits, apply explicit modes, and keep internal state private."""
    catalog = tmp_path / "catalog"
    manifest = _create_source(catalog)
    manifest.write_text(
        BASE_MANIFEST + 'file_modes: {".agents/private": "0600"}\n', encoding="utf-8"
    )
    script = catalog / "base/.agents/script.sh"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o744)
    (catalog / "base/.agents/private").write_text("Private", encoding="utf-8")
    target = tmp_path / "target"
    target.mkdir()
    args = [str(target), "--source-root", str(catalog), "--entry", "base"]
    previous = os.umask(mask)
    try:
        assert main(["apply", *args]) == 0
    finally:
        os.umask(previous)
    for path, expected in {
        "AGENTS.md": 0o666,
        ".agents/script.sh": 0o744,
        ".agents/private": 0o600,
        ".agents/.dotlayers-state.json": 0o600,
    }.items():
        assert stat.S_IMODE((target / path).stat().st_mode) == expected & ~mask


@pytest.mark.parametrize("spec", ['"4755"', '"0777"', '"0600"'])
def test_file_modes_reject_special_bits_or_absent_outputs(tmp_path: Path, spec: str) -> None:
    """Reject invalid declarations before writing any destination."""
    catalog = tmp_path / "catalog"
    manifest = _create_source(catalog)
    destination = "AGENTS.md" if spec == '"4755"' else ".agents/absent"
    manifest.write_text(
        BASE_MANIFEST + f'file_modes: {{"{destination}": {spec}}}\n', encoding="utf-8"
    )
    target = tmp_path / "target"
    target.mkdir()
    assert main(["apply", str(target), "--source-root", str(catalog), "--entry", "base"]) == 2
    assert not list(target.iterdir())


def _create_source(root: Path) -> Path:
    """Create a base and team overlay catalog and return the editable base manifest."""
    base = root / "base"
    overlay = root / "team"
    (base / ".agents").mkdir(parents=True)
    (overlay / ".agents").mkdir(parents=True)
    (base / "compose.yaml").write_text(BASE_MANIFEST, encoding="utf-8")
    (overlay / "compose.yaml").write_text(
        "schema:\n  version: 1\nname: Team\nid: team\n", encoding="utf-8"
    )
    (base / "AGENTS.md.j2").write_text(
        "{% for section in sections.values() if section is not none %}"
        "{{ section.title }}: {{ section.body }}\n"
        "{% endfor %}",
        encoding="utf-8",
    )
    (base / "AGENTS.md.yaml").write_text(
        "sections:\n"
        "  shared: {title: Shared, body: Initial}\n"
        "  legacy: {title: Legacy, body: Remove this}\n",
        encoding="utf-8",
    )
    (overlay / "AGENTS.md.yaml").write_text(
        "sections:\n"
        "  shared: {body: Updated}\n"
        "  legacy: null\n"
        "  extra: {title: Extra, body: Add this}\n",
        encoding="utf-8",
    )
    (overlay / ".agents" / "example.md").write_text("Optional file\n", encoding="utf-8")
    return base / "compose.yaml"


def _snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    """Capture destination bytes and modification times to detect unexpected writes."""
    return {
        path.relative_to(root).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }


def test_cli_checks_requirements_against_other_selected_layers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report unmet requirements before writes and accept a later matching layer."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    team = source / "team" / "compose.yaml"
    team_uuid = uuid4()
    team.write_text(
        team.read_text(encoding="utf-8") + f"uuid: {team_uuid}\ntags: [{{communication: mail}}]\n",
        encoding="utf-8",
    )
    requirements = (
        "tags: [communication, {communication: mail}]\n"
        "requirements:\n"
        "  - id: team\n"
        f"  - uuid: {team_uuid}\n"
        "  - tag: communication\n"
        "    description: Mail support is needed to send updates.\n"
        "  - tag: {communication: mail}\n"
    )
    manifest.write_text(BASE_MANIFEST + requirements, encoding="utf-8")
    target = tmp_path / "project"
    target.mkdir()
    args = [str(target), "--source-root", str(source), "--entry", "base"]

    assert main(["apply", *args]) == 2
    error = capsys.readouterr().err
    assert str(manifest) in error
    assert error.count("unmet requirement") == 4
    assert "Mail support is needed to send updates." in error
    assert not list(target.iterdir())

    bypass = [*args, "--manual-requirements"]
    assert main(["plan", *bypass]) == 0
    output = capsys.readouterr()
    assert "create: AGENTS.md" in output.out
    assert "warning: unmet composition requirements" in output.err
    assert output.err.count("unmet requirement for") == 4
    assert not list(target.iterdir())
    assert main(["apply", *bypass]) == 0
    assert (target / "AGENTS.md").is_file()
    assert "Mail support is needed to send updates." in capsys.readouterr().err
    assert main(["check", *bypass]) == 0
    assert "warning: unmet composition requirements" in capsys.readouterr().err

    selection = BASE_MANIFEST + "overlays: [../team]\n"
    manifest.write_text(selection + requirements, encoding="utf-8")
    assert main(["apply", *args]) == 0
    assert (target / "AGENTS.md").is_file()

    manifest.write_text(
        selection
        + requirements.replace("  - tag: {communication: mail}", "  - tag: {other: mail}"),
        encoding="utf-8",
    )
    assert main(["check", *args]) == 2
    assert "{'other': 'mail'}" in capsys.readouterr().err

    manifest.write_text(BASE_MANIFEST + "requirements: [{uuid: invalid}]\n", encoding="utf-8")
    before = _snapshot(target)
    assert main(["apply", *bypass]) == 2
    assert _snapshot(target) == before
    assert "warning: unmet composition requirements" not in capsys.readouterr().err


def test_compose_updates_and_removes_overlay_outputs(tmp_path: Path) -> None:
    """Verify preview, reconciliation, no-op reapply, and removal through the CLI."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    target = tmp_path / "project"
    target.mkdir()
    manual = target / "manual.txt"
    manual.write_bytes(b"User content\n")
    args = [str(target), "--source-root", str(source), "--entry", "base"]

    before = _snapshot(target)
    assert main(["plan", *args]) == 0
    assert _snapshot(target) == before
    assert main(["apply", *args]) == 0
    assert (target / "AGENTS.md").read_bytes() == b"Shared: Initial\nLegacy: Remove this\n"

    manifest.write_text(BASE_MANIFEST + "overlays: [../team]\n", encoding="utf-8")
    assert main(["check", *args]) != 0
    assert main(["apply", *args]) == 0
    assert (target / "AGENTS.md").read_bytes() == b"Shared: Updated\nExtra: Add this\n"
    assert (target / ".agents" / "example.md").exists()
    assert main(["check", *args]) == 0

    applied = _snapshot(target)
    assert main(["apply", *args]) == 0
    assert _snapshot(target) == applied

    manifest.write_text(BASE_MANIFEST, encoding="utf-8")
    assert main(["apply", *args]) == 0
    assert (target / "AGENTS.md").read_bytes() == b"Shared: Initial\nLegacy: Remove this\n"
    assert not (target / ".agents" / "example.md").exists()
    assert manual.read_bytes() == b"User content\n"


def test_compose_repeated_entries_in_command_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Use one ordered composition for preview, apply, check, and overlay constraints."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    manifest.write_text(BASE_MANIFEST + "requirements: [{id: team}]\n", encoding="utf-8")
    target = tmp_path / "project"
    target.mkdir()
    args = [str(target), "--source-root", str(source)]
    forward = [*args, "--entry", "base", "--entry", "team"]
    reverse = [*args, "--entry", "team", "--entry", "base"]

    assert main(["plan", *forward]) == 0
    assert "create: AGENTS.md" in capsys.readouterr().out
    assert not list(target.iterdir())
    assert main(["check", *forward]) == 1
    assert main(["apply", *forward]) == 0
    assert (target / "AGENTS.md").read_bytes() == b"Shared: Updated\nExtra: Add this\n"
    assert main(["check", *forward]) == 0

    applied = _snapshot(target)
    assert main(["apply", *forward]) == 0
    assert _snapshot(target) == applied
    assert main(["check", *reverse]) == 1
    assert main(["apply", *reverse]) == 0
    assert (target / "AGENTS.md").read_bytes() == (
        b"Shared: Initial\nLegacy: Remove this\nExtra: Add this\n"
    )
    assert main(["check", *reverse]) == 0


def test_compose_reuses_paths_at_first_occurrence(tmp_path: Path) -> None:
    """Keep shared overlays and repeated explicit selections in their first positions."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    manifest.write_text(BASE_MANIFEST + "overlays: [../team]\n", encoding="utf-8")
    final = source / "final"
    final.mkdir()
    (final / "compose.yaml").write_text(
        "schema: {version: 1}\nname: Final\nid: final\noverlays: [../team]\n",
        encoding="utf-8",
    )
    (final / "AGENTS.md.yaml").write_text("sections: {shared: {body: Final}}\n", encoding="utf-8")
    target = tmp_path / "project"
    target.mkdir()
    args = [str(target), "--source-root", str(source), "--entry", "base", "--entry", "final"]

    assert main(["apply", *args, "--entry", "team", "--entry", "base"]) == 0
    assert (target / "AGENTS.md").read_bytes() == b"Shared: Final\nExtra: Add this\n"
    assert main(["check", *args]) == 0


def test_compose_checks_duplicate_ids_across_entries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reject two distinct selected manifests with the same ID before writing."""
    source = tmp_path / "catalog"
    _create_source(source)
    (source / "team" / "compose.yaml").write_text(BASE_MANIFEST, encoding="utf-8")
    target = tmp_path / "project"
    target.mkdir()
    args = [str(target), "--source-root", str(source), "--entry", "base", "--entry", "team"]

    assert main(["apply", *args]) == 2
    assert "duplicate composition id 'base'" in capsys.readouterr().err
    assert not list(target.iterdir())


def test_adopt_preserves_project_authored_index_and_rejects_drift(tmp_path: Path) -> None:
    """Keep surrounding instructions during adoption and protect edits inside its block."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    target = tmp_path / "project"
    target.mkdir()
    index = target / "AGENTS.md"
    project_content = b"# Project instructions\r\n\r\nKeep this text.\r\n"
    index.write_bytes(project_content)
    args = [str(target), "--source-root", str(source), "--entry", "base"]

    assert main(["apply", *args]) != 0
    assert index.read_bytes() == project_content
    assert main(["apply", *args, "--adopt-agents-md"]) == 0
    assert index.read_bytes().startswith(project_content)
    assert b"Legacy: Remove this" in index.read_bytes()

    index.write_bytes(index.read_bytes().replace(b"Keep this text.", b"User updated text."))
    manifest.write_text(BASE_MANIFEST + "overlays: [../team]\n", encoding="utf-8")
    assert main(["apply", *args]) == 0
    assert b"User updated text." in index.read_bytes()
    assert b"Legacy: Remove this" not in index.read_bytes()

    index.write_bytes(index.read_bytes().replace(b"Shared: Updated", b"Edited managed content"))
    before = _snapshot(target)
    assert main(["apply", *args]) != 0
    assert _snapshot(target) == before


def test_template_runtime_error_has_source_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report a failed template with its source path and leave the destination empty."""
    source = tmp_path / "catalog"
    target = tmp_path / "project"
    source.mkdir()
    target.mkdir()
    (source / "compose.yaml").write_text(BASE_MANIFEST, encoding="utf-8")
    (source / "AGENTS.md.j2").write_text("{{ 1 / divisor }}", encoding="utf-8")
    (source / "AGENTS.md.yaml").write_text("divisor: 0\n", encoding="utf-8")
    args = [str(target), "--source-root", str(source), "--entry", "."]

    assert main(["apply", *args]) == 2
    diagnostic = capsys.readouterr().err
    assert "AGENTS.md.j2" in diagnostic
    assert "division by zero" in diagnostic
    assert not tuple(target.iterdir())


def test_default_catalog_can_add_then_remove_the_bundled_skill(tmp_path: Path) -> None:
    """Switch built-in entries and remove the optional skill cleanly."""
    target = str(tmp_path)
    optional = ("--entry", "modules/skills")
    skill = tmp_path / ".agents/skills/project-orientation/SKILL.md"
    assert main(["apply", target, *optional]) == 0
    assert main(["check", target, *optional]) == 0
    assert skill.is_file()

    assert main(["apply", target]) == 0
    assert main(["check", target]) == 0
    assert not skill.exists()


def test_manual_conflicts_and_requirements_are_independent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Block all writes until both independently detected issues are overridden."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    team = source / "team" / "compose.yaml"
    team.write_text(
        team.read_text(encoding="utf-8") + "tags: [{communication: teams}]\n", encoding="utf-8"
    )
    manifest.write_text(
        BASE_MANIFEST
        + "overlays: [../team]\n"
        + "requirements:\n  - tag: teams\n    description: Requires an unscoped teams tag.\n"
        + "conflicts:\n"
        + "  - tag: communication\n    description: These settings can overlap.\n"
        + "  - id: team\n    description: Both layers configure the same service.\n"
        + "  - tag: {communication: mail}\n    description: This scope value is absent.\n",
        encoding="utf-8",
    )
    project = tmp_path / "project"
    project.mkdir()
    args = [str(project), "--source-root", str(source), "--entry", "base"]

    assert main(["apply", *args]) == 2
    blocked = capsys.readouterr().err
    assert "unmet requirement for tag 'teams'" in blocked
    assert blocked.count("overlay conflict for") == 2
    assert "This scope value is absent." not in blocked
    assert not list(project.iterdir())

    assert main(["apply", *args, "--manual-conflicts"]) == 2
    capsys.readouterr()
    assert not list(project.iterdir())
    assert main(["apply", *args, "--manual-requirements"]) == 2
    capsys.readouterr()
    assert not list(project.iterdir())

    flags = ["--manual-conflicts", "--manual-requirements"]
    assert main(["apply", *args, *flags]) == 0
    warnings = capsys.readouterr().err
    assert "warning: unmet composition requirements" in warnings
    assert "warning: declared overlay conflicts" in warnings
    assert "Requires an unscoped teams tag." in warnings
    assert "These settings can overlap." in warnings
    assert "Both layers configure the same service." in warnings
    assert (project / "AGENTS.md").is_file()

    assert main(["check", *args, *flags]) == 0


def test_soft_constraints_warn_and_expose_state_to_templates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Use all selector outcomes in Jinja and report only triggered advisories."""
    catalog = tmp_path / "catalog"
    base = catalog / "base"
    team = catalog / "team"
    base.mkdir(parents=True)
    team.mkdir()
    (base / "compose.yaml").write_text(
        BASE_MANIFEST + "overlays: [../team]\nrequirements:\n"
        "  - {id: absent, soft: true, description: Add an optional helper.}\n"
        "  - {id: team}\nconflicts:\n"
        "  - {id: team, soft: true, description: Choose one tool.}\n"
        "  - {id: absent}\n",
        encoding="utf-8",
    )
    (team / "compose.yaml").write_text(
        "schema: {version: 1}\nname: Team\nid: team\n", encoding="utf-8"
    )
    (base / "AGENTS.md.j2").write_text(
        "{% for result in dotlayers.requirements + dotlayers.conflicts %}"
        "{{ result.layer_id }} {{ result.id }} {{ result.matched }} "
        "{{ result.satisfied }} {{ result.soft }}\n{% endfor %}",
        encoding="utf-8",
    )
    target = tmp_path / "project"
    target.mkdir()
    assert main(["apply", str(target), "--source-root", str(catalog), "--entry", "base"]) == 0
    assert (target / "AGENTS.md").read_text(encoding="utf-8") == (
        "base absent False False True\nbase team True True False\n"
        "base team True False True\nbase absent False True False\n"
    )
    assert capsys.readouterr().err.splitlines() == [
        "dotlayers: warning: Add an optional helper.",
        "dotlayers: warning: Choose one tool.",
    ]


def test_nested_boolean_constraints_preserve_child_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Evaluate sibling alternatives and conjunctions before applying or advising."""
    source = tmp_path / "catalog"
    manifest = _create_source(source)
    manifest.write_text(
        BASE_MANIFEST + """overlays: [../team]
requirements:
  - and:
      - id: team
      - or: [{id: absent}, {id: team}]
  - or: [{id: absent, soft: true}, {id: also-absent}]
    description: Choose a supported tool.
conflicts:
  - and: [{id: team}, {id: absent}]
  - or:
      - id: absent
      - and: [{id: team}, {id: team}]
    soft: true
    description: Review duplicate settings.
""",
        encoding="utf-8",
    )
    (source / "base" / "AGENTS.md.j2").write_text(
        "{% set r = dotlayers.requirements %}{% set c = dotlayers.conflicts %}"
        "{{ r[0].satisfied }} {{ r[0]['and'][1]['or'][0].matched }} "
        "{{ r[0]['and'][1]['or'][1].matched }} {{ r[1].satisfied }}\n"
        "{{ c[0].matched }} {{ c[1].matched }} {{ c[1]['or'][1]['and'][0].matched }}\n",
        encoding="utf-8",
    )
    project = tmp_path / "project"
    project.mkdir()
    args = [str(project), "--source-root", str(source), "--entry", "base"]

    assert main(["apply", *args]) == 2
    assert not list(project.iterdir())
    assert "or(id 'absent', id 'also-absent') (Choose a supported tool.)" in capsys.readouterr().err

    assert main(["apply", *args, "--manual-requirements"]) == 0
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == (
        "True False True False\nFalse True True\n"
    )
    stderr = capsys.readouterr().err
    assert "warning: Review duplicate settings." in stderr
    assert "warning: unmet composition requirements" in stderr
