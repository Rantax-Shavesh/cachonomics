"""Tests for the Cline / Roo Code task-history adapter."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from cachonomics.sources import claude, cline, codex, gemini, load_file

FIXTURE = Path(__file__).parent / "fixtures" / "cline_ui_messages.json"
CLAUDE_FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
CODEX_FIXTURE = Path(__file__).parent / "fixtures" / "codex_rollout.jsonl"
GEMINI_FIXTURE = Path(__file__).parent / "fixtures" / "gemini_session.jsonl"


def _fixture_copy() -> Path:
    """Copy the fixture into a ``tasks/<id>/`` layout so detection applies."""
    root = Path(tempfile.mkdtemp())
    task_dir = root / "saoudrizwan.claude-dev" / "tasks" / "1797619200000"
    task_dir.mkdir(parents=True)
    path = task_dir / "ui_messages.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def _write_task(
    extension: str,
    messages: list[dict[str, object]],
    name: str = "ui_messages.json",
) -> Path:
    root = Path(tempfile.mkdtemp())
    task_dir = root / extension / "tasks" / "1797619200000"
    task_dir.mkdir(parents=True)
    path = task_dir / name
    path.write_text(json.dumps(messages), encoding="utf-8")
    return path


def _req(
    ts: int, tokens_in: int, tokens_out: int, cache_writes: int, cache_reads: int
) -> dict[str, object]:
    return {
        "ts": ts,
        "type": "say",
        "say": "api_req_started",
        "text": json.dumps(
            {
                "request": "GET /v1/messages",
                "tokensIn": tokens_in,
                "tokensOut": tokens_out,
                "cacheWrites": cache_writes,
                "cacheReads": cache_reads,
                "cost": 0.01,
            }
        ),
        "modelInfo": {"providerId": "p", "modelId": "m", "mode": "act"},
    }


class ClineAdapterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sessions = cline.parse_file(_fixture_copy())
        self.session = self.sessions[0]

    def test_two_requests_from_api_req_started(self) -> None:
        self.assertEqual(len(self.sessions), 1)
        self.assertEqual(self.session.session_id, "ui_messages")
        self.assertEqual(len(self.session.requests), 2)

    def test_cline_buckets_are_disjoint(self) -> None:
        second = self.session.requests[1].usage
        self.assertEqual(second.input_tokens, 300)
        self.assertEqual(second.cache_read, 2000)
        self.assertEqual(second.cache_write_5m, 500)
        self.assertEqual(second.output_tokens, 120)

    def test_model_and_timestamps(self) -> None:
        for request in self.session.requests:
            self.assertEqual(request.model, "stepfun/step-3.7-flash")
        first = self.session.requests[0].ts
        last = self.session.requests[-1].ts
        assert first is not None and last is not None
        self.assertEqual(first.utcoffset(), timedelta(0))
        self.assertLess(first, last)

    def test_detects_cline_not_other_json_fixtures(self) -> None:
        path = _fixture_copy()
        self.assertTrue(cline.matches(path))
        self.assertFalse(cline.matches(FIXTURE))
        self.assertFalse(cline.matches(CLAUDE_FIXTURE))
        self.assertFalse(cline.matches(CODEX_FIXTURE))
        self.assertFalse(cline.matches(GEMINI_FIXTURE))
        self.assertFalse(claude.matches(path))
        self.assertFalse(codex.matches(path))
        self.assertFalse(gemini.matches(path))

    def test_load_file_dispatches_cline(self) -> None:
        result = load_file(_fixture_copy())
        assert result is not None
        name, sessions = result
        self.assertEqual(name, "cline")
        self.assertEqual(len(sessions[0].requests), 2)

    def test_cline_extension_path_uses_disjoint_buckets(self) -> None:
        path = _write_task(
            "saoudrizwan.claude-dev",
            [_req(1797619201000, 300, 20, 10, 40)],
        )
        usage = cline.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 300)
        self.assertEqual(usage.cache_read, 40)
        self.assertEqual(usage.cache_write_5m, 10)

    def test_roo_extension_path_subtracts_cache_from_tokens_in(self) -> None:
        # Roo Code writes tokensIn as the cache-inclusive total.
        path = _write_task(
            "rooveterinaryinc.roo-cline",
            [_req(1797619201000, 100, 20, 10, 40)],
        )
        usage = cline.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 50)
        self.assertEqual(usage.cache_read, 40)
        self.assertEqual(usage.cache_write_5m, 10)

    def test_zero_token_requests_are_dropped(self) -> None:
        path = _write_task("saoudrizwan.claude-dev", [_req(1, 0, 0, 0, 0)])
        self.assertEqual(cline.parse_file(path), [])

    def test_negative_or_missing_fields_clamp_to_zero(self) -> None:
        message = {
            "ts": 1797619201000,
            "type": "say",
            "say": "api_req_started",
            "text": json.dumps({"tokensIn": -5, "tokensOut": None, "cacheReads": 10}),
        }
        path = _write_task("saoudrizwan.claude-dev", [message])
        usage = cline.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 0)
        self.assertEqual(usage.output_tokens, 0)
        self.assertEqual(usage.cache_read, 10)

    def test_invalid_json_array_raises(self) -> None:
        root = Path(tempfile.mkdtemp())
        task_dir = root / "tasks" / "1"
        task_dir.mkdir(parents=True)
        path = task_dir / "ui_messages.json"
        path.write_text("not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            cline.parse_file(path)

    def test_matches_requires_tasks_layout(self) -> None:
        root = Path(tempfile.mkdtemp())
        loose = root / "ui_messages.json"
        loose.write_text("[]", encoding="utf-8")
        self.assertFalse(cline.matches(loose))

    def test_valid_json_that_is_not_a_list_raises(self) -> None:
        # Valid JSON, but not the array of messages the adapter requires.
        root = Path(tempfile.mkdtemp())
        task_dir = root / "tasks" / "1"
        task_dir.mkdir(parents=True)
        path = task_dir / "ui_messages.json"
        path.write_text('{"not": "a list"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            cline.parse_file(path)

    def test_malformed_entries_are_skipped(self) -> None:
        # Non-dict entries, non-string text, text that is valid JSON but not an
        # object, and text that is not valid JSON are all skipped; only the
        # well-formed request survives.
        good = _req(1797619201000, 300, 20, 10, 40)
        messages: list[object] = [
            "not a dict",
            42,
            {"type": "say", "say": "api_req_started", "text": 123},
            {"type": "say", "say": "api_req_started", "text": "[1,2]"},
            {"type": "say", "say": "api_req_started", "text": "{not json"},
            good,
        ]
        root = Path(tempfile.mkdtemp())
        task_dir = root / "saoudrizwan.claude-dev" / "tasks" / "1797619200000"
        task_dir.mkdir(parents=True)
        path = task_dir / "ui_messages.json"
        path.write_text(json.dumps(messages), encoding="utf-8")
        sessions = cline.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)

    def test_bool_and_float_token_values_are_coerced(self) -> None:
        # as_int: bool -> 0, finite float -> truncated toward zero, non-finite -> 0.
        message = {
            "ts": 1797619201000,
            "type": "say",
            "say": "api_req_started",
            "text": json.dumps(
                {
                    "tokensIn": True,
                    "tokensOut": 2.9,
                    "cacheReads": 10,
                    "cacheWrites": float("inf"),
                }
            ),
        }
        path = _write_task("saoudrizwan.claude-dev", [message])
        usage = cline.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 0)
        self.assertEqual(usage.output_tokens, 2)
        self.assertEqual(usage.cache_read, 10)
        self.assertEqual(usage.cache_write_5m, 0)

    def test_bool_timestamp_resolves_to_none(self) -> None:
        path = _write_task("saoudrizwan.claude-dev", [_req(True, 300, 20, 10, 40)])
        self.assertIsNone(cline.parse_file(path)[0].requests[0].ts)

    def test_overflow_timestamp_resolves_to_none(self) -> None:
        path = _write_task("saoudrizwan.claude-dev", [_req(10 ** 18, 300, 20, 10, 40)])
        self.assertIsNone(cline.parse_file(path)[0].requests[0].ts)


if __name__ == "__main__":
    unittest.main()
