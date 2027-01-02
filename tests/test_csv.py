"""Tests for the CSV adapter."""

from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from cachonomics.sources import csv_source

FIXTURE = Path(__file__).parent / "fixtures" / "usage.csv"


class CsvAdapterTest(unittest.TestCase):
    def test_parses_rows_into_one_session(self) -> None:
        sessions = csv_source.parse_file(FIXTURE)
        self.assertEqual(len(sessions), 1)
        session = sessions[0]
        self.assertEqual(session.session_id, "csv1")
        self.assertEqual(len(session.requests), 3)

    def test_maps_token_columns(self) -> None:
        first = csv_source.parse_file(FIXTURE)[0].requests[0].usage
        self.assertEqual(first.input_tokens, 1000)
        self.assertEqual(first.cache_write_5m, 20000)
        self.assertEqual(first.output_tokens, 500)

    def test_parses_timestamps(self) -> None:
        requests = csv_source.parse_file(FIXTURE)[0].requests
        self.assertIsNotNone(requests[0].ts)
        self.assertEqual(
            requests, sorted(requests, key=lambda r: r.ts.timestamp() if r.ts else 0.0)
        )

    def test_matches_requires_token_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            metrics = Path(tmp) / "metrics.csv"
            metrics.write_text("epoch,loss,input,output\n1,0.5,10,20\n", encoding="utf-8")
            self.assertFalse(csv_source.matches(metrics))
        self.assertTrue(csv_source.matches(FIXTURE))

    def test_epoch_and_iso_timestamps_normalized_to_utc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mixed.csv"
            path.write_text(
                "timestamp,input_tokens\n"
                "1767261600,10\n"
                "1767261600123,10\n"
                "2026-01-01 10:00:00,10\n"
                "2026-01-01T10:00:01Z,10\n",
                encoding="utf-8",
            )
            requests = csv_source.parse_file(path)[0].requests
        for request in requests:
            self.assertIsNotNone(request.ts)
            assert request.ts is not None
            self.assertEqual(request.ts.utcoffset(), timedelta(0))
        first = requests[0].ts
        assert first is not None
        self.assertEqual(first.year, 2026)

    def test_prompt_tokens_excludes_cached_portion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "openai.csv"
            path.write_text(
                "prompt_tokens,cached_tokens,completion_tokens\n10000,8000,50\n",
                encoding="utf-8",
            )
            usage = csv_source.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 2000)
        self.assertEqual(usage.cache_read, 8000)
        self.assertEqual(usage.prompt_tokens, 10000)

    def test_cache_read_aliases(self) -> None:
        for header in ("cache_read_tokens", "prompt_cache_hit_tokens", "cached_input_tokens"):
            with self.subTest(header=header), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "aliases.csv"
                path.write_text(f"{header},output_tokens\n1234,10\n", encoding="utf-8")
                self.assertTrue(csv_source.matches(path))
                usage = csv_source.parse_file(path)[0].requests[0].usage
                self.assertEqual(usage.cache_read, 1234)

    def test_prompt_tokens_with_cached_input_alias(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "openai_aliases.csv"
            path.write_text(
                "prompt_tokens,cached_input_tokens,completion_tokens\n10000,8000,50\n",
                encoding="utf-8",
            )
            usage = csv_source.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 2000)
        self.assertEqual(usage.cache_read, 8000)
        self.assertEqual(usage.prompt_tokens, 10000)

    def test_alias_only_csv_parses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "alias_only.csv"
            path.write_text("cached_input_tokens\n42\n", encoding="utf-8")
            self.assertTrue(csv_source.matches(path))
            sessions = csv_source.parse_file(path)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].requests[0].usage.cache_read, 42)

    def test_cache_read_alias_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "precedence.csv"
            path.write_text("cached_input_tokens,cache_read\n200,100\n", encoding="utf-8")
            usage = csv_source.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.cache_read, 100)

    def test_negative_values_are_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("input_tokens,output_tokens\n-5,10\n", encoding="utf-8")
            usage = csv_source.parse_file(path)[0].requests[0].usage
        self.assertEqual(usage.input_tokens, 0)
        self.assertEqual(usage.output_tokens, 10)

    def test_oversized_field_raises_value_error(self) -> None:
        # csv.Error (field above the module's 131072-char limit) is neither
        # OSError nor ValueError; parse_file must convert it so the CLI
        # reports a per-file error instead of crashing with a traceback.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge.csv"
            big = "x" * 200_000
            path.write_text(
                f"timestamp,input_tokens,notes\n2026-01-01T10:00:00Z,10,{big}\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                csv_source.parse_file(path)
        self.assertIn("cannot parse CSV", str(ctx.exception))
        self.assertIn("field larger than field limit", str(ctx.exception))

    def test_oversized_header_field_is_not_claimed(self) -> None:
        # matches() peeks at the header only: a csv.Error there must degrade
        # to "not my file", never propagate.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge_header.csv"
            path.write_text(
                "timestamp," + "n" * 200_000 + ",input_tokens\n2026-01-01,10\n",
                encoding="utf-8",
            )
            self.assertFalse(csv_source.matches(path))

    def test_invalid_utf8_bytes_are_replaced_not_raised(self) -> None:
        # Transcripts on disk are untrusted: undecodable bytes become
        # replacement characters so the numeric columns still parse.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latin1.csv"
            path.write_bytes(
                "timestamp,input_tokens,notes\n2026-01-01T10:00:00Z,10,caf\xe9\n".encode(
                    "latin-1"
                )
            )
            self.assertTrue(csv_source.matches(path))
            requests = csv_source.parse_file(path)[0].requests
        self.assertEqual(requests[0].usage.input_tokens, 10)

    def test_non_finite_and_absurd_values_are_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text(
                "input_tokens,output_tokens,cache_read,cache_write\n"
                "Infinity,NaN,1e400,7\n"
                "1e15,-5,10,0\n",
                encoding="utf-8",
            )
            requests = csv_source.parse_file(path)[0].requests
        first, second = requests[0].usage, requests[1].usage
        self.assertEqual(first.input_tokens, 0)
        self.assertEqual(first.output_tokens, 0)
        self.assertEqual(first.cache_read, 0)
        self.assertEqual(first.cache_write_5m, 7)
        self.assertEqual(second.input_tokens, 10**12)
        self.assertEqual(second.output_tokens, 0)
        self.assertEqual(second.cache_read, 10)



if __name__ == "__main__":
    unittest.main()
