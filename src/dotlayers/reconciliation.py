"""Build read-only reconciliation plans from desired bytes and recorded ownership."""

import json
import ntpath
import os
import re
import stat
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal, cast

STATE_FILE = ".agents/.dotlayers-state.json"
LOCK_FILE = ".agents/.dotlayers.lock"
PENDING_FILE = ".agents/.dotlayers-pending.json"
_RESERVED = {STATE_FILE, LOCK_FILE, PENDING_FILE}
_ROOT_FILE = "AGENTS.md"
_START = b"<!-- dotlayers:begin -->"
_END = b"<!-- dotlayers:end -->"
_BLOCK = re.compile(rb"^" + _START + rb"\r?\n.*?^" + _END + rb"\r?\n", re.M | re.S)
Action = Literal["create", "update", "remove", "conflict", "forget", "adopt"]


@dataclass(frozen=True)
class Ownership:
    """Fingerprint an owned file or an adopted block.

    For blocks, the digest includes the separator inserted before the block.
    """

    kind: Literal["file", "block"]
    digest: str
    separator: str = ""


@dataclass(frozen=True)
class Change:
    """Record one proposed operation and the bytes it was planned against.

    An absent owner means the operation leaves no ownership record.
    """

    path: str
    action: Action
    previous: bytes | None
    content: bytes | None
    owner: Ownership | None = None
    reason: str = ""


@dataclass(frozen=True)
class Plan:
    """Group ordered operations with the original ownership snapshot and raw state bytes."""

    root: Path
    changes: tuple[Change, ...]
    owners: dict[str, Ownership]
    original_state: bytes | None


def _is_link(info: os.stat_result) -> bool:
    """Identify symlinks and Windows reparse points from metadata."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _check_directory(path: Path) -> None:
    """Require a directory that does not resolve through a link or junction."""
    info = path.lstat()
    if _is_link(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"{path}: expected a directory without symlinks or junctions")


def project_root(target: Path) -> Path:
    """Return the normalized absolute path to a validated project directory.

    :param target: Existing project directory to check along with its ancestors.
    :raises ValueError: If the directory is missing or a path component is unsuitable.
    """
    absolute = target.absolute()
    try:
        for path in (*reversed(absolute.parents), absolute):
            _check_directory(path)
    except FileNotFoundError as exc:
        raise ValueError(f"{target}: project directory does not exist") from exc
    return Path(os.path.normpath(absolute))


def _alias(name: str) -> str:
    """Normalize a filename for portable collision checks."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name.rstrip(" .")).casefold())


def _parts(relative: str) -> list[str]:
    """Split a POSIX target path and reject malformed or reserved components."""
    parts = relative.split("/")
    if relative != _ROOT_FILE and (len(parts) < 2 or parts[0] != ".agents"):
        raise ValueError(f"{relative!r}: expected AGENTS.md or a path inside .agents")
    for part in parts:
        if not part or "\\" in part or part.endswith((".", " ")) or ntpath.isreserved(part):
            raise ValueError(f"{relative!r}: invalid destination path")
    alias = "/".join(map(_alias, parts))
    if relative not in _RESERVED and any(
        alias == reserved or alias.startswith(reserved + "/") for reserved in _RESERVED
    ):
        raise ValueError(f"{relative!r}: reserved destination path")
    return parts


def _validate_paths(paths: Iterable[str]) -> None:
    """Reject path aliases and file paths that are ancestors of other outputs."""
    files: set[tuple[str, ...]] = set()
    prefixes: dict[tuple[str, ...], tuple[str, ...]] = {}
    for path in sorted(set(paths)):
        if path in _RESERVED:
            raise ValueError(f"{path!r}: reserved destination path")
        parts = tuple(_parts(path))
        aliases = tuple(map(_alias, parts))
        files.add(aliases)
        for length in range(1, len(parts) + 1):
            alias, actual = aliases[:length], parts[:length]
            if prefixes.setdefault(alias, actual) != actual:
                raise ValueError(f"{path!r}: aliases {'/'.join(prefixes[alias])!r}")
    for path_alias in files:
        if any(path_alias[:length] in files for length in range(1, len(path_alias))):
            raise ValueError(f"{'/'.join(prefixes[path_alias])!r}: destination file is an ancestor")


