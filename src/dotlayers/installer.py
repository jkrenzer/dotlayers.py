"""Apply composition plans with locking, per-file recovery, and ownership tracking."""

from collections.abc import Mapping
from pathlib import Path

from dotlayers._atomic import atomic_write, exclusive_lock
from dotlayers._recovery import PendingMutation, recover_pending
from dotlayers.reconciliation import (
    LOCK_FILE,
    PENDING_FILE,
    STATE_FILE,
    Plan,
    encode_state,
    parse_state,
    plan_composition,
    project_root,
    read_target,
)


class ApplyError(ValueError):
    """Report an application failure along with paths already reconciled."""


def _finish_interrupted(root: Path) -> None:
    """Validate an interrupted mutation and finish its recovery under the apply lock."""
    raw = read_target(root, PENDING_FILE)
    if raw is None:
        return
    pending = PendingMutation.model_validate_json(raw)
    if pending.path in {STATE_FILE, LOCK_FILE, PENDING_FILE}:
        raise ValueError(f"{pending.path}: invalid recovery destination")
    read_target(root, pending.path)
    read_target(root, STATE_FILE)
    parse_state(pending.state_bytes())
    recover_pending(pending, root / PENDING_FILE, root / pending.path, root / STATE_FILE)


def _apply_changes(plan: Plan, creation_modes: Mapping[str, int] | None) -> None:
    """Journal and apply each operation, publishing updated ownership after each write."""
    current_state = plan.original_state
    owners = plan.owners.copy()
    completed: list[str] = []
    state = plan.root / STATE_FILE
    journal = plan.root / PENDING_FILE
    try:
        for change in plan.changes:
            destination = plan.root / change.path
            if (
                read_target(plan.root, change.path) != change.previous
                or read_target(plan.root, STATE_FILE) != current_state
            ):
                raise ValueError(f"{change.path}: content changed after planning")

            if change.owner is None:
                owners.pop(change.path, None)
            else:
                owners[change.path] = change.owner
            next_state = encode_state(owners)

            if change.previous != change.content:
                destination.parent.mkdir(parents=True, exist_ok=True)
                if read_target(plan.root, change.path) != change.previous:
                    raise ValueError(f"{change.path}: content changed before applying")
                pending = PendingMutation.prepare(
                    change.path, change.previous, change.content, current_state, next_state
                )
                pending.record(journal)
                if read_target(plan.root, change.path) != change.previous:
                    journal.unlink()
                    raise ValueError(f"{change.path}: content changed before writing")
                if change.content is None:
                    destination.unlink()
                else:
                    if change.previous is None:
                        mode = creation_modes.get(change.path, 0o666) if creation_modes else 0o666
                        atomic_write(destination, change.content, creating=True, creation_mode=mode)
                    else:
                        atomic_write(destination, change.content)

            if next_state != current_state:
                if read_target(plan.root, STATE_FILE) != current_state:
                    raise ValueError(f"{STATE_FILE}: ownership changed during apply")
                atomic_write(state, next_state, creating=current_state is None)
                current_state = next_state

            if change.previous != change.content:
                journal.unlink()
            completed.append(change.path)
    except (OSError, ValueError) as error:
        paths = ", ".join(completed) or "none"
        raise ApplyError(f"{error}. Completed paths: {paths}. Rerun apply to recover.") from error


def apply_composition(
    target: Path,
    desired: Mapping[str, bytes],
    *,
    adopt_agents_md: bool = False,
    adopt_identical: bool = False,
    creation_modes: Mapping[str, int] | None = None,
) -> Plan:
    """Reconcile an existing project with the complete rendered composition.

    Recover a pending apply when necessary and replan under the project
    lock before performing writes. Conflicts prevent the planned mutations.

    :param target: Existing project directory.
    :param desired: Desired output bytes keyed by POSIX-relative paths.
    :param adopt_agents_md: Permit adoption of an existing unowned ``AGENTS.md``.
    :param adopt_identical: Take ownership of byte-identical unowned outputs.
    :param creation_modes: Optional POSIX creation modes keyed by output path.
    :returns: The plan used by apply, including any conflicts.
    :raises ApplyError: If a planned mutation fails during execution.
    :raises ValueError: If destination validation or recovery fails.
    :raises OSError: If project locking or setup fails.
    """
    root = project_root(target)
    if read_target(root, PENDING_FILE) is None:
        initial = plan_composition(
            root, desired, adopt_agents_md=adopt_agents_md, adopt_identical=adopt_identical
        )
        if not initial.changes or any(change.action == "conflict" for change in initial.changes):
            return initial

    # Validate before opening the lock and replan after acquiring it.
    read_target(root, LOCK_FILE)
    (root / LOCK_FILE).parent.mkdir(exist_ok=True)
    read_target(root, LOCK_FILE)
    with exclusive_lock(root / LOCK_FILE):
        _finish_interrupted(root)
        plan = plan_composition(
            root, desired, adopt_agents_md=adopt_agents_md, adopt_identical=adopt_identical
        )
        if not any(change.action == "conflict" for change in plan.changes):
            _apply_changes(plan, creation_modes)
        return plan
