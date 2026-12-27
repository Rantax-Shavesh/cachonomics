"""Plain-text terminal report with optional ANSI colors."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable

from cachonomics import __version__
from cachonomics.analyze import (
    CAUSE_COMPACTED,
    CAUSE_EXPIRED,
    CAUSE_INVALIDATED,
    Report,
    SessionReport,
    recommendations,
)
from cachonomics.render.sanitize import sanitize as sanitize

BLOCKS = "\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"
ASCII_BLOCKS = "_.-=+*#"

# Fallback width when the terminal size is unknown (piped output, CI logs).
DEFAULT_WIDTH = 80
# Below this width the side-by-side tokens/cost block no longer fits and is
# stacked into two blocks instead.
STACKED_STATS_WIDTH = 52
# Below this width the break table loses its "after" column and the session id
# column is tightened further.
TINY_BREAKS_WIDTH = 48

Colorizer = Callable[[str], str]


def detect_width(default: int = DEFAULT_WIDTH) -> int:
    """Terminal width in columns, honoring $COLUMNS like shutil.get_terminal_size."""
    columns = shutil.get_terminal_size((default, 24)).columns
    return columns if columns > 0 else default


def format_tokens(count: int) -> str:
    """Compact token counts: 512, 34.2k, 1.2M."""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}k"
    return str(count)


def format_usd(amount: float | None) -> str:
    """Compact dollar amounts with enough precision for small values."""
    if amount is None:
        return "?"
    if amount >= 100:
        return f"${amount:,.0f}"
    if amount >= 1:
        return f"${amount:.2f}"
    return f"${amount:.3f}"


def format_duration(seconds: float | None) -> str:
    """Human-friendly gaps: 45s, 12m, 2.5h."""
    if seconds is None:
        return "?"
    if seconds < 90:
        return f"{seconds:.0f}s"
    if seconds < 90 * 60:
        return f"{seconds / 60:.0f}m"
    return f"{seconds / 3600:.1f}h"


def sparkline(values: list[float], unicode_ok: bool = True) -> str:
    """Map 0..1 values onto block characters."""
    if not values:
        return ""
    chars = BLOCKS if unicode_ok else ASCII_BLOCKS
    top = len(chars) - 1
    return "".join(chars[round(min(1.0, max(0.0, value)) * top)] for value in values)


class Style:
    """Tiny ANSI helper; every method is a no-op when disabled."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def bold(self, text: str) -> str:
        """Bold text."""
        return self._wrap("1", text)

    def dim(self, text: str) -> str:
        """Dimmed text."""
        return self._wrap("2", text)

    def red(self, text: str) -> str:
        """Red text."""
        return self._wrap("31", text)

    def green(self, text: str) -> str:
        """Green text."""
        return self._wrap("32", text)

    def yellow(self, text: str) -> str:
        """Yellow text."""
        return self._wrap("33", text)

    def cyan(self, text: str) -> str:
        """Cyan text."""
        return self._wrap("36", text)


def render(
    report: Report,
    *,
    color: bool | None = None,
    top: int = 10,
    quiet: bool = False,
    width: int | None = None,
) -> str:
    """Render the full terminal report, laid out to fit the terminal width.

    With ``quiet``, only the totals summary (tokens and cost metrics) is
    rendered.
    """
    if color is None:
        color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    if width is None:
        width = detect_width()
    style = Style(color)
    unicode_ok = _unicode_ok()
    dot = " \u00b7 " if unicode_ok else " | "

    totals = _totals_block(report, style, width)
    if quiet:
        return "\n".join(totals)

    lines: list[str] = []
    lines.append(
        style.bold(f"cachonomics {__version__}")
        + style.dim(
            f"{dot}{len(report.sessions)} session(s){dot}{report.requests} request(s)"
        )
    )
    lines.append("")
    lines.extend(totals)
    lines.append("")

    lines.append(style.bold("sessions"))
    session_rows: list[list[str]] = [["id", "reqs", "hit", "cost", "breaks", "cache reuse"]]
    for session in report.sessions:
        session_rows.append(_session_row(session, unicode_ok, _id_width(width)))
    session_rows, hit_colors = _fit_sparkline(session_rows, width, style)
    aligns = "llllll" if len(session_rows[0]) == 6 else "lllll"
    for line in _table(session_rows, aligns, hit_colors, style):
        lines.append("  " + line)
    lines.append("")

    breaks = report.breaks
    if breaks:
        lines.append(style.bold("cache breaks") + style.dim(f"  (top {min(top, len(breaks))})"))
        headers = ["when", "session", "gap", "lost", "extra", "cause", "after"]
        break_colors: list[Colorizer | None] = [
            style.dim,
            None,
            None,
            None,
            style.yellow,
            _cause_colorizer(style),
            None,
        ]
        if width < TINY_BREAKS_WIDTH:
            # Too narrow for the "after" column; drop it rather than wrap.
            headers = headers[:6]
            break_colors = break_colors[:6]
        # Compact timestamps on tiny terminals; the year is rarely actionable.
        date_format = "%Y-%m-%d %H:%M" if width >= TINY_BREAKS_WIDTH else "%m-%d %H:%M"
        break_rows: list[list[str]] = [headers]
        for brk in breaks[:top]:
            row = [
                brk.ts.strftime(date_format) if brk.ts else "?",
                _short(sanitize(brk.session), _break_session_width(width)),
                format_duration(brk.gap_seconds),
                format_tokens(brk.lost_tokens),
                format_usd(brk.extra_cost),
                sanitize(brk.cause),
            ]
            if width >= TINY_BREAKS_WIDTH:
                row.append(sanitize(brk.tool_before or "-"))
            break_rows.append(row)
        for line in _table(break_rows, "llrrrll"[: len(headers)], break_colors, style):
            lines.append("  " + line)
        lines.append("")

    lines.append(style.bold("tips"))
    for tip in recommendations(report):
        lines.append("  - " + sanitize(tip))
    return "\n".join(lines)


