"""Tests for the Claude Code adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest import mock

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

    def test_cyclic_parent_chain_terminates(self) -> None:
        lines = [
            _entry("cyc", "a", "b", input_tokens=100),
            _entry("cyc", "b", "a", input_tokens=200),
        ]
        sessions = claude.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 2)

    def test_cyclic_chain_through_non_request_nodes_terminates(self) -> None:

        lines = [
            _entry("cyc2", "a", "x", input_tokens=100),
            json.dumps({"uuid": "x", "parentUuid": "y", "sessionId": "cyc2"}),
            json.dumps({"uuid": "y", "parentUuid": "x", "sessionId": "cyc2"}),
        ]
        sessions = claude.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].requests[0].prev_id, claude._CYCLIC_CHAIN_SENTINEL)

    def test_non_finite_and_absurd_token_values_are_sanitized(self) -> None:
        lines = [
            json.dumps(
                {
                    "uuid": "n1",
                    "sessionId": "num",
                    "message": {
                        "id": "n1",
                        "model": "m",
                        "usage": {
                            "input_tokens": float("inf"),
                            "cache_read_input_tokens": float("nan"),
                            "cache_creation_input_tokens": 1e400,
                            "output_tokens": 7,
                        },
                    },
                }
            ),
            json.dumps(
                {
                    "uuid": "n2",
                    "sessionId": "num",
                    "message": {
                        "id": "n2",
                        "model": "m",
                        "usage": {"input_tokens": 10**15, "output_tokens": -5},
                    },
                }
            ),
        ]
        requests = claude.parse_lines(lines)[0].requests
        self.assertEqual(len(requests), 2)
        first, second = requests[0].usage, requests[1].usage
        self.assertEqual(first.input_tokens, 0)
        self.assertEqual(first.cache_read, 0)
        self.assertEqual(first.cache_write, 0)
        self.assertEqual(first.output_tokens, 7)
        self.assertEqual(second.input_tokens, 10**12)
        self.assertEqual(second.output_tokens, 0)

    def test_bool_and_finite_float_token_values_are_sanitized(self) -> None:
        # bool is an int subclass in Python but must never count as tokens;
        # a finite float is truncated toward zero and clamped like an int.
        lines = [
            json.dumps(
                {
                    "uuid": "b1",
                    "sessionId": "num2",
                    "message": {
                        "id": "b1",
                        "model": "m",
                        "usage": {
                            "input_tokens": True,
                            "cache_read_input_tokens": False,
                            "cache_creation_input_tokens": 100.9,
                            "output_tokens": 42.7,
                        },
                    },
                }
            ),
        ]
        usage = claude.parse_lines(lines)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 0)
        self.assertEqual(usage.cache_read, 0)
        self.assertEqual(usage.cache_write_5m, 100)
        self.assertEqual(usage.output_tokens, 42)

    def test_non_dict_usage_is_skipped(self) -> None:
        # A message whose usage is a string, null or number carries no tokens
        # and must not crash the parse; the well-formed sibling still lands.
        def entry(uuid: str, usage: Any) -> str:
            message = {"id": f"msg-{uuid}", "model": "m", "usage": usage}
            return json.dumps({"uuid": uuid, "sessionId": "s", "message": message})

        lines = [
            entry("u1", "nope"),
            entry("u2", None),
            entry("u3", 12345),
            _entry("s", "u4", None, input_tokens=100),
        ]
        requests = claude.parse_lines(lines)[0].requests
        self.assertEqual([request.request_id for request in requests], ["u4"])

    def test_blank_lines_are_ignored(self) -> None:
        lines = ["", "   ", "\t", "\ufeff", _entry("bl", "bl1", None, input_tokens=100)]
        sessions = claude.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)

    def test_matches_returns_false_when_file_cannot_be_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "locked.jsonl"
            path.write_text('{"type":"assistant"}\n', encoding="utf-8")
            with mock.patch.object(Path, "open", side_effect=OSError("boom")):
                self.assertFalse(claude.matches(path))

    def test_each_line_is_json_parsed_once(self) -> None:
        lines = [
            _entry("p", "p1", None, input_tokens=10),
            _entry("p", "p2", "p1", input_tokens=20),
            "{not json",
        ]
        calls = 0
        real_loads = json.loads

        def counting(raw: str, **kwargs: Any) -> object:
            nonlocal calls
            calls += 1
            return real_loads(raw, **kwargs)

        with mock.patch.object(json, "loads", side_effect=counting):
            claude.parse_lines(lines)
        self.assertEqual(calls, len(lines))

    def test_bom_prefixed_file_parses_first_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom.jsonl"
            path.write_text(
                "\ufeff" + _entry("bom", "b1", None, input_tokens=10) + "\n",
                encoding="utf-8",
            )
            self.assertTrue(claude.matches(path))
            sessions = claude.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)

    def test_matches_rejects_generic_message_object(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generic.jsonl"
            path.write_text('{"message": {"role": "user"}}\n', encoding="utf-8")
            self.assertFalse(claude.matches(path))

    def test_matches_accepts_specific_markers(self) -> None:
        cases = {
            "session": '{"sessionId": "s"}',
            "uuid-with-parent": '{"uuid": "u", "parentUuid": "p"}',
            "uuid-with-sidechain": '{"uuid": "u", "isSidechain": true}',
            "usage": '{"message": {"usage": {"input_tokens": 1}}}',
            "type": '{"type": "summary"}',
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, line in cases.items():
                path = Path(tmp) / f"{name}.jsonl"
                path.write_text(line + "\n", encoding="utf-8")
                with self.subTest(name=name):
                    self.assertTrue(claude.matches(path))

    def test_bare_uuid_is_not_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bare_uuid.jsonl"
            path.write_text('{"uuid": "u"}\n', encoding="utf-8")
            self.assertFalse(claude.matches(path))

    def test_huge_digit_token_count_does_not_crash(self) -> None:
        huge = "9" * 5000
        line = (
            '{"uuid":"h1","sessionId":"huge","message":{"id":"h1","model":"m",'
            f'"usage":{{"input_tokens":{huge},"output_tokens":1}}}}}}'
        )
        requests = claude.parse_lines([line])[0].requests
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].usage.input_tokens, 10**12)

    def test_bom_mid_file_does_not_lose_line(self) -> None:
        lines = [
            _entry("bom", "b1", None, input_tokens=10),
            "\ufeff" + _entry("bom", "b2", "b1", input_tokens=20),
            _entry("bom", "b3", "b2", input_tokens=30),
        ]
        sessions = claude.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 3)

    def test_self_parent_uses_cyclic_sentinel(self) -> None:
        lines = [_entry("self", "a", "a", input_tokens=100)]
        sessions = claude.parse_lines(lines)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)
        self.assertEqual(sessions[0].requests[0].prev_id, claude._CYCLIC_CHAIN_SENTINEL)

    def test_fully_cyclic_session_produces_no_breaks(self) -> None:
        lines = [
            _entry("cyc", "a", "c", input_tokens=5000, cache_read=5000),
            _entry("cyc", "b", "a", input_tokens=5000, cache_read=0),
            _entry("cyc", "c", "b", input_tokens=5000, cache_read=0),
        ]
        from cachonomics.analyze import analyze_session
        from cachonomics.pricing import Pricing

        sessions = claude.parse_lines(lines)
        for session in sessions:
            report = analyze_session(session, Pricing())
            self.assertEqual(report.breaks, [])


if __name__ == "__main__":
    unittest.main()
