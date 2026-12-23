"""Tests for the Claude Code adapter."""

from __future__ import annotations

import unittest
from pathlib import Path

from cachonomics.sources import claude

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"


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


if __name__ == "__main__":
    unittest.main()
