"""End-to-end tests for the CLI."""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cachonomics.analyze import merge_sessions
from cachonomics.cli import main
from cachonomics.model import Request, Session, Usage
from cachonomics.sources import codex

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
CODEX_FIXTURE = Path(__file__).parent / "fixtures" / "codex_rollout.jsonl"
GEMINI_FIXTURE = Path(__file__).parent / "fixtures" / "gemini_session.jsonl"
GEMINI_LEGACY_FIXTURE = Path(__file__).parent / "fixtures" / "gemini_conversation.json"


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def test_json_report(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--json"])
        self.assertEqual(code, 0)
        doc = json.loads(out)
        self.assertEqual(doc["totals"]["requests"], 6)

    def test_markdown_report(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--markdown"])
        self.assertEqual(code, 0)
        self.assertIn("# Cachonomics report", out)

    def test_text_report(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--no-color"])
        self.assertEqual(code, 0)
        self.assertIn("sessions", out)

    def test_output_writes_text_report_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.txt"
            code, out, _ = _run(["report", str(FIXTURE), "--no-color", "-o", str(target)])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")  # the report goes to the file, not stdout
            content = target.read_text(encoding="utf-8")
            self.assertIn("sessions", content)
            self.assertIn("cache breaks", content)

    def test_output_writes_json_report_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.json"
            code, out, _ = _run(["report", str(FIXTURE), "--json", "--output", str(target)])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            doc = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(doc["totals"]["requests"], 6)

    def test_output_writes_markdown_report_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.md"
            code, _, _ = _run(["report", str(FIXTURE), "--markdown", "-o", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("# Cachonomics report", target.read_text(encoding="utf-8"))

    def test_output_file_is_plain_even_on_a_tty(self) -> None:
        # A saved report must never embed ANSI colors, even when stdout looks
        # like an interactive terminal (the text renderer would colorize then).
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.txt"
            tty = mock.MagicMock()
            tty.isatty.return_value = True
            tty.encoding = "utf-8"  # _unicode_ok() encodes against it
            with mock.patch("sys.stdout", tty), mock.patch("sys.stderr", io.StringIO()):
                code = main(["report", str(FIXTURE), "--output", str(target)])
            self.assertEqual(code, 0)
            content = target.read_text(encoding="utf-8")
            self.assertNotIn("\x1b[", content)
            self.assertIn("sessions", content)

    def test_output_unwritable_path_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "missing-dir" / "report.txt"
            code, _, err = _run(["report", str(FIXTURE), "--no-color", "-o", str(target)])
            self.assertEqual(code, 1)
            self.assertIn("cannot write", err)

    def test_quiet_text_report(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--no-color", "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("cache hit", out)
        self.assertNotIn("sessions", out)
        self.assertNotIn("tips", out)

    def test_quiet_leaves_json_and_markdown_unchanged(self) -> None:
        _, plain_json, _ = _run(["report", str(FIXTURE), "--json"])
        _, quiet_json, _ = _run(["report", str(FIXTURE), "--json", "--quiet"])
        plain_doc = json.loads(plain_json)
        quiet_doc = json.loads(quiet_json)
        plain_doc.pop("generated_at")
        quiet_doc.pop("generated_at")
        self.assertEqual(plain_doc, quiet_doc)
        _, plain_md, _ = _run(["report", str(FIXTURE), "--markdown"])
        _, quiet_md, _ = _run(["report", str(FIXTURE), "--markdown", "--quiet"])
        self.assertEqual(plain_md, quiet_md)

    def test_session_filter(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--session", "s1", "--json"])
        self.assertEqual(code, 0)
        doc = json.loads(out)
        self.assertEqual(doc["totals"]["sessions"], 2)

    def test_missing_path_fails(self) -> None:
        code, _, err = _run(["report", str(FIXTURE.parent / "does-not-exist")])
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

    def test_help_without_command(self) -> None:
        code, out, _ = _run([])
        self.assertEqual(code, 2)
        self.assertIn("usage", out)

    def test_stdin_help_lists_every_detected_format(self) -> None:
        # Stdin detection supports Claude, Codex and Gemini JSONL; the help
        # text must name all three or users will not know piping a Gemini or
        # Codex session works.
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as exited:
            main(["report", "--help"])
        self.assertEqual(exited.exception.code, 0)
        help_text = out.getvalue()
        for name in ("Claude", "Codex", "Gemini"):
            self.assertIn(name, help_text)

    def test_ttl_flag(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--ttl", "1000", "--json"])
        self.assertEqual(code, 0)
        doc = json.loads(out)
        causes = {brk["cause"] for brk in doc["breaks"]}
        self.assertNotIn("expired", causes)

    def test_errors_with_partial_data_exit_1(self) -> None:
        code, out, err = _run(
            ["report", str(FIXTURE), str(FIXTURE.parent / "nope.jsonl"), "--json"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["totals"]["requests"], 6)
        self.assertIn("not found", err)

    def test_stdin_input(self) -> None:
        content = FIXTURE.read_text(encoding="utf-8")
        with mock.patch("sys.stdin", io.StringIO(content)):
            code, out, _ = _run(["report", "-", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 6)

    def test_stdin_dispatches_codex_rollout(self) -> None:
        content = CODEX_FIXTURE.read_text(encoding="utf-8")
        with mock.patch("sys.stdin", io.StringIO(content)):
            code, out, _ = _run(["report", "-", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 4)

    def test_stdin_dispatches_codex_past_peek_cap(self) -> None:
        content = CODEX_FIXTURE.read_text(encoding="utf-8")
        junk = "\n".join('{"junk": true}' for _ in range(25)) + "\n"
        with mock.patch("sys.stdin", io.StringIO(junk + content)):
            code, out, _ = _run(["report", "-", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 4)

    def test_stdin_bom_does_not_lose_first_line(self) -> None:
        content = "\ufeff" + FIXTURE.read_text(encoding="utf-8")
        with mock.patch("sys.stdin", io.StringIO(content)):
            code, out, _ = _run(["report", "-", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 6)

    def test_zero_request_file_is_counted_as_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.jsonl"
            path.write_text('{"type":"summary","sessionId":"s1"}\n', encoding="utf-8")
            code, out, err = _run(["report", str(FIXTURE), str(path), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 6)
        self.assertIn("skipped 1 file", err)

    def test_binary_garbage_file_is_skipped_not_crashed(self) -> None:
        # A forensic tool reads transcripts from untrusted disk state; random
        # bytes must degrade to a clean skip, never an unhandled traceback.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "garbage.jsonl"
            path.write_bytes(bytes(range(256)) * 16)
            code, _out, err = _run(["report", str(path), "--no-color"])
        self.assertIn(code, (0, 1))
        self.assertNotIn("Traceback", err)

    def test_malformed_json_lines_are_skipped_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.jsonl"
            path.write_text(
                "not json at all\n"
                '{"uuid": "u1", "message": }\n'
                "[[[[\n"
                '{"message": {"usage": {"input_tokens": "NaN-string"}}}\n',
                encoding="utf-8",
            )
            code, _out, err = _run(["report", str(path), "--no-color"])
        self.assertIn(code, (0, 1))
        self.assertNotIn("Traceback", err)

    def test_oversized_single_line_is_handled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge.jsonl"
            big = json.dumps(
                {
                    "message": {
                        "usage": {"input_tokens": 1},
                        "content": [{"type": "text", "text": "x" * 200000}],
                    }
                }
            )
            path.write_text(big + "\n", encoding="utf-8")
            code, _out, err = _run(["report", str(path), "--no-color"])
        self.assertIn(code, (0, 1))
        self.assertNotIn("Traceback", err)

    def test_null_and_invalid_utf8_bytes_do_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nulls.jsonl"
            path.write_bytes(
                b'{"message": {"usage": {"input_tokens": 10}}}\x00\x00\n'
                b"\x00\xfe\xff not utf8\n"
            )
            code, _out, err = _run(["report", str(path), "--no-color"])
        self.assertIn(code, (0, 1))
        self.assertNotIn("Traceback", err)

    def test_oversized_csv_field_errors_cleanly(self) -> None:
        # csv.Error is neither OSError nor ValueError; before the adapter
        # converted it, this crashed the whole run with a traceback.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge.csv"
            path.write_text(
                "timestamp,input_tokens,notes\n2026-01-01T10:00:00Z,10,"
                + "x" * 200_000
                + "\n",
                encoding="utf-8",
            )
            code, _out, err = _run(["report", str(path), "--json"])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertIn("cannot parse CSV", err)

    def test_explicit_zst_file_without_zstd_reports_hint(self) -> None:
        with mock.patch.object(codex, "_zstandard", None), tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl.zst"
            path.write_bytes(b"\x28\xb5\x2f\xfd\x00")
            code, _, err = _run(["report", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("pip install cachonomics[zstd]", err)

    def test_duplicate_sessions_across_files_are_merged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            content = FIXTURE.read_text(encoding="utf-8")
            (directory / "copy1.jsonl").write_text(content, encoding="utf-8")
            (directory / "copy2.jsonl").write_text(content, encoding="utf-8")
            code, out, _ = _run(["report", str(directory), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 6)

    def test_duplicate_codex_rollouts_are_merged_by_fingerprint(self) -> None:
        # Codex requests carry no message id: without the fingerprint fallback
        # two copies of the same rollout double count to 8 requests.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            content = CODEX_FIXTURE.read_text(encoding="utf-8")
            (directory / "copy1.jsonl").write_text(content, encoding="utf-8")
            (directory / "copy2.jsonl").write_text(content, encoding="utf-8")
            code, out, _ = _run(["report", str(directory), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 4)

    def test_directory_discovery_finds_opencode_db(self) -> None:
        # An OpenCode database is discovered like any other transcript; an
        # unrelated SQLite file is claimed by no adapter and counted as skipped.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            connection = sqlite3.connect(directory / "unrelated.db")
            connection.execute("CREATE TABLE unrelated (x INTEGER)")
            connection.commit()
            connection.close()
            connection = sqlite3.connect(directory / "opencode.db")
            connection.execute(
                "CREATE TABLE session_v2 (id TEXT, parent_id TEXT, time_created INTEGER)"
            )
            connection.execute(
                "CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT,"
                " time_created INTEGER, data TEXT)"
            )
            connection.execute("INSERT INTO session_v2 VALUES ('s1', NULL, 1797619550185)")
            data = json.dumps(
                {
                    "tokens": {
                        "input": 100,
                        "output": 20,
                        "reasoning": 30,
                        "cache": {"read": 500, "write": 0},
                    },
                    "model": {"providerID": "anthropic", "id": "claude-sonnet-4"},
                }
            )
            connection.execute(
                "INSERT INTO session_message VALUES ('m1', 's1', 'assistant', ?, ?)",
                (1797619550185, data),
            )
            connection.commit()
            connection.close()
            code, out, err = _run(["report", str(directory), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 1)
        self.assertIn("skipped 1 file", err)

    def test_directory_discovery_finds_legacy_gemini_json(self) -> None:
        # Legacy whole-file Gemini recordings are discovered under their
        # ``session-`` name; unrelated or oddly named JSON files are left alone.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            legacy = GEMINI_LEGACY_FIXTURE.read_text(encoding="utf-8")
            (directory / "session-legacy.json").write_text(legacy, encoding="utf-8")
            (directory / "other.json").write_text(legacy, encoding="utf-8")
            (directory / "package.json").write_text('{"name": "demo"}', encoding="utf-8")
            (directory / "main.jsonl").write_text(
                FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
            )
            code, out, err = _run(["report", str(directory), "--json"])
        self.assertEqual(code, 0)
        doc = json.loads(out)
        # 6 Claude requests + 4 legacy Gemini requests. ``other.json`` and
        # ``package.json`` are never opened, so nothing is reported as skipped.
        self.assertEqual(doc["totals"]["requests"], 10)
        self.assertEqual(doc["totals"]["sessions"], 3)
        self.assertNotIn("skipped", err)

    def test_legacy_and_migrated_jsonl_same_session_not_double_counted(self) -> None:
        # A session present as both the legacy ``.json`` and its migrated
        # ``.jsonl`` twin must count each message id only once.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            legacy = GEMINI_LEGACY_FIXTURE.read_text(encoding="utf-8")
            (directory / "session-twin.json").write_text(legacy, encoding="utf-8")
            (directory / "session-twin.jsonl").write_text(
                GEMINI_FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
            )
            code, out, _ = _run(["report", str(directory), "--json"])
        self.assertEqual(code, 0)
        doc = json.loads(out)
        self.assertEqual(doc["totals"]["sessions"], 1)
        self.assertEqual(doc["totals"]["requests"], 4)

    def test_explicit_legacy_gemini_json_path(self) -> None:
        code, out, _ = _run(["report", str(GEMINI_LEGACY_FIXTURE), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["requests"], 4)

    def test_merge_keeps_different_sources_apart(self) -> None:
        request = Request(
            session_id="same",
            stream="main",
            source="alpha",
            model="m",
            ts=datetime(2026, 1, 1, tzinfo=timezone.utc),
            usage=Usage(input_tokens=1),
        )
        sessions = [
            Session(session_id="same", stream="main", source="alpha", requests=[request]),
            Session(session_id="same", stream="main", source="beta", requests=[request]),
        ]
        self.assertEqual(len(merge_sessions(sessions)), 2)

    def test_fingerprint_includes_model(self) -> None:
        ts = datetime(2026, 1, 1, tzinfo=timezone.utc)
        usage = Usage(input_tokens=1000, cache_read=500)
        sessions = [
            Session(
                session_id="s",
                stream="main",
                source="csv",
                requests=[
                    Request(
                        session_id="s", stream="main", source="csv",
                        model=model, ts=ts, usage=usage,
                    )
                ],
            )
            for model in ("alpha", "beta")
        ]
        merged = merge_sessions(sessions)
        self.assertEqual(len(merged[0].requests), 2)

    def test_fail_over_waste_notes_unpriced_requests(self) -> None:
        priced = [
            '{"type":"assistant","timestamp":"2026-01-01T10:00:00.000Z","sessionId":"s1",'
            '"uuid":"a1","parentUuid":null,"message":{"id":"a1","model":"claude-sonnet-4-5",'
            '"usage":{"input_tokens":1000,"cache_creation_input_tokens":20000,'
            '"cache_read_input_tokens":0,"output_tokens":100}}}',
            '{"type":"assistant","timestamp":"2026-01-01T10:00:30.000Z","sessionId":"s1",'
            '"uuid":"a2","parentUuid":"a1","message":{"id":"a2","model":"claude-sonnet-4-5",'
            '"usage":{"input_tokens":50000,"cache_creation_input_tokens":0,'
            '"cache_read_input_tokens":0,"output_tokens":100}}}',
        ]
        unpriced = (
            '{"type":"assistant","timestamp":"2026-01-01T10:00:00.000Z","sessionId":"s2",'
            '"uuid":"b1","parentUuid":null,"message":{"id":"b1","model":"mystery-model",'
            '"usage":{"input_tokens":100,"output_tokens":10}}}'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            path.write_text("\n".join([*priced, unpriced]) + "\n", encoding="utf-8")
            code, _, err = _run(
                ["report", str(path), "--no-color", "--fail-over-waste", "0.000001"]
            )
        self.assertEqual(code, 1)
        self.assertIn("priced requests only", err)

    def test_non_ascii_report_does_not_crash_on_cp1252_stdout(self) -> None:
        # cp1252 cannot encode the grinning face (U+1F600); without the
        # stdout reconfigure this raised UnicodeEncodeError.
        payload = {
            "type": "assistant",
            "sessionId": "\N{GRINNING FACE}",
            "uuid": "u1",
            "parentUuid": None,
            "message": {
                "id": "m1",
                "model": "sonnet",
                "usage": {"input_tokens": 100, "output_tokens": 5},
            },
        }
        buffer = io.BytesIO()
        stdout = io.TextIOWrapper(buffer, encoding="cp1252", errors="strict")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "emoji.jsonl"
            path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
            with mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", io.StringIO()):
                code = main(["report", str(path), "--no-color"])
        stdout.flush()
        self.assertEqual(code, 0)
        self.assertTrue(buffer.getvalue())

    def test_since_without_timezone_means_utc(self) -> None:
        _, naive, _ = _run(["report", str(FIXTURE), "--since", "2026-01-01T10:00:30", "--json"])
        _, aware, _ = _run(["report", str(FIXTURE), "--since", "2026-01-01T10:00:30Z", "--json"])
        self.assertEqual(
            json.loads(naive)["totals"]["requests"], json.loads(aware)["totals"]["requests"]
        )
        self.assertEqual(json.loads(aware)["totals"]["requests"], 5)

    def test_invalid_top_is_rejected(self) -> None:
        with self.assertRaises(SystemExit):
            _run(["report", str(FIXTURE), "--top", "-1"])

    def test_budget_gate_fails(self) -> None:
        code, _, err = _run(
            ["report", str(FIXTURE), "--no-color", "--fail-over-budget", "0.001"]
        )
        self.assertEqual(code, 1)
        self.assertIn("budget", err)

    def test_budget_gate_passes(self) -> None:
        code, _, _ = _run(["report", str(FIXTURE), "--no-color", "--fail-over-budget", "100"])
        self.assertEqual(code, 0)

    def test_waste_gate_fails(self) -> None:
        code, _, err = _run(
            ["report", str(FIXTURE), "--no-color", "--fail-over-waste", "0.0001"]
        )
        self.assertEqual(code, 1)
        self.assertIn("waste", err)

    def test_waste_gate_passes(self) -> None:
        code, _, _ = _run(["report", str(FIXTURE), "--no-color", "--fail-over-waste", "100"])
        self.assertEqual(code, 0)

    def test_non_finite_gates_and_ttl_are_rejected(self) -> None:
        for flag, value in (
            ("--fail-over-budget", "nan"),
            ("--fail-over-budget", "inf"),
            ("--fail-over-waste", "nan"),
            ("--fail-over-waste", "inf"),
            ("--ttl", "nan"),
            ("--ttl", "inf"),
        ):
            with self.subTest(flag=flag, value=value), self.assertRaises(SystemExit):
                _run(["report", str(FIXTURE), flag, value])

    def test_invalid_pricing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text("{not json", encoding="utf-8")
            code, _, err = _run(["report", str(FIXTURE), "--pricing", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("cachonomics:", err)

    def test_no_path_and_missing_default_dir_errors(self) -> None:
        # No path given and ~/.claude/projects absent: a clean usage error,
        # not a crash or a silent zero-request run.
        with mock.patch("cachonomics.cli.DEFAULT_CLAUDE_DIR") as fake_dir:
            fake_dir.exists.return_value = False
            code, _, err = _run(["report"])
        self.assertEqual(code, 1)
        self.assertIn("no transcript path given", err)
        self.assertIn("usage:", err)

    def test_invalid_argument_values_are_rejected(self) -> None:
        # argparse type-validator error paths: an invalid value for a typed
        # flag must exit non-zero rather than crash or run the report.
        for flag, value in (
            ("--since", "not-a-date"),
            ("--min-break-tokens", "abc"),
            ("--fail-over-budget", "abc"),
            ("--fail-over-waste", "abc"),
            ("--ttl", "abc"),
            ("--ttl", "0"),
        ):
            with self.subTest(flag=flag, value=value), self.assertRaises(SystemExit):
                _run(["report", str(FIXTURE), flag, value])


if __name__ == "__main__":
    unittest.main()
