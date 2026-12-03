"""Regression cases for composition manifests and overlay context."""

from pathlib import Path
from uuid import uuid4

import pytest

from dot_agents.composition_config import CompositionConfig, Tag, load_composition_config
from dot_agents.composition_render import render_composition


def _manifest(identity: str) -> str:
    """Return a minimally valid composition manifest for a test layer."""
    return f"schema:\n  version: 1\nname: {identity}\nid: {identity}\n"


@pytest.mark.parametrize(
    "document",
    [
        "version: 1\n",
        "schema: {}\n",
        "schema:\n  version: true\n",
        "schema:\n  version: 2\n",
        "schema:\n  version: 1\n  kind: schema.krenzer.space/dot_agents/other/v1\n",
        "schema:\n  version: 1\n  version: 1\n",
        "schema:\n  version: 1\noverlays: [../team, ../team/.]\n",
        "schema:\n  version: 1\noverlays: [/outside]\n",
        "schema:\n  version: 1\nunknown: true\n",
    ],
)
def test_manifest_rejects_invalid_input(tmp_path: Path, document: str) -> None:
    """Reject invalid schema and overlay cases with a manifest-path diagnostic."""
    manifest = tmp_path / "compose.yaml"
    manifest.write_text("name: Example\nid: example\n" + document, encoding="utf-8")

    with pytest.raises(ValueError, match="compose.yaml"):
        load_composition_config(tmp_path)


def test_manifest_defaults_kind_and_serializes_schema_key(tmp_path: Path) -> None:
    """Default the fixed kind and serialize the documented top-level schema key."""
    (tmp_path / "compose.yaml").write_text(_manifest("example"), encoding="utf-8")

    config = load_composition_config(tmp_path)
    expected = {
        "schema": {"version": 1, "kind": "schema.krenzer.space/dot_agents/compose/v1"},
        "name": "example",
        "id": "example",
        "uuid": config.uuid,
        "tags": [],
        "overlays": [],
        "requirements": [],
        "conflicts": [],
    }
    assert config.model_dump() == expected
    assert CompositionConfig.model_validate(expected) == config


def test_manifest_round_trips_uuid_and_both_tag_forms(tmp_path: Path) -> None:
    """Generate independent UUID4 identities and preserve compact tag forms on dump."""
    manifest = tmp_path / "compose.yaml"
    manifest.write_text(
        _manifest("coworking") + "tags:\n  - onboarding\n  - communication: mail\n",
        encoding="utf-8",
    )
    config = load_composition_config(tmp_path)
    assert config.uuid.version == 4
    assert load_composition_config(tmp_path).uuid != config.uuid
    assert all(isinstance(tag, Tag) for tag in config.tags)
    assert [tag.is_scoped for tag in config.tags] == [False, True]
    serialized = config.model_dump(mode="json")
    assert serialized["uuid"] == str(config.uuid)
    assert serialized["tags"] == ["onboarding", {"communication": "mail"}]
    assert CompositionConfig.model_validate(serialized) == config


@pytest.mark.parametrize(
    "fields",
    [
        {"id": " "},
        {"name": ""},
        {"uuid": "not-a-uuid"},
        {"uuid": "00000000-0000-1000-8000-000000000000"},
        {"tags": [42]},
        {"tags": [""]},
        {"tags": [{}]},
        {"tags": [{"": "mail"}]},
        {"tags": [{"communication": 42}]},
        {"tags": [{"communication": "mail", "other": "value"}]},
    ],
)
def test_manifest_rejects_invalid_identity_and_tags(fields: dict[str, object]) -> None:
    """Reject invalid names, identifiers, UUID versions, and tag shapes."""
    valid = {"schema": {"version": 1}, "name": "Coworking Team", "id": "coworking"}
    with pytest.raises(ValueError):
        CompositionConfig.model_validate(valid | fields)


@pytest.mark.parametrize(
    "selector",
    [
        {},
        {"id": "base", "tag": "mail"},
        {"uuid": "invalid"},
        {"tag": {"a": "b", "c": "d"}},
        {"and": []},
        {"or": {}},
        {"and": [{"id": "base"}], "or": [{"id": "team"}]},
        {"or": [{"id": "base", "and": [{"id": "team"}]}]},
    ],
)
def test_manifest_requires_one_valid_requirement_selector(selector: dict[str, object]) -> None:
    """Reject missing, ambiguous, and invalid selectors even with a description."""
    with pytest.raises(ValueError, match="requirements"):
        CompositionConfig.model_validate(
            {
                "schema": {"version": 1},
                "name": "Example",
                "id": "example",
                "requirements": [{"description": "A reason"} | selector],
            }
        )