def _target_file(root: Path, relative: str) -> Path | None:
    """Locate an existing regular file or return absence after validating its path."""
    parts = _parts(relative)
    path = project_root(root)
    for index, part in enumerate(parts):
        names = {entry.name for entry in path.iterdir()}
        for name in sorted(names):
            if name != part and _alias(name) == _alias(part):
                raise ValueError(f"{path / part}: aliases existing destination {name!r}")
        path = path / part
        try:
            info = path.lstat()
            if part not in names:
                raise ValueError(f"{path}: resolved under a different destination name")
            if index < len(parts) - 1:
                _check_directory(path)
                continue
            if _is_link(info) or not stat.S_ISREG(info.st_mode):
                raise ValueError(f"{path}: expected a regular file without symlinks or junctions")
            return path
        except FileNotFoundError:
            return None
    raise AssertionError("validated paths have at least one component")


def read_target(root: Path, relative: str) -> bytes | None:
    """Read a regular destination file without accepting link or path aliases.

    :param root: Project directory.
    :param relative: POSIX-relative destination path.
    :returns: The file bytes, or ``None`` if the path is absent.
    :raises ValueError: If the path or existing file is unsuitable.
    """
    path = _target_file(root, relative)
    return None if path is None else path.read_bytes()


def encode_state(owners: Mapping[str, Ownership]) -> bytes:
    """Serialize ownership deterministically for stable writes and digest checks.

    :param owners: Project-relative paths mapped to ownership records.
    :returns: UTF-8 JSON containing the versioned state.
    """
    value = {"version": 1, "owners": {path: asdict(owner) for path, owner in owners.items()}}
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Build a JSON object, rejecting duplicate keys before state validation."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate state key {key!r}")
        result[key] = value
    return result


def parse_state(raw: bytes | None) -> dict[str, Ownership]:
    """Validate on-disk ownership state before trusting recorded paths or digests.

    :param raw: Stored JSON bytes, or ``None`` for an uninitialized project.
    :returns: Ownership records keyed by their project-relative paths.
    :raises ValueError: If the state format, records, or paths are invalid.
    """
    if raw is None:
        return {}
    try:
        state = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
        if (
            not isinstance(state, dict)
            or set(state) != {"version", "owners"}
            or type(state["version"]) is not int
            or state["version"] != 1
            or not isinstance(state["owners"], dict)
        ):
            raise ValueError("expected version 1 ownership records")
        owners: dict[str, Ownership] = {}
        for path, record in state["owners"].items():
            if not isinstance(record, dict) or set(record) != {"kind", "digest", "separator"}:
                raise ValueError(f"{path!r}: invalid ownership record")
            kind, digest, separator = record["kind"], record["digest"], record["separator"]
            if (
                kind not in ("file", "block")
                or not isinstance(digest, str)
                or re.fullmatch("[0-9a-f]{64}", digest) is None
                or separator not in ("", "\n", "\r\n")
                or (kind == "file" and separator != "")
                or (kind == "block" and path != _ROOT_FILE)
            ):
                raise ValueError(f"{path!r}: invalid ownership record")
            owners[path] = Ownership(cast(Literal["file", "block"], kind), digest, separator)
        _validate_paths(owners)
    except ValueError as exc:
        raise ValueError(f"{STATE_FILE}: {exc}") from exc
    return owners


def _managed_block(content: bytes, line_ending: bytes) -> bytes:
    """Wrap rendered instructions in managed markers and reject embedded markers."""
    if _START in content or _END in content:
        raise ValueError("AGENTS.md: desired content contains a managed block marker")
    if content and not content.endswith(b"\n"):
        content += line_ending
    return _START + line_ending + content + _END + line_ending


def _conflict(path: str, previous: bytes, reason: str) -> Change:
    """Represent a plan conflict without proposing replacement bytes."""
    return Change(path, "conflict", previous, None, reason=reason)


