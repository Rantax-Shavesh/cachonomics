"""Tests for the three output renderers."""

from __future__ import annotations

import json
import os
import shutil
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cachonomics.analyze import CacheBreak, Report, SessionReport, build_report
from cachonomics.model import Request, Session, Usage
from cachonomics.pricing import Price, Pricing
from cachonomics.render import jsondoc, markdown, text
from cachonomics.sources import claude

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
PRICING = Pricing(
    {"sonnet": Price(input=1, output=1, cache_read=0.1, cache_write_5m=1, cache_write_1h=1)}
)


class FormattingTest(unittest.TestCase):
    def test_tokens(self) -> None:
        self.assertEqual(text.format_tokens(999), "999")
        self.assertEqual(text.format_tokens(1500), "1.5k")
        self.assertEqual(text.format_tokens(2_000_000), "2.0M")

    def test_usd(self) -> None:
        self.assertEqual(text.format_usd(None), "?")
        self.assertEqual(text.format_usd(0.0123), "$0.012")
        self.assertEqual(text.format_usd(12.345), "$12.35")
        self.assertEqual(text.format_usd(1234.0), "$1,234")

    def test_duration(self) -> None:
        self.assertEqual(text.format_duration(None), "?")
        self.assertEqual(text.format_duration(45), "45s")
        self.assertEqual(text.format_duration(600), "10m")
        self.assertEqual(text.format_duration(7200), "2.0h")

    def test_sparkline(self) -> None:
        line = text.sparkline([0.0, 0.5, 1.0])
        self.assertEqual(len(line), 3)
        self.assertEqual(line[0], text.BLOCKS[0])
        self.assertEqual(line[-1], text.BLOCKS[-1])
        ascii_line = text.sparkline([0.0, 1.0], unicode_ok=False)
        self.assertEqual(ascii_line, text.ASCII_BLOCKS[0] + text.ASCII_BLOCKS[-1])
        self.assertEqual(text.sparkline([]), "")


