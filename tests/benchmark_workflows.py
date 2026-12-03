"""Opt-in benchmarks for the dotlayers CLI workflows."""

from itertools import count
from pathlib import Path

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from dotlayers.cli import main
from dotlayers.composition_render import render_composition
from dotlayers.resources import builtin_source_root

ROUNDS = 7
WARMUP_ROUNDS = 1


@pytest.mark.parametrize(
    ("command", "installed_entry", "entry"),
    [
        ("scaffold", None, None),
        ("plan", None, "recipes/clients"),
        ("apply", None, "recipes/clients"),
        ("apply", "recipes/clients", "recipes/clients"),
        ("check", "recipes/clients", "recipes/clients"),
        ("apply", "recipes/clients", "base"),
    ],
    ids=["scaffold", "plan", "first-apply", "repeat-apply", "check", "remove-overlay"],
)
def test_project_workflow(
    benchmark: BenchmarkFixture,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    command: str,
    installed_entry: str | None,
    entry: str | None,
) -> None:
    """Measure one command per round against an equivalent project state."""
    rounds = count()

    def setup() -> tuple[tuple[list[str]], dict[str, object]]:
        """Create and optionally install the project outside the measured interval."""
        project = tmp_path / str(next(rounds))
        project.mkdir()
        if installed_entry is not None:
            assert main(["apply", str(project), "--entry", installed_entry]) == 0
        args = [command, str(project)]
        if entry is not None:
            args.extend(["--entry", entry])
        else:
            args.extend(["--name", "Benchmark", "--id", "benchmark"])
        capsys.readouterr()
        return (args,), {}

    def run(args: list[str]) -> None:
        """Run the command and verify it succeeded."""
        assert main(args) == 0

    benchmark.pedantic(run, setup=setup, rounds=ROUNDS, warmup_rounds=WARMUP_ROUNDS)


def test_catalog_search(benchmark: BenchmarkFixture) -> None:
    """Measure a combined tag and fuzzy query against the bundled catalog."""

    def search() -> None:
        """Run the search and require a match."""
        assert main(["search", "tag:serena AND similar:serena", "--json"]) == 0

    benchmark.pedantic(search, rounds=ROUNDS, warmup_rounds=WARMUP_ROUNDS)


def test_render_overlays(benchmark: BenchmarkFixture) -> None:
    """Measure rendering the clients recipe separately from project reconciliation."""
    with builtin_source_root() as source:
        rendered = benchmark.pedantic(
            render_composition,
            args=(source, "recipes/clients"),
            rounds=ROUNDS,
            warmup_rounds=WARMUP_ROUNDS,
        )
    assert "AGENTS.md" in rendered
