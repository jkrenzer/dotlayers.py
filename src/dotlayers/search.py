"""Discover and search overlay catalogs without rendering their templates."""

import stat
from collections.abc import Iterator, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import cached_property, partial
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from dotlayers._paths import resolve_subtree, source_mode
from dotlayers.composition_config import (
    CONFIG_FILENAME,
    CompositionConfig,
    Tag,
    load_composition_config,
)
from dotlayers.composition_render import _inventory
from dotlayers.composition_sources import CompositionSources
from dotlayers.project_config import load_project_config
from dotlayers.search_query import (
    Evidence,
    Predicate,
    evaluate,
    optional_module,
    parse_query,
    terms,
)

TEXT_LIMIT = 4 * 1024 * 1024
REGEX_TIMEOUT = 0.1


@dataclass(frozen=True)
class SearchLocation:
    """Describe a discovered entry and how to select it again."""

    directory: Path
    entry: str
    source: str
    source_root: str | None = None


@dataclass
class Overlay:
    """Lazily expose one layer's metadata, payload paths, and raw text."""

    location: SearchLocation
    config: CompositionConfig
    sources: CompositionSources
    contents: dict[Path, str | None] = field(default_factory=dict)

    @property
    def directory(self) -> Path:
        """Return the directory for this overlay's source files."""
        return self.location.directory

    def text(self, path: Path) -> str | None:
        """Read a regular UTF-8 file once, excluding binary data."""
        if path not in self.contents:
            if not stat.S_ISREG(source_mode(path)):
                raise ValueError(f"{path}: expected a regular file")
            with path.open("rb") as stream:
                data = stream.read(TEXT_LIMIT + 1)
            self.contents[path] = decode_text(data, str(path))
        return self.contents[path]

    @cached_property
    def readme(self) -> str:
        """Read only the top-level README, if one is present."""
        if self.directory in self.sources.manifest_urls:
            data = self.sources.read_manifest_sibling(self.directory, "README.md", TEXT_LIMIT + 1)
            return decode_text(data, self.location.entry) or "" if data is not None else ""
        try:
            return self.text(self.directory / "README.md") or ""
        except FileNotFoundError:
            return ""

    @cached_property
    def payload(self) -> dict[str, Path]:
        """Get this layer's installable destinations and owned source paths."""
        layer = _inventory(self.directory)
        files = layer.static | layer.templates
        for name, path in layer.context_candidates.items():
            destination = PurePosixPath(name).with_suffix("").as_posix()
            if name.startswith(".agents/") and destination not in layer.templates:
                files[name] = path

        if self.directory in self.sources.manifest_urls:
            for reference in self.config.overlays:
                if not urlsplit(reference).fragment or urlsplit(reference).scheme not in {
                    "",
                    "http",
                    "https",
                }:
                    continue
                resolved = self.sources.resolve(reference, self.directory)
                if resolved is not None:
                    root, _ = resolved
                    remote = _inventory(root)
                    files.update(remote.static | remote.templates | remote.context_candidates)
        return files

    def raw_files(self) -> Iterator[tuple[str, str]]:
        """Yield raw source files without recursing into nested overlays."""
        for directory, _, filenames in walk_overlay(self.directory):
            for name in sorted(filenames):
                path = directory / name
                if name == ".git" or path.is_symlink() or path.is_junction():
                    continue
                content = self.text(path)
                if content is not None:
                    yield path.relative_to(self.directory).as_posix(), content
        if self.directory in self.sources.manifest_urls:
            if self.readme:
                yield "README.md", self.readme
            for name, path in sorted(self.payload.items()):
                content = self.text(path)
                if content is not None:
                    yield name, content


def decode_text(data: bytes, label: str) -> str | None:
    """Decode bounded text, skipping binary and non-UTF-8 input."""
    if b"\0" in data:
        return None
    if len(data) > TEXT_LIMIT:
        raise ValueError(f"{label}: text exceeds the {TEXT_LIMIT}-byte search limit")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def raise_walk_error(error: OSError) -> None:
    """Propagate an incomplete directory walk."""
    raise error


