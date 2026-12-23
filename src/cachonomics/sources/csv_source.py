"""CSV adapter: one row per request with token columns.

Column names are matched case-insensitively against common aliases, e.g.
``timestamp``/``time``/``ts``, ``input_tokens``/``prompt_tokens``,
``cache_read_input_tokens``/``cached_tokens``. See :data:`ALIASES` for the
full map. Rows without any token value are skipped, and a missing session
column groups everything under the file name.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from cachonomics.model import Request, Session, Usage, sort_requests

NAME = "csv"

ALIASES: dict[str, tuple[str, ...]] = {
    "ts": ("timestamp", "time", "ts", "datetime", "date"),
    "model": ("model", "model_name"),
    "session": ("session_id", "session", "conversation_id"),
    "input": ("input_tokens", "input", "prompt_tokens", "uncached_input_tokens"),
    "cache_read": ("cache_read", "cache_read_input_tokens", "cached_tokens", "cache_hit_tokens"),
    "cache_write": ("cache_write", "cache_creation_input_tokens", "cache_write_tokens"),
    "cache_write_1h": ("cache_write_1h", "cache_creation_1h_input_tokens"),
    "output": ("output_tokens", "output", "completion_tokens"),
}


def matches(path: Path) -> bool:
    """CSV files are always claimed."""
    return path.suffix.lower() == ".csv"


def parse_file(path: Path) -> list[Session]:
    """Parse a CSV export with one request per row."""
    sessions: dict[str, Session] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = {name.strip().lower(): name for name in (reader.fieldnames or []) if name}
        columns = {key: _column(fields, aliases) for key, aliases in ALIASES.items()}
        for raw_row in reader:
            row: dict[str, str] = {}
            for raw_key, value in raw_row.items():
                if isinstance(raw_key, str) and isinstance(value, str):
                    row[raw_key] = value
            usage_1h = _int(row, columns["cache_write_1h"])
            usage = Usage(
                input_tokens=_int(row, columns["input"]),
                cache_read=_int(row, columns["cache_read"]),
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
    result = list(sessions.values())
    for session in result:
        session.requests = sort_requests(session.requests)
    return result


def _column(fields: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        if alias in fields:
            return fields[alias]
    return None


def _str(row: dict[str, str], column: str | None) -> str:
    if column is None:
        return ""
    return row.get(column, "").strip()


def _int(row: dict[str, str], column: str | None) -> int:
    raw = _str(row, column).replace(",", "").replace("_", "")
    if not raw:
        return 0
    try:
        return int(float(raw))
    except ValueError:
        return 0


def _parse_ts(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        pass
    try:
        return datetime.fromtimestamp(float(raw))
    except (ValueError, OverflowError, OSError):
        return None
