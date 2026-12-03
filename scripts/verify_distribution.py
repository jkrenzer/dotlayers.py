"""Build and exercise the project distributions from temporary installations."""

import os
import subprocess
import sys
import tomllib
import venv
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
STATE_FILES = {
    ".agents/.dot-agents-state.json",
    ".agents/.dot-agents.lock",
}
BASE_FILES = {"AGENTS.md", ".agents/README.md"}
SKILL = ".agents/skills/project-orientation/SKILL.md"


def _run(*command: str, cwd: Path) -> str:
    """Run a build or CLI command and return its text output."""
    return subprocess.check_output(command, cwd=cwd, text=True)


def _snapshot(target: Path) -> dict[str, tuple[bytes, int]]:
    """Read the contents and modification times of files below a project."""
    return {
        path.relative_to(target).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in target.rglob("*")
        if path.is_file()
    }


def _verify_wheel(wheel: Path, work: Path, version: str) -> None:
    """Install one wheel and exercise the real entry point outside the checkout."""
    work.mkdir()
    environment = work / "env"
    venv.create(environment, with_pip=True)
    if os.name == "nt":
        python = environment / "Scripts" / "python.exe"
        executable = environment / "Scripts" / "dot-agents.exe"
    else:
        python = environment / "bin" / "python"
        executable = environment / "bin" / "dot-agents"
    _run(str(python), "-m", "pip", "install", str(wheel), cwd=work)
    assert _run(str(executable), "--version", cwd=work).strip() == f"dot-agents {version}"

    target = work / "project"
    target.mkdir()
    command = str(executable)
    overlay = ("--entry", "modules/skills")
    preview = _run(command, "plan", str(target), *overlay, cwd=work).splitlines()
    assert set(preview) == {f"create: {path}" for path in BASE_FILES | {SKILL}}
    assert not list(target.iterdir()), "plan changed the target"
    _run(command, "apply", str(target), *overlay, cwd=work)
    _run(command, "check", str(target), *overlay, cwd=work)
    before = _snapshot(target)
    assert set(before) == BASE_FILES | STATE_FILES | {SKILL}
    assert SKILL.encode() in (target / "AGENTS.md").read_bytes()
    _run(command, "apply", str(target), *overlay, cwd=work)
    assert _snapshot(target) == before, "repeat apply changed installed files"

    teardown = _run(command, "plan", str(target), cwd=work).splitlines()
    assert set(teardown) == {"update: AGENTS.md", f"remove: {SKILL}"}
    _run(command, "apply", str(target), cwd=work)
    _run(command, "check", str(target), cwd=work)
    assert set(_snapshot(target)) == BASE_FILES | STATE_FILES
    assert SKILL.encode() not in (target / "AGENTS.md").read_bytes()
    print(f"Installed CLI checks passed for {wheel.parent.name}/{wheel.name}.")


def main() -> None:
    """Build both distribution forms and verify their installed commands."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    with TemporaryDirectory(prefix="dot-agents-distribution-") as directory:
        work = Path(directory).resolve()
        dist = work / "dist"
        rebuilt = work / "rebuilt"
        _run("poetry", "build", "--output", str(dist), cwd=ROOT)
        (original,) = dist.glob("*.whl")
        (sdist,) = dist.glob("*.tar.gz")
        _run(
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--wheel-dir",
            str(rebuilt),
            str(sdist),
            cwd=work,
        )
        (from_sdist,) = rebuilt.glob("*.whl")
        _verify_wheel(original, work / "from-wheel", version)
        _verify_wheel(from_sdist, work / "from-sdist", version)


if __name__ == "__main__":
    main()
