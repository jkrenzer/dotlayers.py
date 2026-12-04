#!/usr/bin/env python3
"""Snapshot and restore Claude Code auto memory for one project (mirror mode).

Explicit and project-only. Nothing here runs when the overlay is selected.
Every location is named by the caller; nothing is guessed.

    H=claude_memory_recovery.py
    $H snapshot --project-id ID --source DIR --vault DIR [--apply]
    $H restore  --project-id ID --destination DIR --vault DIR [--snapshot SID] [--apply]
    $H verify   --project-id ID --vault DIR [--snapshot SID]

`snapshot` and `restore` only preview unless `--apply` is given.

- Only Markdown files (MEMORY.md and topic files) are captured. Transcripts,
  settings, credentials and anything else are skipped and reported.
- The vault is private (0700/0600). A vault readable by others is refused.
- A snapshot is named after its content checksum; repeating it changes nothing.
- Restore verifies every checksum first and refuses the whole run on a mismatch.
- Restore creates missing files only. A destination file that differs is kept and
  reported as a conflict (exit 1). Nothing is ever deleted or overwritten.
- A symlinked source or destination is refused: mirror and symlink modes are
  mutually exclusive, and symlink mode is not supported.

Exit codes: 0 done or nothing to do, 1 conflicts preserved, 2 refused or error.
Location of auto memory is documented at https://code.claude.com/docs/en/memory
(unverified against a live client).
"""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

PROJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z")
SNAPSHOT = re.compile(r"[0-9a-f]{16}\Z")
MAX_FILES = 500
MAX_BYTES = 1024 * 1024


class Refused(Exception):
    """An operation was refused before changing anything."""


def sha256(data: bytes) -> str:
    """Hash bytes."""
    return hashlib.sha256(data).hexdigest()


def atomic_write(path: Path, data: bytes, mode: int) -> None:
    """Write a file atomically with the given permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".recover-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def require_directory(path: Path, label: str) -> Path:
    """Require an existing real directory, never a symlink."""
    if path.is_symlink():
        raise Refused(f"{label} is a symlink; mirror mode does not follow symlinks: {path}")
    if not path.is_dir():
        raise Refused(f"{label} is not a directory: {path}")
    return path.resolve()


def private_vault(vault: Path, create: bool) -> Path:
    """Return the vault, creating it privately and refusing wide permissions."""
    if vault.is_symlink():
        raise Refused(f"vault is a symlink: {vault}")
    if not vault.exists():
        if not create:
            raise Refused(f"vault does not exist: {vault}")
        vault.mkdir(parents=True, mode=0o700)
    if stat.S_IMODE(vault.stat().st_mode) & 0o077:
        raise Refused(f"vault is accessible to other users, chmod 700 it: {vault}")
    return vault.resolve()


def check_separate(*places: Path) -> None:
    """Refuse locations that contain one another."""
    for one in places:
        for two in places:
            if one is not two and (one == two or one in two.parents):
                raise Refused(f"locations overlap: {one} and {two}")


def collect(source: Path) -> tuple[dict[str, bytes], list[str]]:
    """Read memory files and name what was skipped."""
    files: dict[str, bytes] = {}
    skipped: list[str] = []
    for path in sorted(source.rglob("*")):
        rel = path.relative_to(source).as_posix()
        if path.is_dir() and not path.is_symlink():
            continue
        if path.is_symlink() or not path.is_file():
            skipped.append(f"{rel} (not a regular file)")
        elif path.suffix != ".md":
            skipped.append(f"{rel} (not Markdown)")
        elif path.stat().st_size > MAX_BYTES:
            skipped.append(f"{rel} (over {MAX_BYTES} bytes)")
        else:
            files[rel] = path.read_bytes()
    if len(files) > MAX_FILES:
        raise Refused(f"more than {MAX_FILES} memory files; refusing")
    return files, skipped


def snapshot_id(sums: dict[str, str]) -> str:
    """Name a snapshot after its content."""
    text = "".join(f"{rel}\0{digest}\n" for rel, digest in sorted(sums.items()))
    return sha256(text.encode("utf-8"))[:16]


def safe_relative(rel: str) -> str:
    """Reject manifest paths that could escape a directory."""
    parts = rel.split("/")
    if not rel or rel.startswith("/") or "\\" in rel or any(p in {"", ".", ".."} for p in parts):
        raise Refused(f"unsafe path in manifest: {rel!r}")
    return rel


def project_dir(vault: Path, project_id: str) -> Path:
    """Locate the project's folder in the vault."""
    if not PROJECT.match(project_id):
        raise Refused(f"invalid project id: {project_id!r}")
    return vault / project_id


