"""Watch an Agent Mail inbox and nudge an agent when new delivery events arrive.

The watcher polls ``am inbox-events`` for durable inbox events. By default it
prints a terminal bell and a short notice for each event; an optional command
can instead receive the event as JSON on stdin for integration with an agent
runner or notification service. The delivery cursor is saved under the user's
cache directory so the watcher can resume after a restart.
"""

import argparse
import hashlib
import json
import math
import os
import subprocess  # nosec B404 - runs the local am CLI and an operator-supplied notifier
import sys
import time
from pathlib import Path
from typing import Any

EXIT_DELIVERED = 0
EXIT_ERROR = 1
EXIT_TIMEOUT = 3
DEFAULT_WAIT_TIMEOUT = 30.0


def parse_args() -> argparse.Namespace:
    """Parse watcher options from the command line and environment.

    :returns: Validated inbox identity, polling options, and optional notifier command.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project",
        default=os.environ.get("AGENT_MAIL_PROJECT", str(Path.cwd())),
        help="Agent Mail project path or slug (default: AGENT_MAIL_PROJECT or cwd)",
    )
    parser.add_argument(
        "--agent",
        default=os.environ.get("AGENT_MAIL_AGENT", os.environ.get("AGENT_NAME")),
        help="Inbox agent name (default: AGENT_MAIL_AGENT or AGENT_NAME)",
        required=os.environ.get("AGENT_MAIL_AGENT") is None
        and os.environ.get("AGENT_NAME") is None,
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=2.0,
        help="Seconds between inbox checks (default: 2)",
    )
    parser.add_argument(
        "--cursor-file",
        type=Path,
        help="Path for the saved delivery cursor (default: user cache directory)",
    )
    parser.add_argument(
        "--after",
        type=int,
        help="Start after this delivery cursor instead of the saved cursor or current inbox tail",
    )
    parser.add_argument(
        "--wait-timeout",
        type=float,
        default=DEFAULT_WAIT_TIMEOUT,
        help=(
            "Wait for mail and exit as soon as any arrives; return status 3 if this many "
            f"seconds elapse (default: {DEFAULT_WAIT_TIMEOUT:g})"
        ),
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Watch continuously instead of exiting after one delivery or timeout",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Save the starting cursor (--after, else the current inbox tail), print it, and exit",
    )
    parser.add_argument(
        "--notify-command",
        nargs=argparse.REMAINDER,
        help="Run this command for each event, sending the event JSON to its stdin",
    )
    args = parser.parse_args()
    if args.poll_interval <= 0:
        parser.error("--poll-interval must be greater than zero")
    if args.notify_command == []:
        parser.error("--notify-command requires a command")
    if args.after is not None and args.after < 0:
        parser.error("--after must be a non-negative delivery cursor")
    if args.wait_timeout is not None and (
        not math.isfinite(args.wait_timeout) or args.wait_timeout < 0
    ):
        parser.error("--wait-timeout must be a finite, non-negative number")
    return args


def default_cursor_file(project: str, agent: str) -> Path:
    """Return a cache path keyed by the project and agent identifiers.

    Use ``XDG_CACHE_HOME`` when configured, otherwise use the user's cache directory.
    """
    cache_root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    identity = hashlib.sha256(f"{project}\0{agent}".encode()).hexdigest()[:24]
    return cache_root / "agent-mail" / "inbox-nudge" / f"{identity}.cursor"


def run_inbox_events(
    project: str, agent: str, *, after: int | None = None, position_now: bool = False
) -> dict[str, Any]:
    """Read one page from the durable Agent Mail event stream.

    :param project: Agent Mail project key.
    :param agent: Recipient inbox name.
    :param after: Last processed delivery cursor, if known.
    :param position_now: Request the current stream position without events.
    :returns: Validated response containing the next cursor.
    :raises RuntimeError: If the Agent Mail command reports failure.
    :raises ValueError: If the response is malformed.
    """
    command = ["am", "inbox-events", "--json", "--project", project, "--agent", agent]
    if position_now:
        command.append("--position-now")
    elif after is not None:
        command.extend(["--after", str(after)])

    result = subprocess.run(
        command, capture_output=True, text=True
    )  # nosec B603 - fixed argv, no shell
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"am inbox-events exited with status {result.returncode}: {details}")
    response: Any = json.loads(result.stdout)
    if not isinstance(response, dict):
        raise ValueError("am inbox-events returned JSON that is not an object")
    if response.get("status") == "error":
        raise RuntimeError(f"am inbox-events failed: {response.get('message', response)}")
    if not isinstance(response.get("events"), list) and not position_now:
        raise ValueError("am inbox-events response is missing its events list")
    if not isinstance(response.get("next_cursor"), int):
        raise ValueError("am inbox-events response is missing its integer next_cursor")
    return response


def save_cursor(path: Path, cursor: int) -> None:
    """Replace the cursor file with the last fully processed delivery cursor.

    Create its parent directory if needed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(f"{cursor}\n", encoding="utf-8")
    temporary_path.replace(path)


