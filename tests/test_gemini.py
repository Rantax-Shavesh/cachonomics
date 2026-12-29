"""Tests for the Gemini CLI session adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from cachonomics.sources import gemini, load_file

FIXTURE = Path(__file__).parent / "fixtures" / "gemini_session.jsonl"
CLAUDE_FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
CODEX_FIXTURE = Path(__file__).parent / "fixtures" / "codex_rollout.jsonl"


def _write_tmp(text: str, name: str = "gem.jsonl") -> Path:
    directory = Path(tempfile.mkdtemp())
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


class GeminiAdapterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sessions = gemini.parse_file(FIXTURE)
        self.session = self.sessions[0]

    def test_one_session_with_deduped_requests(self) -> None:
        self.assertEqual(len(self.sessions), 1)
        self.assertEqual(self.session.session_id, "gem-session-1")
        # m1 appears twice (streaming update); the update must not double count.
        self.assertEqual(len(self.session.requests), 4)
        self.assertEqual(
            [request.message_id for request in self.session.requests],
            ["m1", "m2", "m3", "m4"],
        )

    def test_cached_input_is_subtracted_from_input(self) -> None:
        first = self.session.requests[0].usage
        self.assertEqual(first.cache_read, 2029)
        self.assertEqual(first.input_tokens, 8989)
        self.assertEqual(first.prompt_tokens, 11018)

    def test_thoughts_count_as_output(self) -> None:
        first = self.session.requests[0].usage
        self.assertEqual(first.output_tokens, 81 + 126)

    def test_tool_tokens_count_as_uncached_input(self) -> None:
        # total = prompt + tool + thoughts + candidates, and tool is additive.
        fourth = self.session.requests[3].usage
        self.assertEqual(fourth.cache_read, 40)
        self.assertEqual(fourth.input_tokens, (100 - 40) + 120)
        self.assertEqual(fourth.output_tokens, 10)
        # total = prompt(100) + tool(120) + thoughts(0) + candidates(10) = 230,
        # i.e. the cached part is not counted twice.
        self.assertEqual(fourth.total_tokens, 230)

    def test_model_and_timestamps(self) -> None:
        for request in self.session.requests:
            self.assertEqual(request.model, "gemini-3.5-flash-lite")
        first_ts = self.session.requests[0].ts
        last_ts = self.session.requests[-1].ts
        assert first_ts is not None and last_ts is not None
        self.assertEqual(first_ts.utcoffset(), timedelta(0))
        self.assertLess(first_ts, last_ts)

    def test_detects_gemini_not_claude_or_codex(self) -> None:
        self.assertTrue(gemini.matches(FIXTURE))
        self.assertFalse(gemini.matches(CLAUDE_FIXTURE))
        self.assertFalse(gemini.matches(CODEX_FIXTURE))

    def test_load_file_dispatches_gemini(self) -> None:
        result = load_file(FIXTURE)
        assert result is not None
        name, sessions = result
        self.assertEqual(name, "gemini")
        self.assertEqual(len(sessions[0].requests), 4)

    def test_stdin_dispatches_gemini(self) -> None:
        sessions = gemini.parse_lines(FIXTURE.read_text(encoding="utf-8").splitlines())
        self.assertEqual(len(sessions[0].requests), 4)

    def test_bom_prefixed_file_parses(self) -> None:
        text = "﻿" + FIXTURE.read_text(encoding="utf-8")
        sessions = gemini.parse_lines(text.splitlines())
        self.assertEqual(len(sessions[0].requests), 4)
        self.assertEqual(sessions[0].session_id, "gem-session-1")

    def test_records_without_tokens_are_ignored(self) -> None:
        text = "\n".join(
            [
                json.dumps(
                    {
                        "sessionId": "g2",
                        "projectHash": "p",
                        "startTime": "2026-11-15T10:00:00.000Z",
                        "lastUpdated": "2026-11-15T10:00:00.000Z",
                        "kind": "main",
                    }
                ),
                json.dumps({"id": "x", "type": "gemini", "tokens": None, "model": "m"}),
                json.dumps(
                    {"id": "y", "type": "info", "content": "hi", "tokens": {"input": 5}}
                ),
            ]
        )
        sessions = gemini.parse_lines(text.splitlines())
        self.assertEqual(sessions, [])

    def test_zero_tokens_gemini_record_is_dropped(self) -> None:
        text = json.dumps(
            {
                "id": "z",
                "type": "gemini",
                "timestamp": "2026-11-15T10:00:00.000Z",
                "tokens": {"input": 0, "output": 0, "cached": 0},
                "model": "m",
            }
        )
        self.assertEqual(gemini.parse_lines([text]), [])

    def test_cached_larger_than_input_is_clamped(self) -> None:
        text = json.dumps(
            {
                "id": "c",
                "type": "gemini",
                "timestamp": "2026-11-15T10:00:00.000Z",
                "tokens": {"input": 10, "output": 1, "cached": 50, "thoughts": 0, "tool": 0},
                "model": "m",
            }
        )
        usage = gemini.parse_lines([text])[0].requests[0].usage
        self.assertEqual(usage.cache_read, 10)
        self.assertEqual(usage.input_tokens, 0)
        self.assertEqual(usage.prompt_tokens, 10)

    def test_records_without_ids_are_kept(self) -> None:
        text = json.dumps(
            {
                "type": "gemini",
                "timestamp": "2026-11-15T10:00:00.000Z",
                "tokens": {"input": 10, "output": 1, "cached": 0},
                "model": "m",
            }
        )
        sessions = gemini.parse_lines([text, text])
        # Without ids, distinct records are kept; a duplicate with the same
        # (timestamp, usage) collapses through the fallback fingerprint.
        self.assertEqual(len(sessions[0].requests), 1)

    def test_missing_session_id_falls_back_to_origin(self) -> None:
        text = json.dumps(
            {
                "id": "a",
                "type": "gemini",
                "timestamp": "2026-11-15T10:00:00.000Z",
                "tokens": {"input": 10, "output": 1, "cached": 0},
                "model": "m",
            }
        )
        sessions = gemini.parse_lines([text], origin="my-session")
        self.assertEqual(sessions[0].session_id, "my-session")

    def test_matches_ignores_non_jsonl(self) -> None:
        self.assertFalse(gemini.matches(Path(__file__)))


if __name__ == "__main__":
    unittest.main()