def _owned_block(previous: bytes, desired: bytes | None, owner: Ownership) -> Change | None:
    """Plan an update or removal after verifying the exact adopted block digest."""
    match = _BLOCK.search(previous)
    separator = owner.separator.encode("ascii")
    if match is None or previous.count(_START) != 1 or previous.count(_END) != 1:
        return _conflict(_ROOT_FILE, previous, "managed block markers are missing or ambiguous")
    start = match.start() - len(separator)
    if start < 0 or sha256(previous[start : match.end()]).hexdigest() != owner.digest:
        return _conflict(_ROOT_FILE, previous, "managed block was edited")

    if desired is None:
        return Change(_ROOT_FILE, "update", previous, previous[:start] + previous[match.end() :])
    line_ending = b"\r\n" if match.group().startswith(_START + b"\r\n") else b"\n"
    block = separator + _managed_block(desired, line_ending)
    content = previous[:start] + block + previous[match.end() :]
    if content == previous:
        return None
    next_owner = Ownership("block", sha256(block).hexdigest(), owner.separator)
    return Change(_ROOT_FILE, "update", previous, content, next_owner)


def _adopt(previous: bytes, desired: bytes) -> Change:
    """Append a managed block and record any separator added to existing instructions."""
    if _START in previous or _END in previous:
        return _conflict(_ROOT_FILE, previous, "unowned managed block marker already exists")
    first_newline = previous.find(b"\n")
    line_ending = b"\r\n" if first_newline > 0 and previous[first_newline - 1] == 13 else b"\n"
    separator = line_ending if previous and not previous.endswith(b"\n") else b""
    block = separator + _managed_block(desired, line_ending)
    owner = Ownership("block", sha256(block).hexdigest(), separator.decode("ascii"))
    return Change(_ROOT_FILE, "update", previous, previous + block, owner)


def _plan_path(
    path: str,
    previous: bytes | None,
    desired: bytes | None,
    owner: Ownership | None,
    adopt_agents_md: bool,
    adopt_identical: bool,
) -> Change | None:
    """Classify one destination using its current bytes, desired bytes, and ownership."""
    if previous is None:
        if desired is None:
            return Change(path, "forget", None, None)
        return Change(path, "create", None, desired, Ownership("file", sha256(desired).hexdigest()))

    if owner is None:
        if previous == desired:
            if adopt_identical and desired is not None:
                owner = Ownership("file", sha256(desired).hexdigest())
                return Change(path, "adopt", previous, desired, owner)
            return None
        if path == _ROOT_FILE and adopt_agents_md and desired is not None:
            return _adopt(previous, desired)
        return _conflict(path, previous, "existing unowned file differs from desired content")

    if owner.kind == "block":
        return _owned_block(previous, desired, owner)

    if sha256(previous).hexdigest() != owner.digest:
        return _conflict(path, previous, "owned file was edited")
    if desired is None:
        return Change(path, "remove", previous, None)
    if desired == previous:
        return None
    return Change(path, "update", previous, desired, Ownership("file", sha256(desired).hexdigest()))


def plan_composition(
    target: Path,
    desired: Mapping[str, bytes],
    *,
    adopt_agents_md: bool = False,
    adopt_identical: bool = False,
) -> Plan:
    """Compare desired outputs with a project without changing its files.

    :param target: Existing project directory.
    :param desired: Complete desired outputs keyed by POSIX-relative paths.
    :param adopt_agents_md: Permit a managed region in an existing unowned
        ``AGENTS.md``.
    :param adopt_identical: Take ownership of byte-identical unowned outputs.
    :returns: Ordered operations, including conflicts, and original ownership.
    :raises ValueError: If paths or state are invalid, or apply must recover
        a pending mutation first.
    """
    root = project_root(target)
    original_state = read_target(root, STATE_FILE)
    owners = parse_state(original_state)
    paths = desired.keys() | owners.keys()
    _validate_paths(paths)
    _target_file(root, LOCK_FILE)
    if _target_file(root, PENDING_FILE) is not None:
        raise ValueError(f"{PENDING_FILE}: interrupted apply requires recovery with apply")

    changes = []
    for path in sorted(paths):
        change = _plan_path(
            path,
            read_target(root, path),
            desired.get(path),
            owners.get(path),
            adopt_agents_md,
            adopt_identical,
        )
        if change is None:
            continue
        changes.append(change)

    return Plan(root, tuple(changes), owners, original_state)
