"""Core data model shared by every source adapter and report."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(frozen=True, slots=True)
class Usage:
    """Token usage for one model request.

    ``input_tokens`` counts only the uncached part of the prompt. The full
    prompt size is ``input_tokens + cache_read + cache_write_5m +
    cache_write_1h``.
    """

    input_tokens: int = 0
    cache_read: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    output_tokens: int = 0

    @property
    def cache_write(self) -> int:
        """Total tokens written to the prompt cache."""
        return self.cache_write_5m + self.cache_write_1h

    @property
    def prompt_tokens(self) -> int:
        """Everything sent to the model: cached, uncached and newly written."""
        return self.input_tokens + self.cache_read + self.cache_write

    @property
    def total_tokens(self) -> int:
        """Prompt plus output tokens."""
        return self.prompt_tokens + self.output_tokens

    def is_empty(self) -> bool:
        """True when the request carried no tokens at all."""
        return self.total_tokens == 0


@dataclass(frozen=True, slots=True)
class Request:
    """A single model request with its usage and context."""

    session_id: str
    stream: str
    source: str
    model: str
    ts: datetime | None
    usage: Usage
    tool_before: str | None = None
    message_id: str | None = None
    request_id: str | None = None
    prev_id: str | None = None


@dataclass
class Session:
    """A linear chain of requests.

    One chain exists per session file and agent stream: the main conversation
    and each subagent stream are analyzed separately because their prompts
    diverge from each other.
    """

    session_id: str
    stream: str
    source: str
    requests: list[Request] = field(default_factory=list)

    @property
    def display_id(self) -> str:
        """Human readable identifier, e.g. ``abc123 (subagent)``."""
        if self.stream == "main":
            return self.session_id
        return f"{self.session_id} ({self.stream})"


def parse_iso_utc(value: object) -> datetime | None:
    """Parse an ISO timestamp, assuming UTC when it has no timezone."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def sort_requests(requests: list[Request]) -> list[Request]:
    """Order requests chronologically.

    Timestamped requests are sorted by time; requests without a timestamp are
    placed after them in their original order.
    """
    return sorted(
        requests,
        key=lambda request: (request.ts is None, request.ts.timestamp() if request.ts else 0.0),
    )
