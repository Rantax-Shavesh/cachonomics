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

import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, parse_iso_utc, sort_requests
from cachonomics.sources.json_lines import load_dict

NAME = "claude-code"

_STRUCTURE_SCAN_LINES = 20
_SESSION_MARKERS = frozenset({"assistant", "user", "summary", "system"})
_MAX_TOKEN_COUNT = 10**12
# Sentinel prev_id for requests whose parent chain is cyclic and never reaches
# a root. It is truthy so the analyzer treats the stream as chain-linked
# (never falling back to comparing unrelated requests in order) and resolves
# to no request, so no break is charged to them. It is never rendered.
_CYCLIC_CHAIN_SENTINEL = "<cyclic-chain>"


def matches(path: Path) -> bool:
    """Heuristically detect Claude Code JSONL by peeking at the first lines."""
    if path.suffix.lower() != ".jsonl":
        return False
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as handle:
            for count, raw in enumerate(handle):
                if count >= _STRUCTURE_SCAN_LINES:
                    break
                line = raw.lstrip("\ufeff").strip()
                if not line:
                    continue
                obj = load_dict(line)
                if obj is not None and _looks_like_entry(obj):
                    return True
    except OSError:
        return False
    return False


def _looks_like_entry(obj: dict[str, Any]) -> bool:
    """True for a line that is specific enough to be a Claude Code entry.

    A bare ``message`` object is common in unrelated JSONL, so it only counts
    when it carries ``usage``; a ``uuid`` alone is too generic, so it only
    counts alongside a structural parent or sidechain marker; otherwise the
    line needs a session or type marker.
    """
    message = obj.get("message")
    if isinstance(message, dict) and isinstance(message.get("usage"), dict):
        return True
    if isinstance(obj.get("sessionId"), str) or isinstance(obj.get("session_id"), str):
        return True
    if obj.get("type") in _SESSION_MARKERS:
        return True
    return isinstance(obj.get("uuid"), str) and any(
        key in obj for key in ("parentUuid", "isSidechain")
    )


def parse_file(path: Path) -> list[Session]:
    """Parse one transcript file into sessions."""
    with path.open(encoding="utf-8-sig", errors="replace") as handle:
        return parse_lines(handle, origin=path.stem)


