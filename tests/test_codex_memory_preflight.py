"""Exercise the read-only Codex preflight on synthetic SQLite fixtures."""

import importlib.util
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="requires Linux /proc")

SCRIPT = (
    Path(__file__).parents[1]
    / "src/dotlayers/templates/modules/memory-recovery-codex-cli"
    / ".agents/scripts/codex_memory_preflight.py"
)


def _load() -> ModuleType:
    """Import the shipped helper by path."""
    spec = importlib.util.spec_from_file_location("codex_memory_preflight", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


preflight = _load()


@pytest.fixture(autouse=True)
def no_codex_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the host's processes out of the tests."""
    monkeypatch.setattr(preflight, "codex_processes", list)


def _store(home: Path, name: str = "memories_1.sqlite") -> Path:
    """Create a closed synthetic store."""
    path = home / name
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            "CREATE TABLE memory (id INTEGER PRIMARY KEY, project_path TEXT, body TEXT)"
        )
        connection.execute("INSERT INTO memory (project_path, body) VALUES ('/x', 'synthetic')")
        connection.commit()
    return path


def _fingerprint(path: Path) -> str:
    """Compute the schema fingerprint of a fixture."""
    return str(preflight.fingerprint(preflight.schema_of(path)))


def _snapshot(home: Path) -> dict[str, tuple[int, int]]:
    """Record names, sizes and mtimes of everything in a directory."""
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in home.iterdir()}


def test_unsupported_schema_is_refused_with_fingerprint(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without an allowed fingerprint every store is refused and the evidence printed."""
    path = _store(tmp_path)
    assert preflight.main(["--codex-home", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "refused: memories_1.sqlite" in out and _fingerprint(path) in out
    assert "unsupported schema" in out


def test_allowed_quiescent_store_is_ready_and_nothing_changes(tmp_path: Path) -> None:
    """A closed, allowed store passes and the preflight leaves the directory untouched."""
    path = _store(tmp_path)
    before = _snapshot(tmp_path)
    args = ["--codex-home", str(tmp_path), "--allow-fingerprint", _fingerprint(path)]
    assert preflight.main(args) == 0
    assert _snapshot(tmp_path) == before


def test_open_store_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A process holding the database open blocks it."""
    path = _store(tmp_path)
    args = ["--codex-home", str(tmp_path), "--allow-fingerprint", _fingerprint(path)]
    with closing(sqlite3.connect(path)):
        assert preflight.main(args) == 1
    assert "open by process" in capsys.readouterr().out


def test_live_wal_shm_and_running_codex_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A non-empty WAL, a SHM sidecar or a running Codex process refuses the store."""
    path = _store(tmp_path)
    args = ["--codex-home", str(tmp_path), "--allow-fingerprint", _fingerprint(path)]
    (tmp_path / "memories_1.sqlite-wal").write_bytes(b"x" * 32)
    assert preflight.main(args) == 1
    assert "non-empty -wal" in capsys.readouterr().out
    (tmp_path / "memories_1.sqlite-wal").unlink()
    (tmp_path / "memories_1.sqlite-shm").write_bytes(b"")
    assert preflight.main(args) == 1
    assert "-shm present" in capsys.readouterr().out
    (tmp_path / "memories_1.sqlite-shm").unlink()
    monkeypatch.setattr(preflight, "codex_processes", lambda: ["42:codex"])
    assert preflight.main(args) == 1
    assert "codex process running" in capsys.readouterr().out


def test_malformed_symlink_and_missing_stores_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Garbage, symlinks and an empty home never pass."""
    assert preflight.main(["--codex-home", str(tmp_path)]) == 1
    assert "no memories*.sqlite stores found" in capsys.readouterr().out
    (tmp_path / "memories_1.sqlite").write_bytes(b"not a database" * 20)
    real = _store(tmp_path, "real.db")
    (tmp_path / "memories_v2_1.sqlite").symlink_to(real)
    assert preflight.main(["--codex-home", str(tmp_path), "--json"]) == 1
    reports = {r["store"]: r for r in json.loads(capsys.readouterr().out)["stores"]}
    assert any("not readable as SQLite" in x for x in reports["memories_1.sqlite"]["reasons"])
    assert any("not a regular file" in x for x in reports["memories_v2_1.sqlite"]["reasons"])


def test_bad_home_is_a_usage_error(tmp_path: Path) -> None:
    """A missing directory is reported as a usage error."""
    assert preflight.main(["--codex-home", str(tmp_path / "missing")]) == 2
