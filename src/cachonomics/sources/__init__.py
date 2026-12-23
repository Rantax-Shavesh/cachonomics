"""Source adapters: turn transcript files into :class:`~cachonomics.model.Session` objects."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from itertools import chain
from pathlib import Path

from cachonomics.model import Session
from cachonomics.sources import claude, codex, csv_source

Matcher = Callable[[Path], bool]
Parser = Callable[[Path], list[Session]]

_ADAPTERS: tuple[tuple[str, Matcher, Parser], ...] = (
    (claude.NAME, claude.matches, claude.parse_file),
    (codex.NAME, codex.matches, codex.parse_file),
    (csv_source.NAME, csv_source.matches, csv_source.parse_file),
)

_PEEK_LINES = 20
_CODEX_MARKERS = frozenset({"session_meta", "turn_context", "event_msg"})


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
    """Parse JSONL from stdin, dispatching to the Claude or Codex parser.

    The first lines are peeked at (without losing them) to detect Codex
    rollout markers; anything else is treated as a Claude Code transcript.
    """
    buffered: list[str] = []
    source = iter(lines)
    for raw in source:
        buffered.append(raw)
        if len(buffered) >= _PEEK_LINES:
            break
    combined = chain(buffered, source)
    if _looks_like_codex(buffered):
        return codex.parse_lines(combined)
    return claude.parse_lines(combined)


def _looks_like_codex(lines: Iterable[str]) -> bool:
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("type") in _CODEX_MARKERS:
            return True
    return False
