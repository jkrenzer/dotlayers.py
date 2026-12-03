"""Exercise manifest scaffolding through the public command."""

from pathlib import Path

import pytest

from dot_agents.cli import main
from dot_agents.composition_config import load_composition_config


def test_scaffold_persists_unique_uuid4s(tmp_path: Path) -> None:
    """Create two layers whose manifest UUIDs are distinct and stable across loads."""
    team = tmp_path / "catalog" / "team"
    base = tmp_path / "catalog" / "base"
    assert main(["scaffold", str(team), "--name", "Coworking Team", "--id", "coworking"]) == 0
    assert main(["scaffold", str(base), "--name", "Base", "--id", "base"]) == 0

    team_config = load_composition_config(team)
    base_config = load_composition_config(base)
    assert team_config.name == "Coworking Team"
    assert team_config.id == "coworking"
    assert team_config.uuid.version == base_config.uuid.version == 4
    assert team_config.uuid != base_config.uuid
    assert load_composition_config(team).uuid == team_config.uuid
    assert str(team_config.uuid) in (team / "compose.yaml").read_text(encoding="utf-8")


def test_scaffold_preserves_an_existing_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report an occupied manifest path without modifying its bytes."""
    existing = tmp_path / "compose.yaml"
    raw = b"schema: {version: 2}\r\nname: Base # customized\r\nid: base\r\n"
    existing.write_bytes(raw)

    assert main(["scaffold", str(tmp_path)]) == 2
    assert existing.read_bytes() == raw
    assert list(tmp_path.iterdir()) == [existing]
    diagnostics = capsys.readouterr().err
    assert "warning:" in diagnostics
    assert "Expected manifest:" in diagnostics


def test_scaffold_validates_before_creating_directories(tmp_path: Path) -> None:
    """Reject a blank display name before creating the requested subtree."""
    subtree = tmp_path / "missing"
    assert main(["scaffold", str(subtree), "--name", " ", "--id", "base"]) == 2
    assert not subtree.exists()


def test_scaffold_fills_missing_fields_and_keeps_bytes_on_repeat(tmp_path: Path) -> None:
    """Complete a flow schema without rewriting comments, tags, or line endings."""
    manifest = tmp_path / "compose.yaml"
    original = (
        b"# team notes\r\nschema: {version: 1} # schema comment\r\n"
        b"name: Coworking Team # display name\r\nid: coworking\r\n"
        b"tags: [team, {communication: mail}]\r\n"
    )
    manifest.write_bytes(original)

    assert main(["scaffold", str(tmp_path)]) == 0
    config = load_composition_config(tmp_path)
    assert config.uuid.version == 4
    assert config.tags[1].is_scoped
    completed = manifest.read_bytes()
    assert b"# team notes\r\n" in completed
    assert b"name: Coworking Team # display name\r\n" in completed
    assert b"# schema comment\r\n" in completed
    assert b"tags: [team, {communication: mail}]\r\n" in completed
    assert main(["scaffold", str(tmp_path)]) == 0
    assert manifest.read_bytes() == completed
    assert load_composition_config(tmp_path).uuid == config.uuid


def test_scaffold_fills_a_missing_nested_version(tmp_path: Path) -> None:
    """Insert the version into an existing block schema and retain its kind."""
    manifest = tmp_path / "compose.yaml"
    manifest.write_text(
        "schema:\n  kind: schema.krenzer.space/dot_agents/compose/v1 # keep\n"
        "name: Base\nid: base\nuuid: 8211d3bc-6d23-4dc5-b863-07690423abc9\n",
        encoding="utf-8",
    )

    assert main(["scaffold", str(tmp_path)]) == 0
    assert "  version: 1\n" in manifest.read_text(encoding="utf-8")
    assert "compose/v1 # keep" in manifest.read_text(encoding="utf-8")
    assert str(load_composition_config(tmp_path).uuid) == "8211d3bc-6d23-4dc5-b863-07690423abc9"


def test_scaffold_fills_defaults_around_custom_identity(tmp_path: Path) -> None:
    """Complete the manifest while keeping an existing valid display name."""
    manifest = tmp_path / "compose.yaml"
    original = b"name: Custom Team # keep\nid: team\n"
    manifest.write_bytes(original)

    assert main(["scaffold", str(tmp_path), "--name", "Other"]) == 0
    assert original in manifest.read_bytes()
    assert load_composition_config(tmp_path).name == "Custom Team"
    assert load_composition_config(tmp_path).uuid.version == 4


def test_scaffold_preserves_existing_comments_in_empty_manifest(tmp_path: Path) -> None:
    """Append identity fields to a comment-only manifest."""
    manifest = tmp_path / "compose.yaml"
    manifest.write_bytes(b"# Keep this")

    assert main(["scaffold", str(tmp_path), "--name", "Base", "--id", "base"]) == 0
    assert manifest.read_bytes().startswith(b"# Keep this\n")
    assert load_composition_config(tmp_path).uuid.version == 4
