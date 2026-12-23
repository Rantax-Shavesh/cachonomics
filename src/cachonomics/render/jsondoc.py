"""Stable machine-readable JSON document for scripts and CI."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from cachonomics import __version__
from cachonomics.analyze import CacheBreak, Report, SessionReport, recommendations


def build(report: Report, *, generated_at: datetime | None = None) -> dict[str, Any]:
    """Build the JSON-ready document for ``report``."""
    moment = generated_at or datetime.now(timezone.utc)
    return {
        "tool": "cachonomics",
        "version": __version__,
        "generated_at": moment.isoformat(),
        "totals": {
            "sessions": len(report.sessions),
            "requests": report.requests,
            "prompt_tokens": report.prompt_tokens,
            "cache_read_tokens": report.cache_read,
            "cache_write_tokens": report.cache_write,
            "output_tokens": report.output_tokens,
            "cache_hit_ratio": round(report.hit_ratio, 4),
            "cost_usd": round(report.cost, 6),
            "wasted_cost_usd": round(report.wasted_cost, 6),
            "breaks": len(report.breaks),
            "unknown_cost_requests": report.unknown_cost_requests,
        },
        "sessions": [_session_doc(session) for session in report.sessions],
        "breaks": [_break_doc(brk) for brk in report.breaks],
        "recommendations": recommendations(report),
    }


def render(report: Report) -> str:
    """Render the report as pretty-printed JSON."""
    return json.dumps(build(report), indent=2)


def _session_doc(session: SessionReport) -> dict[str, Any]:
    return {
        "id": session.session.session_id,
        "stream": session.session.stream,
        "display_id": session.session.display_id,
        "source": session.session.source,
        "requests": session.requests,
        "prompt_tokens": session.prompt_tokens,
        "cache_read_tokens": session.cache_read,
        "cache_write_tokens": session.cache_write,
        "output_tokens": session.output_tokens,
        "cache_hit_ratio": round(session.hit_ratio, 4),
        "cost_usd": round(session.cost, 6),
        "wasted_cost_usd": round(session.wasted_cost, 6),
        "unknown_cost_requests": session.unknown_cost_requests,
        "breaks": [_break_doc(brk) for brk in session.breaks],
    }


def _break_doc(brk: CacheBreak) -> dict[str, Any]:
    return {
        "session": brk.session,
        "timestamp": brk.ts.isoformat() if brk.ts else None,
        "gap_seconds": brk.gap_seconds,
        "cause": brk.cause,
        "lost_tokens": brk.lost_tokens,
        "extra_cost_usd": None if brk.extra_cost is None else round(brk.extra_cost, 6),
        "tool_before": brk.tool_before,
        "prev_cache_read_tokens": brk.prev_cache_read,
        "cache_read_tokens": brk.cache_read,
        "prompt_tokens": brk.prompt_tokens,
    }
