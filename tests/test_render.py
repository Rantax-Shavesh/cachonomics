"""Tests for the three output renderers."""

from __future__ import annotations

import json
import os
import shutil
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cachonomics.analyze import build_report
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
