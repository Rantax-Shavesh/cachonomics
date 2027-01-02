"""Source adapters: turn transcript files into :class:`~cachonomics.model.Session` objects."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from itertools import chain
from pathlib import Path
from typing import Any

from cachonomics.model import Session
from cachonomics.sources import claude, cline, codex, csv_source, gemini, opencode
from cachonomics.sources.json_lines import load_dict

Matcher = Callable[[Path], bool]
Parser = Callable[[Path], list[Session]]

_ADAPTERS: tuple[tuple[str, Matcher, Parser], ...] = (
    # Gemini first: its metadata line carries ``sessionId`` too, and Claude's
    # matcher would otherwise claim Gemini files (both are ``.jsonl``).
    (gemini.NAME, gemini.matches, gemini.parse_file),
    (claude.NAME, claude.matches, claude.parse_file),
    (codex.NAME, codex.matches, codex.parse_file),
    (cline.NAME, cline.matches, cline.parse_file),
    (csv_source.NAME, csv_source.matches, csv_source.parse_file),
    (opencode.NAME, opencode.matches, opencode.parse_file),
)

# Blank and unparseable lines are ignored while detecting stdin; at most this
# many JSON records (and this many raw lines) are peeked before falling back to
# the Claude parser.
_PEEK_JSON_LINES = 100
_PEEK_RAW_LINES = 10000
_CODEX_MARKERS = frozenset({"session_meta", "turn_context", "event_msg"})

# File patterns any adapter might claim when scanning a directory.
# ``session-*.json`` are legacy whole-file Gemini recordings; a bare ``*.json``
# glob would drag every unrelated JSON file (package manifests, source maps,
# ...) into the scan.
_DISCOVERY_PATTERNS = ("*.jsonl", "*.jsonl.zst", "session-*.json", "*.csv", "*.db")


def discover_files(directory: Path) -> list[Path]:
    """Files under ``directory`` that an adapter might claim, deterministically sorted."""
    found: set[Path] = set()
    for pattern in _DISCOVERY_PATTERNS:
        found.update(p for p in directory.rglob(pattern) if p.is_file())
    return sorted(found)


def _is_gemini_record(obj: dict[str, Any]) -> bool:
    """True for a Gemini CLI metadata or ``gemini`` token record."""
    return gemini._looks_like_gemini(obj)  # noqa: SLF001


def adapter_names() -> tuple[str, ...]:
    """Names of every registered adapter, in detection order."""
    return tuple(name for name, _, _ in _ADAPTERS)


def load_file(path: Path) -> tuple[str, list[Session]] | None:
    """Detect the format of ``path`` and parse it.

    Returns ``(adapter_name, sessions)`` or None when no adapter claims the
    file. Parsing errors of the underlying file propagate to the caller.
    """
    for name, matches, parse in _ADAPTERS:
        if matches(path):
            return name, parse(path)
    return None


def parse_stdin(lines: Iterable[str]) -> list[Session]:
    """Parse JSONL from stdin, dispatching to the Claude, Codex or Gemini parser.

    Non-empty, JSON-parseable lines are scanned until a Codex rollout marker
    (``session_meta``, ``turn_context`` or ``event_msg``) or a Gemini CLI
    record (metadata with ``sessionId`` + ``projectHash``, or a ``gemini``
    record with ``tokens``) appears, with a bounded peek (``_PEEK_JSON_LINES``
    JSON records or ``_PEEK_RAW_LINES`` raw lines). Blank and unparseable lines
    neither count toward the cap nor stop the scan. Anything without a marker
    is treated as Claude Code JSONL.
    """
    buffered: list[str] = []
    source = iter(lines)
    json_records = 0
    codex_found = False
    gemini_found = False
    for raw in source:
        buffered.append(raw)
        line = raw.lstrip("﻿").strip()
        if line:
            obj = load_dict(line)
            if obj is not None:
                json_records += 1
                if obj.get("type") in _CODEX_MARKERS:
                    codex_found = True
                    break
                if _is_gemini_record(obj):
                    gemini_found = True
                    break
        if json_records >= _PEEK_JSON_LINES or len(buffered) >= _PEEK_RAW_LINES:
            break
    combined = chain(buffered, source)
    if codex_found:
        return codex.parse_lines(combined)
    if gemini_found:
        return gemini.parse_lines(combined)
    return claude.parse_lines(combined)