def parse_lines(lines: Iterable[str], origin: str = "<stdin>") -> list[Session]:
    """Parse JSONL lines into sessions, one per prompt chain.

    A single streaming pass collects the parent tree and the request candidates
    together; chains are resolved afterwards from the in-memory maps.
    """
    parents: dict[str, str | None] = {}
    sidechain: dict[str, bool] = {}
    candidates: list[Request] = []
    legacy_stream: dict[int, str] = {}
    legacy_tool: dict[tuple[str, str], str] = {}
    tools: dict[str, str] = {}
    seen: dict[str, int] = {}

    for raw in lines:
        line = raw.lstrip("\ufeff").strip()
        if not line:
            continue
        obj = load_dict(line)
        if obj is None:
            continue
        raw_uuid = obj.get("uuid")
        uuid: str | None = raw_uuid if isinstance(raw_uuid, str) else None
        if uuid is not None:
            parent = obj.get("parentUuid")
            parents[uuid] = parent if isinstance(parent, str) else None
            sidechain[uuid] = bool(obj.get("isSidechain"))
        message = obj.get("message")
        if not isinstance(message, dict):
            continue
        tool_name = _last_tool(message.get("content"))
        if uuid is not None and tool_name is not None:
            tools[uuid] = tool_name
        usage_obj = message.get("usage")
        if not isinstance(usage_obj, dict):
            continue
        usage = _usage_from(usage_obj)
        if usage.is_empty():
            continue
        session_id = str(obj.get("sessionId") or obj.get("session_id") or origin)
        message_id = message.get("id") or uuid
        if message_id:
            dedupe_key = f"{session_id}:{message_id}"
        else:
            dedupe_key = (
                f"{session_id}:{obj.get('timestamp')}:{usage.input_tokens}:"
                f"{usage.cache_read}:{usage.cache_write}:{usage.output_tokens}"
            )
        if dedupe_key in seen:
            index = seen[dedupe_key]
            current = candidates[index]
            if usage.total_tokens > current.usage.total_tokens:
                # Direct construction: dataclasses.replace was the biggest
                # parse-stage hotspot on large transcripts (~12us/call).
                candidates[index] = Request(
                    session_id=current.session_id,
                    stream=current.stream,
                    source=current.source,
                    model=current.model,
                    ts=current.ts,
                    usage=usage,
                    tool_before=current.tool_before,
                    message_id=current.message_id,
                    request_id=current.request_id,
                    prev_id=current.prev_id,
                )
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
                ts=parse_iso_utc(obj.get("timestamp")),
                usage=usage,
                tool_before=None if uuid is not None else legacy_tool.get(key),
                message_id=str(message_id) if message_id else None,
                request_id=uuid,
            )
        )
        seen[dedupe_key] = len(candidates) - 1
        if uuid is None and tool_name is not None:
            legacy_tool[key] = tool_name

    _resolve_chains(candidates, parents, sidechain, tools)
    return _group(candidates, legacy_stream)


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
    acyclic_memo: dict[str, bool] = {}
    for index, request in enumerate(requests):
        uuid = request.request_id
        if uuid is None or uuid not in parents:
            continue
        if _chain_is_acyclic(uuid, parents, acyclic_memo):
            prev_id = _nearest_request(uuid, parents, request_uuids, prev_memo)
        else:
            # A cyclic parent chain never reaches a root; mark it so the
            # analyzer does not fall back to comparing unrelated requests.
            prev_id = _CYCLIC_CHAIN_SENTINEL
        stream = _stream_of(uuid, parents, sidechain, stream_memo)
        parent = parents.get(uuid)
        tool = _nearest_tool(parent, parents, tools, tool_memo) if parent else None
        requests[index] = Request(
            session_id=request.session_id,
            stream=stream,
            source=request.source,
            model=request.model,
            ts=request.ts,
            usage=request.usage,
            tool_before=tool,
            message_id=request.message_id,
            request_id=request.request_id,
            prev_id=prev_id,
        )


def _chain_is_acyclic(
    uuid: str,
    parents: dict[str, str | None],
    memo: dict[str, bool],
) -> bool:
    """True when walking parentUuid from uuid reaches a root node."""
    if uuid in memo:
        return memo[uuid]
    trail: list[str] = []
    seen: set[str] = set()
    cur: str | None = uuid
    result = True
    while cur is not None:
        if cur in memo:
            result = memo[cur]
            break
        if cur in seen:
            result = False
            break
        seen.add(cur)
        trail.append(cur)
        cur = parents.get(cur)
    for item in trail:
        memo[item] = result
    return result


def _nearest_request(
    uuid: str,
    parents: dict[str, str | None],
    request_uuids: set[str],
    memo: dict[str, str | None],
) -> str | None:
    trail: list[str] = []
    seen: set[str] = {uuid}
    cur = parents.get(uuid)
    found: str | None = None
    while cur is not None and cur not in seen:
        seen.add(cur)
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
    seen: set[str] = set()
    cur: str | None = uuid
    while cur is not None and cur not in memo and cur not in seen:
        seen.add(cur)
        trail.append(cur)
        cur = parents.get(cur)
    base = memo.get(cur, "main") if cur is not None else "main"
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
    seen: set[str] = set()
    cur: str | None = uuid
    found: str | None = None
    while cur is not None and cur not in seen:
        seen.add(cur)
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
        if request.stream == name:
            sessions[key].requests.append(request)
        else:
            sessions[key].requests.append(
                Request(
                    session_id=request.session_id,
                    stream=name,
                    source=request.source,
                    model=request.model,
                    ts=request.ts,
                    usage=request.usage,
                    tool_before=request.tool_before,
                    message_id=request.message_id,
                    request_id=request.request_id,
                    prev_id=request.prev_id,
                )
            )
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
        if isinstance(value, int):
            return max(0, min(value, _MAX_TOKEN_COUNT))
        if isinstance(value, float):
            if not math.isfinite(value):
                return 0
            return max(0, min(int(value), _MAX_TOKEN_COUNT))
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


