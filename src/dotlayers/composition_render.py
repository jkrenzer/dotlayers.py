"""Resolve ordered template layers and render the desired project tree in memory."""

import stat
from collections.abc import Iterator, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from uuid import UUID
from warnings import warn

import yaml
from jinja2 import Environment, StrictUndefined
from jinja2.sandbox import SandboxedEnvironment

from dotlayers._paths import directory_files, require_directory, resolve_subtree, source_mode
from dotlayers.composition_config import (
    CONFIG_FILENAME,
    AndRequirement,
    CompositionConfig,
    Constraint,
    IDRequirement,
    OrRequirement,
    TagRequirement,
    UniqueKeyLoader,
    UUIDRequirement,
    load_composition_config,
)
from dotlayers.composition_sources import CompositionSources


@dataclass
class _Layer:
    """Collect plain files, templates, and possible context sidecars from one subtree."""

    static: dict[str, Path] = field(default_factory=dict)
    templates: dict[str, Path] = field(default_factory=dict)
    context_candidates: dict[str, Path] = field(default_factory=dict)
    omitted: list[Path] = field(default_factory=list)


_ROOT_PAYLOAD = {"AGENTS.md", "AGENTS.md.j2", "AGENTS.md.jinja2", "AGENTS.md.yaml", "AGENTS.md.yml"}
_CLIENT_PAYLOAD = {
    "claude.md",
    "gemini.md",
    ".claude",
    ".codex",
    ".cursor",
    ".gemini",
    ".mcp.json",
    ".cursorrules",
    ".windsurfrules",
}


def _ordered_subtrees(
    root: Path, entries: Sequence[Path | str], sources: CompositionSources
) -> Iterator[tuple[Path, CompositionConfig]]:
    """Yield unique layers in entry order, traversing each entry depth first.

    :param root: Catalog boundary for all manifest references.
    :param entries: Absolute entry paths or paths relative to the catalog root.
    :raises ValueError: If a path escapes the catalog, a layer or its ID is
        repeated, or a manifest is invalid.
    """
    configs: dict[Path, CompositionConfig] = {}
    identities: dict[str, tuple[Path, UUID]] = {}
    active: list[Path] = []
    seen: set[Path] = set()

    def load(subtree: Path) -> CompositionConfig:
        """Validate a new manifest and reserve its ID across the selection."""
        config = sources.config(subtree)
        manifest = subtree / CONFIG_FILENAME
        if config is None:
            if not stat.S_ISREG(source_mode(manifest)):
                raise ValueError(f"{manifest}: expected a regular manifest file")
            config = load_composition_config(subtree)
        previous = identities.get(config.id)
        if previous is not None:
            previous_manifest, previous_uuid = previous
            raise ValueError(
                f"duplicate composition id {config.id!r}: "
                f"{previous_manifest} ({previous_uuid}) and {manifest} ({config.uuid})"
            )
        identities[config.id] = (manifest, config.uuid)
        return config

    def visit(boundary: Path, subtree: Path) -> Iterator[tuple[Path, CompositionConfig]]:
        """Validate each traversal and yield each unique layer on its first visit."""
        if subtree in active:
            cycle = " -> ".join(str(path) for path in [*active, subtree])
            raise ValueError(f"overlay cycle: {cycle}")
        if subtree in seen:
            raise ValueError(f"{subtree}: overlay is visited more than once")
        seen.add(subtree)
        active.append(subtree)
        config = configs.get(subtree)
        if config is None:
            config = configs[subtree] = load(subtree)
            yield subtree, config
        for overlay in config.overlays:
            resolved = sources.resolve(overlay, subtree)
            if resolved is None:
                yield from visit(boundary, resolve_subtree(boundary, subtree, Path(overlay)))
            else:
                catalog, path = resolved
                yield from visit(catalog, resolve_subtree(catalog, catalog, path))
        active.pop()

    for ancestor in [*reversed(root.absolute().parents), root.absolute()]:
        require_directory(ancestor)
    root = root.resolve(strict=True)
    if not entries:
        raise ValueError("at least one catalog entry is required")
    for entry in entries:
        seen.clear()
        resolved = sources.resolve(entry, root) if isinstance(entry, str) else None
        if resolved is not None:
            catalog, path = resolved
            yield from visit(catalog, resolve_subtree(catalog, catalog, path))
            continue
        entry = Path(entry)
        if entry.is_absolute():
            if not entry.is_relative_to(root):
                raise ValueError(f"{entry}: entry is outside source root {root}")
            entry = entry.relative_to(root)
        yield from visit(root, resolve_subtree(root, root, entry))