def do_snapshot(args: argparse.Namespace) -> int:
    """Capture the source into the vault."""
    source = require_directory(args.source, "source")
    vault = private_vault(args.vault, create=args.apply)
    check_separate(source, vault)
    files, skipped = collect(source)
    for item in skipped:
        print(f"skipped: {item}")
    sums = {rel: sha256(data) for rel, data in files.items()}
    sid = snapshot_id(sums)
    base = project_dir(vault, args.project_id)
    target = base / "snapshots" / sid
    exists = (target / "manifest.json").is_file()
    print(f"snapshot {sid}: {len(files)} files, {'already present' if exists else 'new'}")
    if not args.apply:
        print("preview only; pass --apply to write")
        return 0
    if not exists:
        for rel, data in files.items():
            atomic_write(target / "files" / rel, data, 0o600)
        manifest = {"version": 1, "project": args.project_id, "files": sums}
        atomic_write(
            target / "manifest.json",
            (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(),
            0o600,
        )
    latest = base / "LATEST"
    if not latest.exists() or latest.read_text(encoding="utf-8").strip() != sid:
        atomic_write(latest, f"{sid}\n".encode(), 0o600)
    return 0


def load_snapshot(
    vault: Path, project_id: str, requested: str | None
) -> tuple[str, dict[str, bytes]]:
    """Load and verify a snapshot from the vault."""
    base = project_dir(vault, project_id)
    sid = requested
    if sid is None:
        latest = base / "LATEST"
        if not latest.is_file():
            raise Refused(f"no snapshot recorded for {project_id}")
        sid = latest.read_text(encoding="utf-8").strip()
    if not SNAPSHOT.match(sid):
        raise Refused(f"invalid snapshot id: {sid!r}")
    folder = base / "snapshots" / sid
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        sums = manifest["files"]
        if (
            manifest.get("version") != 1
            or manifest["project"] != project_id
            or not isinstance(sums, dict)
        ):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused(
            f"snapshot {sid} is missing, malformed or belongs to another project"
        ) from None
    data: dict[str, bytes] = {}
    for rel, digest in sums.items():
        path = folder / "files" / safe_relative(rel)
        if path.is_symlink() or not path.is_file() or sha256(path.read_bytes()) != digest:
            raise Refused(f"snapshot {sid} failed verification at {rel}")
        data[rel] = path.read_bytes()
    if snapshot_id(sums) != sid:
        raise Refused(f"snapshot {sid} name does not match its content")
    return sid, data


def do_verify(args: argparse.Namespace) -> int:
    """Verify a snapshot without touching any destination."""
    vault = private_vault(args.vault, create=False)
    sid, data = load_snapshot(vault, args.project_id, args.snapshot)
    print(f"verified {sid}: {len(data)} files")
    return 0


def do_restore(args: argparse.Namespace) -> int:
    """Restore missing files from a verified snapshot."""
    destination = require_directory(args.destination, "destination")
    vault = private_vault(args.vault, create=False)
    check_separate(destination, vault)
    sid, data = load_snapshot(vault, args.project_id, args.snapshot)
    conflicts = 0
    pending = []
    for rel, content in data.items():
        target = destination / rel
        if target.is_symlink() or (target.exists() and not target.is_file()):
            print(f"conflict: {rel} (destination is not a regular file)")
            conflicts += 1
        elif not target.exists():
            print(f"restore: {rel}")
            pending.append((target, content))
        elif target.read_bytes() == content:
            print(f"unchanged: {rel}")
        else:
            print(f"conflict: {rel} (destination differs; kept)")
            conflicts += 1
    if not args.apply:
        print("preview only; pass --apply to write")
        return 1 if conflicts else 0
    for target, content in pending:
        atomic_write(target, content, 0o644)
    return 1 if conflicts else 0


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler in (
        ("snapshot", do_snapshot),
        ("restore", do_restore),
        ("verify", do_verify),
    ):
        sub = commands.add_parser(name)
        sub.set_defaults(handler=handler)
        sub.add_argument("--project-id", required=True)
        sub.add_argument("--vault", type=Path, required=True)
        if name == "snapshot":
            sub.add_argument("--source", type=Path, required=True)
        if name == "restore":
            sub.add_argument("--destination", type=Path, required=True)
        if name != "snapshot":
            sub.add_argument("--snapshot")
        if name != "verify":
            sub.add_argument("--apply", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the requested operation."""
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
