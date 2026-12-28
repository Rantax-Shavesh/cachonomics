"""Tests for the GitHub Actions workflow-command renderer and --github flag."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cachonomics.analyze import Report, build_report
from cachonomics.cli import main
from cachonomics.model import Request, Session, Usage
from cachonomics.pricing import Price, Pricing
from cachonomics.render import github

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
PRICING = Pricing(
    {"m": Price(input=3, output=15, cache_read=0.3, cache_write_5m=3.75, cache_write_1h=3.75)}
)

HOSTILE_ID = "evil\n::error::pwned 100%"


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


def _request(session_id: str, *, input_tokens: int, cache_read: int, model: str = "m") -> Request:
    return Request(
        session_id=session_id,
        stream="main",
        source="claude",
        model=model,
        ts=None,
        usage=Usage(input_tokens=input_tokens, cache_read=cache_read),
    )


def _break_report(*, session_id: str = "s1", model: str = "m") -> Report:
    previous = _request(session_id, input_tokens=0, cache_read=2000, model=model)
    current = _request(session_id, input_tokens=1500, cache_read=0, model=model)
    session = Session(
        session_id=session_id, stream="main", source="claude", requests=[previous, current]
    )
    return build_report([session], PRICING)


class GithubRendererTest(unittest.TestCase):
    def test_break_emits_warning_line(self) -> None:
        output = github.render(_break_report())
        warnings = [line for line in output.split("\n") if line.startswith("::warning::")]
        self.assertEqual(len(warnings), 1)
        message = warnings[0]
        self.assertIn("s1", message)
        self.assertIn("unknown", message)
        self.assertIn("1.5k", message)  # lost tokens, compacted via format_tokens
        self.assertIn("$", message)  # extra cost present for a priced model

    def test_hostile_values_cannot_inject_commands(self) -> None:
        output = github.render(_break_report(session_id=HOSTILE_ID))
        self.assertNotIn(HOSTILE_ID, output)  # raw newline/percent never emitted
        self.assertIn("100%25", output)  # % is percent-encoded
        self.assertIn("evil ::error", output)  # newline collapsed to a space by sanitize()
        # Every non-empty line is exactly one complete workflow command; a
        # crafted "::error::" inside data stays mid-line and cannot start one.
        lines = [line for line in output.split("\n") if line]
        self.assertEqual(len(lines), 2)  # one notice + one warning
        for line in lines:
            self.assertTrue(line.startswith("::notice::") or line.startswith("::warning::"))

    def test_control_and_bidi_chars_are_stripped(self) -> None:
        # sanitize() must strip display-spoofing / log-pollution vectors that
        # percent-encoding alone leaves intact: ANSI/CSI escapes, C0 controls
        # (BEL), bidi overrides and zero-width chars. chr() keeps the source
        # free of ambiguous escapes.
        hostile = "evil" + chr(27) + "[31m" + chr(7) + chr(0x202E) + chr(0x200B) + "text"
        output = github.render(_break_report(session_id=hostile))
        for bad in (chr(27), chr(7), chr(0x202E), chr(0x200B)):
            self.assertNotIn(bad, output)
        self.assertIn("evil", output)  # benign text survives sanitization
        self.assertIn("text", output)

    def test_notice_summary_present(self) -> None:
        output = github.render(_break_report())
        notices = [line for line in output.split("\n") if line.startswith("::notice::")]
        self.assertEqual(len(notices), 1)
        self.assertIn("1 session(s)", notices[0])
        self.assertIn("2 request(s)", notices[0])
        self.assertIn("1 cache break(s)", notices[0])
        self.assertIn("wasted", notices[0])

    def test_unpriced_model_flagged_in_notice(self) -> None:
        # "gpt-x" matches no price fragment (not even the single-char "m").
        output = github.render(_break_report(model="gpt-x"))
        self.assertIn("::notice::", output)
        self.assertIn("without a price", output)
        self.assertNotIn("$0.00, ", output)  # no invented cost figure
        warning = [line for line in output.split("\n") if line.startswith("::warning::")][0]
        self.assertIn("extra cost ?", warning)

    def test_empty_report_still_emits_valid_notice(self) -> None:
        output = github.render(build_report([], PRICING))
        lines = [line for line in output.split("\n") if line]
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("::notice::"))
        self.assertIn("0 cache break(s)", lines[0])


class GithubCliTest(unittest.TestCase):
    def test_github_flag(self) -> None:
        code, out, _ = _run(["report", str(FIXTURE), "--github"])
        self.assertEqual(code, 0)
        self.assertIn("::notice::", out)
        self.assertIn("::warning::", out)

    def test_github_is_exclusive_with_other_output_modes(self) -> None:
        for flag in ("--json", "--markdown"):
            with self.subTest(flag=flag), self.assertRaises(SystemExit):
                _run(["report", str(FIXTURE), "--github", flag])


if __name__ == "__main__":
    unittest.main()