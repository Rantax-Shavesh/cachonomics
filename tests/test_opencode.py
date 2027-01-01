"""Tests for the OpenCode local-storage adapter."""

from __future__ import annotations

import json
import sqlite3
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from cachonomics.analyze import analyze_session
from cachonomics.pricing import Price, Pricing
from cachonomics.sources import load_file, opencode

_T0 = 1797619550185  # epoch milliseconds, like OpenCode stores it
_SQLITE_MAGIC = b"SQLite format 3\x00"


def _message(
    tokens: dict[str, object] | None = None,
    model: dict[str, object] | None = None,
    *,
    type_: str = "assistant",
) -> str:
    data: dict[str, object] = {"time": {"created": _T0}}
    if tokens is not None:
        data["tokens"] = tokens
    if model is not None:
        data["model"] = model
    return json.dumps(data)


def _tokens(
    input: int = 0,
    output: int = 0,
    reasoning: int = 0,
    cache_read: int = 0,
    cache_write: int = 0,
) -> dict[str, object]:
    return {
        "input": input,
        "output": output,
        "reasoning": reasoning,
        "cache": {"read": cache_read, "write": cache_write},
    }


def _make_db(
    path: Path,
    sessions: list[tuple[str, str | None, int]],
    messages: list[tuple[str, str, str, int, str]],
) -> None:
    """Create a synthetic OpenCode-shaped database.

    ``sessions`` rows are ``(id, parent_id, time_created)``; ``messages`` rows
    are ``(id, session_id, type, time_created, data)``. Only the columns the
    adapter reads are created, on purpose.
    """
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "CREATE TABLE session_v2 (id TEXT, parent_id TEXT, time_created INTEGER)"
        )
        connection.execute(
            "CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT,"
            " time_created INTEGER, data TEXT)"
        )
        connection.executemany("INSERT INTO session_v2 VALUES (?, ?, ?)", sessions)
        connection.executemany(
            "INSERT INTO session_message VALUES (?, ?, ?, ?, ?)", messages
        )
        connection.commit()
    finally:
        connection.close()


def _write_db(path: Path) -> Path:
    _make_db(
        path,
        sessions=[("ses_root", None, _T0), ("ses_child", "ses_root", _T0 + 1000)],
        messages=[
            (
                "msg_1",
                "ses_root",
                "assistant",
                _T0,
                _message(_tokens(input=100, output=20, reasoning=30, cache_read=500),
                          {"providerID": "anthropic", "id": "claude-sonnet-4"}),
            ),
            (
                "msg_2",
                "ses_child",
                "assistant",
                _T0 + 1000,
                _message(_tokens(input=10, output=1), {"providerID": "openai", "id": "gpt-5"}),
            ),
        ],
    )
    return path


