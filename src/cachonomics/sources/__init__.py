"""Source adapters: turn transcript files into :class:`~cachonomics.model.Session` objects."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from itertools import chain
from pathlib import Path

from cachonomics.model import Session
from cachonomics.sources import claude, codex, csv_source
from cachonomics.sources.json_lines import load_dict

Matcher = Callable[[Path], bool]
Parser = Callable[[Path], list[Session]]

_ADAPTERS: tuple[tuple[str, Matcher, Parser], ...] = (
    (claude.NAME, claude.matches, claude.parse_file),
    (codex.NAME, codex.matches, codex.parse_file),
    (csv_source.NAME, csv_source.matches, csv_source.parse_file),
)

# Blank and unparseable lines are ignored while detecting stdin; at most this
# many JSON records (and this many raw lines) are peeked before falling back to
# the Claude parser.
_PEEK_JSON_LINES = 100
_PEEK_RAW_LINES = 10000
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

    Non-empty, JSON-parseable lines are scanned until a Codex rollout marker
    (``session_meta``, ``turn_context`` or ``event_msg``) appears, with a
    bounded peek (``_PEEK_JSON_LINES`` JSON records or ``_PEEK_RAW_LINES`` raw
    lines). Blank and unparseable lines neither count toward the cap nor
    stop the scan. Anything without a Codex marker is treated as Claude Code
    JSONL.
    """
    buffered: list[str] = []
    source = iter(lines)
    json_records = 0
    codex_found = False
    for raw in source:
        buffered.append(raw)
        line = raw.lstrip("\ufeff").strip()
        if line:
            obj = load_dict(line)
            if obj is not None:
                json_records += 1
                if obj.get("type") in _CODEX_MARKERS:
                    codex_found = True
                    break
        if json_records >= _PEEK_JSON_LINES or len(buffered) >= _PEEK_RAW_LINES:
            break
    combined = chain(buffered, source)
    if codex_found or _looks_like_codex(buffered):
        return codex.parse_lines(combined)
    return claude.parse_lines(combined)


def _looks_like_codex(lines: Iterable[str]) -> bool:
    for raw in lines:
        line = raw.lstrip("\ufeff").strip()
        if not line:
            continue
        obj = load_dict(line)
        if obj is not None and obj.get("type") in _CODEX_MARKERS:
            return True
    return False
