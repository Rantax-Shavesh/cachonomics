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

import codecs
import importlib
import math
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from cachonomics.model import Request, Session, Usage, parse_iso_utc
from cachonomics.sources.json_lines import load_dict

NAME = "codex"

def _load_zstandard() -> Any:
    try:  # optional dependency for .jsonl.zst rollouts
        return importlib.import_module("zstandard")
    except ImportError:
        return None


_zstandard: Any = _load_zstandard()

_MAX_TOKEN_COUNT = 10**12


def zstd_available() -> bool:
    """True when the optional ``zstandard`` package is installed."""
    return _zstandard is not None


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
            line = raw.lstrip("\ufeff").strip()
            if not line:
                continue
            obj = load_dict(line)
            if obj is not None and obj.get("type") in {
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
    return parse_lines(_iter_lines(path), session_id=session_id)


def parse_lines(lines: Iterable[str], session_id: str = "<stdin>") -> list[Session]:
    """Parse rollout JSONL lines into a single session stream."""
    model = "unknown"
    requests: list[Request] = []
    for raw in lines:
        line = raw.lstrip("\ufeff").strip()
        if not line:
            continue
        obj = load_dict(line)
        if obj is None:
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
            reader = _zstandard.ZstdDecompressor().stream_reader(raw)
            decoder = codecs.getincrementaldecoder("utf-8")("replace")
            buffer = ""
            try:
                while True:
                    chunk = reader.read(65536)
                    if not chunk:
                        break
                    buffer += decoder.decode(chunk)
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        yield line
            except Exception as error:
                zstd_error = getattr(_zstandard, "ZstdError", None)
                if zstd_error is not None and isinstance(error, zstd_error):
                    raise ValueError(f"{path}: corrupt zstd data: {error}") from error
                raise
            buffer += decoder.decode(b"", final=True)
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                yield line
            if buffer:
                yield buffer
    else:
        with path.open(encoding="utf-8-sig", errors="replace") as handle:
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
        if isinstance(value, int):
            return max(0, min(value, _MAX_TOKEN_COUNT))
        if isinstance(value, float):
            if not math.isfinite(value):
                return 0
            return max(0, min(int(value), _MAX_TOKEN_COUNT))
        return 0

    total_input = as_int(last.get("input_tokens"))
    cached = as_int(last.get("cached_input_tokens"))
    return Usage(
        input_tokens=max(0, total_input - cached),
        cache_read=cached,
        cache_write_5m=as_int(last.get("cache_write_input_tokens")),
        output_tokens=as_int(last.get("output_tokens")),
    )
