"""Cover project structure diagnostics through the installed command entry point."""

import subprocess
from pathlib import Path

import pytest

from dotlayers.checker import check_structure
from dotlayers.cli import main


def test_git_ignored_guidance_stays_out_of_structure_diagnostics(tmp_path: Path) -> None:
    """Keep ignored scratch quiet while still checking tracked and composed guidance."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    agents = tmp_path / ".agents"
    agents.mkdir()
    (tmp_path / ".gitignore").write_text(".agents/*.md\n", encoding="utf-8")
    for name in ("scratch.md", "tracked.md", "rendered.md"):
        (agents / name).write_text("[Missing](missing.md)\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-f", ".agents/tracked.md"], check=True)
    issues = check_structure(tmp_path.resolve(), composed={".agents/rendered.md"})
    assert {issue.split(":", 1)[0] for issue in issues} == {
        ".agents/rendered.md",
        ".agents/tracked.md",
    }


def test_check_reports_broken_links_and_miscased_skill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report both problems without changing bytes or affecting plan and apply."""
    args = [str(tmp_path)]
    assert main(["apply", *args]) == 0
    skill = tmp_path / ".agents/skills/example/skill.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("# Skill\n\n[Missing reference][missing]\n\n[missing]: guide.md\n")
    before = skill.read_bytes()

    assert main(["plan", *args]) == 0
    assert main(["apply", *args]) == 0
    assert main(["check", *args]) == 1
    output = capsys.readouterr().err
    assert ".agents/skills/example/skill.md: rename skill.md to SKILL.md" in output
    assert ".agents/skills/example/skill.md:3: broken local link to 'guide.md'" in output
    assert skill.read_bytes() == before


def test_check_handles_local_urls_and_ignores_markdown_samples(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Resolve escaped, absolute, and parent-relative paths in real Markdown links."""
    assert main(["apply", str(tmp_path)]) == 0
    guide = tmp_path / ".agents/notes.markdown"
    guide.write_text(
        "[Space](a%20b.txt?mode=test#fragment)\n"
        "[Parent](../AGENTS.md)\n"
        "[Root](/AGENTS.md)\n"
        "[External](https://example.org/absent)\n"
        "[Anchor](#example)\n"
        "`[Inline sample](missing.txt)`\n\n"
        "```md\n[Sample](missing.txt)\n```\n",
        encoding="utf-8",
    )
    (guide.parent / "a b.txt").write_text("File\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 0

    with guide.open("a", encoding="utf-8") as stream:
        stream.write("\n![Missing image](image.png)\n")
    assert main(["check", str(tmp_path)]) == 1
    assert "broken local link to 'image.png'" in capsys.readouterr().err
