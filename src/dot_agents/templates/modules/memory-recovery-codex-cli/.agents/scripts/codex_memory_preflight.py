#!/usr/bin/env python3
"""Read-only Linux preflight for Codex SQLite memory stores.

    codex_memory_preflight.py --codex-home DIR [--sqlite-home DIR]
        [--allow-fingerprint SHA256 ...] [--json]

It inspects `memories*.sqlite` files and reports whether each one could be
recovered safely. It never writes, moves, checkpoints or deletes anything, and
it opens databases read-only and immutable so SQLite creates no WAL/SHM files.

A store is "ready" only when all of these hold; otherwise it is refused:
- it is a regular file (not a symlink) that opens as a SQLite database;
- no process holds it or its -wal/-shm files open or locked, and no Codex
  process is running (uncertainty counts as open);
- it has no non-empty -wal or any -shm sidecar (a live or unflushed store);
- its schema fingerprint is one you passed with `--allow-fingerprint`.

No schema fingerprints are shipped: none could be verified because no Codex
client was available when this was written. Run it on a quiescent store, record
the printed fingerprint and the Codex version as evidence, and then allow it.

Exit codes: 0 every store ready, 1 at least one refused or none found, 2 usage.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

PROC = Path("/proc")
HINTS = ("project", "cwd", "workspace", "path", "repo")


def codex_processes() -> list[str]:
    """List running processes whose command name mentions codex."""
    found = []
    for entry in PROC.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            name = (entry / "comm").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if "codex" in name.lower():
            found.append(f"{entry.name}:{name}")
    return found


def identities(paths: list[Path]) -> set[tuple[int, int]]:
    """Return device and inode pairs for paths that exist."""
    result = set()
    for path in paths:
        try:
            info = path.stat()
        except OSError:
            continue
        result.add((info.st_dev, info.st_ino))
    return result


def holders(paths: list[Path]) -> list[str]:
    """Find processes with any path open and advisory locks on any path."""
    wanted = identities(paths)
    found = []
    if not wanted:
        return found
    for entry in PROC.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            for descriptor in (entry / "fd").iterdir():
                try:
                    info = descriptor.stat()
                except OSError:
                    continue
                if (info.st_dev, info.st_ino) in wanted:
                    found.append(f"open by process {entry.name}")
        except OSError:
            continue
    inodes = {inode for _, inode in wanted}
    try:
        lines = (PROC / "locks").read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        fields = line.split()
        for field in fields:
            parts = field.split(":")
            if len(parts) == 3 and parts[2].isdigit() and int(parts[2]) in inodes:
                found.append(f"locked: {line.strip()}")
    return found


def pragma(table: str) -> str:
    """Build a table_info statement with the name quoted as an identifier."""
    return 'PRAGMA table_info("' + table.replace('"', '""') + '")'


def schema_of(path: Path) -> dict[str, list[str]]:
    """Read table and column names without modifying the database."""
    uri = f"file:{path}?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as connection:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {table: [row[1] for row in connection.execute(pragma(table))] for table in tables}


def fingerprint(schema: dict[str, list[str]]) -> str:
    """Hash a normalised schema."""
    text = json.dumps(schema, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def inspect(store: Path, allowed: set[str], running: list[str]) -> dict[str, object]:
    """Judge one store."""
    report: dict[str, object] = {"store": store.name, "status": "refused", "reasons": []}
    reasons: list[str] = report["reasons"]  # type: ignore[assignment]
    if store.is_symlink() or not store.is_file():
        reasons.append("not a regular file (symlink or other)")
        return report
    sidecars = [Path(f"{store}-wal"), Path(f"{store}-shm")]
    if sidecars[0].exists() and sidecars[0].stat().st_size:
        reasons.append("non-empty -wal present (store was not cleanly closed)")
    if sidecars[1].exists():
        reasons.append("-shm present (store may be open)")
    reasons.extend(holders([store, *sidecars]))
    reasons.extend(f"codex process running ({item})" for item in running)
    try:
        schema = schema_of(store)
    except sqlite3.Error as error:
        reasons.append(f"not readable as SQLite: {error}")
        return report
    digest = fingerprint(schema)
    report["fingerprint"] = digest
    report["tables"] = schema
    report["project_hints"] = {
        table: [c for c in cols if any(h in c.lower() for h in HINTS)]
        for table, cols in schema.items()
    }
    if digest not in allowed:
        reasons.append("unsupported schema: fingerprint is not in the allow list")
    if not reasons:
        report["status"] = "ready"
    return report


def main(argv: list[str] | None = None) -> int:
    """Run the preflight."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--sqlite-home", type=Path)
    parser.add_argument("--allow-fingerprint", action="append", default=[])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not PROC.is_dir():
        print("refused: /proc is unavailable; only Linux is supported", file=sys.stderr)
        return 1
    home = args.sqlite_home or args.codex_home
    if not home.is_dir():
        print(f"error: not a directory: {home}", file=sys.stderr)
        return 2
    running = codex_processes()
    stores = sorted(p for p in home.glob("memories*.sqlite"))
    reports = [inspect(store, set(args.allow_fingerprint), running) for store in stores]
    memories = args.codex_home / "memories"
    files = sum(1 for p in memories.rglob("*") if p.is_file()) if memories.is_dir() else 0
    if args.json:
        print(json.dumps({"stores": reports, "memory_files": files}, indent=2, sort_keys=True))
    else:
        for report in reports:
            print(f"{report['status']}: {report['store']}")
            for reason in report["reasons"]:  # type: ignore[attr-defined]
                print(f"  - {reason}")
            if "fingerprint" in report:
                print(f"  fingerprint: {report['fingerprint']}")
        print(f"file-based memories: {files} files (not inspected further)")
        if not reports:
            print("no memories*.sqlite stores found")
    return 0 if reports and all(r["status"] == "ready" for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
