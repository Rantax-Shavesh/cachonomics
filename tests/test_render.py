"""Tests for the three output renderers."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
