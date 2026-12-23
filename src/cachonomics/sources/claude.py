"""Claude Code transcript adapter.

Claude Code writes one JSONL file per session under ``~/.claude/projects``.
Assistant entries carry ``message.usage`` with ``input_tokens``,
``cache_read_input_tokens``, ``cache_creation_input_tokens`` (split into
5-minute and 1-hour ephemeral caches under ``cache_creation``) and
``output_tokens``.

Entries form a tree through ``uuid``/``parentUuid``: subagents, rewinds and
branches are all separate chains interleaved in one file. Each request is
linked to its nearest request ancestor (:attr:`Request.prev_id`) so that
cache-break analysis only ever compares a request with its real predecessor,
and every subagent chain becomes its own session stream. Files without that
structure fall back to linear, file-order analysis.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, sort_requests

NAME = "claude-code"

_STRUCTURE_SCAN_LINES = 20
_SESSION_MARKERS = frozenset({"assistant", "user", "summary", "system"})


def matches(path: Path) -> bool:
    """Heuristically detect Claude Code JSONL by peeking at the first lines."""
    if path.suffix.lower() != ".jsonl":
        return False
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for count, raw in enumerate(handle):
                if count >= _STRUCTURE_SCAN_LINES:
                    break
                line = raw.strip()
                if not line:
                    continue
                try:
                    obj: Any = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if (
                    "sessionId" in obj
                    or obj.get("type") in _SESSION_MARKERS
                    or isinstance(obj.get("message"), dict)
                ):
                    return True
    except OSError:
        return False
    return False


def parse_file(path: Path) -> list[Session]:
    """Parse one transcript file into sessions."""
    with path.open(encoding="utf-8", errors="replace") as handle:
        return parse_lines(handle, origin=path.stem)


def parse_lines(lines: Iterable[str], origin: str = "<stdin>") -> list[Session]:
    """Parse JSONL lines into sessions, one per prompt chain."""
    raw_lines = [line for line in lines if line.strip()]
    parents, sidechain = _structure(raw_lines)

    candidates: list[Request] = []
    legacy_stream: dict[int, str] = {}
    legacy_tool: dict[tuple[str, str], str] = {}
    tools: dict[str, str] = {}
    seen: dict[str, int] = {}

    for raw in raw_lines:
        obj = _load(raw)
        if obj is None:
            continue
        message = obj.get("message")
        if not isinstance(message, dict):
            continue
        request_uuid = obj.get("uuid") if isinstance(obj.get("uuid"), str) else None
        tool_name = _last_tool(message.get("content"))
        if request_uuid is not None and tool_name is not None:
            tools[request_uuid] = tool_name
        usage_obj = message.get("usage")
        if not isinstance(usage_obj, dict):
            continue
        usage = _usage_from(usage_obj)
        if usage.is_empty():
            continue
        session_id = str(obj.get("sessionId") or obj.get("session_id") or origin)
        message_id = message.get("id") or obj.get("uuid")
        if message_id:
            dedupe_key = f"{session_id}:{message_id}"
        else:
            dedupe_key = (
                f"{session_id}:{obj.get('timestamp')}:{usage.input_tokens}:"
                f"{usage.cache_read}:{usage.cache_write}:{usage.output_tokens}"
            )
        if dedupe_key in seen:
            index = seen[dedupe_key]
            if usage.total_tokens > candidates[index].usage.total_tokens:
                candidates[index] = replace(candidates[index], usage=usage)
            continue
        is_side = bool(obj.get("isSidechain"))
        key = (session_id, "subagent" if is_side else "main")
        legacy_stream[len(candidates)] = "subagent" if is_side else "main"
        candidates.append(
            Request(
                session_id=session_id,
                stream="subagent" if is_side else "main",
                source=NAME,
                model=str(message.get("model") or "unknown"),
                ts=_parse_ts(obj.get("timestamp")),
                usage=usage,
                tool_before=None if request_uuid is not None else legacy_tool.get(key),
                message_id=str(message_id) if message_id else None,
                request_id=request_uuid,
            )
        )
        seen[dedupe_key] = len(candidates) - 1
        if request_uuid is None and tool_name is not None:
            legacy_tool[key] = tool_name

    _resolve_chains(candidates, parents, sidechain, tools)
    return _group(candidates, legacy_stream)


def _structure(raw_lines: list[str]) -> tuple[dict[str, str | None], dict[str, bool]]:
    """Collect the uuid -> parent map and sidechain flags from a first pass."""
    parents: dict[str, str | None] = {}
    sidechain: dict[str, bool] = {}
    for raw in raw_lines:
        obj = _load(raw)
        if obj is None:
            continue
        uuid = obj.get("uuid")
        if not isinstance(uuid, str):
            continue
        parent = obj.get("parentUuid")
        parents[uuid] = parent if isinstance(parent, str) else None
        sidechain[uuid] = bool(obj.get("isSidechain"))
    return parents, sidechain


def _resolve_chains(
    requests: list[Request],
    parents: dict[str, str | None],
    sidechain: dict[str, bool],
    tools: dict[str, str],
) -> None:
    """Fill in prev_id, stream and tool_before from the parent chain."""
    request_uuids = {request.request_id for request in requests if request.request_id}
    prev_memo: dict[str, str | None] = {}
    stream_memo: dict[str, str] = {}
    tool_memo: dict[str, str | None] = {}
    for index, request in enumerate(requests):
        uuid = request.request_id
        if uuid is None or uuid not in parents:
            continue
        prev_id = _nearest_request(uuid, parents, request_uuids, prev_memo)
        stream = _stream_of(uuid, parents, sidechain, stream_memo)
        parent = parents.get(uuid)
        tool = _nearest_tool(parent, parents, tools, tool_memo) if parent else None
        requests[index] = replace(request, prev_id=prev_id, stream=stream, tool_before=tool)


def _nearest_request(
    uuid: str,
    parents: dict[str, str | None],
    request_uuids: set[str],
    memo: dict[str, str | None],
) -> str | None:
    trail: list[str] = []
    cur = parents.get(uuid)
    found: str | None = None
    while cur is not None:
        if cur in request_uuids:
            found = cur
            break
        if cur in memo:
            found = memo[cur]
            break
        trail.append(cur)
        cur = parents.get(cur)
    for item in trail:
        memo[item] = found
    memo[uuid] = found
    return found


def _stream_of(
    uuid: str,
    parents: dict[str, str | None],
    sidechain: dict[str, bool],
    memo: dict[str, str],
) -> str:
    trail: list[str] = []
    cur: str | None = uuid
    while cur is not None and cur not in memo:
        trail.append(cur)
        cur = parents.get(cur)
    base = memo[cur] if cur is not None else "main"
    if base == "main":
        root_index = None
        for index in range(len(trail) - 1, -1, -1):
            if sidechain.get(trail[index]):
                root_index = index
                break
        if root_index is not None:
            stream = "sub:" + trail[root_index]
            for item in trail[: root_index + 1]:
                memo[item] = stream
            for item in trail[root_index + 1 :]:
                memo[item] = "main"
            return stream
    for item in trail:
        memo[item] = base
    return base


def _nearest_tool(
    uuid: str,
    parents: dict[str, str | None],
    tools: dict[str, str],
    memo: dict[str, str | None],
) -> str | None:
    trail: list[str] = []
    cur: str | None = uuid
    found: str | None = None
    while cur is not None:
        if cur in memo:
            found = memo[cur]
            break
        trail.append(cur)
        if cur in tools:
            found = tools[cur]
            break
        cur = parents.get(cur)
    for item in trail:
        memo[item] = found
    return found


def _group(requests: list[Request], legacy_stream: dict[int, str]) -> list[Session]:
    """Split requests into one session per prompt chain."""
    sessions: dict[tuple[str, str], Session] = {}
    order: list[tuple[str, str]] = []
    sub_counts: dict[str, int] = {}
    stream_names: dict[tuple[str, str], str] = {}
    for index, request in enumerate(requests):
        raw_stream = request.stream
        if raw_stream.startswith("sub:"):
            map_key = (request.session_id, raw_stream)
            if map_key not in stream_names:
                count = sub_counts.get(request.session_id, 0)
                sub_counts[request.session_id] = count + 1
                stream_names[map_key] = "subagent" if count == 0 else f"subagent-{count + 1}"
            name = stream_names[map_key]
        elif raw_stream == "subagent" or legacy_stream.get(index) == "subagent":
            name = "subagent"
        else:
            name = "main"
        key = (request.session_id, name)
        if key not in sessions:
            order.append(key)
            sessions[key] = Session(session_id=request.session_id, stream=name, source=NAME)
        sessions[key].requests.append(replace(request, stream=name))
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


def _last_tool(content: object) -> str | None:
    if not isinstance(content, list):
        return None
    name: str | None = None
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            value = block.get("name")
            if isinstance(value, str):
                name = value
    return name


def _load(raw: str) -> dict[str, Any] | None:
    try:
        obj: Any = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _parse_ts(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
