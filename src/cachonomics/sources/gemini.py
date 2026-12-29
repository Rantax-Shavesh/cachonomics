"""Gemini CLI session adapter.

Gemini CLI writes one append-only JSONL file per chat under
``~/.gemini/tmp/<project-hash>/chats/session-*.jsonl``. Every line is one of:

- a session metadata record (``sessionId``, ``projectHash``, ``startTime``,
  ``lastUpdated``, ``kind``; no ``type``);
- a ``$set`` marker (ignored);
- a message record: ``user``, ``info``, ``error`` or ``warning`` entries carry
  ``content``; ``gemini`` entries carry the request usage in ``tokens`` and
  the model name in ``model``.

The ``tokens`` object mirrors the Gemini API ``usageMetadata`` counters
(``input`` = promptTokenCount *including* the cached part, ``cached`` =
cachedContentTokenCount, ``output`` = candidatesTokenCount, ``thoughts`` =
thoughtsTokenCount, ``tool`` = toolUsePromptTokenCount, ``total`` =
totalTokenCount). Since ``total = prompt + tool + thoughts + candidates``, the
mapping here is:

- ``cache_read = cached`` (clamped to ``input``);
- ``input_tokens = (input - cached) + tool`` - the tool-use prompt tokens are
  billed input and additive to ``promptTokenCount``;
- ``output_tokens = output + thoughts`` - thinking tokens are billed output.

Records are appended as the response streams, so a message can appear more than
once with the same ``id`` (e.g. updated with tool calls); later records replace
earlier ones instead of double counting. Without an ``id`` a
``(timestamp, model, usage)`` fingerprint is used as the fallback key.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, parse_iso_utc, sort_requests
from cachonomics.sources.json_lines import load_dict

NAME = "gemini"

STRUCTURE_SCAN_LINES = 20
_MAX_TOKEN_COUNT = 10**12


def matches(path: Path) -> bool:
    """Detect Gemini CLI session JSONL by peeking at the first lines."""
    if path.suffix.lower() != ".jsonl":
        return False
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as handle:
            for count, raw in enumerate(handle):
                if count >= STRUCTURE_SCAN_LINES:
                    break
                line = raw.lstrip("﻿").strip()
                if not line:
                    continue
                obj = load_dict(line)
                if obj is not None and _looks_like_gemini(obj):
                    return True
    except OSError:
        return False
    return False


def _looks_like_gemini(obj: dict[str, Any]) -> bool:
    """True for a line that is specific enough to be a Gemini CLI record."""
    if _is_metadata(obj):
        return True
    return obj.get("type") == "gemini" and isinstance(obj.get("tokens"), dict)


def _is_metadata(obj: dict[str, Any]) -> bool:
    return all(
        isinstance(obj.get(key), str)
        for key in ("sessionId", "projectHash", "startTime", "lastUpdated", "kind")
    )


def parse_file(path: Path) -> list[Session]:
    """Parse one Gemini CLI session file into a single main stream."""
    with path.open(encoding="utf-8-sig", errors="replace") as handle:
        return parse_lines(handle, origin=path.stem)


def parse_lines(lines: Iterable[str], origin: str = "<stdin>") -> list[Session]:
    """Parse session JSONL lines into one session with a main stream."""
    session_id: str | None = None
    requests: list[Request] = []
    seen: dict[str, int] = {}

    for raw in lines:
        line = raw.lstrip("﻿").strip()
        if not line:
            continue
        obj = load_dict(line)
        if obj is None or "$set" in obj:
            continue
        if session_id is None and _is_metadata(obj):
            value = obj.get("sessionId")
            session_id = value if isinstance(value, str) and value else None
            continue
        if obj.get("type") != "gemini":
            continue
        tokens = obj.get("tokens")
        if not isinstance(tokens, dict):
            continue
        usage = _usage_from(tokens)
        if usage is None or usage.is_empty():
            continue
        raw_id = obj.get("id")
        message_id = raw_id if isinstance(raw_id, str) and raw_id else None
        model = obj.get("model")
        model_name = model if isinstance(model, str) and model else "unknown"
        ts = parse_iso_utc(obj.get("timestamp"))
        if message_id is not None:
            key = f"id:{message_id}"
        else:
            key = (
                f"fp:{obj.get('timestamp')}:{model_name}:"
                f"{usage.input_tokens}:{usage.cache_read}:{usage.output_tokens}"
            )
        index = seen.get(key)
        if index is not None:
            # A streaming update of the same record: keep the newest usage and
            # timestamp, never double count.
            current = requests[index]
            requests[index] = replace(
                current,
                usage=usage,
                ts=ts if ts is not None else current.ts,
                model=model_name if model_name != "unknown" else current.model,
            )
            continue
        seen[key] = len(requests)
        requests.append(
            Request(
                session_id=session_id or origin,
                stream="main",
                source=NAME,
                model=model_name,
                ts=ts,
                usage=usage,
                message_id=message_id,
            )
        )

    if not requests:
        return []
    session = Session(session_id=session_id or origin, stream="main", source=NAME)
    session.requests = sort_requests(requests)
    return [session]


def _usage_from(tokens: dict[str, Any]) -> Usage | None:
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

    input_tokens = as_int(tokens.get("input"))
    cached = min(as_int(tokens.get("cached")), input_tokens)
    tool = as_int(tokens.get("tool"))
    output = as_int(tokens.get("output"))
    thoughts = as_int(tokens.get("thoughts"))
    return Usage(
        input_tokens=min(input_tokens - cached + tool, _MAX_TOKEN_COUNT),
        cache_read=cached,
        output_tokens=min(output + thoughts, _MAX_TOKEN_COUNT),
    )
