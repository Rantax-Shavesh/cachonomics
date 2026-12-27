"""End-to-end tests for the CLI."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from cachonomics.cli import main
from cachonomics.sources import codex

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
CODEX_FIXTURE = Path(__file__).parent / "fixtures" / "codex_rollout.jsonl"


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

    def test_invalid_pricing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text("{not json", encoding="utf-8")
            code, _, err = _run(["report", str(FIXTURE), "--pricing", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("cachonomics:", err)


if __name__ == "__main__":
    unittest.main()
