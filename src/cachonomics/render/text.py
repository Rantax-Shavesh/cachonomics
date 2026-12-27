"""Plain-text terminal report with optional ANSI colors."""

from __future__ import annotations

import os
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

Colorizer = Callable[[str], str]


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
    report: Report, *, color: bool | None = None, top: int = 10, quiet: bool = False
) -> str:
    """Render the full terminal report.

    With ``quiet``, only the totals summary (tokens and cost metrics) is
    rendered.
    """
    if color is None:
        color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    style = Style(color)
    unicode_ok = _unicode_ok()
    dot = " \u00b7 " if unicode_ok else " | "

    totals = _totals_block(report, style)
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
        session_rows.append(_session_row(session, unicode_ok))
    hit_colors: list[Colorizer | None] = [None, None, _hit_colorizer(style), None, None, style.cyan]
    for line in _table(session_rows, "llllll", hit_colors, style):
        lines.append("  " + line)
    lines.append("")

    breaks = report.breaks
    if breaks:
        lines.append(style.bold("cache breaks") + style.dim(f"  (top {min(top, len(breaks))})"))
        headers = ["when", "session", "gap", "lost", "extra", "cause", "after"]
        break_rows: list[list[str]] = [headers]
        for brk in breaks[:top]:
            break_rows.append(
                [
                    brk.ts.strftime("%Y-%m-%d %H:%M") if brk.ts else "?",
                    _short(sanitize(brk.session), 14),
                    format_duration(brk.gap_seconds),
                    format_tokens(brk.lost_tokens),
                    format_usd(brk.extra_cost),
                    sanitize(brk.cause),
                    sanitize(brk.tool_before or "-"),
                ]
            )
        break_colors: list[Colorizer | None] = [
            style.dim,
            None,
            None,
            None,
            style.yellow,
            _cause_colorizer(style),
            None,
        ]
        for line in _table(break_rows, "llrrrll", break_colors, style):
            lines.append("  " + line)
        lines.append("")

    lines.append(style.bold("tips"))
    for tip in recommendations(report):
        lines.append("  - " + sanitize(tip))
    return "\n".join(lines)


def _totals_block(report: Report, style: Style) -> list[str]:
    """The compact one-line-per-metric tokens and cost summary."""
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
    lines = [style.bold("tokens") + " " * 13 + style.bold("cost")]
    for index in range(max(len(token_rows), len(cost_rows))):
        left = token_rows[index] if index < len(token_rows) else ("", "")
        right = cost_rows[index] if index < len(cost_rows) else ("", "")
        lines.append(f"  {left[0]:<12}{left[1]:>8}     {right[0]:<10}{right[1]}")
    return lines


def _session_row(session: SessionReport, unicode_ok: bool) -> list[str]:
    series = session.hit_series()[-40:]
    return [
        _short(sanitize(session.session.display_id), 26),
        str(session.requests),
        f"{session.hit_ratio:.0%}",
        format_usd(session.cost),
        str(len(session.breaks)),
        sparkline(series, unicode_ok),
    ]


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
