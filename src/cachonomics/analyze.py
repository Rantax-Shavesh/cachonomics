"""Cache-break detection and cost attribution.

A cache break is a request whose prompt was mostly re-processed instead of
being served from the prompt cache, even though a cache existed for the
previous request in the same stream. Breaks are classified by what the
evidence supports:

- ``expired``: the idle gap exceeded the cache TTL, so the cache presumably
  timed out. This is the only cause the transcript proves by itself.
- ``invalidated``: the gap was short, so something changed the prompt prefix
  (tool output, file edits, new instructions, a model switch).
- ``compacted``: the prompt shrank sharply, which usually means the context
  was compacted; the cache miss is then expected but still costly.
- ``unknown``: no timestamps were available to distinguish the cases.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from cachonomics.model import Request, Session, sort_requests
from cachonomics.pricing import Pricing

DEFAULT_TTL_SECONDS = 300.0
ONE_HOUR_TTL_SECONDS = 3600.0
MIN_PROMPT_TOKENS = 1024
BREAK_HIT_RATIO = 0.5

CAUSE_EXPIRED = "expired"
CAUSE_INVALIDATED = "invalidated"
CAUSE_COMPACTED = "compacted"
CAUSE_UNKNOWN = "unknown"

#: Human phrases for each cause, used by the savings-opportunity tip so the
#: "biggest lever" reads as a habit, not an enum.
_CAUSE_PHRASES = {
    CAUSE_EXPIRED: "idle gaps past the cache TTL",
    CAUSE_INVALIDATED: "mid-activity prefix changes",
    CAUSE_COMPACTED: "context compaction",
    CAUSE_UNKNOWN: "breaks with no timestamps",
}


@dataclass(frozen=True, slots=True)
class CacheBreak:
    """One request that had to re-process context that used to be cached."""

    session: str
    ts: datetime | None
    gap_seconds: float | None
    cause: str
    lost_tokens: int
    extra_cost: float | None
    tool_before: str | None
    prev_cache_read: int
    cache_read: int
    prompt_tokens: int


@dataclass
class SessionReport:
    """Analysis of one session stream."""

    session: Session
    breaks: list[CacheBreak] = field(default_factory=list)
    cost: float = 0.0
    wasted_cost: float = 0.0
    unknown_cost_requests: int = 0
    prompt_tokens: int = 0
    cache_read: int = 0
    cache_write: int = 0
    output_tokens: int = 0

    @property
    def requests(self) -> int:
        """Number of requests in the stream."""
        return len(self.session.requests)

    @property
    def hit_ratio(self) -> float:
        """Share of prompt tokens served from the cache."""
        return self.cache_read / self.prompt_tokens if self.prompt_tokens else 0.0

    @property
    def expired_breaks(self) -> int:
        """Breaks classified as TTL expiry."""
        return sum(1 for brk in self.breaks if brk.cause == CAUSE_EXPIRED)

    @property
    def invalidated_breaks(self) -> int:
        """Breaks classified as mid-activity invalidation."""
        return sum(1 for brk in self.breaks if brk.cause == CAUSE_INVALIDATED)

    def hit_series(self) -> list[float]:
        """Per-request cache hit fractions, for sparklines."""
        series: list[float] = []
        for request in self.session.requests:
            prompt = request.usage.prompt_tokens
            series.append(request.usage.cache_read / prompt if prompt else 0.0)
        return series


@dataclass
class Report:
    """Aggregate analysis across sessions."""

    sessions: list[SessionReport] = field(default_factory=list)

    @property
    def requests(self) -> int:
        """Total requests across all sessions."""
        return sum(session.requests for session in self.sessions)

    @property
    def prompt_tokens(self) -> int:
        """Total prompt tokens across all sessions."""
        return sum(session.prompt_tokens for session in self.sessions)

    @property
    def cache_read(self) -> int:
        """Total tokens served from cache."""
        return sum(session.cache_read for session in self.sessions)

    @property
    def cache_write(self) -> int:
        """Total tokens written to cache."""
        return sum(session.cache_write for session in self.sessions)

    @property
    def output_tokens(self) -> int:
        """Total output tokens."""
        return sum(session.output_tokens for session in self.sessions)

    @property
    def hit_ratio(self) -> float:
        """Overall share of prompt tokens served from the cache."""
        return self.cache_read / self.prompt_tokens if self.prompt_tokens else 0.0

    @property
    def cost(self) -> float:
        """Total estimated cost in USD."""
        return sum(session.cost for session in self.sessions)

    @property
    def wasted_cost(self) -> float:
        """Estimated extra cost caused by cache breaks, in USD."""
        return sum(session.wasted_cost for session in self.sessions)

    @property
    def unknown_cost_requests(self) -> int:
        """Requests whose model had no price entry."""
        return sum(session.unknown_cost_requests for session in self.sessions)

    @property
    def breaks(self) -> list[CacheBreak]:
        """All breaks, most expensive first."""
        breaks = [brk for session in self.sessions for brk in session.breaks]
        return sorted(
            breaks,
            key=lambda brk: brk.extra_cost if brk.extra_cost is not None else -math.inf,
            reverse=True,
        )


def merge_sessions(sessions: list[Session]) -> list[Session]:
    """Merge streams repeated across files (backups, copies).

    Sessions are keyed by source, id and stream: the same id from two
    different adapters is not the same conversation. Requests are matched by
    message id, or by a timestamp+usage fingerprint when the adapter has no
    message id, so copied Codex rollouts or CSV exports collapse instead of
    double counting.
    """
    merged: dict[tuple[str, str, str], Session] = {}
    order: list[tuple[str, str, str]] = []
    for session in sessions:
        key = (session.source, session.session_id, session.stream)
        target = merged.get(key)
        if target is None:
            merged[key] = Session(
                session_id=session.session_id,
                stream=session.stream,
                source=session.source,
                requests=list(session.requests),
            )
            order.append(key)
            continue
        seen = {_request_key(request) for request in target.requests}
        for request in session.requests:
            fingerprint = _request_key(request)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            target.requests.append(request)
        target.requests = sort_requests(target.requests)
    return [merged[key] for key in order]


def _request_key(request: Request) -> tuple[object, ...]:
    """Identity of a request for duplicate detection across copied files."""
    if request.message_id is not None:
        return ("id", request.message_id)
    usage = request.usage
    ts = request.ts.timestamp() if request.ts is not None else None
    return (
        "fingerprint",
        ts,
        request.model,
        usage.input_tokens,
        usage.cache_read,
        usage.cache_write_5m,
        usage.cache_write_1h,
        usage.output_tokens,
    )


def build_report(
    sessions: list[Session],
    pricing: Pricing,
    *,
    ttl_seconds: float | None = None,
    min_prompt_tokens: int = MIN_PROMPT_TOKENS,
    break_ratio: float = BREAK_HIT_RATIO,
) -> Report:
    """Analyze sessions and aggregate them into a :class:`Report`."""
    report = Report()
    for session in sessions:
        if not session.requests:
            continue
        report.sessions.append(
            analyze_session(
                session,
                pricing,
                ttl_seconds=ttl_seconds,
                min_prompt_tokens=min_prompt_tokens,
                break_ratio=break_ratio,
            )
        )
    report.sessions.sort(key=lambda item: (item.wasted_cost, item.cost), reverse=True)
    return report


def analyze_session(
    session: Session,
    pricing: Pricing,
    *,
    ttl_seconds: float | None = None,
    min_prompt_tokens: int = MIN_PROMPT_TOKENS,
    break_ratio: float = BREAK_HIT_RATIO,
) -> SessionReport:
    """Detect breaks in one session stream and price everything.

    When the requests carry parent-chain links (``prev_id``), each request is
    only compared with its real predecessor in the conversation - branches,
    rewinds and subagent chains never get paired with unrelated neighbours.
    Without links, consecutive requests are compared in order.
    """
    report = SessionReport(session=session)
    by_id = {request.request_id: request for request in session.requests if request.request_id}
    chained = any(request.prev_id for request in session.requests)
    previous: Request | None = None
    # Carry the 1-hour cache window forward, but only while it is still open:
    # once the write is older than ONE_HOUR_TTL_SECONDS, later gaps fall back
    # to the default TTL instead of staying 1-hour forever.
    last_write_1h_ts: datetime | None = None
    wrote_1h_untimed = False
    for request in session.requests:
        usage = request.usage
        report.prompt_tokens += usage.prompt_tokens
        report.cache_read += usage.cache_read
        report.cache_write += usage.cache_write
        report.output_tokens += usage.output_tokens
        cost = pricing.cost(request.model, usage)
        if cost is None:
            report.unknown_cost_requests += 1
        else:
            report.cost += cost
        if chained:
            predecessor = by_id.get(request.prev_id) if request.prev_id else None
        else:
            predecessor = previous
        if predecessor is not None:
            ttl = ttl_seconds
            if ttl is None:
                ttl = ONE_HOUR_TTL_SECONDS if _within_1h_window(
                    request.ts, last_write_1h_ts, wrote_1h_untimed
                ) else DEFAULT_TTL_SECONDS
            brk = _detect_break(
                predecessor,
                request,
                pricing,
                ttl_seconds=ttl,
                min_prompt_tokens=min_prompt_tokens,
                break_ratio=break_ratio,
            )
            if brk is not None:
                report.breaks.append(brk)
                if brk.extra_cost is not None:
                    report.wasted_cost += brk.extra_cost
        if usage.cache_write_1h:
            # A 1-hour cache write stays valid for the requests after it, even
            # when they only read from it; carry that TTL forward along the
            # chain, but only for as long as the 1-hour window is still open.
            if request.ts is None:
                wrote_1h_untimed = True
            else:
                last_write_1h_ts = request.ts
        previous = request
    return report


def _within_1h_window(
    request_ts: datetime | None,
    last_write_1h_ts: datetime | None,
    wrote_1h_untimed: bool,
) -> bool:
    """True while the 1-hour cache written earlier may still be live."""
    if last_write_1h_ts is not None and request_ts is not None:
        return (request_ts - last_write_1h_ts).total_seconds() <= ONE_HOUR_TTL_SECONDS
    # Without full timing information, keep the permissive 1-hour reading.
    return wrote_1h_untimed or last_write_1h_ts is not None


def _detect_break(
    previous: Request,
    current: Request,
    pricing: Pricing,
    *,
    ttl_seconds: float,
    min_prompt_tokens: int,
    break_ratio: float,
) -> CacheBreak | None:
    prev = previous.usage
    cur = current.usage
    if prev.cache_read + prev.cache_write == 0:
        # Nothing was cached for the previous request, so there is no cache
        # to break; this is just an uncached conversation.
        return None
    if prev.prompt_tokens < min_prompt_tokens or cur.prompt_tokens < min_prompt_tokens:
        return None
    if cur.cache_read >= prev.prompt_tokens * break_ratio:
        return None
    gap = _gap_seconds(previous.ts, current.ts)
    if gap is not None and gap >= ttl_seconds:
        cause = CAUSE_EXPIRED
    elif cur.prompt_tokens * 2 < prev.prompt_tokens:
        cause = CAUSE_COMPACTED
    elif gap is None:
        cause = CAUSE_UNKNOWN
    else:
        cause = CAUSE_INVALIDATED
    lost = max(0, min(prev.prompt_tokens, cur.prompt_tokens) - cur.cache_read)
    if lost == 0:
        return None
    price = pricing.price_for(current.model)
    extra_cost = lost * (price.input - price.cache_read) / 1_000_000 if price else None
    return CacheBreak(
        session=current.session_id,
        ts=current.ts,
        gap_seconds=gap,
        cause=cause,
        lost_tokens=lost,
        extra_cost=extra_cost,
        tool_before=current.tool_before,
        prev_cache_read=prev.cache_read,
        cache_read=cur.cache_read,
        prompt_tokens=cur.prompt_tokens,
    )


def _gap_seconds(previous: datetime | None, current: datetime | None) -> float | None:
    if previous is None or current is None:
        return None
    return (_as_utc(current) - _as_utc(previous)).total_seconds()


def _as_utc(moment: datetime) -> datetime:
    """Normalize to aware UTC; naive timestamps are assumed to be UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _grouped_extra_cost(brks: Iterable[CacheBreak]) -> float | None:
    """Sum the extra cost of a group of breaks; None when nothing is priceable."""
    costs = [brk.extra_cost for brk in brks if brk.extra_cost is not None]
    return sum(costs) if costs else None


