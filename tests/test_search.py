"""Verify catalog discovery, query semantics, and project defaults through the CLI."""

import json
import sys
from pathlib import Path

import pytest

from dotlayers.cli import main
from dotlayers.search import search_overlays

HEADER = "schema: {version: 1, kind: schema.krenzer.space/dotlayers/config/v1}\n"


def manifest(root: Path, name: str, tags: str = "[]") -> Path:
    """Create one overlay with a README and a templated payload."""
    (root / ".agents").mkdir(parents=True)
    (root / "compose.yaml").write_text(
        f"schema: {{version: 1}}\nname: {name}\nid: {name}\ntags: {tags}\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text(f"# {name}\nFind sample text.\n", encoding="utf-8")
    (root / ".agents/guide.md.j2").write_text("Transport: streamable HTTP\n", encoding="utf-8")
    return root


def test_search_boolean_fields_and_sources(tmp_path: Path) -> None:
    """Resolve named roots and combine exact predicates with explicit precedence."""
    manifest(tmp_path / "local/one", "one", "[mcp, {language: python}]")
    manifest(tmp_path / "upstream/two", "two", "[mcp]")
    manifest(tmp_path / "upstream/three", "three", "[documentation]")
    (tmp_path / "dotlayers.yaml").write_text(
        HEADER + "catalog: {roots: [local]}\nsources: {team: upstream}\ncompose: null\n",
        encoding="utf-8",
    )

    results, errors = search_overlays(
        'tag:mcp AND (tag:"language:python" XOR readme:"two") OR (tag:mcp AND NOT file:**/*.md)',
        [],
        tmp_path,
        75,
    )
    assert not errors
    assert [row["entry"] for row in results] == ["local/one", "two"]
    assert results[0]["source_root"] == str(tmp_path)

    results, errors = search_overlays(
        'NOT NOT tag:language AND "SAMPLE TEXT" AND file:".agents/**/*.md"', [], tmp_path, 75
    )
    assert not errors
    assert [row["id"] for row in results] == ["one"]
    assert any(hit["path"] == ".agents/guide.md" for hit in results[0]["matches"] if "path" in hit)
    results, errors = search_overlays("tag:mcp", ["team"], tmp_path, 75)
    assert not errors
    assert [row["id"] for row in results] == ["two"]


def test_grep_skips_nested_overlays_and_binary_files(tmp_path: Path) -> None:
    """Attribute raw matches to their own overlay and preserve regex escapes."""
    pytest.importorskip("regex")
    parent = manifest(tmp_path / "parent", "parent")
    child = manifest(parent / "nested", "child")
    (child / ".agents/guide.md.j2").write_text("start key42 end\n", encoding="utf-8")
    (parent / "binary").write_bytes(b"key42\0")
    results, errors = search_overlays(r'grep:"\bkey\d+"', ["."], tmp_path, 75)
    assert not errors
    assert [row["id"] for row in results] == ["child"]
    assert results[0]["matches"][0]["path"] == ".agents/guide.md.j2"
    assert results[0]["matches"][0]["line"] == 1


def test_fuzzy_search_ranks_misspelled_ids(tmp_path: Path) -> None:
    """Return scores and apply the requested cutoff before evaluating boolean operators."""
    pytest.importorskip("rapidfuzz")
    manifest(tmp_path / "serena", "serena", "[mcp]")
    manifest(tmp_path / "unrelated", "unrelated", "[mcp]")
    results, errors = search_overlays('tag:mcp AND similar:"sereena"', ["."], tmp_path, 75)
    assert not errors
    assert [row["id"] for row in results] == ["serena"]
    assert 75 <= results[0]["matches"][1]["score"] < 100
    results, errors = search_overlays('similar:"sereena"', ["."], tmp_path, 100)
    assert not results
    assert not errors


def test_search_reports_partial_results(tmp_path: Path, capsys) -> None:
    """Keep good results and indicate a malformed overlay made coverage incomplete."""
    manifest(tmp_path / "good", "good", "[mcp]")
    bad = manifest(tmp_path / "bad", "bad")
    (bad / "compose.yaml").write_text("malformed", encoding="utf-8")
    assert main(["search", "NOT tag:other", "--source", str(tmp_path), "--json"]) == 2
    data = json.loads(capsys.readouterr().out)
    assert [row["id"] for row in data["results"]] == ["good"]
    assert "compose.yaml" in data["diagnostics"][0]


@pytest.mark.parametrize(
    "value",
    ["entries/one/compose.yaml", "\n  name: Inline\n  id: inline\n  overlays: [entries/one]"],
)
def test_project_default_composition(tmp_path: Path, value: str) -> None:
    """Render a pointed or inline composition without adopting root project files as inputs."""
    manifest(tmp_path / "entries/one", "one")
    (tmp_path / "dotlayers.yaml").write_text(HEADER + f"compose: {value}\n", encoding="utf-8")
    assert main(["apply", str(tmp_path)]) == 0
    assert (tmp_path / ".agents/guide.md").read_text(
        encoding="utf-8"
    ) == "Transport: streamable HTTP\n"
    assert main(["check", str(tmp_path)]) == 0


def test_explicit_selection_overrides_null_composition(tmp_path: Path, capsys) -> None:
    """Require an explicit entry for a catalog-only project without applying anything."""
    (tmp_path / "dotlayers.yaml").write_text(
        HEADER + "catalog: {}\ncompose: null\n", encoding="utf-8"
    )
    assert main(["apply", str(tmp_path)]) == 2
    assert "no default composition" in capsys.readouterr().err
    assert not (tmp_path / "AGENTS.md").exists()
    assert main(["apply", str(tmp_path), "--entry", "base"]) == 0


def test_search_text_output_and_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Give readable evidence and distinguish no match from malformed input."""
    manifest(tmp_path / "serena", "serena", "[mcp]")
    args = ["--source", str(tmp_path)]
    assert main(["search", 'tag:mcp AND readme:"sample text" AND file:**/*.md', *args]) == 0
    output = capsys.readouterr().out
    assert "serena [serena]" in output
    assert "README.md:2: Find sample text." in output
    assert ".agents/guide.md" in output

    assert main(["search", "tag:unlisted", *args]) == 1
    assert "No matching overlays." in capsys.readouterr().out
    for query in ("tag:mcp AND", 'readme:""', "unexpected:field"):
        assert main(["search", query, *args]) == 2
        assert capsys.readouterr().err
    assert main(["search", "tag:mcp", *args, "--min-score", "101"]) == 2
    assert "--min-score" in capsys.readouterr().err


def test_search_default_builtin(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """Use the bundled catalog outside a configured project."""
    assert main(["search", "tag:serena", "--project", str(tmp_path)]) == 0
    assert "builtin:modules/serena" in capsys.readouterr().out


def test_search_reports_source_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Report unsearchable sources in text mode while retaining healthy matches."""
    manifest(tmp_path / "catalog/serena", "serena", "[mcp]")
    assert (
        main(
            [
                "search",
                "tag:mcp",
                "--project",
                str(tmp_path),
                "--source",
                "missing",
                "--source",
                "catalog",
            ]
        )
        == 2
    )
    output = capsys.readouterr()
    assert "serena [serena]" in output.out
    assert "search incomplete: missing" in output.err


@pytest.mark.parametrize(
    "config",
    [
        HEADER.replace("version: 1", "version: 2") + "compose: null\n",
        HEADER + "catalog: {roots: [../escape]}\n",
        HEADER + "compose: /absolute/compose.yaml\n",
        HEADER + "compose: C:/absolute/compose.yaml\n",
        HEADER + "compose: C:relative/compose.yaml\n",
        HEADER + "compose: //server/share/compose.yaml\n",
        HEADER + "catalog: {roots: [/absolute]}\n",
        HEADER + "compose: entries/README.md\n",
        HEADER + "compose: {schema: {version: 1}, name: Invalid, id: invalid}\n",
        HEADER + "catalog: {}\ncatalog: {}\n",
    ],
)
def test_invalid_root_config(
    tmp_path: Path, config: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Reject malformed or escaping root settings without changing project files."""
    (tmp_path / "dotlayers.yaml").write_text(config, encoding="utf-8")
    assert main(["plan", str(tmp_path)]) == 2
    assert "dotlayers.yaml" in capsys.readouterr().err


def test_regex_and_similarity_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Validate patterns up front and explain when the search extra is missing."""
    pytest.importorskip("regex")
    manifest(tmp_path / "serena", "serena")
    assert main(["search", 'grep:"["', "--source", str(tmp_path)]) == 2
    assert "invalid grep pattern" in capsys.readouterr().err
    monkeypatch.setitem(sys.modules, "rapidfuzz", None)
    assert main(["search", "similar:serena", "--source", str(tmp_path)]) == 2
    assert "install dotlayers[search]" in capsys.readouterr().err


def test_text_limits_do_not_create_negative_matches(tmp_path: Path) -> None:
    """Mark a query incomplete when the requested text couldn't be inspected."""
    from dotlayers.search import TEXT_LIMIT

    layer = manifest(tmp_path / "layer", "layer")
    (layer / "README.md").write_bytes(b"x" * (TEXT_LIMIT + 1))
    results, errors = search_overlays("NOT readme:absent", ["."], tmp_path, 75)
    assert not results
    assert "search limit" in errors[0]


def test_search_reports_regex_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Treat a timed-out regex as unknown even when negated."""
    regex = pytest.importorskip("regex")

    class SlowPattern:
        """Stand in for a pathological regex match."""

        def search(self, content: str, *, timeout: float) -> None:
            """Raise the same exception as the real match timeout."""
            assert content and timeout > 0
            raise TimeoutError

    def compile_pattern(value: str) -> SlowPattern:
        """Return a matcher that cannot complete."""
        assert value == "needle"
        return SlowPattern()

    manifest(tmp_path / "serena", "serena")
    monkeypatch.setattr(regex, "compile", compile_pattern)
    results, errors = search_overlays("NOT grep:needle", ["."], tmp_path, 75)
    assert not results
    assert "regex search timed out" in errors[0]


def test_search_deduplicates_roots_and_handles_context_files(tmp_path: Path) -> None:
    """Search overlapping roots once and report only effective standalone output names."""
    layer = manifest(tmp_path / "catalog/layer", "layer")
    (layer / ".agents/guide.md.yaml").write_text("value: guide\n", encoding="utf-8")
    (layer / ".agents/settings.md.yaml").write_text("value: alone\n", encoding="utf-8")
    (tmp_path / "dotlayers.yaml").write_text(
        HEADER + "catalog: {roots: [catalog, catalog/layer]}\n", encoding="utf-8"
    )
    results, errors = search_overlays(
        "file:**/settings.md.yaml AND NOT file:**/guide.md.yaml",
        [".", "catalog/layer"],
        tmp_path,
        75,
    )
    assert not errors
    assert [row["entry"] for row in results] == ["catalog/layer"]


def test_search_missing_readme_and_invalid_utf8(tmp_path: Path) -> None:
    """Treat an absent README and binary sources as content without a match."""
    pytest.importorskip("regex")
    layer = manifest(tmp_path / "catalog/layer", "layer")
    (layer / "README.md").unlink()
    (layer / "opaque.txt").write_bytes(b"needle\xff")
    results, errors = search_overlays(
        "NOT readme:sample AND NOT grep:needle", ["catalog"], tmp_path, 75
    )
    assert not errors
    assert [row["entry"] for row in results] == ["layer"]


def test_search_reports_nonregular_manifest(tmp_path: Path) -> None:
    """Avoid reading manifest links and distinguish them from valid files."""
    path = manifest(tmp_path / "layer", "layer") / "compose.yaml"
    replacement = path.with_name("payload.yaml")
    path.rename(replacement)
    try:
        path.symlink_to(replacement)
    except OSError:
        pytest.skip("symlink creation unavailable")
    results, errors = search_overlays("NOT tag:missing", ["."], tmp_path, 75)
    assert not results
    assert "symbolic links" in errors[0]
