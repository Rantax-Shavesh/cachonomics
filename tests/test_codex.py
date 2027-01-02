"""Tests for the Codex rollout adapter."""

from __future__ import annotations

import json
import unittest
from datetime import timedelta
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

from cachonomics.analyze import analyze_session
from cachonomics.pricing import Price, Pricing
from cachonomics.sources import claude, codex


def _zstd_module() -> Any:
    try:
        return import_module("zstandard")
    except ImportError:
        return None


zstandard: Any = _zstd_module()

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
                data: bytes = fh.read()

                class _Reader:
                    def __init__(self) -> None:
                        self.pos = 0

                    def read(self, size: int = -1) -> bytes:
                        if self.pos >= len(data):
                            return b""
                        chunk = data[self.pos : self.pos + 1]  # one byte per read
                        self.pos += len(chunk)
                        return chunk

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

    @unittest.skipUnless(zstandard is not None, "zstandard not installed")
    def test_real_zstd_roundtrip(self) -> None:
        turns = (
            '{"type":"turn_context","timestamp":"2026-01-01T00:00:00Z",'
            '"payload":{"model":"gpt-5-codé 🚀"}}\n'
        )
        event = (
            '{"type":"event_msg","timestamp":"2026-01-01T00:00:01Z",'
            '"payload":{"type":"token_count","info":{"last_token_usage":'
            '{"input_tokens":10,"output_tokens":1}}}}\n'
        )
        blob = zstandard.ZstdCompressor().compress((turns + event).encode("utf-8"))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            path.write_bytes(blob)
            sessions = codex.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].requests[0].model, "gpt-5-codé 🚀")

    @unittest.skipUnless(zstandard is not None, "zstandard not installed")
    def test_corrupt_zstd_raises_value_error(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            path.write_bytes(b"\x28\xb5\x2f\xfd" + b"not-valid-zstd-data")
            with self.assertRaises(ValueError):
                codex.parse_file(path)

    def test_blank_and_malformed_lines_are_skipped(self) -> None:
        good = json.dumps(
            {
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {"last_token_usage": {"input_tokens": 10, "output_tokens": 1}},
                },
            }
        )
        # Blank, whitespace, non-JSON, a JSON array and a bare number are all
        # dropped; only the well-formed token_count record survives.
        sessions = codex.parse_lines(["", "   ", "not json at all", "[1,2,3]", "42", good])
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)
        self.assertEqual(sessions[0].requests[0].usage.input_tokens, 10)

    def test_token_count_with_unusable_info_is_skipped(self) -> None:
        def rec(info: object) -> str:
            return json.dumps(
                {"type": "event_msg", "payload": {"type": "token_count", "info": info}}
            )

        lines = [
            rec(None),
            rec("not a dict"),
            rec({}),
            rec({"last_token_usage": None}),
            rec({"last_token_usage": [1]}),
            rec({"last_token_usage": {"input_tokens": 0, "output_tokens": 0}}),
        ]
        self.assertEqual(codex.parse_lines(lines), [])

    def test_bool_and_finite_float_tokens_are_coerced(self) -> None:
        row = {"input_tokens": True, "cached_input_tokens": 2.9, "output_tokens": 5}
        record = {
            "type": "event_msg",
            "payload": {"type": "token_count", "info": {"last_token_usage": row}},
        }
        usage = codex.parse_lines([json.dumps(record)])[0].requests[0].usage
        # bool -> 0; finite float 2.9 -> 2; input = max(0, 0 - 2) = 0.
        self.assertEqual(usage.input_tokens, 0)
        self.assertEqual(usage.cache_read, 2)
        self.assertEqual(usage.output_tokens, 5)



    def test_matches_rejects_other_extensions(self) -> None:
        with TemporaryDirectory() as tmp:
            for name in ("notes.txt", "data.json"):
                path = Path(tmp) / name
                path.write_text('{"type":"session_meta","payload":{}}\n', encoding="utf-8")
                self.assertFalse(codex.matches(path), name)

    def test_matches_skips_blank_lines_before_marker(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl"
            path.write_text(
                '\n   \n{"type":"session_meta","payload":{"session_id":"s"}}\n', encoding="utf-8"
            )
            self.assertTrue(codex.matches(path))

    def test_matches_gives_up_after_peek_limit(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl"
            junk = "".join('{"type":"other","payload":{}}\n' for _ in range(25))
            marker = '{"type":"session_meta","payload":{"session_id":"s"}}\n'
            path.write_text(junk + marker, encoding="utf-8")
            # The marker sits on line 26, past the 20-line peek: not a match.
            self.assertFalse(codex.matches(path))

    def test_matches_returns_false_for_unreadable_path(self) -> None:
        self.assertFalse(codex.matches(Path("does-not-exist.jsonl")))
        # A directory also raises OSError at open time.
        with TemporaryDirectory() as tmp:
            self.assertFalse(codex.matches(Path(tmp)))

    def test_matches_zst_follows_zstandard_availability(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            # Detection for .zst is name + library based; content is irrelevant.
            path.write_bytes(b"\x28\xb5\x2f\xfd")
            self.assertEqual(codex.matches(path), codex.zstd_available())
            with mock.patch.object(codex, "_zstandard", None):
                self.assertFalse(codex.matches(path))

    def test_zstd_available_reflects_module_state(self) -> None:
        self.assertIsInstance(codex.zstd_available(), bool)
        with mock.patch.object(codex, "_zstandard", None):
            self.assertFalse(codex.zstd_available())

    def test_parse_zst_without_zstandard_raises_helpful_error(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            path.write_bytes(b"\x28\xb5\x2f\xfd" + b"data")
            with mock.patch.object(codex, "_zstandard", None), self.assertRaises(ValueError) as ctx:
                codex.parse_file(path)
        self.assertIn("zstandard", str(ctx.exception))

    def test_load_zstandard_survives_import_error(self) -> None:
        with mock.patch("importlib.import_module", side_effect=ImportError):
            self.assertIsNone(codex._load_zstandard())

    def test_parse_lines_skips_non_dict_payload(self) -> None:
        good = json.dumps(
            {
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {"last_token_usage": {"input_tokens": 10, "output_tokens": 1}},
                },
            }
        )
        hostile = [
            '{"type":"event_msg","payload":"oops"}',
            '{"type":"event_msg","payload":[1,2]}',
            '{"type":"session_meta","payload":42}',
            '{"type":"turn_context","payload":null}',
        ]
        sessions = codex.parse_lines(hostile + [good])
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)

    @unittest.skipUnless(zstandard is not None, "zstandard not installed")
    def test_real_zstd_without_trailing_newline_still_parses(self) -> None:
        turns = (
            '{"type":"turn_context","timestamp":"2026-01-01T00:00:00Z",'
            '"payload":{"model":"gpt-5-codex"}}\n'
        )
        # Deliberately no trailing newline: the tail flush must still yield it.
        event = (
            '{"type":"event_msg","timestamp":"2026-01-01T00:00:01Z",'
            '"payload":{"type":"token_count","info":{"last_token_usage":'
            '{"input_tokens":10,"output_tokens":1}}}}'
        )
        blob = zstandard.ZstdCompressor().compress((turns + event).encode("utf-8"))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            path.write_bytes(blob)
            sessions = codex.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)
        self.assertEqual(sessions[0].requests[0].model, "gpt-5-codex")


if __name__ == "__main__":
    unittest.main()