def load_cursor(path: Path) -> int | None:
    """Read a saved nonnegative cursor or return ``None`` for a missing file.

    :raises ValueError: If the file does not contain a valid cursor.
    """
    if not path.exists():
        return None
    try:
        cursor = int(path.read_text(encoding="utf-8").strip())
    except ValueError as error:
        raise ValueError(f"Invalid delivery cursor in {path}") from error
    if cursor < 0:
        raise ValueError(f"Invalid negative delivery cursor in {path}")
    return cursor


def nudge(event: Any, agent: str, command: list[str] | None) -> None:
    """Notify the inbox recipient about a single event.

    :param event: Event returned by the Agent Mail stream.
    :param agent: Inbox name for the terminal notice.
    :param command: Optional command receiving event JSON on standard input.
    :raises subprocess.CalledProcessError: If the command exits unsuccessfully.
    """
    if command:
        subprocess.run(  # nosec B603 - operator-supplied argv, no shell
            command,
            input=json.dumps(event, ensure_ascii=False) + "\n",
            check=True,
            text=True,
        )
        return

    subject = ""
    if isinstance(event, dict):
        subject = str(event.get("subject") or event.get("message_subject") or "")
    summary = f": {subject}" if subject else ""
    print(f"\aNew Agent Mail for {agent}{summary}", flush=True)


def starting_cursor(args: argparse.Namespace, cursor_file: Path) -> int:
    """Choose an explicit cursor, the cached cursor, or the current stream tail.

    Persist the current tail when initializing a new cursor.
    """
    if args.after is not None:
        cursor = args.after
        save_cursor(cursor_file, cursor)
    else:
        cursor = load_cursor(cursor_file)

    if cursor is None:
        initial = run_inbox_events(args.project, args.agent, position_now=True)
        cursor = initial["next_cursor"]
        save_cursor(cursor_file, cursor)
    return cursor


def poll_and_nudge(
    args: argparse.Namespace, cursor_file: Path, cursor: int
) -> tuple[int, list[Any], bool]:
    """Deliver notifications for one page before persisting its cursor.

    :param args: Parsed inbox and notification options.
    :param cursor_file: Cache path for the acknowledged cursor.
    :param cursor: Last processed delivery cursor.
    :returns: Next cursor, the delivered events, and whether more pages are
        available.
    """
    page = run_inbox_events(args.project, args.agent, after=cursor)
    events = page["events"]
    for event in events:
        nudge(event, args.agent, args.notify_command)

    next_cursor = page["next_cursor"]
    has_more = bool(page.get("has_more"))
    if has_more and (not events or next_cursor <= cursor):
        raise ValueError("Inbox event stream reported more events without cursor progress")
    save_cursor(cursor_file, next_cursor)
    return next_cursor, events, has_more


def watch(args: argparse.Namespace) -> None:
    """Poll until interrupted, draining available pages before sleeping between polls."""
    cursor_file = args.cursor_file or default_cursor_file(args.project, args.agent)
    cursor = starting_cursor(args, cursor_file)

    while True:
        cursor, _, has_more = poll_and_nudge(args, cursor_file, cursor)
        if has_more:
            continue
        time.sleep(args.poll_interval)


def wait_once(args: argparse.Namespace) -> int:
    """Poll for one delivery window, including one poll when the timeout is zero.

    :returns: Zero for a delivery, or three if the wait expires.
    """
    cursor_file = args.cursor_file or default_cursor_file(args.project, args.agent)
    cursor = starting_cursor(args, cursor_file)
    deadline = time.monotonic() + args.wait_timeout

    while True:
        cursor, events, has_more = poll_and_nudge(args, cursor_file, cursor)
        if events:
            for event in events:
                print(json.dumps(event, ensure_ascii=False), flush=True)
            print(
                f"inbox_status=delivered agent={args.agent} cursor={cursor} count={len(events)}",
                flush=True,
            )
            return EXIT_DELIVERED
        if has_more:
            continue

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print(f"inbox_status=timeout agent={args.agent} cursor={cursor}", flush=True)
            return EXIT_TIMEOUT
        time.sleep(min(args.poll_interval, remaining))


def init_cursor(args: argparse.Namespace) -> int:
    """Save the starting cursor (explicit, else the current tail) and report it."""
    cursor_file = args.cursor_file or default_cursor_file(args.project, args.agent)
    if args.after is not None:
        cursor = args.after
    else:
        cursor = run_inbox_events(args.project, args.agent, position_now=True)["next_cursor"]
    save_cursor(cursor_file, cursor)
    print(f"inbox_status=initialized agent={args.agent} cursor={cursor}", flush=True)
    return EXIT_DELIVERED


def main() -> int:
    """Dispatch to cursor initialization, continuous watching, or a one-shot wait.

    :returns: Zero for delivery, three for timeout, one for operational
        failure, or 130 for a keyboard interrupt.
    """
    args = parse_args()
    try:
        if args.init:
            return init_cursor(args)
        if not args.watch:
            return wait_once(args)
        watch(args)
    except KeyboardInterrupt:
        print("\nInbox watcher stopped.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Inbox watcher error: {error}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_DELIVERED


if __name__ == "__main__":
    raise SystemExit(main())
