"""Tests for the Codex rollout adapter."""

from __future__ import annotations

import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from cachonomics.analyze import analyze_session
from cachonomics.pricing import Price, Pricing
from cachonomics.sources import claude, codex

FIXTURE = Path(__file__).parent / "fixtures" / "codex_rollout.jsonl"
CLAUDE_FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"


class CodexAdapterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sessions = codex.parse_file(FIXTURE)
        self.session = self.sessions[0]

    def test_one_session_with_four_requests(self) -> None:
        self.assertEqual(len(self.sessions), 1)
        self.assertEqual(len(self.session.requests), 4)
        self.assertEqual(self.session.session_id, "cx1")

    def test_model_from_turn_context(self) -> None:
        self.assertEqual(self.session.requests[0].model, "gpt-5-codex")

    def test_cached_input_is_subtracted_from_input(self) -> None:
        second = self.session.requests[1].usage
        self.assertEqual(second.cache_read, 10000)
        self.assertEqual(second.input_tokens, 2000)
        self.assertEqual(second.prompt_tokens, 12000)

    def test_timestamps_are_utc(self) -> None:
        ts = self.session.requests[0].ts
        self.assertIsNotNone(ts)
        assert ts is not None
        self.assertEqual(ts.utcoffset(), timedelta(0))

    def test_detects_one_break(self) -> None:
        pricing = Pricing(
            {"gpt": Price(input=1, output=1, cache_read=0.1, cache_write_5m=1, cache_write_1h=1)}
        )
        report = analyze_session(self.session, pricing)
        self.assertEqual(len(report.breaks), 1)
        self.assertEqual(report.breaks[0].cause, "invalidated")
        self.assertEqual(report.breaks[0].lost_tokens, 12000)

    def test_matches_rollout_not_claude_transcript(self) -> None:
        self.assertTrue(codex.matches(FIXTURE))
        self.assertFalse(codex.matches(CLAUDE_FIXTURE))
        self.assertFalse(claude.matches(FIXTURE))

    def test_empty_rollout(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.jsonl"
            path.write_text(
                '{"type":"session_meta","payload":{"session_id":"e"}}\n', encoding="utf-8"
            )
            self.assertEqual(codex.parse_file(path), [])


if __name__ == "__main__":
    unittest.main()
