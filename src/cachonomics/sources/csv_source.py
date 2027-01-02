"""CSV adapter: one row per request with token columns.

Column names are matched case-insensitively against common aliases, e.g.
``timestamp``/``time``/``ts``, ``input_tokens``/``prompt_tokens``,
``cache_read_input_tokens``/``cached_tokens``/``prompt_cache_hit_tokens``. See
:data:`ALIASES` for the full map. Aliases are tried in tuple order, so when a
header has several columns for the same field the first one wins - for cache
reads, ``cache_read`` takes precedence over ``cached_input_tokens``.

A file is only claimed when its header contains at least one token-specific
column, so unrelated CSVs (metrics, spreadsheets) are never mistaken for
transcripts. When the input column is OpenAI-style ``prompt_tokens`` - which
already includes cached tokens - the cached part is subtracted so prompts are
not double counted. Timestamps are normalized to UTC: naive values are
assumed to be UTC, numeric epochs (seconds or milliseconds) are converted.

Structurally broken files degrade instead of crashing: undecodable bytes are
replaced (the numeric columns still parse), a header the csv module rejects
never gets claimed, and a field above the csv module's size limit raises
:class:`ValueError` so the CLI reports a per-file error rather than letting
``csv.Error`` - which is neither ``OSError`` nor ``ValueError`` - escape.
"""

from __future__ import annotations

import csv
import math
from datetime import datetime, timezone
from pathlib import Path

from cachonomics.model import Request, Session, Usage, sort_requests

NAME = "csv"

_MAX_TOKEN_COUNT = 10**12

ALIASES: dict[str, tuple[str, ...]] = {
    "ts": ("timestamp", "time", "ts", "datetime", "date"),
    "model": ("model", "model_name"),
    "session": ("session_id", "session", "conversation_id"),
    "input": ("input_tokens", "input", "prompt_tokens", "uncached_input_tokens"),
    "cache_read": (
        "cache_read",
        "cache_read_input_tokens",
        "cached_tokens",
        "cache_hit_tokens",
        "cache_read_tokens",
        "prompt_cache_hit_tokens",
        "cached_input_tokens",
    ),
    "cache_write": ("cache_write", "cache_creation_input_tokens", "cache_write_tokens"),
    "cache_write_1h": ("cache_write_1h", "cache_creation_1h_input_tokens"),
    "output": ("output_tokens", "output", "completion_tokens"),
}

_TOKEN_KEYS = ("input", "cache_read", "cache_write", "cache_write_1h", "output")
_GENERIC_ALIASES = frozenset({"input", "output"})
TOKEN_HEADERS = frozenset(
    alias
    for key in _TOKEN_KEYS
    for alias in ALIASES[key]
    if alias not in _GENERIC_ALIASES
)


def matches(path: Path) -> bool:
    """Claim a CSV only when its header has a token-specific column."""
    if path.suffix.lower() != ".csv":
        return False
    try:
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
            header = next(csv.reader(handle), [])
    except (OSError, csv.Error):
        return False
    return any(name.strip().lower() in TOKEN_HEADERS for name in header)


def parse_file(path: Path) -> list[Session]:
    """Parse a CSV export with one request per row.

    Raises:
        ValueError: If the csv module rejects the file (e.g. a field above
            its size limit). ``csv.Error`` is not an ``OSError`` or a
            ``ValueError``, so it is converted here: the CLI catches
            ``ValueError`` per file and keeps the rest of the run going.
    """
    sessions: dict[str, Session] = {}
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        try:
            fields = {
                name.strip().lower(): name for name in (reader.fieldnames or []) if name
            }
            columns = {key: _column(fields, aliases) for key, aliases in ALIASES.items()}
            for raw_row in reader:
                row: dict[str, str] = {}
                for raw_key, value in raw_row.items():
                    if isinstance(raw_key, str) and isinstance(value, str):
                        row[raw_key] = value
                cache_read = _int(row, columns["cache_read"])
                input_tokens = _int(row, columns["input"])
                if columns["input"] is not None and columns["input"][1] == "prompt_tokens":
                    # OpenAI-style prompt_tokens already includes cached tokens.
                    input_tokens = max(0, input_tokens - cache_read)
                usage_1h = _int(row, columns["cache_write_1h"])
                usage = Usage(
                    input_tokens=input_tokens,
                    cache_read=cache_read,
                    cache_write_5m=max(0, _int(row, columns["cache_write"]) - usage_1h),
                    cache_write_1h=usage_1h,
                    output_tokens=_int(row, columns["output"]),
                )
                if usage.is_empty():
                    continue
                session_id = _str(row, columns["session"]) or path.stem
                session = sessions.get(session_id)
                if session is None:
                    session = Session(session_id=session_id, stream="main", source=NAME)
                    sessions[session_id] = session
                session.requests.append(
                    Request(
                        session_id=session_id,
                        stream="main",
                        source=NAME,
                        model=_str(row, columns["model"]) or "unknown",
                        ts=_parse_ts(_str(row, columns["ts"])),
                        usage=usage,
                    )
                )
        except csv.Error as error:
            raise ValueError(f"{path}: cannot parse CSV: {error}") from error
    result = list(sessions.values())
    for session in result:
        session.requests = sort_requests(session.requests)
    return result


def _column(fields: dict[str, str], aliases: tuple[str, ...]) -> tuple[str, str] | None:
    for alias in aliases:
        if alias in fields:
            return fields[alias], alias
    return None


def _str(row: dict[str, str], column: tuple[str, str] | None) -> str:
    if column is None:
        return ""
    return row.get(column[0], "").strip()


def _int(row: dict[str, str], column: tuple[str, str] | None) -> int:
    raw = _str(row, column).replace(",", "").replace("_", "")
    if not raw:
        return 0
    try:
        value = float(raw)
    except ValueError:
        return 0
    if not math.isfinite(value):
        return 0
    return max(0, min(int(value), _MAX_TOKEN_COUNT))


def _parse_ts(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        pass
    else:
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    try:
        value = float(raw)
    except ValueError:
        return None
    if abs(value) >= 1e11:  # epoch milliseconds
        value /= 1000.0
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
