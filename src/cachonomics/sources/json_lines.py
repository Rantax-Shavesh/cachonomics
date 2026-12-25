"""Shared JSON parsing for transcript adapters."""

from __future__ import annotations

import json
from typing import Any

# Transcript fields are sanitized to at most 10**12 tokens, so integers with
# more digits than this are never meaningful. Python 3.11+ raises ValueError
# for integers longer than 4300 digits, so the hook bounds the magnitude first
# instead of letting the decoder error out.
_MAX_JSON_INT_DIGITS = 18
_HUGE_INT = 10**12


def _parse_int(digits: str) -> int:
    sign = -1 if digits.startswith("-") else 1
    magnitude = digits.lstrip("-")
    if len(magnitude) > _MAX_JSON_INT_DIGITS:
        return sign * _HUGE_INT
    return int(digits)


def load_dict(raw: str) -> dict[str, Any] | None:
    """Parse one JSONL record and return the object when it is a dict."""
    try:
        obj: Any = json.loads(raw, parse_int=_parse_int)
    except (ValueError, TypeError, RecursionError):
        return None
    return obj if isinstance(obj, dict) else None
