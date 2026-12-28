"""GitHub Actions workflow-command report.

Emits ``::warning::`` per cache break and a ``::notice::`` summary so
cachonomics findings surface inline in the Actions log and PR annotations.

Transcript-derived values (session id, tool name) are untrusted: they are
escaped with GitHub's workflow-command encoding (``%`` -> ``%25``,
``\\r`` -> ``%0D``, ``\\n`` -> ``%0A``) so a crafted value can neither
terminate the command early nor inject extra commands or properties.
"""

from __future__ import annotations

from cachonomics.analyze import CacheBreak, Report
from cachonomics.render.sanitize import sanitize
from cachonomics.render.text import format_duration, format_tokens, format_usd


def escape(value: str) -> str:
    """Make a value safe inside a workflow-command message body.

    ``sanitize`` strips ANSI/OSC/CSI escapes, C0/C1 controls (incl. BEL), bidi
    overrides and zero-width characters - the display-spoofing and log-pollution
    vectors - and collapses line breaks to spaces; percent-encoding then makes
    ``%`` safe so a crafted value cannot forge its own ``%0A``/``%25`` sequences
    or terminate the command early.
    """
    return sanitize(value).replace("%", "%25")


def _command(level: str, message: str) -> str:
    """Build one workflow command; the message is always escaped."""
    return f"::{level}::{escape(message)}"


def _break_message(brk: CacheBreak) -> str:
    gap = format_duration(brk.gap_seconds)
    cost = format_usd(brk.extra_cost)
    tool = f" after tool {brk.tool_before}" if brk.tool_before else ""
    return (
        f"cache break in session {brk.session}: {brk.cause}{tool}, "
        f"gap {gap}, {format_tokens(brk.lost_tokens)} cached tokens lost, extra cost {cost}"
    )


def _summary(report: Report) -> str:
    summary = (
        f"cachonomics: {len(report.sessions)} session(s), {report.requests} request(s), "
        f"{len(report.breaks)} cache break(s), wasted ${report.wasted_cost:.2f}"
    )
    if report.unknown_cost_requests:
        summary += (
            f"; {report.unknown_cost_requests} request(s) used a model without a price"
            " entry (excluded from costs)"
        )
    return summary


def render(report: Report, *, top: int = 10) -> str:
    """Render the report as GitHub Actions workflow commands."""
    lines = [_command("notice", _summary(report))]
    for brk in report.breaks[:top]:
        lines.append(_command("warning", _break_message(brk)))
    return "\n".join(lines)