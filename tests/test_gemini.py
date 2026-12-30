"""Tests for the Gemini CLI session adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from cachonomics.sources import gemini, load_file

FIXTURE = Path(__file__).parent / "fixtures" / "gemini_session.jsonl"
LEGACY_FIXTURE = Path(__file__).parent / "fixtures" / "gemini_conversation.json"
CLAUDE_FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
CODEX_FIXTURE = Path(__file__).parent / "fixtures" / "codex_rollout.jsonl"
CLINE_FIXTURE = Path(__file__).parent / "fixtures" / "cline_ui_messages.json"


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


class LegacyConversationTest(unittest.TestCase):
    """Legacy whole-file ``.json`` ConversationRecord sessions."""

    def setUp(self) -> None:
        self.sessions = gemini.parse_file(LEGACY_FIXTURE)
        self.session = self.sessions[0]

    def test_legacy_conversation_matches_the_jsonl_fixture(self) -> None:
        # The legacy record mirrors tests/fixtures/gemini_session.jsonl and
        # must produce exactly the same session: same ids, same token mapping.
        jsonl_session = gemini.parse_file(FIXTURE)[0]
        self.assertEqual(self.session.session_id, "gem-session-1")
        self.assertEqual(
            [(request.message_id, request.model, request.ts, request.usage)
             for request in self.session.requests],
            [(request.message_id, request.model, request.ts, request.usage)
             for request in jsonl_session.requests],
        )
        self.assertEqual(len(self.session.requests), 4)

    def test_streaming_duplicate_in_legacy_messages_is_deduped(self) -> None:
        self.assertEqual(
            [request.message_id for request in self.session.requests],
            ["m1", "m2", "m3", "m4"],
        )

    def test_matches_claims_legacy_conversation(self) -> None:
        self.assertTrue(gemini.matches(LEGACY_FIXTURE))

    def test_matches_rejects_unrelated_json(self) -> None:
        package = _write_tmp('{"name": "demo", "version": "1.0.0"}', name="package.json")
        self.assertFalse(gemini.matches(package))
        array = _write_tmp(
            '[{"id": "m", "type": "gemini", "tokens": {"input": 1}}]',
            name="session-array.json",
        )
        self.assertFalse(gemini.matches(array))
        # Cline task files stay with the Cline adapter.
        self.assertFalse(gemini.matches(CLINE_FIXTURE))

    def test_load_file_dispatches_legacy_gemini(self) -> None:
        result = load_file(LEGACY_FIXTURE)
        assert result is not None
        name, sessions = result
        self.assertEqual(name, "gemini")
        self.assertEqual(len(sessions[0].requests), 4)

    def test_legacy_without_session_id_falls_back_to_file_stem(self) -> None:
        record = {
            "projectHash": "p",
            "startTime": "2026-11-15T10:18:51.708Z",
            "lastUpdated": "2026-11-15T10:26:55.100Z",
            "messages": [
                {
                    "id": "m1",
                    "timestamp": "2026-11-15T10:25:44.737Z",
                    "type": "gemini",
                    "tokens": {"input": 10, "output": 1, "cached": 0},
                    "model": "m",
                }
            ],
        }
        path = _write_tmp(json.dumps(record), name="session-abc.json")
        sessions = gemini.parse_file(path)
        self.assertEqual(sessions[0].session_id, "session-abc")

    def test_legacy_invalid_json_raises(self) -> None:
        path = _write_tmp("{not json", name="session-bad.json")
        self.assertFalse(gemini.matches(path))
        with self.assertRaises(ValueError):
            gemini.parse_file(path)

    def test_legacy_record_without_messages_is_skipped(self) -> None:
        path = _write_tmp('{"sessionId": "s", "projectHash": "p"}', name="session-empty.json")
        self.assertFalse(gemini.matches(path))
        self.assertEqual(gemini.parse_file(path), [])

    def test_bom_prefixed_legacy_file_parses(self) -> None:
        text = "\ufeff" + LEGACY_FIXTURE.read_text(encoding="utf-8")
        path = _write_tmp(text, name="session-bom.json")
        self.assertTrue(gemini.matches(path))
        self.assertEqual(len(gemini.parse_file(path)[0].requests), 4)


if __name__ == "__main__":
    unittest.main()
