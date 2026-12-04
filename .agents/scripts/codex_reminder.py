#!/usr/bin/env python3
"""Queue a one-shot self-reminder through the installed Codex CLI."""

import argparse
import atexit
import json
import math
import os
import signal
import subprocess  # nosec B404
import sys
import time
from datetime import UTC, datetime, timedelta
from types import FrameType


class Reminder:
    """Own delivery state and best-effort abort notification."""

    def __init__(self, args: argparse.Namespace, due: datetime) -> None:
        """Store validated settings and register cleanup."""
        self.args = args
        self.settings = json.dumps(
            {
                "thread": args.thread,
                "message": args.message,
                "due": due.isoformat(),
                "after": args.after,
                "at": args.at,
                "resume": args.resume,
                "codex": args.codex,
                "timeout": args.timeout,
                "pid": os.getpid(),
            },
            ensure_ascii=False,
        )
        self.finished = False
        self.reason = "process exited before reminder delivery"
        atexit.register(self.abort)

    def send(self, message: str, *, resume: bool = False) -> None:
        """Queue text without shell interpolation; fail on CLI errors."""
        command = [
            self.args.codex,
            "queue",
            "--thread",
            self.args.thread,
            "--message",
            message,
        ]
        if resume:
            command.append("--resume")
        # Invoke the configured CLI directly; message text is a single argument.
        result = subprocess.run(  # nosec B603
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=self.args.timeout,
        )
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
        if result.returncode:
            raise RuntimeError(f"codex queue exited {result.returncode}: {result.stderr.strip()}")

    def interrupted(self, signum: int, frame: FrameType | None) -> None:
        """Convert handled signals into orderly exit with a reason."""
        self.reason = f"received {signal.Signals(signum).name}"
        raise SystemExit(128 + signum)

    def abort(self) -> None:
        """Attempt exactly one abort notification if delivery did not finish."""
        if self.finished:
            return
        self.finished = True
        message = f"Reminder aborted: {self.reason}. Settings: {self.settings}"
        print(message, file=sys.stderr, flush=True)
        try:
            self.send(message)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Abort notification failed: {error}", file=sys.stderr)


def parse_args() -> tuple[argparse.Namespace, datetime]:
    """Parse settings and reject invalid schedules before activation."""
    parser = argparse.ArgumentParser(
        description=(
            "Codex agents: schedule a one-shot prompt to your own session so you "
            "can check progress or resume work later. Run from repository root."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Agent workflow:
  1. Set --message to a self-contained instruction for your future turn.
  2. Use --after SECONDS or --at TIMESTAMP with an explicit UTC offset.
  3. Target your session with --thread UUID (defaults to CODEX_THREAD_ID).
  4. Run as a managed background job; keep process alive until delivery.
     Add --resume to request waking an inactive session when reminder is due.
  5. Check activation success and retain PID; cancel with kill PID (SIGTERM).

Examples (from repository root):
  python .agents/scripts/codex_reminder.py --after 300 \\
    --message "Check test results and continue pending work" --resume &
  python .agents/scripts/codex_reminder.py --thread SESSION_UUID \\
    --at 2030-01-01T09:00:00+01:00 --message "Resume checks" --resume &

Activation sends settings to session and stdout. Handled interrupts or early
exit attempt an abort message with reason. CLI failures also report locally.
Queue success does not prove processing; --resume may only emit a warning
if wake-up fails. No persistence across process/container shutdown; SIGKILL
cannot run cleanup. Claude Code agents should use internal scheduling instead.
""",
    )
    parser.add_argument(
        "--thread",
        default=os.environ.get("CODEX_THREAD_ID"),
        help="Target session UUID or exact name; default: CODEX_THREAD_ID.",
    )
    parser.add_argument(
        "--message",
        required=True,
        help="Prompt for your future turn; include task context and next action.",
    )
    schedule = parser.add_mutually_exclusive_group(required=True)
    schedule.add_argument("--after", type=float, help="Delay in seconds (> 0).")
    schedule.add_argument("--at", help="Future ISO 8601 timestamp with UTC offset.")
    parser.add_argument("--resume", action="store_true", help="Try resuming on delivery.")
    parser.add_argument("--codex", default="codex", help="Codex executable.")
    parser.add_argument("--timeout", type=float, default=30, help="CLI timeout seconds.")
    args = parser.parse_args()
    if not args.thread or not args.thread.strip() or not args.message.strip():
        parser.error("nonempty --thread (or CODEX_THREAD_ID) and --message required")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be finite and positive")
    now = datetime.now(UTC)
    try:
        if args.after is not None:
            if not math.isfinite(args.after) or args.after <= 0:
                raise ValueError("--after must be finite and positive")
            due = now + timedelta(seconds=args.after)
        else:
            due = datetime.fromisoformat(args.at)
            if due.utcoffset() is None:
                raise ValueError("--at requires a UTC offset")
            due = due.astimezone(UTC)
        if due <= now:
            raise ValueError("scheduled time must be in the future")
    except (ValueError, OverflowError) as error:
        parser.error(str(error))
    return args, due


def main() -> int:
    """Activate, wait, and deliver; report failure through exit cleanup."""
    args, due = parse_args()
    reminder = Reminder(args, due)
    signals = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGHUP"):
        signals.append(signal.SIGHUP)
    previous = {sig: signal.signal(sig, reminder.interrupted) for sig in signals}
    try:
        reminder.send(f"Reminder activated successfully. Settings: {reminder.settings}")
        print(
            f"Reminder activated successfully. Settings: {reminder.settings}",
            flush=True,
        )
        while (remaining := (due - datetime.now(UTC)).total_seconds()) > 0:
            time.sleep(min(remaining, 1))
        reminder.send(args.message, resume=args.resume)
        reminder.finished = True
        print("Reminder queued successfully.", flush=True)
        return 0
    except KeyboardInterrupt:
        reminder.reason = "keyboard interrupt"
        return 130
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        reminder.reason = f"{type(error).__name__}: {error}"
        return 1
    except Exception as error:
        reminder.reason = f"unexpected {type(error).__name__}: {error}"
        raise
    finally:
        # Ignore repeated signals while sending abort notification.
        for sig in previous:
            signal.signal(sig, signal.SIG_IGN)
        reminder.abort()
        atexit.unregister(reminder.abort)
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    sys.exit(main())