def _totals_block(report: Report, style: Style, width: int) -> list[str]:
    """The compact tokens and cost summary, laid out to fit ``width``."""
    token_rows = [
        ("prompt", format_tokens(report.prompt_tokens)),
        ("cache read", format_tokens(report.cache_read)),
        ("cache write", format_tokens(report.cache_write)),
        ("output", format_tokens(report.output_tokens)),
        ("cache hit", f"{report.hit_ratio:.0%}"),
    ]
    cost_rows = [
        ("total", format_usd(report.cost)),
        ("breaks", format_usd(report.wasted_cost) + " wasted"),
    ]
    if report.unknown_cost_requests:
        known = report.requests - report.unknown_cost_requests
        cost_rows.append(("priced", f"{known}/{report.requests} reqs"))
    priced = report.requests - report.unknown_cost_requests
    if priced:
        cost_rows.append(("avg/req", format_usd(report.cost / priced)))
    if width >= STACKED_STATS_WIDTH:
        lines = [style.bold("tokens") + " " * 13 + style.bold("cost")]
        for index in range(max(len(token_rows), len(cost_rows))):
            left = token_rows[index] if index < len(token_rows) else ("", "")
            right = cost_rows[index] if index < len(cost_rows) else ("", "")
            lines.append(f"  {left[0]:<12}{left[1]:>8}     {right[0]:<10}{right[1]}")
    else:
        # Very narrow terminal: stack the two stat blocks instead of side-by-side.
        lines = [style.bold("tokens")]
        for label, value in token_rows:
            lines.append(f"  {label:<12}{value:>8}")
        lines.append("")
        lines.append(style.bold("cost"))
        for label, value in cost_rows:
            lines.append(f"  {label:<12}{value:>8}")
    return lines


def _session_row(session: SessionReport, unicode_ok: bool, id_width: int) -> list[str]:
    series = session.hit_series()[-40:]
    return [
        _short(sanitize(session.session.display_id), id_width),
        str(session.requests),
        f"{session.hit_ratio:.0%}",
        format_usd(session.cost),
        str(len(session.breaks)),
        sparkline(series, unicode_ok),
    ]


def _id_width(width: int) -> int:
    """Session id column width, tightened on narrow terminals."""
    if width >= 80:
        return 26
    if width >= 48:
        return 12
    return 6


def _break_session_width(width: int) -> int:
    """Session column width in the break table, tightened on narrow terminals."""
    if width >= 80:
        return 14
    if width >= TINY_BREAKS_WIDTH:
        return 8
    return 5


def _fit_sparkline(
    rows: list[list[str]], width: int, style: Style
) -> tuple[list[list[str]], list[Colorizer | None]]:
    """Cap the sparkline column to what the terminal width allows.

    Returns the (possibly column-dropped) rows and matching colorizers. The
    sparkline is dropped entirely when the fixed columns leave no room, so a
    very narrow terminal never wraps mid-table.
    """
    hit_colors: list[Colorizer | None] = [
        None, None, _hit_colorizer(style), None, None, style.cyan
    ]
    if len(rows[0]) < 6:
        return rows, hit_colors[: len(rows[0])]
    # Width of everything except the sparkline column: indentation, the other
    # five columns at their widest cell, and the two-space gaps between them.
    fixed = 2 + sum(max(len(row[index]) for row in rows) for index in range(5)) + 2 * 5
    available = width - fixed
    if available < len(rows[0][5]):
        # Not even the header fits: drop the column instead of wrapping.
        return [row[:5] for row in rows], hit_colors[:5]
    cap = min(available, 40)
    fitted = [row[:5] + ([row[5][:cap]] if row[5] else []) for row in rows]
    return fitted, hit_colors


def _short(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


def _hit_colorizer(style: Style) -> Colorizer:
    def paint(padded: str) -> str:
        text = padded.strip()
        try:
            ratio = float(text.rstrip("%")) / 100
        except ValueError:
            return padded
        if ratio >= 0.8:
            return style.green(padded)
        if ratio >= 0.5:
            return style.yellow(padded)
        return style.red(padded)

    return paint


def _cause_colorizer(style: Style) -> Colorizer:
    def paint(padded: str) -> str:
        cause = padded.strip()
        if cause == CAUSE_EXPIRED:
            return style.yellow(padded)
        if cause == CAUSE_INVALIDATED:
            return style.red(padded)
        if cause == CAUSE_COMPACTED:
            return style.dim(padded)
        return padded

    return paint


def _table(
    rows: list[list[str]],
    aligns: str,
    colorizers: list[Colorizer | None] | None,
    style: Style,
) -> list[str]:
    widths = [max(len(row[index]) for row in rows) for index in range(len(rows[0]))]
    lines: list[str] = []
    for row_index, row in enumerate(rows):
        cells: list[str] = []
        for index, cell in enumerate(row):
            if aligns[index] == "r":
                padded = cell.rjust(widths[index])
            else:
                padded = cell.ljust(widths[index])
            colorizer = colorizers[index] if colorizers and index < len(colorizers) else None
            if row_index > 0 and colorizer is not None:
                padded = colorizer(padded)
            cells.append(padded)
        line = "  ".join(cells).rstrip()
        lines.append(style.dim(line) if row_index == 0 else line)
    return lines


def _unicode_ok() -> bool:
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        BLOCKS.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return False
    return True
