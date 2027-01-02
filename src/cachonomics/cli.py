"""Command line interface for cachonomics."""

from __future__ import annotations

import argparse
import contextlib
import math
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from cachonomics import __version__
from cachonomics.analyze import build_report, merge_sessions
from cachonomics.model import Session
from cachonomics.pricing import Pricing
from cachonomics.render import github, jsondoc, markdown, text
from cachonomics.sources import codex, discover_files, load_file, parse_stdin
from cachonomics.watch import DEFAULT_INTERVAL_SECONDS, run_watch

DEFAULT_CLAUDE_DIR = Path.home() / ".claude" / "projects"


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="cachonomics",
        description="Prompt-cache forensics for coding-agent sessions.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="command")
    report = sub.add_parser(
        "report",
        help="analyze transcripts and print a cache report",
        description="Analyze transcripts and print a cache report.",
    )
    report.add_argument(
        "paths",
        nargs="*",
        type=Path,
        metavar="PATH",
        help=(
            "transcript files or directories "
            "(default: ~/.claude/projects; '-' reads Claude, Codex or Gemini JSONL "
            "from stdin, detected from the first 100 JSON records)"
        ),
    )
    output = report.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", dest="as_json", help="machine-readable JSON")
    output.add_argument("--markdown", action="store_true", help="GitHub-flavored Markdown")
    output.add_argument(
        "--github",
        action="store_true",
        help="GitHub Actions workflow commands (inline log/PR annotations)",
    )
    report.add_argument(
        "--quiet",
        action="store_true",
        help="text output: print only the totals summary",
    )
    report.add_argument(
        "--since",
        type=_parse_since,
        metavar="DATE",
        help=(
            "only requests at or after this ISO date (UTC when no timezone); "
            "drops requests without timestamps and runs before break detection"
        ),
    )
    report.add_argument(
        "--session",
        metavar="ID",
        help="only sessions whose id contains this text",
    )
    report.add_argument(
        "--pricing",
        type=Path,
        metavar="FILE",
        help="JSON pricing overrides (see README)",
    )
    report.add_argument(
        "--ttl",
        type=_parse_ttl,
        metavar="SECONDS",
        help=(
            "cache TTL used to classify breaks "
            "(default: 300, or 3600 when 1h cache writes are present)"
        ),
    )
    report.add_argument(
        "--min-break-tokens",
        type=_non_negative_int,
        default=1024,
        metavar="N",
        help="ignore breaks on prompts smaller than N tokens (default: 1024)",
    )
    report.add_argument(
        "--top",
        type=_non_negative_int,
        default=10,
        metavar="N",
        help="maximum breaks listed (default: 10)",
    )
    report.add_argument(
        "--fail-over-budget",
        type=_non_negative_float,
        metavar="USD",
        help="exit 1 when the estimated cost exceeds this many US dollars (CI gate)",
    )
    report.add_argument(
        "--fail-over-waste",
        type=_non_negative_float,
        metavar="USD",
        help=(
            "exit 1 when the estimated cost wasted on cache breaks exceeds "
            "this many US dollars (CI gate)"
        ),
    )
    report.add_argument("--no-color", action="store_true", help="disable ANSI colors")
    report.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE",
        help=(
            "write the report to FILE instead of stdout (plain text when the "
            "text renderer is used; ANSI colors are never written to a file)"
        ),
    )
    watch = sub.add_parser(
        "watch",
        help="watch transcripts live and alert on new cache breaks",
        description=(
            "Poll transcript files and print one line per NEW cache break as it "
            "happens, so habits can be fixed mid-session. The first scan prints "
            "only a status line; later scans alert on breaks they have not seen."
        ),
    )
    watch.add_argument(
        "paths",
        nargs="*",
        type=Path,
        metavar="PATH",
        help=(
            "transcript files or directories "
            "(default: ~/.claude/projects; missing paths are retried each scan)"
        ),
    )
    watch.add_argument(
        "--interval",
        type=_positive_float,
        default=DEFAULT_INTERVAL_SECONDS,
        metavar="SECONDS",
        help="seconds between scans (default: 5)",
    )
    watch.add_argument(
        "--once",
        action="store_true",
        help="scan once, print the status line and exit (for cron/CI)",
    )
    watch.add_argument(
        "--pricing",
        type=Path,
        metavar="FILE",
        help="JSON pricing overrides (see README)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    _configure_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "watch":
        try:
            watch_pricing = Pricing.from_file(args.pricing) if args.pricing else Pricing()
        except (OSError, ValueError) as error:
            print(f"cachonomics: {error}", file=sys.stderr)
            return 1
        watch_paths = list(args.paths)
        if not watch_paths:
            if DEFAULT_CLAUDE_DIR.exists():
                watch_paths = [DEFAULT_CLAUDE_DIR]
            else:
                print(
                    "cachonomics: no transcript path given and ~/.claude/projects does not exist.",
                    file=sys.stderr,
                )
                print("usage: cachonomics watch PATH [PATH ...]", file=sys.stderr)
                return 1
        return run_watch(
            watch_paths, pricing=watch_pricing, interval=args.interval, once=args.once
        )
    if args.command != "report":
        parser.print_help()
        return 2
    paths: list[Path] = list(args.paths)
    if not paths:
        if DEFAULT_CLAUDE_DIR.exists():
            paths = [DEFAULT_CLAUDE_DIR]
        else:
            print(
                "cachonomics: no transcript path given and ~/.claude/projects does not exist.",
                file=sys.stderr,
            )
            print(
                "usage: cachonomics report PATH [PATH ...]   (or '-' for JSONL on stdin)",
                file=sys.stderr,
            )
            return 1
    try:
        pricing = Pricing.from_file(args.pricing) if args.pricing else Pricing()
    except (OSError, ValueError) as error:
        print(f"cachonomics: {error}", file=sys.stderr)
        return 1
    sessions, skipped, errors = _collect(paths)
    for message in errors:
        print(f"cachonomics: {message}", file=sys.stderr)
    if args.since is not None or args.session:
        sessions = _filter_sessions(sessions, since=args.since, session_filter=args.session)
    if not sessions:
        print("cachonomics: no requests found in the given paths.", file=sys.stderr)
        if skipped:
            print(
                f"cachonomics: skipped {skipped} file(s) with no recognizable requests.",
                file=sys.stderr,
            )
        return 1
    report = build_report(
        sessions,
        pricing,
        ttl_seconds=args.ttl,
        min_prompt_tokens=args.min_break_tokens,
    )
    if args.as_json:
        rendered = jsondoc.render(report)
    elif args.markdown:
        rendered = markdown.render(report, top=args.top)
    elif args.github:
        rendered = github.render(report, top=args.top)
    else:
        # A saved report is plain text; ANSI colors only make sense on a tty.
        color = False if (args.no_color or args.output is not None) else None
        rendered = text.render(report, color=color, top=args.top, quiet=args.quiet)
    if args.output is not None:
        try:
            with args.output.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(rendered)
        except OSError as error:
            print(f"cachonomics: cannot write {args.output}: {error}", file=sys.stderr)
            return 1
    else:
        print(rendered)
    if skipped:
        print(
            f"cachonomics: note: skipped {skipped} file(s) with no recognizable requests.",
            file=sys.stderr,
        )
    if args.fail_over_budget is not None and report.cost > args.fail_over_budget:
        scope = " (priced requests only)" if report.unknown_cost_requests else ""
        print(
            f"cachonomics: estimated cost ${report.cost:.2f}{scope} exceeds the budget "
            f"of ${args.fail_over_budget:.2f}",
            file=sys.stderr,
        )
        return 1
    if args.fail_over_waste is not None and report.wasted_cost > args.fail_over_waste:
        scope = " (priced requests only)" if report.unknown_cost_requests else ""
        print(
            f"cachonomics: estimated waste ${report.wasted_cost:.2f}{scope} "
            f"from cache breaks exceeds the limit of ${args.fail_over_waste:.2f}",
            file=sys.stderr,
        )
        return 1
    return 1 if errors else 0


def _collect(paths: Sequence[Path]) -> tuple[list[Session], int, list[str]]:
    sessions: list[Session] = []
    skipped = 0
    errors: list[str] = []
    for path in paths:
        if str(path) == "-":
            _force_utf8(sys.stdin)
            sessions.extend(parse_stdin(sys.stdin))
            continue
        if not path.exists():
            errors.append(f"{path}: not found")
            continue
        if path.is_file():
            if path.name.lower().endswith(".jsonl.zst") and not codex.zstd_available():
                errors.append(
                    f"{path}: zstd-compressed rollout: install the optional 'zstandard' "
                    "package (pip install cachonomics[zstd]) or decompress it first"
                )
                continue
            files = [path]
        else:
            files = discover_files(path)
        for file in files:
            try:
                loaded = load_file(file)
            except (OSError, ValueError) as error:
                errors.append(f"{file}: {error}")
                continue
            if loaded is None:
                skipped += 1
                continue
            _, parsed = loaded
            if not any(session.requests for session in parsed):
                skipped += 1
                continue
            sessions.extend(parsed)
    return merge_sessions(sessions), skipped, errors


def _configure_output() -> None:
    """Make stdout/stderr survive text the console encoding cannot represent.

    Redirected streams on Windows often default to a legacy code page such as
    cp1252; a non-ASCII session id or sparkline would otherwise abort the
    report with UnicodeEncodeError. The encoding is kept, only undecodable
    characters are replaced.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(OSError, ValueError):
                reconfigure(errors="replace")


def _force_utf8(stream: object) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        with contextlib.suppress(OSError, ValueError):
            reconfigure(encoding="utf-8", errors="replace")


def _filter_sessions(
    sessions: Sequence[Session], *, since: datetime | None, session_filter: str | None
) -> list[Session]:
    since_epoch = since.timestamp() if since is not None else None
    result: list[Session] = []
    for session in sessions:
        if session_filter and session_filter.lower() not in session.session_id.lower():
            continue
        kept = session.requests
        if since_epoch is not None:
            kept = [
                request
                for request in kept
                if request.ts is not None and request.ts.timestamp() >= since_epoch
            ]
        if kept:
            result.append(
                Session(
                    session_id=session.session_id,
                    stream=session.stream,
                    source=session.source,
                    requests=kept,
                )
            )
    return result


def _parse_since(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"invalid date {value!r}; use ISO format like 2026-01-31"
        ) from error
    # Report timestamps are displayed in UTC; a date without a zone means UTC.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _positive_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid number {value!r}") from error
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return number


def _non_negative_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid integer {value!r}") from error
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def _non_negative_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid number {value!r}") from error
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("must be a finite number")
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def _parse_ttl(value: str) -> float:
    raw = value.strip().lower().removesuffix("s")
    try:
        seconds = float(raw)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"invalid TTL {value!r}; use seconds, e.g. 300"
        ) from error
    if not math.isfinite(seconds):
        raise argparse.ArgumentTypeError("TTL must be a finite number")
    if seconds <= 0:
        raise argparse.ArgumentTypeError("TTL must be positive")
    return seconds
