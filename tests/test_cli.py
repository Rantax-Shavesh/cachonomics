"""End-to-end tests for the CLI."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cachonomics.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"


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


if __name__ == "__main__":
    unittest.main()
