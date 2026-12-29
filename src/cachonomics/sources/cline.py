"""Cline / Roo Code task-history adapter.

Cline and its Roo Code fork keep one folder per task (session) under the VS
Code extension's global storage (or ``~/.cline/data/tasks`` for the CLI):

    .../<extension-id>/tasks/<taskId>/ui_messages.json

``ui_messages.json`` is a JSON array of ordered UI messages; each entry has
``ts`` (epoch milliseconds), ``type`` (``say``/``ask``), a ``say``/``ask``
subtype, optional ``text`` and ``modelInfo``. One LLM request is a
``say: "api_req_started"`` entry whose ``text`` holds JSON
``{request, tokensIn, tokensOut, cacheWrites, cacheReads, cost}``.

Token accounting differs between the two writers, so the adapter picks the
mapping from the task path:

- Cline (``saoudrizwan.claude-dev`` or an unknown host): ``tokensIn``,
  ``cacheReads`` and ``cacheWrites`` are disjoint buckets - the classic
  Cline/webview convention (verified in ``cline/cline``
  ``apps/vscode/src/sdk/message-translator.ts``, which normalizes provider
  usage to disjoint buckets before writing).
- Roo Code (``rooveterinaryinc.roo-cline`` / ``rooveterinaryinc.roo-code``):
  ``tokensIn`` is the cache-inclusive total input (verified in the
  ``consolidateTokenUsage`` source comment), so the cached part is subtracted.

``tokensOut`` is the billed output (thinking tokens are not tracked
separately). The model name comes from ``modelInfo.modelId``. Entries whose
``text`` is not valid JSON, or whose usage is all zero, are skipped.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, sort_requests

NAME = "cline"

_MAX_TOKEN_COUNT = 10**12

# Path segments that mark a Roo Code task folder (tokensIn is cache-inclusive).
_ROO_SEGMENTS = frozenset({"rooveterinaryinc.roo-cline", "rooveterinaryinc.roo-code"})


def matches(path: Path) -> bool:
    """Claim Cline/Roo task ``ui_messages.json`` files."""
    if path.name != "ui_messages.json":
        return False
    parent = path.parent
    if parent.name == "tasks" or parent.parent.name == "tasks":
        return True
    try:
        return (parent / "api_conversation_history.json").exists()
    except OSError:
        return False


def parse_file(path: Path) -> list[Session]:
    """Parse one ``ui_messages.json`` task file into a single main stream."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{path}: cannot read Cline task file: {error}") from error
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON array of Cline messages")

    cache_inclusive = any(
        segment.lower() in _ROO_SEGMENTS for segment in path.parts
    )
    requests: list[Request] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        if entry.get("type") != "say" or entry.get("say") != "api_req_started":
            continue
        text = entry.get("text")
        if not isinstance(text, str):
            continue
        try:
            usage_data: Any = json.loads(text)
        except ValueError:
            continue
        if not isinstance(usage_data, dict):
            continue
        usage = _usage_from(usage_data, cache_inclusive=cache_inclusive)
        if usage is None or usage.is_empty():
            continue
        requests.append(
            Request(
                session_id=path.stem,
                stream="main",
                source=NAME,
                model=_model_of(entry),
                ts=_ts_from_ms(entry.get("ts")),
                usage=usage,
            )
        )

    if not requests:
        return []
    session = Session(session_id=path.stem, stream="main", source=NAME)
    session.requests = sort_requests(requests)
    return [session]


def _usage_from(data: dict[str, Any], *, cache_inclusive: bool) -> Usage | None:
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

    tokens_in = as_int(data.get("tokensIn"))
    cache_read = as_int(data.get("cacheReads"))
    cache_write = as_int(data.get("cacheWrites"))
    if cache_inclusive:
        tokens_in = max(0, tokens_in - cache_read - cache_write)
    return Usage(
        input_tokens=tokens_in,
        cache_read=cache_read,
        cache_write_5m=cache_write,
        output_tokens=as_int(data.get("tokensOut")),
    )


def _model_of(entry: dict[str, Any]) -> str:
    model = entry.get("modelInfo")
    if isinstance(model, dict):
        model_id = model.get("modelId")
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