class RendererTest(unittest.TestCase):
    def setUp(self) -> None:
        self.report = build_report(claude.parse_file(FIXTURE), PRICING)

    def test_json_document_shape(self) -> None:
        doc = jsondoc.build(self.report, generated_at=datetime(2026, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(doc["tool"], "cachonomics")
        self.assertEqual(doc["generated_at"], "2026-01-02T00:00:00+00:00")
        totals = doc["totals"]
        self.assertEqual(totals["requests"], 6)
        self.assertEqual(totals["breaks"], 2)
        self.assertEqual(len(doc["sessions"]), 2)
        self.assertIsInstance(doc["recommendations"], list)
        self.assertIsInstance(doc["breaks"][0]["extra_cost_usd"], float)

    def test_json_roundtrip(self) -> None:
        parsed = json.loads(jsondoc.render(self.report))
        self.assertEqual(parsed["totals"]["requests"], 6)

    def test_markdown_sections(self) -> None:
        output = markdown.render(self.report)
        self.assertIn("# Cachonomics report", output)
        self.assertIn("| Session | Requests |", output)
        self.assertIn("## Cache breaks", output)
        self.assertIn("## Tips", output)
        self.assertIn("Unpriced requests", output)

    def test_text_no_color(self) -> None:
        output = text.render(self.report, color=False)
        self.assertIn("cachonomics", output)
        self.assertIn("cache breaks", output)
        self.assertIn("tips", output)
        self.assertNotIn("\x1b[", output)

    def test_text_with_color(self) -> None:
        output = text.render(self.report, color=True)
        self.assertIn("\x1b[1m", output)

    def test_text_quiet_only_totals(self) -> None:
        output = text.render(self.report, color=False, quiet=True)
        lines = [line.rstrip() for line in output.splitlines()]
        self.assertEqual(
            lines,
            [
                "tokens             cost",
                "  prompt        115.8k     total     $0.072",
                "  cache read     44.1k     breaks    $0.039 wasted",
                "  cache write    67.5k     priced    5/6 reqs",
                "  output          1.3k     avg/req   $0.014",
                "  cache hit        38%",
            ],
        )


def _report_with(
    session_id: str,
    break_session: str,
    tool_before: str,
    cause: str = "invalidated",
) -> Report:
    """A hand-built report carrying exactly the untrusted strings under test."""
    session = Session(
        session_id=session_id,
        stream="main",
        source="claude",
        requests=[
            Request(
                session_id=session_id,
                stream="main",
                source="claude",
                model="sonnet",
                ts=None,
                usage=Usage(input_tokens=100),
            )
        ],
    )
    brk = CacheBreak(
        session=break_session,
        ts=None,
        gap_seconds=None,
        cause=cause,
        lost_tokens=10,
        extra_cost=0.5,
        tool_before=tool_before,
        prev_cache_read=100,
        cache_read=0,
        prompt_tokens=100,
    )
    return Report(
        sessions=[
            SessionReport(
                session=session,
                breaks=[brk],
                cost=0.5,
                wasted_cost=0.5,
                prompt_tokens=100,
                cache_read=0,
                cache_write=0,
            )
        ]
    )


class MarkdownInjectionTest(unittest.TestCase):
    """Finding #7: transcript values must not inject Markdown or HTML."""

    def test_table_cells_are_escaped(self) -> None:
        report = _report_with(
            "sess\n## Injected heading",
            "sess | <b>",
            "Read | <img src=x onerror=alert(1)>",
        )
        output = markdown.render(report)
        self.assertIn(r"Read \| \<img src=x onerror=alert(1)\>", output)
        self.assertIn(r"sess \| \<b\>", output)
        # The newline is collapsed, so the crafted value cannot start a heading.
        self.assertNotIn("\n## Injected heading", output)
        self.assertIn("sess ## Injected heading", output)
        # Every raw '<' is backslash-escaped, so no HTML can render.
        for index, char in enumerate(output):
            if char == "<":
                self.assertGreater(index, 0)
                self.assertEqual(output[index - 1], "\\")

    def test_escape_helper(self) -> None:
        self.assertEqual(markdown.escape("a|b`c\\d"), "a\\|b\\`c\\\\d")
        self.assertEqual(markdown.escape("<img>\r\n## h"), "\\<img\\> ## h")
        self.assertEqual(
            markdown.escape("[pwn](https://evil.example) ![t](https://e/x.png)"),
            "\\[pwn\\](https://evil.example) !\\[t\\](https://e/x.png)",
        )
        self.assertEqual(markdown.escape("plain"), "plain")

    def test_backticks_and_links_cannot_inject(self) -> None:
        # A backtick inside a code span used to close it and leave a live link.
        report = _report_with(
            "x`[pwn](https://evil.example)",
            "sess`[pwn](https://evil.example)",
            "[click](https://evil.example)",
        )
        output = markdown.render(report)
        self.assertIn(r"x\`\[pwn\](https://evil.example)", output)
        self.assertNotIn("`[pwn]", output)
        self.assertNotIn("[pwn](", output)
        self.assertNotIn("[click](", output)
        # No table cell wraps an untrusted value in a single-backtick code span.
        self.assertNotIn("| `", output)
        # Every remaining backtick is backslash-escaped (inert as a fence).
        for index, char in enumerate(output):
            if char == "`":
                self.assertGreater(index, 0)
                self.assertEqual(output[index - 1], "\\")

    def test_markdown_strips_terminal_and_invisible_characters(self) -> None:
        report = _report_with(
            "\x1b]52;c;cHdu\x07\x1b[2Jsess\u2028## injected\u202e",
            "sess\x1b[31m\u200b",
            "Read\x1b[2J",
            cause="a|b\x1b[31m\u202e",
        )
        output = markdown.render(report)
        for forbidden in ("\x1b", "\x07", "\u2028", "\u202e", "\u200b"):
            self.assertNotIn(forbidden, output)
        self.assertNotIn("\n## injected", output)
        self.assertIn("sess ## injected", output)
        self.assertIn(r"a\|b", output)

    def test_cause_column_is_escaped(self) -> None:
        report = _report_with("sess", "sess", "Read", cause="a|b<tag>[x]")
        output = markdown.render(report)
        self.assertIn(r"a\|b\<tag\>\[x\]", output)
        self.assertNotIn("a|b<tag>", output)


class TerminalInjectionTest(unittest.TestCase):
    """Finding #8: escape sequences must not reach the terminal."""

    def test_render_strips_escape_sequences(self) -> None:
        report = _report_with(
            "\x1b]8;;https://evil.example\x07sess\x1b]8;;\x07",
            "\x1b[31msess\x07",
            "\x1b]8;;https://evil.example\x07click\x1b]8;;\x07\x1b[31mRead\x07",
        )
        output = text.render(report, color=False)
        self.assertNotIn("\x1b", output)
        self.assertNotIn("\x07", output)
        self.assertIn("click", output)
        self.assertIn("Read", output)

    def test_sanitize_helper(self) -> None:
        self.assertEqual(text.sanitize("\x1b]8;;https://x\x07link\x1b]8;;\x07"), "link")
        self.assertEqual(text.sanitize("\x1b[31mred\x1b[0m"), "red")
        self.assertEqual(text.sanitize("a\x07b"), "ab")
        self.assertEqual(text.sanitize("a\tb"), "a\tb")
        self.assertEqual(text.sanitize("a\r\nb"), "a b")
        self.assertEqual(text.sanitize("\x1b]8;;https://x"), "")

    def test_sanitize_strips_dcs_pm_apc_sos_and_two_char_escapes(self) -> None:
        self.assertEqual(text.sanitize("\x1bPqhidden\x1b\\visible"), "visible")
        self.assertEqual(text.sanitize("\x1b^pm\x1b\\ok"), "ok")
        self.assertEqual(text.sanitize("\x1b_apc\x1b\\ok"), "ok")
        self.assertEqual(text.sanitize("\x1bXsos\x1b\\ok"), "ok")
        self.assertEqual(text.sanitize("\x1bMok"), "ok")
        self.assertEqual(text.sanitize("\x1b7ok"), "ok")
        self.assertEqual(text.sanitize("\x1bPqunterminated"), "")

    def test_sanitize_collapses_unicode_separators_and_strips_bidi(self) -> None:
        self.assertEqual(text.sanitize("a\u2028b\u2029c\u0085d"), "a b c d")
        self.assertEqual(text.sanitize("\u202eabc\u202c\u200b\u2066d\u2069"), "abcd")
        self.assertEqual(text.sanitize("a\u200db"), "ab")

    def test_render_strips_cause_and_invisible_characters(self) -> None:
        report = _report_with(
            "sess\u2028\x1b[2J",
            "\x1b[31msess\u202e",
            "\x1bPqhidden\x1b\\Read",
            cause="invalidated\x1b[31m\u200b\u2028x",
        )
        output = text.render(report, color=False)
        for forbidden in ("\x1b", "\u2028", "\u202e", "\u200b"):
            self.assertNotIn(forbidden, output)
        self.assertNotIn("hidden", output)
        self.assertIn("invalidated x", output)


class TerminalWidthTest(unittest.TestCase):
    def setUp(self) -> None:
        self.report = build_report(claude.parse_file(FIXTURE), PRICING)

    def render(self, width: int) -> str:
        return text.render(self.report, color=False, width=width)

    def test_detect_width_uses_columns_env(self) -> None:
        with mock.patch.dict(os.environ, {"COLUMNS": "42"}):
            self.assertEqual(text.detect_width(), 42)

    def test_detect_width_falls_back_when_unknown(self) -> None:
        with mock.patch.object(
            shutil, "get_terminal_size", return_value=os.terminal_size((0, 0))
        ):
            self.assertEqual(text.detect_width(), text.DEFAULT_WIDTH)
        with mock.patch.object(
            shutil,
            "get_terminal_size",
            return_value=os.terminal_size((37, 24)),
        ):
            self.assertEqual(text.detect_width(), 37)

    def test_render_uses_detected_width_by_default(self) -> None:
        with mock.patch.object(
            shutil, "get_terminal_size", return_value=os.terminal_size((40, 24))
        ):
            output = text.render(self.report, color=False)
        self.assertNotIn("cache reuse", output)

    def test_wide_terminal_keeps_full_layout(self) -> None:
        output = self.render(120)
        self.assertIn("cache reuse", output)
        self.assertIn("after", output)
        # Side-by-side stats block, not stacked.
        self.assertRegex(output, r"tokens\s+cost")

    def test_narrow_terminal_stacks_stats(self) -> None:
        output = self.render(40)
        lines = output.splitlines()
        self.assertIn("tokens", lines)
        self.assertIn("cost", lines)
        self.assertNotRegex(output, r"tokens\s+cost")

    def test_narrow_terminal_fits_session_table(self) -> None:
        output = self.render(40)
        section = output.split("sessions", 1)[1].split("cache breaks", 1)[0]
        table_lines = [line for line in section.splitlines() if line.strip()]
        self.assertTrue(table_lines)
        for line in table_lines:
            self.assertLessEqual(len(line), 40, f"line overflows width 40: {line!r}")
        # The sparkline column is dropped when it cannot fit.
        self.assertNotIn("cache reuse", output)

    def test_tiny_terminal_trims_break_table(self) -> None:
        output = self.render(36)
        section = output.split("cache breaks", 1)[1].split("tips", 1)[0]
        header = next(line for line in section.splitlines() if line.strip().startswith("when"))
        self.assertNotIn("after", header)
        # Compact timestamps without the year.
        self.assertRegex(section, r"\d{2}-\d{2} \d{2}:\d{2}")
        self.assertNotIn("2026-", section)

    def test_width_does_not_change_numbers(self) -> None:
        wide = self.render(120)
        tiny = self.render(36)
        for fragment in ("cache hit", "total", "tips"):
            self.assertIn(fragment, wide)
            self.assertIn(fragment, tiny)


if __name__ == "__main__":
    unittest.main()
