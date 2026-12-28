"""OpenCode local-storage adapter.

OpenCode keeps its history in one SQLite database - ``opencode.db`` under
``~/.local/share/opencode``. Two tables carry what this adapter needs:

- ``session_v2``: one row per session (``id``, ``parent_id``, ``time_created``).
- ``session_message``: one row per message (``session_id``, ``id``,
  ``time_created``, ``data`` holding a JSON document).

Every ``assistant`` and ``compaction`` message whose ``data`` carries a
``tokens`` object becomes one request: ``tokens.input`` counts only the
uncached prompt, ``tokens.cache.read`` / ``tokens.cache.write`` are the cache
counters and ``tokens.output`` plus ``tokens.reasoning`` are the generated
tokens (reasoning is billed at the output rate, verified against the cost
OpenCode records per message). Cache writes carry no TTL split and are
recorded as 5-minute writes. The model name comes from ``data.model`` as
``providerID/id``.

Sessions with a ``parent_id`` (subagents and tasks) are separate prompt
chains and become their own ``subagent`` stream. Message ids are kept, so
copies of the database merge instead of double counting.

The database is opened read-only (``mode=ro`` URI). A WAL that OpenCode has
not checkpointed can make the file unopenable while it is running - close
OpenCode, or copy the database aside, and retry.
"""

from __future__ import annotations

import contextlib
import json
import math
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, sort_requests

NAME = "opencode"

_SQLITE_MAGIC = b"SQLite format 3\x00"
_MAX_TOKEN_COUNT = 10**12

# Only these message types carry a tokens object, and only rows whose data
# mentions "tokens" at all are worth loading (SQL-side prefilter).
_SELECT = """
    SELECT s.id, s.parent_id, m.id, m.time_created, m.data
    FROM session_message AS m
    JOIN session_v2 AS s ON s.id = m.session_id
    WHERE m.type IN ('assistant', 'compaction') AND m.data LIKE '%"tokens"%'
    ORDER BY s.time_created, m.time_created, m.rowid
    """


def matches(path: Path) -> bool:
    """Claim SQLite files that carry an OpenCode ``session_v2`` table."""
    try:
        with path.open("rb") as handle:
            if handle.read(len(_SQLITE_MAGIC)) != _SQLITE_MAGIC:
                return False
    except OSError:
        return False
    try:
        with _connect(path) as connection:
            connection.execute("SELECT 1 FROM session_v2 LIMIT 1").fetchone()
    except (OSError, sqlite3.Error):
        return False
    return True


def parse_file(path: Path) -> list[Session]:
    """Parse an OpenCode database into one session per prompt chain."""
    try:
        with _connect(path) as connection:
            rows = connection.execute(_SELECT).fetchall()
    except sqlite3.Error as error:
        raise ValueError(f"{path}: cannot open OpenCode database: {error}") from error

    sessions: dict[str, Session] = {}
    seen_message_ids: set[str] = set()
    for session_id, parent_id, message_id, time_created, raw_data in rows:
        if not isinstance(session_id, str) or not session_id:
            continue
        stream = "main" if parent_id is None else "subagent"
        if isinstance(message_id, str) and message_id:
            if message_id in seen_message_ids:
                continue
            seen_message_ids.add(message_id)
        data = _load_data(raw_data)
        if data is None:
            continue
        usage = _usage_from(data)
        if usage is None or usage.is_empty():
            continue
        session = sessions.get(session_id)
        if session is None:
            session = Session(session_id=session_id, stream=stream, source=NAME)
            sessions[session_id] = session
        session.requests.append(
            Request(
                session_id=session_id,
                stream=stream,
                source=NAME,
                model=_model_of(data),
                ts=_ts_from_ms(time_created),
                usage=usage,
                message_id=message_id if isinstance(message_id, str) and message_id else None,
            )
        )
    result = list(sessions.values())
    for session in result:
        session.requests = sort_requests(session.requests)
    return result


@contextlib.contextmanager
def _connect(path: Path) -> Iterator[sqlite3.Connection]:
    """Open ``path`` read-only; the URI form percent-encodes special characters."""
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        yield connection
    finally:
        connection.close()


def _load_data(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, str):
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _usage_from(data: dict[str, Any]) -> Usage | None:
    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        return None

    def as_int(value: object) -> int:
        if isinstance(value, bool):
            return 0
        if isinstance(value, int):
            return max(0, min(value, _MAX_TOKEN_COUNT))
        if isinstance(value, float):
            if not math.isfinite(value):
                return 0
            return max(0, min(int(value), _MAX_TOKEN_COUNT))
        return 0

    cache = tokens.get("cache")
    cache_read = as_int(cache.get("read")) if isinstance(cache, dict) else 0
    cache_write = as_int(cache.get("write")) if isinstance(cache, dict) else 0
    output = as_int(tokens.get("output"))
    reasoning = as_int(tokens.get("reasoning"))
    return Usage(
        input_tokens=as_int(tokens.get("input")),
        cache_read=cache_read,
        cache_write_5m=cache_write,
        output_tokens=min(output + reasoning, _MAX_TOKEN_COUNT),
    )


def _model_of(data: dict[str, Any]) -> str:
    model = data.get("model")
    if not isinstance(model, dict):
        return "unknown"
    provider = model.get("providerID")
    model_id = model.get("id")
    if isinstance(provider, str) and provider and isinstance(model_id, str) and model_id:
        return f"{provider}/{model_id}"
    if isinstance(model_id, str) and model_id:
        return model_id
    return "unknown"


def _ts_from_ms(value: object) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None