def _evaluate_selector(
    selector: Constraint, candidates: list[CompositionConfig], layer_id: str, conflict: bool
) -> tuple[bool, str, dict[str, object]]:
    """Evaluate a selector and retain each child's result for template rendering."""
    if isinstance(selector, (AndRequirement, OrRequirement)):
        conjunction = isinstance(selector, AndRequirement)
        operator = "and" if conjunction else "or"
        children = selector.all_of if isinstance(selector, AndRequirement) else selector.any_of
        results = [_evaluate_selector(child, candidates, layer_id, conflict) for child in children]
        matches = (matched for matched, _, _ in results)
        matched = all(matches) if conjunction else any(matches)
        technical = f"{operator}(" + ", ".join(label for _, label, _ in results) + ")"
        expression = {operator: [state for _, _, state in results]}
    else:
        matched, technical = _selector_match(selector, candidates)
        expression = selector.model_dump(mode="json")
    return (
        matched,
        technical,
        {
            **expression,
            "description": selector.description,
            "soft": selector.soft,
            "layer_id": layer_id,
            "matched": matched,
            "satisfied": matched != conflict,
        },
    )


def _selector_match(
    selector: UUIDRequirement | IDRequirement | TagRequirement,
    candidates: list[CompositionConfig],
) -> tuple[bool, str]:
    """Return the match status and technical label for an overlay selector."""
    match selector:
        case UUIDRequirement(uuid=value):
            return any(candidate.uuid == value for candidate in candidates), f"uuid {value}"
        case IDRequirement(id=value):
            return any(candidate.id == value for candidate in candidates), f"id {value!r}"
        case TagRequirement(tag=tag):
            matched = any(
                tag.matches(candidate_tag)
                for candidate in candidates
                for candidate_tag in candidate.tags
            )
            return matched, f"tag {tag.root!r}"


def _evaluate_constraints(
    subtrees: list[tuple[Path, CompositionConfig]],
) -> tuple[dict[str, list[dict[str, object]]], list[str], list[str], list[str]]:
    """Collect template state, strict diagnostics, and advisory descriptions."""
    state: dict[str, list[dict[str, object]]] = {"requirements": [], "conflicts": []}
    missing: list[str] = []
    conflicts: list[str] = []
    advisory: list[str] = []
    for subtree, config in subtrees:
        if not (config.requirements or config.conflicts):
            continue
        candidates = [candidate for path, candidate in subtrees if path != subtree]
        for category, selectors, diagnostics, report_on_match, label in (
            ("requirements", config.requirements, missing, False, "unmet requirement"),
            ("conflicts", config.conflicts, conflicts, True, "overlay conflict"),
        ):
            for selector in selectors:
                matched, technical, result = _evaluate_selector(
                    selector, candidates, config.id, report_on_match
                )
                state[category].append(result)
                if matched != report_on_match:
                    continue
                if selector.soft:
                    advisory.append(selector.description or f"Advisory {label}")
                    continue
                message = f"{subtree / CONFIG_FILENAME}: {label} for {technical}"
                if selector.description:
                    message += f" ({selector.description})"
                diagnostics.append(message)
    return state, missing, conflicts, advisory


def _add_source(sources: dict[str, Path], destination: str, path: Path) -> None:
    """Record a source by output path and reject duplicate candidates in one layer."""
    if destination in sources:
        raise ValueError(
            f"{path}: ambiguous source for {destination}, also found {sources[destination]}"
        )
    sources[destination] = path


def _inventory(subtree: Path) -> _Layer:
    """Classify a subtree's root instruction file and files beneath ``.agents/``."""
    layer = _Layer()
    paths: list[Path] = []
    for path in sorted(subtree.iterdir()):
        if path.name == ".agents":
            paths.extend(directory_files(path))
        elif path.name in _ROOT_PAYLOAD:
            if not stat.S_ISREG(source_mode(path)):
                raise ValueError(f"{path}: expected a regular source file")
            paths.append(path)
        elif path.name.casefold() in _CLIENT_PAYLOAD | {".agents", "agents.md"}:
            layer.omitted.append(path)
        elif (
            path.name == ".github" and stat.S_ISDIR(path.lstat().st_mode) and not path.is_junction()
        ):
            layer.omitted.extend(
                candidate
                for name in ("copilot-instructions.md", "instructions")
                if (candidate := path / name).exists(follow_symlinks=False)
            )

    for path in sorted(paths, key=lambda source: source.relative_to(subtree).as_posix()):
        relative = path.relative_to(subtree)
        destination = relative.with_suffix("") if relative.suffix else relative
        if relative.suffix in {".j2", ".jinja2"} and destination.suffix:
            _add_source(layer.templates, destination.as_posix(), path)
        elif relative.suffix in {".yaml", ".yml"} and destination.suffix:
            layer.context_candidates[relative.as_posix()] = path
        else:
            _add_source(layer.static, relative.as_posix(), path)
    return layer