@pytest.mark.parametrize("same_uuid", [False, True])
def test_duplicate_ids_report_manifest_paths_and_uuids(tmp_path: Path, same_uuid: bool) -> None:
    """Report competing manifests even when one is a copy of the other."""
    base = tmp_path / "base"
    overlay = tmp_path / "overlay"
    base.mkdir()
    overlay.mkdir()
    first = uuid4()
    second = first if same_uuid else uuid4()
    (base / "compose.yaml").write_text(
        _manifest("example") + f"uuid: {first}\noverlays: [../overlay]\n", encoding="utf-8"
    )
    (overlay / "compose.yaml").write_text(
        _manifest("example") + f"uuid: {second}\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="duplicate composition id 'example'") as error:
        render_composition(tmp_path, base)
    assert f"{base / 'compose.yaml'} ({first})" in str(error.value)
    assert f"{overlay / 'compose.yaml'} ({second})" in str(error.value)


def test_nested_layers_contribute_context_to_the_winning_template(tmp_path: Path) -> None:
    """Supply context from every visited layer to the last matching template."""
    base, team, policy = (tmp_path / name for name in ("base", "team", "policy"))
    for subtree in (base, team, policy):
        subtree.mkdir()
        (subtree / "compose.yaml").write_text(_manifest(subtree.name), encoding="utf-8")

    (base / "compose.yaml").write_text(
        _manifest("base") + "overlays: [../team]\n", encoding="utf-8"
    )
    (team / "compose.yaml").write_text(
        _manifest("team") + "overlays: [../policy]\n", encoding="utf-8"
    )
    (base / "AGENTS.md.j2").write_text("base template", encoding="utf-8")
    (team / "AGENTS.md.jinja2").write_text(
        "{{ instructions.title }}: {{ instructions.body }}\n", encoding="utf-8"
    )
    (base / "AGENTS.md.yaml").write_text(
        "instructions: {title: Review, body: Initial}\n", encoding="utf-8"
    )
    (team / "AGENTS.md.yml").write_text("instructions: {body: Team}\n", encoding="utf-8")
    (policy / "AGENTS.md.yaml").write_text("instructions: {body: Policy}\n", encoding="utf-8")

    assert render_composition(tmp_path, Path("base")) == {"AGENTS.md": b"Review: Policy\n"}


def test_unmatched_context_is_rejected_without_becoming_payload(tmp_path: Path) -> None:
    """Reject an orphaned root instruction sidecar before rendering."""
    (tmp_path / "compose.yaml").write_text(_manifest("example"), encoding="utf-8")
    (tmp_path / "AGENTS.md.yaml").write_text("title: Orphan\n", encoding="utf-8")

    with pytest.raises(ValueError, match="orphaned context for AGENTS.md"):
        render_composition(tmp_path, tmp_path)


def test_yaml_context_matches_only_an_actual_template(tmp_path: Path) -> None:
    """Keep unmatched YAML as payload and allow named YAML outputs alongside sidecars."""
    (tmp_path / "compose.yaml").write_text(_manifest("example"), encoding="utf-8")
    tree = tmp_path / ".agents"
    tree.mkdir()
    sources = {
        "config.prod.yaml": b"- keep\r\n- exact bytes\r\n",
        "note.md.j2": b"{{ title }}\n",
        "note.md.yaml": b"title: Markdown\n",
        "note.md.yaml.j2": b"title: {{ title }}\n",
        "note.md.yaml.yaml": b"title: YAML\n",
    }
    for name, content in sources.items():
        (tree / name).write_bytes(content)

    assert render_composition(tmp_path, tmp_path) == {
        ".agents/config.prod.yaml": sources["config.prod.yaml"],
        ".agents/note.md": b"Markdown\n",
        ".agents/note.md.yaml": b"title: YAML\n",
    }


def test_overlay_cycle_fails_before_rendering(tmp_path: Path) -> None:
    """Reject cyclic overlay references during catalog traversal."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    for subtree, overlay in ((first, second), (second, first)):
        subtree.mkdir()
        (subtree / "compose.yaml").write_text(
            _manifest(subtree.name) + f"overlays: [../{overlay.name}]\n", encoding="utf-8"
        )

    with pytest.raises(ValueError, match="overlay cycle"):
        render_composition(tmp_path, first)