class OpencodeAdapterTest(unittest.TestCase):
    def test_matches_opencode_db(self) -> None:
        with TemporaryDirectory() as tmp:
            path = _write_db(Path(tmp) / "opencode.db")
            self.assertTrue(opencode.matches(path))
            loaded = load_file(path)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            name, sessions = loaded
            self.assertEqual(name, "opencode")
            self.assertEqual(len(sessions), 2)

    def test_does_not_match_other_files(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            plain = root / "notes.txt"
            plain.write_text("SQLite format 3\0", encoding="utf-8")
            other_db = root / "other.db"
            connection = sqlite3.connect(other_db)
            connection.execute("CREATE TABLE unrelated (x INTEGER)")
            connection.commit()
            connection.close()
            self.assertFalse(opencode.matches(plain))
            self.assertFalse(opencode.matches(other_db))
            self.assertFalse(opencode.matches(root / "missing.db"))

    def test_root_and_subagent_streams(self) -> None:
        with TemporaryDirectory() as tmp:
            sessions = opencode.parse_file(_write_db(Path(tmp) / "opencode.db"))
        by_id = {session.session_id: session for session in sessions}
        self.assertEqual(by_id["ses_root"].stream, "main")
        self.assertEqual(by_id["ses_child"].stream, "subagent")
        self.assertEqual(by_id["ses_child"].display_id, "ses_child (subagent)")
        self.assertEqual(sessions[0].session_id, "ses_root")  # created first

    def test_usage_mapping_pins_the_numbers(self) -> None:
        with TemporaryDirectory() as tmp:
            sessions = opencode.parse_file(_write_db(Path(tmp) / "opencode.db"))
        usage = sessions[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 100)
        self.assertEqual(usage.cache_read, 500)
        self.assertEqual(usage.cache_write_5m, 0)
        self.assertEqual(usage.cache_write_1h, 0)
        # reasoning tokens are billed as output, so they are added to output
        self.assertEqual(usage.output_tokens, 50)
        self.assertEqual(usage.prompt_tokens, 600)
        self.assertEqual(usage.total_tokens, 650)

    def test_message_metadata(self) -> None:
        with TemporaryDirectory() as tmp:
            sessions = opencode.parse_file(_write_db(Path(tmp) / "opencode.db"))
        request = sessions[0].requests[0]
        self.assertEqual(request.source, "opencode")
        self.assertEqual(request.model, "anthropic/claude-sonnet-4")
        self.assertEqual(request.message_id, "msg_1")
        self.assertIsNone(request.prev_id)
        ts = request.ts
        self.assertIsNotNone(ts)
        assert ts is not None
        self.assertEqual(ts.utcoffset(), timedelta(0))
        self.assertEqual(ts.timestamp() * 1000, _T0)

    def test_compaction_message_is_a_request(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("ses_1", None, _T0)],
                messages=[
                    (
                        "msg_c",
                        "ses_1",
                        "compaction",
                        _T0,
                        _message(_tokens(input=88, output=1567, cache_read=165760)),
                    ),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(len(sessions[0].requests), 1)
        usage = sessions[0].requests[0].usage
        self.assertEqual(usage.cache_read, 165760)
        self.assertEqual(usage.output_tokens, 1567)

    def test_rows_without_tokens_or_with_broken_json_are_skipped(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("ses_1", None, _T0)],
                messages=[
                    ("msg_u", "ses_1", "assistant", _T0, json.dumps({"time": {}})),
                    ("msg_b", "ses_1", "assistant", _T0 + 1, "{not json"),
                    ("msg_e", "ses_1", "assistant", _T0 + 2, _message(_tokens())),
                    (
                        "msg_ok",
                        "ses_1",
                        "assistant",
                        _T0 + 3,
                        _message(_tokens(input=5, output=1)),
                    ),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual([r.message_id for r in sessions[0].requests], ["msg_ok"])

    def test_orphan_messages_are_ignored(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("ses_1", None, _T0)],
                messages=[
                    ("msg_o", "ses_gone", "assistant", _T0, _message(_tokens(input=1))),
                ],
            )
            self.assertEqual(opencode.parse_file(path), [])

    def test_duplicate_message_ids_collapse(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("ses_1", None, _T0)],
                messages=[
                    ("msg_1", "ses_1", "assistant", _T0, _message(_tokens(input=1))),
                    ("msg_1", "ses_1", "assistant", _T0, _message(_tokens(input=2))),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertEqual(len(sessions[0].requests), 1)
        self.assertEqual(sessions[0].requests[0].usage.input_tokens, 1)

    def test_missing_model_is_unknown(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("ses_1", None, _T0)],
                messages=[
                    ("msg_1", "ses_1", "assistant", _T0, _message(_tokens(input=1))),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertEqual(sessions[0].requests[0].model, "unknown")

    def test_absurd_and_non_finite_token_values_are_sanitized(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            hostile = json.dumps(
                {
                    "tokens": {
                        "input": 10**15,
                        "output": float("inf"),
                        "reasoning": True,
                        "cache": {"read": float("nan"), "write": -5},
                    }
                }
            )
            _make_db(
                path,
                sessions=[("ses_1", None, _T0)],
                messages=[("msg_1", "ses_1", "assistant", _T0, hostile)],
            )
            sessions = opencode.parse_file(path)
        usage = sessions[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 10**12)
        self.assertEqual(usage.output_tokens, 0)
        self.assertEqual(usage.cache_read, 0)
        self.assertEqual(usage.cache_write_5m, 0)

    def test_malformed_data_and_non_dict_tokens_are_skipped(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("s1", None, _T0)],
                messages=[
                    # Carries "tokens" so it clears the SQL prefilter, but is
                    # not valid JSON -> _load_data returns None.
                    ("m1", "s1", "assistant", _T0, '{"tokens": '),
                    # tokens is a string, not an object.
                    ("m2", "s1", "assistant", _T0 + 1,
                     json.dumps({"time": {"created": _T0}, "tokens": "not-a-dict"})),
                    # tokens is a list, not an object.
                    ("m3", "s1", "assistant", _T0 + 2,
                     json.dumps({"time": {"created": _T0}, "tokens": [1, 2]})),
                    # The only well-formed message.
                    ("m4", "s1", "assistant", _T0 + 3,
                     _message(_tokens(input=10, output=1), {"providerID": "p", "id": "m"})),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual([r.message_id for r in sessions[0].requests], ["m4"])

    def test_model_without_provider_uses_id_only(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("s1", None, _T0)],
                messages=[
                    ("m1", "s1", "assistant", _T0,
                     _message(_tokens(input=10, output=1), {"id": "lonely-model"})),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertEqual(sessions[0].requests[0].model, "lonely-model")

    def test_overflow_timestamp_resolves_to_none(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("s1", None, _T0)],
                messages=[
                    ("m1", "s1", "assistant", 10 ** 18,
                     _message(_tokens(input=10, output=1), {"providerID": "p", "id": "m"})),
                ],
            )
            sessions = opencode.parse_file(path)
        self.assertIsNone(sessions[0].requests[0].ts)

    def test_finite_float_and_missing_token_fields_are_coerced(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("s1", None, _T0)],
                messages=[
                    ("m1", "s1", "assistant", _T0,
                     _message({"input": 0, "output": 2.9,
                               "cache": {"read": 5, "write": 0}}, None)),
                ],
            )
            sessions = opencode.parse_file(path)
        usage = sessions[0].requests[0].usage
        # finite float 2.9 -> 2; missing reasoning -> None -> 0; output = 2 + 0.
        self.assertEqual(usage.output_tokens, 2)
        self.assertEqual(usage.cache_read, 5)
        self.assertEqual(usage.input_tokens, 0)

    def test_unopenable_database_raises_value_error(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            path.write_bytes(_SQLITE_MAGIC + b"garbage that is not a database")
            self.assertFalse(opencode.matches(path))
            with self.assertRaises(ValueError):
                opencode.parse_file(path)

    def test_analyzed_session_finds_a_break_after_a_subagent_detour(self) -> None:
        # The main stream sends a large cached prompt, a subagent runs in
        # between, then the main stream continues: its own chain stays
        # contiguous, so no break is invented by the interleaving.
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.db"
            _make_db(
                path,
                sessions=[("ses_main", None, _T0), ("ses_sub", "ses_main", _T0 + 1)],
                messages=[
                    (
                        "m1",
                        "ses_main",
                        "assistant",
                        _T0,
                        _message(
                            _tokens(input=1000, output=10, cache_read=20000),
                            {"providerID": "p", "id": "m"},
                        ),
                    ),
                    (
                        "m2",
                        "ses_sub",
                        "assistant",
                        _T0 + 1,
                        _message(_tokens(input=50, output=5)),
                    ),
                    (
                        "m3",
                        "ses_main",
                        "assistant",
                        _T0 + 2,
                        _message(
                            _tokens(input=200, output=10, cache_read=20500),
                            {"providerID": "p", "id": "m"},
                        ),
                    ),
                ],
            )
            sessions = opencode.parse_file(path)
        main = next(s for s in sessions if s.session_id == "ses_main")
        pricing = Pricing(
            {"p/m": Price(input=1, output=1, cache_read=0.1, cache_write_5m=1, cache_write_1h=1)}
        )
        report = analyze_session(main, pricing)
        self.assertEqual(len(report.breaks), 0)
        self.assertEqual(len(main.requests), 2)


if __name__ == "__main__":
    unittest.main()