"""Journal each destination mutation so ownership can be recovered after interruption."""

from __future__ import annotations

import base64
import re
from hashlib import sha256
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from dotlayers._atomic import atomic_write


def digest(content: bytes | None) -> str | None:
    """Return a SHA-256 hexadecimal digest, preserving ``None`` for an absent file."""
    return None if content is None else sha256(content).hexdigest()


def read_optional(path: Path) -> bytes | None:
    """Read a file's bytes, returning ``None`` if it has disappeared."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


class PendingMutation(BaseModel):
    """Record one pending write or removal using file digests and the resulting state bytes.

    Use :meth:`prepare` to construct the record before modifying the project.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    path: str
    original: str | None
    result: str | None
    original_state: str | None
    result_state: str

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        """Validate the digests, ensure a real content transition, and decode the recorded state."""
        for value in (self.original, self.result, self.original_state):
            if value is not None and re.fullmatch("[0-9a-f]{64}", value) is None:
                raise ValueError("invalid SHA-256 digest")
        if self.original == self.result:
            raise ValueError("pending file mutation has no effect")
        self.state_bytes()
        return self

    @classmethod
    def prepare(
        cls,
        path: str,
        original: bytes | None,
        result: bytes | None,
        original_state: bytes | None,
        result_state: bytes,
    ) -> Self:
        """Build a journal record from the current and planned bytes.

        :param path: Project-relative path being changed.
        :param original: Original destination bytes, or ``None`` for creation.
        :param result: Resulting bytes, or ``None`` for deletion.
        :param original_state: Existing ownership state bytes, if present.
        :param result_state: Ownership state to publish after the change.
        :returns: A validated pending mutation.
        """
        return cls(
            path=path,
            original=digest(original),
            result=digest(result),
            original_state=digest(original_state),
            result_state=base64.b64encode(result_state).decode("ascii"),
        )

    def state_bytes(self) -> bytes:
        """Decode the ownership state bytes to publish after the destination mutation."""
        return base64.b64decode(self.result_state, validate=True)

    def record(self, journal: Path) -> None:
        """Write this record before the destination mutation.

        :param journal: Recovery journal path to create exclusively.
        :raises FileExistsError: If a pending record already exists.
        """
        atomic_write(journal, self.model_dump_json().encode("utf-8"), creating=True)


def recover_pending(
    pending: PendingMutation, journal: Path, destination: Path, state: Path
) -> None:
    """Resolve a journal by comparing the live destination and ownership state.

    Discard the record if its mutation never started, or finalize ownership
    if the resulting bytes are already present.

    :param pending: Validated record from the journal.
    :param journal: Path to remove after successful recovery.
    :param destination: Validated path to the affected output.
    :param state: Validated path to the ownership state.
    :raises ValueError: If live bytes match neither recoverable state.
    :raises OSError: If reading, updating, or removing a file fails.
    """
    current = digest(read_optional(destination))
    current_state = digest(read_optional(state))
    if current == pending.original and current_state == pending.original_state:
        journal.unlink()
        return

    next_state = pending.state_bytes()
    if current != pending.result or current_state not in {
        pending.original_state,
        digest(next_state),
    }:
        raise ValueError(f"{pending.path}: interrupted apply conflicts with current project files")
    if current_state != digest(next_state):
        atomic_write(state, next_state, creating=current_state is None)
    journal.unlink()
