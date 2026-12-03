"""Load repository-level dotlayers settings."""

import stat
from pathlib import Path, PureWindowsPath
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from dotlayers.composition_config import CompositionConfig, NonBlank, UniqueKeyLoader

PROJECT_CONFIG = "dotlayers.yaml"


def relative_path(value: str) -> str:
    """Validate a relative POSIX path contained in the declaring repository."""
    if not value.strip() or Path(value).is_absolute() or PureWindowsPath(value).drive:
        raise ValueError(f"expected a relative POSIX path: {value!r}")
    if "\\" in value or "\x00" in value or ".." in value.split("/"):
        raise ValueError(f"expected a contained POSIX path: {value!r}")
    return value


class ProjectSchema(BaseModel):
    """Identify version one of the project configuration format."""

    model_config = ConfigDict(extra="forbid", strict=True)
    version: StrictInt
    kind: Literal["schema.krenzer.space/dotlayers/config/v1"]

    @field_validator("version")
    @classmethod
    def validate_version(cls, value: int) -> int:
        """Reject unknown versions."""
        if value != 1:
            raise ValueError("version must be 1")
        return value


class CatalogConfig(BaseModel):
    """Configure the overlay roots published by this repository."""

    model_config = ConfigDict(extra="forbid", strict=True)
    roots: list[NonBlank] = Field(default_factory=list)

    @field_validator("roots")
    @classmethod
    def validate_roots(cls, values: list[str]) -> list[str]:
        """Keep catalog roots inside the repository."""
        return [relative_path(value) for value in values]


class ProjectConfig(BaseModel):
    """Describe upstreams, local discovery roots, and the default composition."""

    model_config = ConfigDict(extra="forbid", strict=True)
    schema_metadata: ProjectSchema = Field(alias="schema")
    sources: dict[NonBlank, NonBlank] = Field(default_factory=dict)
    catalog: CatalogConfig | None = None
    compose: str | CompositionConfig | None = None

    @field_validator("compose", mode="before")
    @classmethod
    def parse_compose(cls, value: object) -> object:
        """Validate inline compositions with the ordinary manifest model."""
        if isinstance(value, dict):
            if "schema" in value:
                raise ValueError("inline compose inherits its schema")
            return CompositionConfig.model_validate({"schema": {"version": 1}, **value})
        if isinstance(value, str):
            relative_path(value)
            if Path(value).name != "compose.yaml":
                raise ValueError("compose must point to a compose.yaml file")
        return value


def load_project_config(root: Path) -> ProjectConfig | None:
    """Read the repository config if present and report its path on errors."""
    path = root / PROJECT_CONFIG
    try:
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(mode):
            raise ValueError("expected a regular file")
        return ProjectConfig.model_validate(
            yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)  # nosec B506
        )
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{path}: {error}") from error
