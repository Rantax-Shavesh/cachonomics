"""Tests for cache-break detection and cost attribution."""

from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cachonomics.analyze import (
    CAUSE_COMPACTED,
    CAUSE_EXPIRED,
    CAUSE_INVALIDATED,
    CAUSE_UNKNOWN,
    analyze_session,
    build_report,
    recommendations,
)
from cachonomics.model import Request, Session, Usage
from cachonomics.pricing import Price, Pricing
from cachonomics.sources import claude

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
PRICE = Price(input=1, output=1, cache_read=0.1, cache_write_5m=1, cache_write_1h=1)
PRICING = Pricing({"sonnet": PRICE, "haiku": PRICE})


def _request(
    ts: datetime | None,
    prompt: int,
    cache_read: int = 0,
    output: int = 0,
    cache_write: int = 0,
) -> Request:
    return Request(
        session_id="t",
        stream="main",
        source="test",
        model="sonnet",
        ts=ts,
        usage=Usage(
            input_tokens=prompt,
            cache_read=cache_read,
            cache_write_5m=cache_write,
            output_tokens=output,
        ),
    )


def _session(requests: list[Request]) -> Session:
    return Session(session_id="t", stream="main", source="test", requests=requests)


class AnalyzeFixtureTest(unittest.TestCase):
    def setUp(self) -> None:
        sessions = claude.parse_file(FIXTURE)
        self.main = analyze_session(sessions[0], PRICING)
        self.subagent = analyze_session(sessions[1], PRICING)

    def test_totals(self) -> None:
        self.assertEqual(self.main.requests, 5)
        self.assertEqual(self.main.prompt_tokens, 110550)
        self.assertEqual(self.main.cache_read, 44100)
        self.assertEqual(self.main.cache_write, 62500)
        self.assertEqual(self.main.output_tokens, 1250)
        self.assertAlmostEqual(self.main.hit_ratio, 44100 / 110550)

    def test_cost_with_custom_pricing(self) -> None:
        self.assertAlmostEqual(self.main.cost, 0.07211)

    def test_detects_two_breaks_with_causes(self) -> None:
        self.assertEqual(
            [brk.cause for brk in self.main.breaks], [CAUSE_EXPIRED, CAUSE_INVALIDATED]
        )

    def test_lost_tokens(self) -> None:
        self.assertEqual([brk.lost_tokens for brk in self.main.breaks], [21600, 22000])

    def test_wasted_cost(self) -> None:
        self.assertAlmostEqual(self.main.wasted_cost, 0.03924)

    def test_break_context(self) -> None:
        expired = self.main.breaks[0]
        assert expired.gap_seconds is not None
        self.assertAlmostEqual(expired.gap_seconds, 690.0)
        self.assertEqual(expired.tool_before, "Edit")
        self.assertEqual(self.main.breaks[1].tool_before, "Read")

    def test_subagent_has_no_breaks(self) -> None:
        self.assertEqual(len(self.subagent.breaks), 0)
        self.assertAlmostEqual(self.subagent.cost, 0.00525)

    def test_ttl_override_reclassifies(self) -> None:
        sessions = claude.parse_file(FIXTURE)
        report = analyze_session(sessions[0], PRICING, ttl_seconds=1000)
        self.assertEqual(
            [brk.cause for brk in report.breaks], [CAUSE_INVALIDATED, CAUSE_INVALIDATED]
        )

    def test_one_hour_writes_extend_ttl(self) -> None:
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        first = Request(
            session_id="t",
            stream="main",
            source="test",
            model="sonnet",
            ts=t0,
            usage=Usage(input_tokens=5000, cache_write_1h=5000),
        )
        second = _request(t0 + timedelta(seconds=1000), 6000)
        report = analyze_session(_session([first, second]), PRICING)
        self.assertEqual([brk.cause for brk in report.breaks], [CAUSE_INVALIDATED])

    def test_one_hour_write_carries_forward_past_a_reader(self) -> None:
        # A writes a 1h cache, B only reads it, C arrives 1000s after B: the
        # 1h TTL still covers C, so C is invalidated, not expired.
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        writer = Request(
            session_id="t",
            stream="main",
            source="test",
            model="sonnet",
            ts=t0,
            usage=Usage(input_tokens=5000, cache_write_1h=5000),
        )
        reader = _request(t0 + timedelta(seconds=10), 0, cache_read=5000)
        third = _request(t0 + timedelta(seconds=1010), 5000)
        report = analyze_session(_session([writer, reader, third]), PRICING)
        self.assertEqual(len(report.breaks), 1)
        self.assertEqual(report.breaks[0].cause, CAUSE_INVALIDATED)
        gap = report.breaks[0].gap_seconds
        assert gap is not None
        self.assertAlmostEqual(gap, 1000.0)

    def test_stale_one_hour_write_does_not_mask_expiry(self) -> None:
        # A writes a 1h cache at t0; the 1h window closes at t0+3600.
        # Long after it closed, a 350s gap must be 'expired' (the default
        # 5-minute TTL applies again), not 'invalidated'.
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        writer = Request(
            session_id="t",
            stream="main",
            source="test",
            model="sonnet",
            ts=t0,
            usage=Usage(input_tokens=5000, cache_write_1h=5000),
        )
        reader = _request(t0 + timedelta(seconds=3700), 0, cache_read=5000)
        third = _request(t0 + timedelta(seconds=4050), 5000)
        report = analyze_session(_session([writer, reader, third]), PRICING)
        causes = [brk.cause for brk in report.breaks]
        self.assertEqual(causes[-1], CAUSE_EXPIRED)
        gap = report.breaks[-1].gap_seconds
        assert gap is not None
        self.assertAlmostEqual(gap, 350.0)

    def test_ttl_boundary_is_expired(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = analyze_session(
            _session(
                [
                    _request(t0, 5000, cache_write=5000),
                    _request(t0 + timedelta(seconds=300), 5000),
                ]
            ),
            PRICING,
        )
        self.assertEqual([brk.cause for brk in report.breaks], [CAUSE_EXPIRED])


class AnalyzeSyntheticTest(unittest.TestCase):
    def test_compaction_when_prompt_shrinks(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = analyze_session(
            _session(
                [
                    _request(t0, 30000, cache_write=30000),
                    _request(t0 + timedelta(seconds=60), 10000),
                ]
            ),
            PRICING,
        )
        self.assertEqual([brk.cause for brk in report.breaks], [CAUSE_COMPACTED])

    def test_unknown_without_timestamps(self) -> None:
        report = analyze_session(
            _session([_request(None, 5000, cache_write=5000), _request(None, 5000)]), PRICING
        )
        self.assertEqual([brk.cause for brk in report.breaks], [CAUSE_UNKNOWN])

    def test_short_prompts_are_ignored(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = analyze_session(
            _session(
                [
                    _request(t0, 500, cache_write=500),
                    _request(t0 + timedelta(seconds=600), 500),
                ]
            ),
            PRICING,
        )
        self.assertEqual(report.breaks, [])

    def test_no_cache_activity_means_no_breaks(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = analyze_session(
            _session([_request(t0, 5000), _request(t0 + timedelta(seconds=600), 5000)]),
            PRICING,
        )
        self.assertEqual(report.breaks, [])

    def test_chain_links_prevent_false_pairing(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        first = replace(_request(t0, 5000, cache_write=5000), request_id="a")
        warm = replace(
            _request(t0 + timedelta(seconds=10), 500, cache_read=500),
            request_id="b",
            prev_id="a",
        )
        suspect = replace(
            _request(t0 + timedelta(seconds=20), 5000), request_id="c", prev_id="a"
        )
        report = analyze_session(_session([first, warm, suspect]), PRICING)
        self.assertEqual(len(report.breaks), 1)
        self.assertEqual(report.breaks[0].lost_tokens, 5000)

    def test_recommendation_when_cache_disabled(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = build_report(
            [_session([_request(t0, 5000), _request(t0 + timedelta(seconds=600), 5000)])],
            PRICING,
        )
        tips = recommendations(report)
        self.assertTrue(any("No cache activity" in tip for tip in tips))

    def test_unknown_model_has_no_cost(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        request = Request(
            session_id="t",
            stream="main",
            source="test",
            model="mystery",
            ts=t0,
            usage=Usage(input_tokens=5000),
        )
        report = analyze_session(_session([request]), PRICING)
        self.assertEqual(report.unknown_cost_requests, 1)
        self.assertEqual(report.cost, 0.0)


class AggregateTest(unittest.TestCase):
    def test_report_totals_and_ordering(self) -> None:
        sessions = claude.parse_file(FIXTURE)
        report = build_report(sessions, PRICING)
        self.assertEqual(report.requests, 6)
        self.assertEqual(len(report.sessions), 2)
        self.assertAlmostEqual(report.cost, 0.07736)
        self.assertAlmostEqual(report.wasted_cost, 0.03924)
        self.assertEqual(len(report.breaks), 2)

    def test_recommendations_mention_expiry(self) -> None:
        report = build_report(claude.parse_file(FIXTURE), PRICING)
        tips = recommendations(report)
        self.assertTrue(any("idle gap" in tip for tip in tips))
        self.assertTrue(any("mid-activity" in tip for tip in tips))

    def test_break_tips_carry_dollar_amounts(self) -> None:
        # The fixture's breaks are priced, so the cause tips name the money
        # they re-billed - the "real results" framing of the report.
        report = build_report(claude.parse_file(FIXTURE), PRICING)
        tips = recommendations(report)
        self.assertTrue(any("re-billed an estimated $" in tip for tip in tips))

    def test_cache_disabled_tip_carries_billed_cost(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        report = build_report(
            [_session([_request(t0, 5000), _request(t0 + timedelta(seconds=600), 5000)])],
            PRICING,
        )
        tips = recommendations(report)
        tip = next(t for t in tips if "No cache activity" in t)
        self.assertIn("At current table prices these requests cost $", tip)

    def test_savings_opportunity_tip_names_the_biggest_lever(self) -> None:
        report = build_report(claude.parse_file(FIXTURE), PRICING)
        tips = recommendations(report)
        savings = next(t for t in tips if t.startswith("Savings opportunity:"))
        self.assertIn("$0.04", savings)  # the fixture's measured 0.03924 waste
        self.assertIn("2 cache break(s)", savings)
        self.assertIn("Biggest lever:", savings)

    def test_savings_tip_absent_without_waste(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        # A clean cache-hit session: no breaks, so nothing to claim as savings.
        sessions = [
            _session(
                [
                    _request(t0, 5000, cache_write=5000),
                    _request(t0 + timedelta(seconds=60), 5000, cache_read=5000),
                ]
            )
        ]
        tips = recommendations(build_report(sessions, PRICING))
        self.assertFalse(any(t.startswith("Savings opportunity:") for t in tips))

    def test_plan_headroom_tip_on_compaction(self) -> None:
        t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        # The prompt shrinks to less than half -> a compaction break.
        sessions = [
            _session(
                [
                    _request(t0, 5000, cache_write=5000),
                    _request(t0 + timedelta(seconds=60), 3900, cache_read=100),
                ]
            )
        ]
        tips = recommendations(build_report(sessions, PRICING))
        headroom = next(t for t in tips if t.startswith("Plan headroom"))
        self.assertIn("1 compaction(s)", headroom)
        self.assertIn("10,000 tokens", headroom)  # the longest prompt observed
        self.assertIn("Message-capped plans", headroom)

    def test_plan_headroom_absent_without_compaction(self) -> None:
        report = build_report(claude.parse_file(FIXTURE), PRICING)
        tips = recommendations(report)
        self.assertFalse(any(t.startswith("Plan headroom") for t in tips))

    def test_empty_report_recommendation(self) -> None:
        tips = recommendations(build_report([], PRICING))
        self.assertTrue(any("No requests found" in tip for tip in tips))


if __name__ == "__main__":
    unittest.main()
