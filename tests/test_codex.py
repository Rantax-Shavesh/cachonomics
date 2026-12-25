"""Tests for the Codex rollout adapter."""

from __future__ import annotations

import json
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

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

    def test_bom_prefixed_rollout_parses(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom.jsonl"
            path.write_text(
                "\ufeff"
                '{"type":"session_meta","payload":{"session_id":"bom1"}}\n'
                '{"type":"event_msg","payload":{"type":"token_count","info":'
                '{"last_token_usage":{"input_tokens":10,"output_tokens":1}}}}\n',
                encoding="utf-8",
            )
            sessions = codex.parse_file(path)
        self.assertEqual(sessions[0].session_id, "bom1")
        self.assertEqual(len(sessions[0].requests), 1)

    def test_bom_mid_rollout_does_not_lose_line(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom_mid.jsonl"
            path.write_text(
                '{"type":"session_meta","payload":{"session_id":"bm"}}\n'
                "\ufeff"
                '{"type":"event_msg","payload":{"type":"token_count","info":'
                '{"last_token_usage":{"input_tokens":10,"output_tokens":1}}}}\n'
                '{"type":"event_msg","payload":{"type":"token_count","info":'
                '{"last_token_usage":{"input_tokens":20,"output_tokens":2}}}}\n',
                encoding="utf-8",
            )
            sessions = codex.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 2)
        self.assertEqual(sessions[0].requests[0].usage.input_tokens, 10)
        self.assertEqual(sessions[0].requests[1].usage.input_tokens, 20)

    def test_non_finite_and_absurd_token_values_are_sanitized(self) -> None:
        rows = [
            {
                "input_tokens": float("inf"),
                "cached_input_tokens": float("nan"),
                "cache_write_input_tokens": 1e400,
                "output_tokens": 3,
            },
            {"input_tokens": 10**15, "cached_input_tokens": -10, "output_tokens": -1},
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl"
            path.write_text(
                "".join(
                    json.dumps(
                        {
                            "type": "event_msg",
                            "payload": {"type": "token_count", "info": {"last_token_usage": row}},
                        }
                    )
                    + "\n"
                    for row in rows
                ),
                encoding="utf-8",
            )
            requests = codex.parse_file(path)[0].requests
        first, second = requests[0].usage, requests[1].usage
        self.assertEqual(first.input_tokens, 0)
        self.assertEqual(first.cache_read, 0)
        self.assertEqual(first.cache_write_5m, 0)
        self.assertEqual(first.output_tokens, 3)
        self.assertEqual(second.input_tokens, 10**12)
        self.assertEqual(second.output_tokens, 0)



    def test_zstd_stream_split_multibyte_utf8_decodes_cleanly(self) -> None:
        class _FakeDecompressor:
            def stream_reader(self, fh: Any) -> Any:
                data = fh.read()

                class _Reader:
                    def __iter__(self) -> Any:
                        for i in range(len(data)):
                            yield data[i : i + 1]

                return _Reader()

        class _FakeZstd:
            @staticmethod
            def ZstdDecompressor() -> _FakeDecompressor:
                return _FakeDecompressor()

        turns = (
            '{"type":"turn_context","timestamp":"2026-01-01T00:00:00Z",'
            '"payload":{"model":"gpt-5-cod\u00e9"}}\n'
        )
        event = (
            '{"type":"event_msg","timestamp":"2026-01-01T00:00:01Z",'
            '"payload":{"type":"token_count","info":{"last_token_usage":'
            '{"input_tokens":10,"output_tokens":1}}}}\n'
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            path.write_bytes((turns + event).encode("utf-8"))
            with mock.patch.object(codex, "_zstandard", _FakeZstd):
                sessions = codex.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].requests[0].model, "gpt-5-codé")



if __name__ == "__main__":
    unittest.main()
