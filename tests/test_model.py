"""Tests for the core data-model helpers shared by every adapter."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from cachonomics.model import Request, Usage, parse_iso_utc, sort_requests


def _request(ts: datetime | None) -> Request:
    return Request(
        session_id="s",
        stream="main",
        source="test",
        model="m",
        ts=ts,
        usage=Usage(input_tokens=1),
    )


class ParseIsoUtcTest(unittest.TestCase):
    def test_zulu_timestamp_is_parsed_as_utc(self) -> None:
        parsed = parse_iso_utc("2026-01-01T10:00:00Z")
        assert parsed is not None
        self.assertEqual(parsed.utcoffset(), timezone.utc.utcoffset(None))

    def test_naive_timestamp_is_assumed_utc(self) -> None:
        parsed = parse_iso_utc("2026-01-01T10:00:00")
        assert parsed is not None
        self.assertEqual(parsed.utcoffset(), timezone.utc.utcoffset(None))

    def test_unparseable_string_returns_none(self) -> None:
        # A non-empty string that is not a valid ISO date must not raise; the
        # adapter layer relies on this to drop corrupt timestamps gracefully.
        self.assertIsNone(parse_iso_utc("not-a-date"))
        self.assertIsNone(parse_iso_utc("2026-13-45T99:99:99Z"))

    def test_empty_or_non_string_returns_none(self) -> None:
        self.assertIsNone(parse_iso_utc(""))
        self.assertIsNone(parse_iso_utc(None))
        self.assertIsNone(parse_iso_utc(1_700_000_000))


class SortRequestsTest(unittest.TestCase):
    def test_timestamped_requests_sort_chronologically(self) -> None:
        late = _request(datetime(2026, 1, 2, tzinfo=timezone.utc))
        middle = _request(datetime(2026, 1, 1, 12, tzinfo=timezone.utc))
        early = _request(datetime(2026, 1, 1, tzinfo=timezone.utc))
        ordered = sort_requests([late, middle, early])
        self.assertEqual([r.ts for r in ordered], [early.ts, middle.ts, late.ts])

    def test_untimestamped_requests_keep_order_after_timestamped(self) -> None:
        timed = _request(datetime(2026, 1, 1, tzinfo=timezone.utc))
        untimed_a = _request(None)
        untimed_b = _request(None)
        ordered = sort_requests([untimed_a, timed, untimed_b])
        self.assertIs(ordered[0], timed)
        self.assertIs(ordered[1], untimed_a)
        self.assertIs(ordered[2], untimed_b)


if __name__ == "__main__":
    unittest.main()