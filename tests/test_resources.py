"""Exercise composition through the bundled resource catalog."""

from pathlib import Path

from dot_agents.composition_render import render_composition
from dot_agents.resources import DEFAULT_ENTRY, builtin_source_root


def test_builtin_base_and_optional_skill() -> None:
    """Verify that the bundled skill entry adds its payload and link without changing base
    guidance.
    """
    with builtin_source_root() as source_root:
        base = render_composition(source_root, DEFAULT_ENTRY)
        with_skill = render_composition(source_root, Path("modules/skills"))

    assert sorted(base) == [".agents/README.md", "AGENTS.md"]
    assert b"(.agents/README.md)" in base["AGENTS.md"]

    skill = with_skill.pop(".agents/skills/project-orientation/SKILL.md")
    assert with_skill[".agents/README.md"] == base[".agents/README.md"]
    assert b".agents/skills/project-orientation/SKILL.md" in with_skill["AGENTS.md"]
    assert b".agents/skills/project-orientation/SKILL.md" not in base["AGENTS.md"]
    assert skill.startswith(b'---\nname: project-orientation\ndescription: "Find project guidance')
