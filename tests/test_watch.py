"""Tests for the live watch mode."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cachonomics.analyze import CacheBreak
from cachonomics.cli import main
from cachonomics.pricing import Price, Pricing
from cachonomics.watch import _WatchState, break_key, run_watch

FIXTURE = Path(__file__).parent / "fixtures" / "claude_session.jsonl"
PRICING = Pricing(
    {"sonnet": Price(input=1, output=1, cache_read=0.1, cache_write_5m=1, cache_write_1h=1)}
)


def _entry(
    uuid: str,
    parent: str | None,
    *,
    input_tokens: int,
    cache_read: int = 0,
    cache_write: int = 0,
) -> str:
    usage = {
        "input_tokens": input_tokens,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write,
        "output_tokens": 1,
    }
    return json.dumps(
        {
            "type": "assistant",
            "sessionId": "w",
            "uuid": uuid,
            "parentUuid": parent,
            "timestamp": "2026-01-01T10:00:00Z",
            "message": {"id": f"msg-{uuid}", "model": "sonnet", "usage": usage, "content": []},
        }
    )


def _break(lost: int = 100, cause: str = "expired") -> CacheBreak:
    return CacheBreak(
        session="s",
        ts=datetime(2026, 1, 1, tzinfo=timezone.utc),
        gap_seconds=600.0,
        cause=cause,
        lost_tokens=lost,
        extra_cost=0.09,
        tool_before=None,
        prev_cache_read=0,
        cache_read=0,
        prompt_tokens=0,
    )


class BreakKeyTest(unittest.TestCase):
    def test_identical_breaks_share_a_key(self) -> None:
        self.assertEqual(break_key(_break()), break_key(_break()))

    def test_different_size_or_cause_changes_the_key(self) -> None:
        self.assertNotEqual(break_key(_break(100)), break_key(_break(101)))
        expired = _break(100, "expired")
        invalidated = _break(100, "invalidated")
        self.assertNotEqual(break_key(expired), break_key(invalidated))


class WatchStateTest(unittest.TestCase):
    def test_refresh_parses_changed_files_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.jsonl"
            path.write_text(_entry("a", None, input_tokens=100) + "\n", encoding="utf-8")
            state = _WatchState(PRICING)
            self.assertEqual(state.refresh([path]), [path])
            self.assertEqual(state.report().requests, 1)
            # Unchanged signature -> no re-parse.
            self.assertEqual(state.refresh([path]), [])
            # File grows -> re-parse picks up the new request.
            with path.open("a", encoding="utf-8") as handle:
                handle.write(_entry("b", "a", input_tokens=100, cache_read=100) + "\n")
            self.assertEqual(state.refresh([path]), [path])
            self.assertEqual(state.report().requests, 2)

    def test_removed_file_drops_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.jsonl"
            path.write_text(_entry("a", None, input_tokens=100) + "\n", encoding="utf-8")
            state = _WatchState(PRICING)
            state.refresh([path])
            self.assertEqual(state.report().requests, 1)
            path.unlink()
            state.refresh([])
            self.assertEqual(state.report().requests, 0)

    def test_new_break_is_surfaced_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.jsonl"
            # First request: 10k-token prompt with a cache write, no predecessor.
            path.write_text(
                _entry("a", None, input_tokens=5000, cache_write=5000) + "\n", encoding="utf-8"
            )
            state = _WatchState(PRICING)
            state.refresh([path])
            self.assertEqual(state.take_new_breaks(state.report()), [])
            # Second request: prompt stays above half the previous one (so the
            # cause is invalidation, not compaction) but barely reads cache.
            with path.open("a", encoding="utf-8") as handle:
                handle.write(_entry("b", "a", input_tokens=4900, cache_read=100) + "\n")
            state.refresh([path])
            report = state.report()
            self.assertEqual(len(report.breaks), 1)
            fresh = state.take_new_breaks(report)
            self.assertEqual(len(fresh), 1)
            self.assertEqual(fresh[0].cause, "invalidated")
            self.assertIsNotNone(fresh[0].extra_cost)
            # The same break is never surfaced twice.
            self.assertEqual(state.take_new_breaks(report), [])

    def test_parse_errors_warn_once_per_signature(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            state = _WatchState(PRICING)
            err = io.StringIO()
            with (
                mock.patch("cachonomics.watch.load_file", side_effect=ValueError("boom")),
                redirect_stderr(err),
            ):
                state.refresh([path])
                # Same signature: cached, so no second warning.
                state.refresh([path])
                self.assertEqual(err.getvalue().count("boom"), 1)
                # New signature: re-parsed, warns again.
                path.write_text("{}{}\n", encoding="utf-8")
                state.refresh([path])
                self.assertEqual(err.getvalue().count("boom"), 2)


class WatchOnceTest(unittest.TestCase):
    def test_once_prints_status_line_and_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "claude_session.jsonl"
            target.write_bytes(FIXTURE.read_bytes())
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["watch", tmp, "--once"])
            self.assertEqual(code, 0)
            line = out.getvalue()
            self.assertIn("watch:", line)
            self.assertIn("6 request(s)", line)
            self.assertIn("2 break(s)", line)
            self.assertIn("waste $", line)

    def test_interval_must_be_positive(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as exited:
            main(["watch", ".", "--interval", "0"])
        self.assertEqual(exited.exception.code, 2)

    def test_missing_pricing_file_fails_cleanly(self) -> None:
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = main(["watch", ".", "--once", "--pricing", "no-such-prices.json"])
        self.assertEqual(code, 1)
        self.assertIn("cachonomics:", err.getvalue())


class WatchLoopTest(unittest.TestCase):
    def test_loop_alerts_only_on_genuinely_new_breaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.jsonl"
            path.write_text(
                _entry("a", None, input_tokens=5000, cache_write=5000) + "\n", encoding="utf-8"
            )
            out = io.StringIO()

            def fake_sleep(_seconds: float) -> None:
                # Simulate the agent writing the next request between ticks.
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(_entry("b", "a", input_tokens=4900, cache_read=100) + "\n")

            with redirect_stdout(out):
                code = run_watch(
                    [Path(tmp)], pricing=PRICING, interval=0.01, sleep=fake_sleep, max_ticks=2
                )
            self.assertEqual(code, 0)
            lines = out.getvalue().splitlines()
            # Tick 1 seeds silently (status only); tick 2 reports the change
            # and alerts exactly the one new break.
            self.assertEqual(sum(1 for line in lines if line.startswith("watch:")), 2)
            alerts = [line for line in lines if "new cache break" in line]
            self.assertEqual(len(alerts), 1)
            self.assertIn("invalidated", alerts[0])
            self.assertIn("re-billed", alerts[0])


if __name__ == "__main__":
    unittest.main()