def _money_sentence(amount: float | None) -> str:
    """The dollar tail shared by the break tips: what the group re-billed."""
    return f" Those re-billed an estimated ${amount:.2f} of prefix." if amount else ""


def recommendations(report: Report) -> list[str]:
    """Human-readable suggestions derived from the report's patterns."""
    if not report.sessions or not report.requests:
        return [
            "No requests found. Point cachonomics at Claude Code transcripts "
            "(~/.claude/projects) or a CSV export with token columns."
        ]
    tips: list[str] = []
    all_breaks = report.breaks
    expired_breaks = [brk for brk in all_breaks if brk.cause == CAUSE_EXPIRED]
    invalidated_breaks = [brk for brk in all_breaks if brk.cause == CAUSE_INVALIDATED]
    compacted_breaks = [brk for brk in all_breaks if brk.cause == CAUSE_COMPACTED]
    expired = len(expired_breaks)
    invalidated = len(invalidated_breaks)
    compacted = len(compacted_breaks)
    if expired:
        tips.append(
            f"{expired} cache break(s) followed an idle gap longer than the TTL. "
            "Batch prompts together, or enable the 1-hour cache for long-running sessions."
            + _money_sentence(_grouped_extra_cost(expired_breaks))
        )
    if invalidated:
        tools = Counter(brk.tool_before for brk in invalidated_breaks if brk.tool_before)
        detail = ""
        if tools:
            top = ", ".join(f"{name} ({count})" for name, count in tools.most_common(3))
            detail = f" Most frequent tool before a break: {top}."
        tips.append(
            f"{invalidated} break(s) happened mid-activity, where something changed the "
            f"prompt prefix (new tool output, file edits, model switch).{detail}"
            + _money_sentence(_grouped_extra_cost(invalidated_breaks))
        )
    if compacted:
        tips.append(
            f"{compacted} break(s) came right after the context shrank sharply (compaction). "
            "Expected, but each one re-bills the remaining context."
            + _money_sentence(_grouped_extra_cost(compacted_breaks))
        )
    if report.wasted_cost > 0 and all_breaks:
        # Savings opportunity: the measured waste, its share of spend, and the
        # single cause worth fixing first. All numbers come from this report -
        # nothing is projected.
        group_costs: dict[str, float | None] = {
            CAUSE_EXPIRED: _grouped_extra_cost(expired_breaks),
            CAUSE_INVALIDATED: _grouped_extra_cost(invalidated_breaks),
            CAUSE_COMPACTED: _grouped_extra_cost(compacted_breaks),
            CAUSE_UNKNOWN: _grouped_extra_cost(
                [brk for brk in all_breaks if brk.cause == CAUSE_UNKNOWN]
            ),
        }
        priced = {cause: cost for cause, cost in group_costs.items() if cost}
        if priced:
            lever = max(priced, key=lambda cause: priced[cause])
            lever_tail = f" (${priced[lever]:.2f})"
        else:
            lever = Counter(brk.cause for brk in all_breaks).most_common(1)[0][0]
            lever_tail = ""
        share = (
            f" - {report.wasted_cost / report.cost:.0%} of the ${report.cost:.2f} estimated spend"
            if report.cost
            else ""
        )
        # A break can carry a cause outside the four known ones (custom
        # transcripts); never echo an unknown cause string into the tip.
        lever_phrase = _CAUSE_PHRASES.get(lever, "the costliest break cause")
        tips.append(
            f"Savings opportunity: ${report.wasted_cost:.2f} measured across "
            f"{len(all_breaks)} cache break(s){share}. Biggest lever: "
            f"{lever_phrase}{lever_tail}."
        )
    if compacted:
        # Flat-rate (message-capped) plans are not stretched by cache savings;
        # their pressure is context length and compaction. Say that honestly.
        longest = max(
            (
                request.usage.prompt_tokens
                for session in report.sessions
                for request in session.session.requests
            ),
            default=0,
        )
        tips.append(
            f"Plan headroom for flat-rate users: {compacted} compaction(s) and a "
            f"longest prompt of {longest:,} tokens. Message-capped plans are not "
            "stretched by cache savings - the levers there are session length and "
            "prefix stability, because every compaction re-processes your remaining "
            "context."
        )
    has_cache_activity = report.cache_read > 0 or report.cache_write > 0
    if report.requests and not has_cache_activity:
        money = (
            f" At current table prices these requests cost ${report.cost:.2f}."
            if report.cost
            else ""
        )
        tips.append(
            "No cache activity found in these transcripts: every request was billed as fresh "
            "input. Prompt caching may be disabled for this account or client - enabling it is "
            "the single biggest saving available." + money
        )
    elif report.requests >= 20 and report.hit_ratio < 0.7:
        waste = (
            f" Cache breaks re-billed an estimated ${report.wasted_cost:.2f}."
            if report.wasted_cost
            else ""
        )
        tips.append(
            f"Overall cache hit ratio is {report.hit_ratio:.0%}. Long gaps between requests "
            "and frequent context edits are the usual culprits." + waste
        )
    if report.unknown_cost_requests:
        tips.append(
            f"{report.unknown_cost_requests} request(s) used a model without a price entry; "
            "pass --pricing to include them in cost attribution."
        )
    if not tips:
        tips.append("No cache breaks detected - your sessions reuse the prompt cache well.")
    return tips
