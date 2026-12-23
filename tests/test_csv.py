"""Tests for the CSV adapter."""

from __future__ import annotations

import unittest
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
        self.assertEqual(requests, sorted(requests, key=lambda r: r.ts.timestamp() if r.ts else 0.0))


if __name__ == "__main__":
    unittest.main()
