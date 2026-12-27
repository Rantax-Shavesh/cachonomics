"""Codex CLI rollout adapter.

Codex writes one rollout file per session under ``~/.codex/sessions`` -
plain ``.jsonl`` or ``.jsonl.zst``. Token usage is recorded in
``event_msg`` records whose payload type is ``token_count``:
``payload.info.last_token_usage`` holds the per-request counters
(``input_tokens`` includes the cached part, plus ``cached_input_tokens``,
``cache_write_input_tokens`` and ``output_tokens``). The model name comes
from the latest ``turn_context`` record.

``.zst`` files are read when the optional ``zstandard`` package is installed
(``pip install cachonomics[zstd]``).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

from cachonomics.model import Request, Session, Usage, parse_iso_utc

NAME = "codex"

try:  # optional dependency for .jsonl.zst rollouts
    # The ignore list covers both environments: zstandard missing
    # (import-not-found, e.g. CI) and installed (unused-ignore), so
    # `mypy --strict` passes either way.
    import zstandard as _zstandard_mod  # type: ignore[import-not-found,unused-ignore]

    _zstandard: ModuleType | None = _zstandard_mod
except ImportError:  # pragma: no cover - environment dependent
    _zstandard = None


def matches(path: Path) -> bool:
    """Detect Codex rollout files."""
    name = path.name.lower()
    if name.endswith(".jsonl.zst"):
        return _zstandard is not None
    if not name.endswith(".jsonl"):
        return False
    try:
        for count, raw in enumerate(_iter_lines(path)):
            if count >= 20:
                break
            line = raw.strip()
            if not line:
                continue
            try:
                obj: Any = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and obj.get("type") in {
                "session_meta",
                "turn_context",
                "event_msg",
            }:
                return True
    except (OSError, ValueError):
        return False
    return False


def parse_file(path: Path) -> list[Session]:
    """Parse one rollout file into a single session stream."""
    session_id = path.stem.removesuffix(".jsonl")
    model = "unknown"
    requests: list[Request] = []
    for raw in _iter_lines(path):
        line = raw.strip()
        if not line:
            continue
        try:
            obj: Any = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        payload = obj.get("payload")
        if not isinstance(payload, dict):
            continue
        kind = obj.get("type")
        if kind == "session_meta" and isinstance(payload.get("session_id"), str):
            session_id = payload["session_id"]
        elif kind == "turn_context" and isinstance(payload.get("model"), str):
            model = payload["model"]
        elif payload.get("type") == "token_count":
            usage = _usage_from(payload.get("info"))
            if usage is None or usage.is_empty():
                continue
            requests.append(
                Request(
                    session_id=session_id,
                    stream="main",
                    source=NAME,
                    model=model,
                    ts=parse_iso_utc(obj.get("timestamp")),
                    usage=usage,
                )
            )
    if not requests:
        return []
    return [Session(session_id=session_id, stream="main", source=NAME, requests=requests)]


def _iter_lines(path: Path) -> Iterator[str]:
    if path.name.lower().endswith(".zst"):
        if _zstandard is None:
            raise ValueError(
                "zstd-compressed rollout: install the optional 'zstandard' package "
                "(pip install cachonomics[zstd]) or decompress it first"
            )
        with path.open("rb") as raw:
            reader: Iterable[bytes] = _zstandard.ZstdDecompressor().stream_reader(raw)
            for chunk in reader:
                yield chunk.decode("utf-8", "replace")
    else:
        with path.open(encoding="utf-8", errors="replace") as handle:
            yield from handle


def _usage_from(info: object) -> Usage | None:
    if not isinstance(info, dict):
        return None
    last = info.get("last_token_usage")
    if not isinstance(last, dict):
        return None

    def as_int(value: object) -> int:
        if isinstance(value, bool):
            return 0
        if isinstance(value, (int, float)):
            return int(value)
        return 0

    total_input = as_int(last.get("input_tokens"))
    cached = as_int(last.get("cached_input_tokens"))
    return Usage(
        input_tokens=max(0, total_input - cached),
        cache_read=cached,
        cache_write_5m=as_int(last.get("cache_write_input_tokens")),
        output_tokens=as_int(last.get("output_tokens")),
    )
