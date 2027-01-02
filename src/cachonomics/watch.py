"""Live watch mode: alert on new cache breaks while transcripts grow.

``report`` is forensics after the fact; ``watch`` runs the same analysis in a
polling loop over transcript files so a pay-as-you-go user can see waste *while
the session is running* and fix the habit before it re-bills again. Zero
dependencies: portable mtime/size polling (same behaviour on Windows and
Linux), a per-file parse cache so idle directories cost nothing, and
break-level diffing so an already-seen break never re-alerts.

The first scan only seeds state and prints one status line - breaks that
already existed were not caused during this watch, and alerting on them would
be noise. Every later tick alerts only genuinely new breaks.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from cachonomics.analyze import CacheBreak, Report, build_report, merge_sessions
from cachonomics.model import Session
from cachonomics.pricing import Pricing
from cachonomics.sources import discover_files, load_file

DEFAULT_INTERVAL_SECONDS = 5.0

#: A file's (mtime, size): the change signature that gates re-parsing.
_Signature = tuple[float, int]


def break_key(brk: CacheBreak) -> tuple[object, ...]:
    """Stable identity of a break across scans, for diffing."""
    ts = brk.ts.timestamp() if brk.ts is not None else None
    return (brk.session, ts, brk.cause, brk.lost_tokens, brk.gap_seconds)


def _file_signature(path: Path) -> _Signature | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime, stat.st_size)


class _WatchState:
    """Parse cache and seen-break set carried across ticks."""

    def __init__(self, pricing: Pricing) -> None:
        self.pricing = pricing
        self.sessions: dict[Path, list[Session]] = {}
        self.signatures: dict[Path, _Signature] = {}
        self.seen_breaks: set[tuple[object, ...]] = set()
        self.warned: set[tuple[Path, _Signature]] = set()
        self.first_scan = True

    def refresh(self, files: Sequence[Path]) -> list[Path]:
        """Re-parse files whose (mtime, size) changed; return those paths.

        A file that fails to parse is reported once per signature, so a corrupt
        transcript warns without flooding the stream every tick.
        """
        changed: list[Path] = []
        current = set(files)
        for path in sorted(current):
            signature = _file_signature(path)
            if signature is None:
                continue
            if self.signatures.get(path) == signature:
                continue
            self.signatures[path] = signature
            try:
                loaded = load_file(path)
            except (OSError, ValueError) as error:
                if (path, signature) not in self.warned:
                    self.warned.add((path, signature))
                    print(f"watch: {path}: {error}", file=sys.stderr)
                continue
            if loaded is None:
                self.sessions.pop(path, None)
                continue
            _, sessions = loaded
            self.sessions[path] = sessions
            changed.append(path)
        for stale in self.signatures.keys() - current:
            del self.signatures[stale]
            self.sessions.pop(stale, None)
        return changed

    def report(self) -> Report:
        """One report over every cached session, de-duplicated across files."""
        sessions = [session for group in self.sessions.values() for session in group]
        return build_report(merge_sessions(sessions), self.pricing)

    def take_new_breaks(self, report: Report) -> list[CacheBreak]:
        """Breaks not seen in earlier scans; marks the current set as seen."""
        fresh = [brk for brk in report.breaks if break_key(brk) not in self.seen_breaks]
        self.seen_breaks.update(break_key(brk) for brk in report.breaks)
        return fresh


def _candidate_files(paths: Sequence[Path]) -> list[Path]:
    """Directories expand to discoverable files; explicit files pass through.

    Missing paths are skipped silently for this tick - they may appear later
    (watching ~/.claude/projects before the first session exists).
    """
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(discover_files(path))
        elif path.is_file():
            files.append(path)
    return files


def _status_line(report: Report) -> str:
    waste = (
        f", waste ${report.wasted_cost:.2f}" if report.wasted_cost else ", no waste measured"
    )
    return (
        f"watch: {len(report.sessions)} session(s), {report.requests} request(s), "
        f"{len(report.breaks)} break(s), hit {report.hit_ratio:.0%}{waste}"
    )


def _alert_line(brk: CacheBreak) -> str:
    stamp = datetime.now().strftime("%H:%M:%S")
    gap = f"gap {brk.gap_seconds:.0f}s" if brk.gap_seconds is not None else "gap unknown"
    money = (
        f" - re-billed ~${brk.extra_cost:.2f}"
        if brk.extra_cost is not None
        else " - cost unknown"
    )
    return f"[{stamp}] {brk.session}: new cache break ({brk.cause}, {gap}){money}"


def run_watch(
    paths: Sequence[Path],
    *,
    pricing: Pricing | None = None,
    interval: float = DEFAULT_INTERVAL_SECONDS,
    once: bool = False,
    sleep: Callable[[float], None] = time.sleep,
    max_ticks: int | None = None,
) -> int:
    """Watch ``paths`` and alert on new cache breaks; return the exit code.

    ``once`` runs a single scan (status line only) and exits, which makes it
    usable from cron or CI. ``sleep`` and ``max_ticks`` exist so tests can
    drive the loop deterministically.
    """
    state = _WatchState(pricing if pricing is not None else Pricing())
    ticks = 0
    try:
        while True:
            changed = state.refresh(_candidate_files(paths))
            report = state.report()
            if state.first_scan:
                state.first_scan = False
                state.take_new_breaks(report)  # seed silently
                print(_status_line(report))
            else:
                if changed:
                    print(_status_line(report))
                for brk in state.take_new_breaks(report):
                    print(_alert_line(brk))
            if once or (max_ticks is not None and ticks + 1 >= max_ticks):
                return 0
            ticks += 1
            sleep(interval)
    except KeyboardInterrupt:
        return 0