"""Create or complete composition manifests while preserving author edits."""

import json
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode

from dot_agents._atomic import atomic_write
from dot_agents.composition_config import CONFIG_FILENAME, CompositionConfig, UniqueKeyLoader

_EXPECTED = """schema:
  version: 1
  kind: schema.krenzer.space/dot_agents/compose/v1
name: Coworking Team
id: coworking
uuid: 8211d3bc-6d23-4dc5-b863-07690423abc9
"""


def _validated_manifest(
    data: dict[str, object], name: str | None, layer_id: str | None
) -> CompositionConfig:
    """Validate supplied values and defaults without changing the parsed document."""
    candidate = data.copy()
    schema = candidate.setdefault("schema", {})
    if isinstance(schema, dict):
        candidate["schema"] = {"version": 1, **schema}
    for field, value in (("name", name), ("id", layer_id)):
        if value is None:
            continue
        candidate.setdefault(field, value)
    return CompositionConfig.model_validate(candidate)


def _mapping_insertion(
    source: str, node: MappingNode, additions: dict[str, object], newline: str
) -> tuple[int, str]:
    """Locate a safe insertion into a block or flow mapping."""
    if node.flow_style:
        offset = node.end_mark.index - 1
        # A nested mapping must fit inside its parent flow mapping.
        items = ", ".join(
            f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in additions.items()
        )
        previous = source[:offset].rstrip()
        prefix = ", " if node.value and not previous.endswith(",") else ""
        return offset, prefix + items

    first = node.value[0][0].start_mark
    offset = first.index - first.column
    block = yaml.safe_dump(additions, sort_keys=False, allow_unicode=True)
    return offset, "".join(" " * first.column + line + newline for line in block.splitlines())


def _complete_document(source: str, data: dict[str, object], config: CompositionConfig) -> str:
    """Insert absent identity keys and confirm the edited YAML still means the same thing."""
    identity = config.model_dump(mode="json", include={"schema_metadata", "name", "id", "uuid"})
    additions = {key: value for key, value in identity.items() if key not in data}
    schema = data.get("schema")
    schema_additions = (
        {key: value for key, value in identity["schema"].items() if key not in schema}
        if isinstance(schema, dict)
        else {}
    )
    if not additions and not schema_additions:
        return source

    root = yaml.compose(source, Loader=UniqueKeyLoader)
    newline = "\r\n" if "\r\n" in source else "\n"
    if root is None:
        block = yaml.safe_dump(additions, sort_keys=False, allow_unicode=True)
        separator = newline if source and not source.endswith(("\r", "\n")) else ""
        return source + separator + block.replace("\n", newline)
    if not isinstance(root, MappingNode):
        raise ValueError("expected a YAML mapping")
    insertions = []
    if additions:
        insertions.append(_mapping_insertion(source, root, additions, newline))
    if schema_additions:
        for key, value in root.value:
            if (
                isinstance(key, ScalarNode)
                and key.value == "schema"
                and isinstance(value, MappingNode)
            ):
                insertions.append(_mapping_insertion(source, value, schema_additions, newline))
                break
    for offset, insertion in sorted(insertions, reverse=True):
        source = source[:offset] + insertion + source[offset:]
    if CompositionConfig.model_validate(_parse_manifest(source)) != config:
        raise ValueError("could not insert missing fields without changing existing values")
    return source


def _parse_manifest(source: str) -> dict[str, object]:
    """Read one YAML mapping using the same strict key handling as composition."""
    data = yaml.load(source, Loader=UniqueKeyLoader)  # nosec B506 - UniqueKeyLoader is safe.
    if not isinstance(data, dict):
        raise ValueError("expected a YAML mapping")
    return data


def scaffold_composition(
    subtree: Path, *, name: str | None = None, layer_id: str | None = None
) -> Path:
    """Create or complete a manifest, persisting a UUID4 if it is absent.

    :param subtree: Directory containing the manifest. Created if necessary.
    :param name: Display name to use when the manifest does not specify one.
    :param layer_id: Human-readable ID to use when the manifest omits it.
    :returns: Path to the scaffolded manifest.
    :raises ValueError: If the input is invalid or would overwrite custom values.
    :raises OSError: If the manifest cannot be read or written safely.
    """
    manifest = subtree / CONFIG_FILENAME
    if manifest.is_symlink():
        raise ValueError(
            f"warning: {manifest}: cannot scaffold a symlink\nExpected manifest:\n{_EXPECTED}"
        )
    try:
        original = manifest.read_bytes()
    except FileNotFoundError:
        original = None
    try:
        if original is None:
            config = _validated_manifest({}, name, layer_id)
            document = config.model_dump(
                mode="json", include={"schema_metadata", "name", "id", "uuid"}
            )
            source = yaml.safe_dump(document, sort_keys=False, allow_unicode=True).encode("utf-8")
        else:
            bom = b"\xef\xbb\xbf" if original.startswith(b"\xef\xbb\xbf") else b""
            existing = original.decode("utf-8-sig")
            root = yaml.compose(existing, Loader=UniqueKeyLoader)
            data = {} if root is None else _parse_manifest(existing)
            config = _validated_manifest(data, name, layer_id)
            source = bom + _complete_document(existing, data, config).encode("utf-8")
    except (ValueError, yaml.YAMLError) as error:
        raise ValueError(
            f"warning: {manifest}: {error}\nExpected manifest:\n{_EXPECTED}"
        ) from error

    if source != original:
        subtree.mkdir(parents=True, exist_ok=True)
        if original is not None and manifest.read_bytes() != original:
            raise ValueError(f"warning: {manifest}: manifest changed during scaffolding")
        atomic_write(manifest, source, creating=original is None)
    return manifest