def _validate_context_values(value: object, active: set[int]) -> None:
    """Reject recursive aliases and unordered sets before merging context values."""
    if isinstance(value, (dict, list, tuple)):
        if id(value) in active:
            raise ValueError("recursive YAML aliases are unsupported")
        active.add(id(value))
        children = value.values() if isinstance(value, dict) else value
        for child in children:
            _validate_context_values(child, active)
        active.remove(id(value))
    elif isinstance(value, set):
        raise ValueError("unordered YAML sets are unsupported")


def _read_context(source: Path) -> dict[str, object]:
    """Read a safe, single YAML mapping and include its source path in parse errors."""
    try:
        # UniqueKeyLoader extends SafeLoader to reject duplicate mapping keys.
        document = yaml.load(  # nosec B506
            source.read_text(encoding="utf-8"), Loader=UniqueKeyLoader
        )
        if not isinstance(document, dict):
            raise ValueError("expected a single YAML mapping")
        _validate_context_values(document, set())
        return document
    except (ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{source}: {error}") from error


def _merge_context(base: dict[str, object], overlay: dict[str, object]) -> dict[str, object]:
    """Merge mapping pairs recursively, replacing all other values from the later layer."""
    merged = base.copy()
    for key, value in overlay.items():
        prior = merged.get(key)
        merged[key] = (
            _merge_context(prior, value)
            if isinstance(prior, dict) and isinstance(value, dict)
            else value
        )
    return merged


def render_composition(
    source_root: Path,
    entry: Path | str | Sequence[Path | str],
    *,
    allow_unmet_requirements: bool = False,
    unmet_requirements: list[str] | None = None,
    allow_conflicts: bool = False,
    detected_conflicts: list[str] | None = None,
    advisory_messages: list[str] | None = None,
    inline: CompositionConfig | None = None,
    strict_payload: bool = False,
    creation_modes: dict[str, int] | None = None,
) -> dict[str, bytes]:
    """Render ordered catalog entries into project-relative output paths and bytes.

    Overlays contribute matching YAML sidecars in traversal order. The last
    template for each destination renders with the merged mapping. Plain
    files retain their original bytes.

    :param source_root: Directory bounding the catalog.
    :param entry: One path or a nonempty ordered sequence of paths to entries.
        Entries may be local paths, bundled selectors, or source URLs. Layers
        shared across entries retain their first position in the composition.
    :param allow_unmet_requirements: Continue rendering despite unsatisfied selectors.
    :param unmet_requirements: Optional list to append unsatisfied selector diagnostics to.
    :param allow_conflicts: Continue rendering despite declared overlay conflicts.
    :param detected_conflicts: Optional list to append matched conflict diagnostics to.
    :param advisory_messages: Optional list to collect triggered soft constraint warnings.
    :param inline: Optional composition declared at the source root without payload files.
    :param strict_payload: Reject recognizable client payload outside the managed layout.
    :param creation_modes: Optional mapping to receive the new-file modes of rendered outputs.
    :returns: Desired output bytes keyed by sorted POSIX-relative paths.
    :raises ValueError: If catalog traversal, source validation, or rendering fails.
    """
    try:
        with ExitStack() as resources:
            entries = (entry,) if isinstance(entry, (Path, str)) else entry
            sources = CompositionSources(resources)
            inline_root = source_root.resolve() if inline is not None else None
            if inline_root is not None and inline is not None:
                sources.inline[inline_root] = inline
                entries = (Path("."),)
            subtrees = list(_ordered_subtrees(source_root, entries, sources))
            return _render_layers(
                subtrees,
                allow_unmet_requirements,
                unmet_requirements,
                allow_conflicts,
                detected_conflicts,
                advisory_messages,
                sandbox_templates=sources.has_remote_sources,
                inline_root=inline_root,
                strict_payload=strict_payload,
                creation_modes=creation_modes,
            )
    except OSError as error:
        raise ValueError(str(error)) from error


def _render_layers(
    subtrees: list[tuple[Path, CompositionConfig]],
    allow_unmet_requirements: bool,
    unmet_requirements: list[str] | None,
    allow_conflicts: bool,
    detected_conflicts: list[str] | None,
    advisory_messages: list[str] | None,
    *,
    sandbox_templates: bool,
    inline_root: Path | None,
    strict_payload: bool,
    creation_modes: dict[str, int] | None,
) -> dict[str, bytes]:
    """Render the ordered layers while their sources remain available."""
    state, missing, conflicts, advisory = _evaluate_constraints(subtrees)
    if advisory_messages is not None:
        advisory_messages.extend(advisory)
    else:
        for message in advisory:
            warn(message, stacklevel=2)
    if unmet_requirements is not None:
        unmet_requirements.extend(missing)
    if detected_conflicts is not None:
        detected_conflicts.extend(conflicts)
    blocked = ([] if allow_unmet_requirements else missing) + ([] if allow_conflicts else conflicts)
    if blocked:
        raise ValueError("\n".join(blocked))
    layers = [
        (_inventory(subtree), config) for subtree, config in subtrees if subtree != inline_root
    ]
    if any(subtree == inline_root and config.file_modes for subtree, config in subtrees):
        raise ValueError("file_modes must be declared in a layer containing the named outputs")
    omitted = [
        f"{path}: unsupported overlay payload; only AGENTS.md and .agents/ are managed"
        for layer, _ in layers
        for path in layer.omitted
    ]
    if strict_payload and omitted:
        raise ValueError("\n".join(omitted))
    if advisory_messages is not None:
        advisory_messages.extend(omitted)
    else:
        for message in omitted:
            warn(message, stacklevel=2)
    templates = {
        destination: source
        for layer, _ in layers
        for destination, source in layer.templates.items()
    }
    static: dict[str, Path] = {}
    contexts: dict[str, dict[str, object]] = {}
    explicit_modes: dict[tuple[str, Path], int] = {}
    for layer, config in layers:
        static.update(layer.static)
        layer_files = layer.static | layer.templates
        layer_contexts: dict[str, Path] = {}
        for filename, source in layer.context_candidates.items():
            destination = PurePosixPath(filename).with_suffix("").as_posix()
            if destination not in templates:
                if filename.startswith(".agents/"):
                    static[filename] = source
                    layer_files[filename] = source
                    continue
                raise ValueError(f"{source}: orphaned context for {destination}")
            _add_source(layer_contexts, destination, source)

        for destination, source in layer_contexts.items():
            contexts[destination] = _merge_context(
                contexts.get(destination, {}), _read_context(source)
            )
        for destination, mode in config.file_modes.items():
            if destination not in layer_files:
                raise ValueError(
                    f"{config.id}: file_modes names no output in this layer: {destination}"
                )
            explicit_modes[destination, layer_files[destination]] = int(mode, 8)

    for destination in sorted(static.keys() & templates.keys()):
        raise ValueError(
            f"{destination}: static source {static[destination]} "
            f"collides with {templates[destination]}"
        )

    paths = static | templates
    for destination in sorted(paths):
        for parent in PurePosixPath(destination).parents:
            if parent.as_posix() in paths:
                raise ValueError(f"{destination}: output ancestor {parent} is also a file")

    # Templates generate arbitrary project files, including Markdown and YAML.
    environment = SandboxedEnvironment if sandbox_templates else Environment
    renderer = environment(undefined=StrictUndefined, keep_trailing_newline=True, autoescape=False)
    renderer.filters.pop("random", None)
    desired: dict[str, bytes] = {}
    for destination, source in sorted(paths.items()):
        if destination in static:
            desired[destination] = source.read_bytes()
            continue
        try:
            template = renderer.from_string(source.read_text(encoding="utf-8"))
            context = contexts.get(destination, {})
            if "dotlayers" in context:
                raise ValueError("template context key 'dotlayers' is reserved")
            desired[destination] = template.render(context, dotlayers=state).encode("utf-8")
        except Exception as error:
            raise ValueError(f"{source}: {error}") from error
    if creation_modes is not None:
        for destination, source in paths.items():
            explicit = explicit_modes.get((destination, source))
            creation_modes[destination] = (
                explicit if explicit is not None else 0o666 | (source_mode(source) & 0o111)
            )
    return desired
