"""Verify the development user's Python environment and tool installation.

Run inside the development container to check the interpreter, tool
versions, and project environment against the bootstrap expectations.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

venv = Path(os.environ["VIRTUAL_ENV"])
assert sys.version_info[:2] == (3, 14), sys.version
assert Path(sys.prefix) == venv, sys.prefix
assert Path(sys.executable).parent == venv / "bin", sys.executable
assert venv.stat().st_uid == os.getuid(), f"{venv} must belong to the development user"
assert Path.cwd() == Path(os.environ["WORKSPACE"]), Path.cwd()

poetry_prefix = subprocess.check_output(
    ["poetry", "run", "python", "-c", "import sys; print(sys.prefix)"], text=True
).strip()
assert Path(poetry_prefix) == venv, poetry_prefix
assert shutil.which("pip") == str(venv / "bin" / "pip")
subprocess.run([sys.executable, "-m", "pip", "check"], check=True)

for tool in (
    "am",
    "agentic-memory-mcp",
    "bandit",
    "black",
    "caut",
    "cz",
    "git",
    "interrogate",
    "jq",
    "mdq",
    "mcp-agent-mail",
    "mypy",
    "pip-audit",
    "poe",
    "prek",
    "pytest",
    "radon",
    "rg",
    "ruff",
    "s6-svscan",
    "sphinx-build",
    "uv",
):
    assert shutil.which(tool), f"Missing executable on PATH: {tool}"

print(f"Environment checks passed using {sys.executable}")
