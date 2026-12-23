"""Source adapters: turn transcript files into :class:`~cachonomics.model.Session` objects."""

from __future__ import annotations

from collections.abc import Callable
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
