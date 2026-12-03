"""Expose the installed ``dot-agents`` console command and its composition operations."""

import sys
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from dot_agents.checker import check_structure
from dot_agents.composition_render import render_composition
from dot_agents.installer import apply_composition
from dot_agents.reconciliation import plan_composition
from dot_agents.resources import DEFAULT_ENTRY, builtin_source_root
from dot_agents.scaffold import scaffold_composition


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
        prog="dot-agents", description="Compose portable project instructions and agent resources."
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('dot-agents-directory')}"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    scaffold = commands.add_parser("scaffold", help="Create or complete a composition manifest")
    scaffold.add_argument("subtree", type=Path, help="directory for the new manifest")
    scaffold.add_argument("--name", help="friendly name when absent from the manifest")
    scaffold.add_argument("--id", help="layer ID when absent from the manifest")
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
        if name != "check":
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
                print(f"dot-agents: warning: {message}", file=sys.stderr)
        for diagnostics, manual_flag, heading in (
            (missing, "manual_requirements", "unmet composition requirements"),
            (conflicts, "manual_conflicts", "declared overlay conflicts"),
        ):
            if diagnostics and getattr(args, manual_flag):
                sys.stdout.flush()
                print(f"dot-agents: warning: {heading}", file=sys.stderr)
                for message in diagnostics:
                    print(f"  {message}", file=sys.stderr)


def _execute(args: Namespace, missing: list[str], conflicts: list[str], advisory: list[str]) -> int:
    """Execute one command and collect overlay diagnostics for the caller."""

    def render(source: Path) -> dict[str, bytes]:
        """Render the selected entries using the command's requirement policy."""
        return render_composition(
            source,
            args.entry if args.entry is not None else DEFAULT_ENTRY,
            allow_unmet_requirements=args.manual_requirements,
            unmet_requirements=missing,
            allow_conflicts=args.manual_conflicts,
            detected_conflicts=conflicts,
            advisory_messages=advisory,
        )

    try:
        if args.command == "scaffold":
            manifest = scaffold_composition(args.subtree, name=args.name, layer_id=args.id)
            print(f"scaffold: {manifest}")
            return 0
        if args.source_root is None:
            with builtin_source_root() as source:
                desired = render(source)
        else:
            desired = render(args.source_root)

        adopt: bool = getattr(args, "adopt_agents_md", False)
        operation = apply_composition if args.command == "apply" else plan_composition
        plan = operation(args.target, desired, adopt_agents_md=adopt)
        issues = check_structure(plan.root) if args.command == "check" else ()
    except (OSError, ValueError) as error:
        print(f"dot-agents: {error}", file=sys.stderr)
        return 2

    for change in plan.changes:
        suffix = f" ({change.reason})" if change.reason else ""
        print(f"{change.action}: {change.path}{suffix}")
    for issue in issues:
        print(f"dot-agents: {issue}", file=sys.stderr)
    if not plan.changes and not issues:
        print("No changes.")
    if any(change.action == "conflict" for change in plan.changes):
        if args.command == "apply":
            print("Apply blocked by destination conflicts.", file=sys.stderr)
        return 1
    return int(args.command == "check" and bool(plan.changes or issues))
