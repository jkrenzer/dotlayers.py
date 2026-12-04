"""Expose the installed ``dotlayers`` console command and its composition operations."""

import json
import os
import sys
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from dotlayers.checker import check_structure
from dotlayers.composition_config import CompositionConfig
from dotlayers.composition_render import render_composition
from dotlayers.installer import apply_composition
from dotlayers.project_config import load_project_config
from dotlayers.reconciliation import plan_composition, project_root
from dotlayers.resources import DEFAULT_ENTRY, builtin_source_root
from dotlayers.scaffold import scaffold_composition
from dotlayers.search import search_overlays


def main(argv: Sequence[str] | None = None) -> int:
    """Run the selected composition command.

    Plan and check inspect the target. Apply can create, update, or remove
    owned content. Supply a catalog with ``--source-root`` and select its
    entries with repeatable ``--entry``. Scaffold creates a new manifest with a generated UUID4.

    :param argv: Arguments excluding the executable name, or ``None`` to use
        the process command line.
    :returns: Zero on success, one for conflicts or pending changes in check
        mode, including structure diagnostics, and two for configuration or
        operational errors.
    :raises SystemExit: If argparse handles help, version, or invalid arguments.
    """
    parser = ArgumentParser(
        prog="dotlayers", description="Compose portable project instructions and agent resources."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('dotlayers')}")
    commands = parser.add_subparsers(dest="command", required=True)
    scaffold = commands.add_parser("scaffold", help="Create or complete a composition manifest")
    scaffold.add_argument("subtree", type=Path, help="directory for the new manifest")
    scaffold.add_argument("--name", help="friendly name when absent from the manifest")
    scaffold.add_argument("--id", help="layer ID when absent from the manifest")
    search = commands.add_parser("search", help="Find overlays across catalogs")
    search.add_argument(
        "query", help="boolean expression of tag, readme, file, grep, or similar terms"
    )
    search.add_argument(
        "--source", action="append", default=[], help="catalog path, alias, or URL (repeatable)"
    )
    search.add_argument(
        "--project", type=Path, default=Path("."), help="directory with project dotlayers.yaml"
    )
    search.add_argument(
        "--json", action="store_true", help="output structured matches and diagnostics"
    )
    search.add_argument("--min-score", type=float, default=75, help="fuzzy score cutoff (0–100)")
    for name, help_text in (
        ("plan", "Preview project changes"),
        ("apply", "Reconcile the selected composition"),
        ("check", "Check composition and project structure"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("target", type=Path, help="existing project directory")
        command.add_argument("--source-root", type=Path, help="custom template catalog")
        command.add_argument(
            "--entry",
            action="append",
            help="catalog entry or source URL (repeatable, applied in order)",
        )
        command.add_argument(
            "--manual-requirements",
            action="store_true",
            help="continue and report any unsatisfied overlay requirements",
        )
        command.add_argument(
            "--manual-conflicts",
            action="store_true",
            help="continue and report any declared overlay conflicts",
        )
        command.add_argument(
            "--strict-payload",
            action="store_true",
            help="fail if an overlay contains unsupported client payload",
        )
        if name != "check":
            command.add_argument(
                "--adopt-identical",
                action="store_true",
                help="take ownership of byte-identical existing outputs",
            )
            command.add_argument(
                "--adopt-agents-md",
                action="store_true",
                help="add a managed region to an existing AGENTS.md",
            )
    args = parser.parse_args(argv)
    missing: list[str] = []
    conflicts: list[str] = []
    advisory: list[str] = []
    try:
        return _execute(args, missing, conflicts, advisory)
    finally:
        if advisory:
            sys.stdout.flush()
            for message in advisory:
                print(f"dotlayers: warning: {message}", file=sys.stderr)
        for diagnostics, manual_flag, heading in (
            (missing, "manual_requirements", "unmet composition requirements"),
            (conflicts, "manual_conflicts", "declared overlay conflicts"),
        ):
            if diagnostics and getattr(args, manual_flag):
                sys.stdout.flush()
                print(f"dotlayers: warning: {heading}", file=sys.stderr)
                for message in diagnostics:
                    print(f"  {message}", file=sys.stderr)


def _execute(args: Namespace, missing: list[str], conflicts: list[str], advisory: list[str]) -> int:
    """Execute one command and collect overlay diagnostics for the caller."""
    creation_modes: dict[str, int] | None = (
        {} if args.command == "apply" and os.name == "posix" else None
    )

    def render(
        source: Path,
        entries: Path | list[str] = DEFAULT_ENTRY,
        inline: CompositionConfig | None = None,
    ) -> dict[str, bytes]:
        """Render the selected entries using the command's requirement policy."""
        return render_composition(
            source,
            entries,
            inline=inline,
            allow_unmet_requirements=args.manual_requirements,
            unmet_requirements=missing,
            allow_conflicts=args.manual_conflicts,
            detected_conflicts=conflicts,
            advisory_messages=advisory,
            strict_payload=args.strict_payload,
            creation_modes=creation_modes,
        )

    try:
        if args.command == "scaffold":
            manifest = scaffold_composition(args.subtree, name=args.name, layer_id=args.id)
            print(f"scaffold: {manifest}")
            return 0
        if args.command == "search":
            return _print_search(args)
        config = None
        if args.source_root is None and args.entry is None:
            config = load_project_config(project_root(args.target))
        if config is not None:
            if config.compose is None:
                raise ValueError("dotlayers.yaml has no default composition; select --entry")
            target = project_root(args.target)
            if isinstance(config.compose, CompositionConfig):
                desired = render(target, inline=config.compose)
            else:
                desired = render(target, [Path(config.compose).parent.as_posix()])
        elif args.source_root is None:
            with builtin_source_root() as source:
                desired = render(source, args.entry if args.entry is not None else DEFAULT_ENTRY)
        else:
            desired = render(
                args.source_root, args.entry if args.entry is not None else DEFAULT_ENTRY
            )

        adopt: bool = getattr(args, "adopt_agents_md", False)
        adopt_identical = getattr(args, "adopt_identical", False)
        if args.command == "apply":
            plan = apply_composition(
                args.target,
                desired,
                adopt_agents_md=adopt,
                adopt_identical=adopt_identical,
                creation_modes=creation_modes,
            )
        else:
            plan = plan_composition(
                args.target, desired, adopt_agents_md=adopt, adopt_identical=adopt_identical
            )
        issues = check_structure(plan.root, composed=desired) if args.command == "check" else ()
    except (OSError, ValueError) as error:
        print(f"dotlayers: {error}", file=sys.stderr)
        return 2

    for change in plan.changes:
        suffix = f" ({change.reason})" if change.reason else ""
        print(f"{change.action}: {change.path}{suffix}")
    for issue in issues:
        print(f"dotlayers: {issue}", file=sys.stderr)
    if not plan.changes and not issues:
        print("No changes.")
    if any(change.action == "conflict" for change in plan.changes):
        if args.command == "apply":
            print("Apply blocked by destination conflicts.", file=sys.stderr)
        return 1
    return int(args.command == "check" and bool(plan.changes or issues))


def _print_search(args: Namespace) -> int:
    """Print human-readable or structured results, including partial-search errors."""
    if not 0 <= args.min_score <= 100:
        raise ValueError("--min-score must be between 0 and 100")
    results, diagnostics = search_overlays(args.query, args.source, args.project, args.min_score)
    if args.json:
        print(json.dumps({"results": results, "diagnostics": diagnostics}, ensure_ascii=True))
    else:
        for result in results:
            source = f"{result['source_root']}/" if result["source_root"] else ""
            print(f"{result['name']} [{result['id']}]  {source}{result['entry']}")
            if result["tags"]:
                print(f"  tags: {', '.join(result['tags'])}")
            for match in result["matches"]:
                if "score" in match:
                    print(
                        f"  {match['score']:.1f} similarity ({match['matched_field']}): "
                        f"{match['excerpt']}"
                    )
                elif "path" in match:
                    line = f":{match['line']}" if "line" in match else ""
                    excerpt = f": {match['excerpt']}" if "excerpt" in match else ""
                    print(f"  {match['path']}{line}{excerpt}")
        for diagnostic in diagnostics:
            print(f"dotlayers: search incomplete: {diagnostic}", file=sys.stderr)
        if not results and not diagnostics:
            print("No matching overlays.")
    return 2 if diagnostics else (0 if results else 1)