def directories(root: Path) -> Iterator[tuple[Path, list[str], list[str]]]:
    """Walk in stable order without following links or inspecting Git state."""
    for directory, dirs, filenames in root.walk(on_error=raise_walk_error):
        dirs[:] = sorted(
            name for name in dirs if name != ".git" and not (directory / name).is_junction()
        )
        yield directory, dirs, filenames


def walk_overlay(root: Path) -> Iterator[tuple[Path, list[str], list[str]]]:
    """Walk just the current overlay, leaving nested layers to discovery."""
    for directory, dirs, files in directories(root):
        if directory != root and CONFIG_FILENAME in files:
            dirs.clear()
            continue
        yield directory, dirs, files


def _reference(source: str, relative: str) -> str:
    """Build a copyable selection reference for a discovered entry."""
    if source.startswith("builtin:"):
        return f"builtin:{relative}"
    url = urlsplit(source)
    if url.scheme.startswith("git+"):
        params = dict(parse_qsl(url.fragment))
        params["path"] = relative
        return url._replace(fragment=urlencode(params, safe="/")).geturl()
    return relative


def _catalog_locations(
    sources: CompositionSources, reference: str, base: Path, *, project_catalog: bool = False
) -> Iterator[SearchLocation]:
    """Enumerate the catalog roots for a local, bundled, or Git source."""
    resolved = sources.resolve(reference, base)
    path_only = False
    if resolved is None:
        root = (base / reference).absolute()
        anchor = Path(root.anchor)
        root = resolve_subtree(anchor, anchor, root.relative_to(anchor))
        selected = root
    else:
        root, path = resolved
        selected = resolve_subtree(root, root, path)
        path_only = path != Path(".")
        if urlsplit(reference).scheme in {"http", "https"}:
            yield SearchLocation(selected, reference, reference)
            return
    config = load_project_config(selected) if not path_only else None
    if config is not None:
        paths = config.catalog.roots if config.catalog is not None else []
        roots = [resolve_subtree(selected, selected, Path(path)) for path in paths]
    else:
        roots = [] if project_catalog else [selected]
    seen = set()
    for catalog in roots:
        for directory, _, filenames in directories(catalog):
            if CONFIG_FILENAME not in filenames or directory in seen:
                continue
            seen.add(directory)
            relative = directory.relative_to(root).as_posix()
            entry = _reference(reference, relative)
            yield SearchLocation(
                directory, entry, reference, str(root) if resolved is None else None
            )


class Matchers:
    """Prepare search predicates once and evaluate them against an overlay."""

    def __init__(self, predicates: set[Predicate], minimum_score: float) -> None:
        """Validate all terms before fetching sources."""
        self.minimum_score = minimum_score
        self.tags: dict[Predicate, Tag] = {}
        self.patterns: dict[Predicate, Any] = {}
        self.fuzz = None
        for term in sorted(predicates, key=lambda item: (item.field, item.value)):
            if not term.value.strip():
                raise ValueError(f"{term.field}: expected a nonempty search term")
            if term.field == "tag":
                key, separator, value = term.value.partition(":")
                self.tags[term] = Tag.model_validate({key: value} if separator else key)
            elif term.field == "grep":
                engine = optional_module("regex")
                try:
                    self.patterns[term] = engine.compile(term.value)
                except engine.error as error:
                    raise ValueError(f"invalid grep pattern: {error}") from error
            elif term.field == "similar":
                self.fuzz = optional_module("rapidfuzz").fuzz

    def match(self, overlay: Overlay, term: Predicate) -> Evidence | None:
        """Find the first match or best similarity for one predicate."""
        match term.field:
            case "tag":
                if any(self.tags[term].matches(tag) for tag in overlay.config.tags):
                    return {"field": "tag", "value": term.value}
            case "readme":
                offset = overlay.readme.casefold().find(term.value.casefold())
                if offset >= 0:
                    folded = overlay.readme.casefold()
                    # Count lines in the folded string since casefold may expand characters.
                    line = folded.count("\n", 0, offset) + 1
                    return {
                        "field": "readme",
                        "path": "README.md",
                        "line": line,
                        "excerpt": overlay.readme.split("\n")[line - 1][:200],
                    }
            case "file":
                for destination in sorted(overlay.payload):
                    if PurePosixPath(destination).full_match(term.value):
                        return {"field": "file", "path": destination}
            case "grep":
                for name, content in overlay.raw_files():
                    try:
                        found = self.patterns[term].search(content, timeout=REGEX_TIMEOUT)
                    except TimeoutError as error:
                        raise ValueError(f"{name}: regex search timed out") from error
                    if found:
                        start = content.rfind("\n", 0, found.start()) + 1
                        line = content.count("\n", 0, start) + 1
                        return {
                            "field": "grep",
                            "path": name,
                            "line": line,
                            "excerpt": content[start:].split("\n", 1)[0][:200],
                        }
            case "similar":
                return self.similar(overlay, term.value)
        return None

    def similar(self, overlay: Overlay, query: str) -> Evidence | None:
        """Rank names, IDs, tags, and short README lines using fuzzy scores."""
        fuzz = self.fuzz
        if fuzz is None:
            raise RuntimeError("Fuzzy search requires a prepared similarity predicate")
        candidates = [
            ("name", overlay.config.name, 1.0),
            ("id", overlay.config.id, 1.0),
            *[("tag", _format_tag(tag), 1.0) for tag in overlay.config.tags],
            *[("readme", line[:300], 0.92) for line in overlay.readme.splitlines() if line.strip()],
        ]
        field_name, text, score = max(
            (
                (name, text, weight * fuzz.WRatio(query.casefold(), text.casefold()))
                for name, text, weight in candidates
            ),
            key=lambda item: item[2],
        )
        if score < self.minimum_score:
            return None
        return {
            "field": "similar",
            "matched_field": field_name,
            "score": round(score, 2),
            "excerpt": text[:200],
        }


