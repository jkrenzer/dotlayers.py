"""Load and validate the ``compose.yaml`` manifest at the root of each template layer."""

from __future__ import annotations

import posixpath
from pathlib import Path, PureWindowsPath
from typing import Annotated, Literal
from uuid import uuid4

import yaml
from pydantic import (
    UUID4,
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
    field_validator,
)
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode

CONFIG_FILENAME = "compose.yaml"
NonBlank = Annotated[str, StringConstraints(pattern=r"\S")]
ScopedTag = Annotated[dict[NonBlank, NonBlank], Field(min_length=1, max_length=1)]
FileMode = Annotated[str, StringConstraints(pattern=r"^0?[4567][0-7]{2}$")]


class UniqueKeyLoader(yaml.SafeLoader):
    """Read safe YAML while requiring unique string keys in every mapping."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[object, object]:
        """Construct a mapping after resolving YAML merge keys.

        :param node: YAML mapping node to construct.
        :param deep: Whether to fully construct nested values immediately.
        :returns: The resulting mapping.
        :raises ConstructorError: If a key is repeated or is not a string.
        """
        self.flatten_mapping(node)
        mapping: dict[object, object] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in mapping:
                raise ConstructorError(
                    "while constructing a mapping",
                    node.start_mark,
                    f"expected a unique string key, got {key!r}",
                    key_node.start_mark,
                )
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


class CompositionSchema(BaseModel):
    """Identify a composition manifest with integer version 1 and the fixed kind identifier.

    The literal kind defaults to the composition identifier when omitted.
    """

    model_config = ConfigDict(extra="forbid", strict=True)

    version: Literal[1]
    kind: Literal["schema.krenzer.space/dotlayers/compose/v1"] = (
        "schema.krenzer.space/dotlayers/compose/v1"
    )

    @field_validator("version", mode="before")
    @classmethod
    def validate_version(cls, value: object) -> object:
        # Literal[1] also compares equal to True and 1.0 in Python.
        """Require an actual integer before literal validation, rejecting booleans and floats."""
        if type(value) is not int:
            raise ValueError("version must be the integer 1")
        return value


class Tag(RootModel[NonBlank | ScopedTag]):
    """Represent a named tag or a one-entry mapping from scope to tag name.

    Validate and serialize each tag in its original YAML shape.
    """

    model_config = ConfigDict(strict=True)

    @property
    def is_scoped(self) -> bool:
        """Return whether the tag specifies a scope."""
        return isinstance(self.root, dict)

    def matches(self, candidate: Tag) -> bool:
        """Match a candidate tag, allowing a simple tag to match a scoped tag by scope."""
        if isinstance(self.root, str) and isinstance(candidate.root, dict):
            return self.root in candidate.root
        return self.root == candidate.root


class _Requirement(BaseModel):
    """Carry an optional rationale for a requirement or conflict."""

    model_config = ConfigDict(extra="forbid", strict=True, serialize_by_alias=True)

    description: str | None = None
    soft: bool = False


class UUIDRequirement(_Requirement):
    """Require another selected overlay with the given UUID4."""

    uuid: UUID4 = Field(strict=False)


class IDRequirement(_Requirement):
    """Require another selected overlay with the given manifest ID."""

    id: NonBlank


class TagRequirement(_Requirement):
    """Require another selected overlay that declares a matching tag."""

    tag: Tag


class AndRequirement(_Requirement):
    """Match when every child selector matches another selected layer."""

    all_of: list[Constraint] = Field(alias="and", min_length=1)


class OrRequirement(_Requirement):
    """Match when any child selector matches another selected layer."""

    any_of: list[Constraint] = Field(alias="or", min_length=1)


type Constraint = UUIDRequirement | IDRequirement | TagRequirement | AndRequirement | OrRequirement


class CompositionConfig(BaseModel):
    """Identify a composition and declare its ordered overlay references.

    Local references use POSIX syntax and resolve from the declaring subtree.
    Save the generated UUID in the manifest to keep its identity across reads.
    """

    model_config = ConfigDict(extra="forbid", strict=True, serialize_by_alias=True)

    schema_metadata: CompositionSchema = Field(alias="schema")
    name: NonBlank
    id: NonBlank
    uuid: UUID4 = Field(default_factory=uuid4, strict=False)
    tags: list[Tag] = Field(default_factory=list)
    overlays: list[str] = Field(default_factory=list)
    requirements: list[Constraint] = Field(default_factory=list)

    conflicts: list[Constraint] = Field(default_factory=list)
    file_modes: dict[NonBlank, FileMode] = Field(
        default_factory=dict, exclude_if=lambda modes: not modes
    )

    @field_validator("overlays")
    @classmethod
    def validate_overlays(cls, values: list[str]) -> list[str]:
        """Validate overlay references while preserving their spelling and order.

        :raises ValueError: If a reference is invalid, self-referential, or
            duplicates another normalized reference.
        """
        seen: set[str] = set()
        for value in values:
            if value.startswith(
                ("http://", "https://", "git+http://", "git+https://", "git+ssh://", "builtin:")
            ):
                if value in seen:
                    raise ValueError(f"duplicate overlay source: {value!r}")
                seen.add(value)
                continue
            if (
                not value.strip()
                or value.startswith("/")
                or "\\" in value
                or "\x00" in value
                or PureWindowsPath(value).drive
            ):
                raise ValueError(f"overlay must be a nonempty relative POSIX path: {value!r}")
            normalized = posixpath.normpath(value)
            if normalized == ".":
                raise ValueError(f"overlay cannot refer to its own subtree: {value!r}")
            if normalized in seen:
                raise ValueError(f"duplicate overlay path: {value!r}")
            seen.add(normalized)
        return values


def load_composition_config(subtree: Path) -> CompositionConfig:
    """Read and validate the manifest at the top of a template subtree.

    :param subtree: Directory containing ``compose.yaml``.
    :returns: The validated manifest, including defaults.
    :raises ValueError: If reading, parsing, or validation fails. The error
        includes the manifest path.
    """
    source = subtree / CONFIG_FILENAME
    try:
        # UniqueKeyLoader extends SafeLoader to reject duplicate mapping keys.
        document = yaml.load(  # nosec B506
            source.read_text(encoding="utf-8"), Loader=UniqueKeyLoader
        )
        if not isinstance(document, dict):
            raise ValueError("expected a single YAML mapping")
        return CompositionConfig.model_validate(document)
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{source}: {error}") from error
