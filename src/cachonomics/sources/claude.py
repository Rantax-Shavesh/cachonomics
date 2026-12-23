"""Claude Code transcript adapter.

Claude Code writes one JSONL file per session under ``~/.claude/projects``.
Assistant entries carry ``message.usage`` with ``input_tokens``,
``cache_read_input_tokens``, ``cache_creation_input_tokens`` (split into
5-minute and 1-hour ephemeral caches under ``cache_creation``) and
``output_tokens``. Subagent traffic is interleaved into the same file with
``isSidechain: true`` and is kept as its own stream.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, sort_requests

NAME = "claude-code"


def matches(path: Path) -> bool:
    """Heuristically detect Claude Code JSONL by peeking at the first object."""
    if path.suffix.lower() != ".jsonl":
        return False
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.strip()
                if not line:
                    continue
                obj: Any = json.loads(line)
                if not isinstance(obj, dict):
                    return False
                return (
                    "sessionId" in obj
                    or obj.get("type") in {"assistant", "user", "summary", "system"}
                    or isinstance(obj.get("message"), dict)
                )
    except (OSError, json.JSONDecodeError):
        return False
    return False


def parse_file(path: Path) -> list[Session]:
    """Parse one transcript file into sessions."""
    with path.open(encoding="utf-8", errors="replace") as handle:
        return parse_lines(handle, origin=path.stem)


def parse_lines(lines: Iterable[str], origin: str = "<stdin>") -> list[Session]:
    """Parse JSONL lines into sessions, one per (session id, stream) pair."""
    order: list[tuple[str, str]] = []
    sessions: dict[tuple[str, str], Session] = {}
    last_tool: dict[tuple[str, str], str] = {}
    seen: set[str] = set()

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        try:
            obj: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        message = obj.get("message")
        if not isinstance(message, dict):
            continue
        usage_obj = message.get("usage")
        if not isinstance(usage_obj, dict):
            continue
        usage = _usage_from(usage_obj)
        if usage.is_empty():
            continue
        session_id = str(obj.get("sessionId") or obj.get("session_id") or origin)
        stream = "subagent" if obj.get("isSidechain") else "main"
        key = (session_id, stream)
        message_id = message.get("id") or obj.get("uuid")
        if message_id:
            dedupe_key = f"{session_id}:{message_id}"
        else:
            dedupe_key = (
                f"{session_id}:{obj.get('timestamp')}:{usage.input_tokens}:"
                f"{usage.cache_read}:{usage.cache_write}:{usage.output_tokens}"
            )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        request = Request(
            session_id=session_id,
            stream=stream,
            source=NAME,
            model=str(message.get("model") or "unknown"),
            ts=_parse_ts(obj.get("timestamp")),
            usage=usage,
            tool_before=last_tool.get(key),
            message_id=str(message_id) if message_id else None,
        )
        if key not in sessions:
            order.append(key)
            sessions[key] = Session(session_id=session_id, stream=stream, source=NAME)
        sessions[key].requests.append(request)
        _track_tools(message.get("content"), last_tool, key)

    result: list[Session] = []
    for key in order:
        session = sessions[key]
        session.requests = sort_requests(session.requests)
        result.append(session)
    return result


def _usage_from(usage: dict[str, Any]) -> Usage:
    def as_int(value: object) -> int:
        if isinstance(value, bool):
            return 0
        if isinstance(value, (int, float)):
            return int(value)
        return 0

    total_write = as_int(usage.get("cache_creation_input_tokens"))
    write_5m = 0
    write_1h = 0
    split = usage.get("cache_creation")
    if isinstance(split, dict):
        write_5m = as_int(split.get("ephemeral_5m_input_tokens"))
        write_1h = as_int(split.get("ephemeral_1h_input_tokens"))
    if write_5m + write_1h == 0 and total_write:
        write_5m = total_write
    return Usage(
        input_tokens=as_int(usage.get("input_tokens")),
        cache_read=as_int(usage.get("cache_read_input_tokens")),
        cache_write_5m=write_5m,
        cache_write_1h=write_1h,
        output_tokens=as_int(usage.get("output_tokens")),
    )


def _track_tools(
    content: object, last_tool: dict[tuple[str, str], str], key: tuple[str, str]
) -> None:
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            name = block.get("name")
            if isinstance(name, str):
                last_tool[key] = name


def _parse_ts(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