def _format_tag(tag: Tag) -> str:
    """Present scoped tags as a single readable term."""
    return ":".join(next(iter(tag.root.items()))) if isinstance(tag.root, dict) else tag.root


def search_overlays(
    query: str, references: Sequence[str], project: Path, minimum_score: float
) -> tuple[list[dict[str, Any]], list[str]]:
    """Search declared sources and retain diagnostics for partial coverage."""
    expression = parse_query(query)
    matchers = Matchers(terms(expression), minimum_score)
    config = load_project_config(project)
    upstreams = config.sources if config is not None else {}
    selected = [(upstreams.get(ref, ref), False) for ref in references]
    if not selected and config is not None:
        if config.catalog is not None and config.catalog.roots:
            selected.append((".", True))
        selected.extend((ref, False) for ref in upstreams.values())
    if not selected:
        selected.append(("builtin:", False))

    results: list[dict[str, Any]] = []
    diagnostics: list[str] = []
    seen = set()
    with ExitStack() as stack:
        sources = CompositionSources(stack)
        for ref, project_catalog in selected:
            try:
                for location in _catalog_locations(
                    sources, ref, project, project_catalog=project_catalog
                ):
                    if location.directory in seen:
                        continue
                    seen.add(location.directory)
                    try:
                        overlay = _read_overlay(sources, location)
                        matched, evidence = evaluate(expression, partial(matchers.match, overlay))
                        if matched:
                            results.append(
                                {
                                    "id": overlay.config.id,
                                    "name": overlay.config.name,
                                    "tags": [_format_tag(tag) for tag in overlay.config.tags],
                                    "source": location.source,
                                    "source_root": location.source_root,
                                    "entry": location.entry,
                                    "matches": evidence,
                                }
                            )
                    except (OSError, ValueError) as error:
                        diagnostics.append(f"{location.entry}: {error}")
            except (OSError, ValueError) as error:
                diagnostics.append(f"{ref}: {error}")

    def score(result: dict[str, Any]) -> float:
        """Sort by the strongest fuzzy match, preserving discovery order for ties."""
        return max((item.get("score", 0.0) for item in result["matches"]), default=0.0)

    results.sort(key=score, reverse=True)
    return results, diagnostics


def _read_overlay(sources: CompositionSources, location: SearchLocation) -> Overlay:
    """Validate metadata for one discovered overlay."""
    config = sources.config(location.directory)
    if config is None:
        manifest = location.directory / CONFIG_FILENAME
        if not stat.S_ISREG(source_mode(manifest)):
            raise ValueError(f"{manifest}: expected a regular manifest file")
        config = load_composition_config(location.directory)
    return Overlay(location, config, sources)
