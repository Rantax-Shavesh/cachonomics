"""Tests for the Claude Code adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from cachonomics.analyze import build_report
from cachonomics.pricing import Price, Pricing
from cachonomics.sources import claude

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"


def _entry(
    session: str,
    uuid: str,
    parent: str | None,
    *,
    input_tokens: int = 0,
    cache_read: int = 0,
    cache_write: int = 0,
    side: bool = False,
) -> str:
    usage = {
        "input_tokens": input_tokens,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write,
        "output_tokens": 1,
    }
    return json.dumps(
        {
            "type": "assistant",
            "sessionId": session,
            "uuid": uuid,
            "parentUuid": parent,
            "isSidechain": side,
            "timestamp": "2026-01-01T10:00:00Z",
            "message": {"id": f"msg-{uuid}", "model": "m", "usage": usage, "content": []},
        }
    )


class ClaudeAdapterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sessions = claude.parse_file(FIXTURE)
        self.main = self.sessions[0]
        self.subagent = self.sessions[1]

    def test_splits_main_and_subagent_streams(self) -> None:
        self.assertEqual([s.display_id for s in self.sessions], ["s1", "s1 (subagent)"])
        self.assertEqual(self.subagent.stream, "subagent")

    def test_deduplicates_repeated_message_ids(self) -> None:
        self.assertEqual(len(self.main.requests), 5)

    def test_skips_entries_without_tokens(self) -> None:
        self.assertFalse(any(request.usage.is_empty() for request in self.main.requests))

    def test_orders_chronologically(self) -> None:
        timestamps = [request.ts for request in self.main.requests]
        self.assertTrue(all(ts is not None for ts in timestamps))
        self.assertEqual(timestamps, sorted(timestamps))

    def test_parses_timezone_aware_timestamps(self) -> None:
        first = self.main.requests[0]
        self.assertIsNotNone(first.ts)
        assert first.ts is not None
        self.assertIsNotNone(first.ts.utcoffset())

    def test_splits_cache_creation(self) -> None:
        first = self.main.requests[0].usage
        self.assertEqual(first.cache_write_5m, 20000)
        self.assertEqual(first.cache_write_1h, 0)
        self.assertEqual(first.prompt_tokens, 21000)

    def test_attributes_last_tool(self) -> None:
        tools = [request.tool_before for request in self.main.requests]
        self.assertEqual(tools, [None, "Bash", "Edit", "Bash", "Read"])

    def test_sidechain_has_own_model(self) -> None:
        self.assertEqual(self.subagent.requests[0].model, "claude-haiku-4-5")

    def test_matches_transcript_with_snapshot_first_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.jsonl"
            first = FIXTURE.read_text(encoding="utf-8").splitlines()[0]
            path.write_text(
                '{"type":"file-history-snapshot","messageId":"x"}\n' + first + "\n",
                encoding="utf-8",
            )
            self.assertTrue(claude.matches(path))

    def test_matches_rejects_unrelated_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "other.jsonl"
            path.write_text('{"foo": "bar"}\n', encoding="utf-8")
            self.assertFalse(claude.matches(path))
        self.assertTrue(claude.matches(FIXTURE))

    def test_naive_timestamps_are_assumed_utc(self) -> None:
        lines = [
            '{"uuid":"x","sessionId":"n","timestamp":"2026-01-01T10:00:00",'
            '"message":{"id":"n1","model":"m","usage":{"input_tokens":100}}}'
        ]
        request = claude.parse_lines(lines)[0].requests[0]
        self.assertIsNotNone(request.ts)
        assert request.ts is not None
        self.assertEqual(request.ts.utcoffset(), timedelta(0))

    def test_dedupe_keeps_largest_usage(self) -> None:
        lines = [
            '{"uuid":"x1","sessionId":"d","message":{"id":"dup","model":"m",'
            '"usage":{"input_tokens":100,"output_tokens":1}}}',
            '{"uuid":"x2","sessionId":"d","message":{"id":"dup","model":"m",'
            '"usage":{"input_tokens":100,"output_tokens":999}}}',
        ]
        requests = claude.parse_lines(lines)[0].requests
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].usage.output_tokens, 999)

    def test_parallel_subagents_are_separate_streams(self) -> None:
        lines = [
            _entry("c", "m1", None, input_tokens=2000, cache_write=2000),
            _entry("c", "a1", "m1", input_tokens=1000, cache_write=5000, side=True),
            _entry("c", "b1", "m1", input_tokens=1000, cache_write=5000, side=True),
            _entry("c", "a2", "a1", cache_read=5000, side=True),
            _entry("c", "b2", "b1", cache_read=5000, side=True),
        ]
        sessions = claude.parse_lines(lines)
        self.assertEqual(
            [s.display_id for s in sessions], ["c", "c (subagent)", "c (subagent-2)"]
        )
        report = build_report(sessions, Pricing({"m": Price(1, 1, 0.1, 1, 1)}))
        self.assertEqual(report.breaks, [])

    def test_rewind_keeps_true_parent(self) -> None:
        lines = [
            _entry("b", "r1", None, input_tokens=5000),
            _entry("b", "r2a", "r1", input_tokens=100, cache_read=5000),
            _entry("b", "r2b", "r1", input_tokens=200),
            _entry("b", "r3", "r2a", input_tokens=100, cache_read=5200),
        ]
        sessions = claude.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].requests[3].prev_id, "r2a")


if __name__ == "__main__":
    unittest.main()
