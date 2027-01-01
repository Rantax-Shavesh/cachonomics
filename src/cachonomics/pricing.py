"""Model pricing, in USD per million tokens.

The built-in table is a snapshot and provider prices change; pass
``--pricing prices.json`` to override any entry. The override file maps a
model name fragment (matched case-insensitively against the model string) to
a price object::

    {
      "sonnet-5": {"input": 2, "output": 10, "cache_read": 0.2,
                   "cache_write_5m": 2.5, "cache_write_1h": 4}
    }

Keys are matched against the model string as case-insensitive substrings,
longest fragment first, so a ``opus-4`` entry wins over a generic ``opus``
one. Overrides for an existing key are merged field by field; a brand-new key
must either match an existing entry or define all five fields.

Override fragments are consulted before built-in ones, so an override of
``sonnet`` also covers ``claude-sonnet-5-...`` transcripts instead of losing
to the more specific built-in ``sonnet-5`` entry. Within each group the
longest fragment still wins.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields
from pathlib import Path

from cachonomics.model import Usage

#: Token counters above this are clamped before cost math. A transcript with a
#: corrupted (or hostile) count would otherwise overflow when multiplied by a
#: float price.
MAX_TOKEN_COUNT = 10**12


@dataclass(frozen=True, slots=True)
class Price:
    """Price of a model in USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write_5m: float
    cache_write_1h: float


#: Snapshot taken 2026-12-30 from https://docs.claude.com/en/docs/about-claude/pricing
#: (USD per million tokens). Provider prices change; check that page, or pass
#: ``--pricing prices.json``, before trusting these.
DEFAULT_PRICES: dict[str, Price] = {
    # Current generation. Opus 4.5 through 4.8 and Opus 5 share one price; the
    # 5.5 family is cheaper and reads cache at 0.05x input instead of 0.1x.
    "opus-4-5": Price(
        input=5.0, output=25.0, cache_read=0.5, cache_write_5m=6.25, cache_write_1h=10.0
    ),
    "opus-4-6": Price(
        input=5.0, output=25.0, cache_read=0.5, cache_write_5m=6.25, cache_write_1h=10.0
    ),
    "opus-4-7": Price(
        input=5.0, output=25.0, cache_read=0.5, cache_write_5m=6.25, cache_write_1h=10.0
    ),
    "opus-4-8": Price(
        input=5.0, output=25.0, cache_read=0.5, cache_write_5m=6.25, cache_write_1h=10.0
    ),
    "opus-5": Price(
        input=5.0, output=25.0, cache_read=0.5, cache_write_5m=6.25, cache_write_1h=10.0
    ),
    "opus-5-5": Price(
        input=4.0, output=20.0, cache_read=0.2, cache_write_5m=5.0, cache_write_1h=8.0
    ),
    "sonnet-5": Price(
        input=2.0, output=10.0, cache_read=0.2, cache_write_5m=2.5, cache_write_1h=4.0
    ),
    "sonnet-5-5": Price(
        input=2.0, output=10.0, cache_read=0.1, cache_write_5m=2.5, cache_write_1h=4.0
    ),
    # Older generations, kept as fallbacks so historical transcripts stay priced.
    "opus": Price(
        input=15.0, output=75.0, cache_read=1.5, cache_write_5m=18.75, cache_write_1h=30.0
    ),
    "sonnet": Price(
        input=3.0, output=15.0, cache_read=0.3, cache_write_5m=3.75, cache_write_1h=6.0
    ),
    "haiku": Price(
        input=1.0, output=5.0, cache_read=0.1, cache_write_5m=1.25, cache_write_1h=2.0
    ),
    # Google Gemini, snapshot 2026-12-30 from https://aistudio.google.com/docs/pricing,
    # 3.8/3.6 Flash refreshed 2027-01-01 (paid standard tier, USD per million
    # tokens). Gemini 3 generation caching is implicit: cache reads are billed at
    # the published cache rate and cache writes cost nothing, so the write fields
    # stay 0. Explicit context-caching storage ($/million token-hours) and
    # >200k-prompt tiers are not modeled; override with ``--pricing prices.json``
    # if your bill needs them. The 3.8/3.6 Flash introductory rates ended
    # 2026-12-31 and the doubled standard rates took effect 2027-01-01 (Google's
    # pricing page, cross-checked against dated trackers). Next scheduled change:
    # Gemini 4 cache writes at 1.25x input from 2027-01-12.
    "gemini-3.8-flash": Price(
        input=1.5, output=7.5, cache_read=0.15, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-3.6-flash": Price(
        input=1.5, output=7.5, cache_read=0.15, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-3.5-flash-lite": Price(
        input=0.3, output=2.5, cache_read=0.03, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-3.1-pro": Price(
        input=2.0, output=12.0, cache_read=0.2, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-3-pro": Price(
        input=2.0, output=12.0, cache_read=0.2, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-3-flash": Price(
        input=0.5, output=3.0, cache_read=0.05, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-helium": Price(
        input=1.5, output=7.5, cache_read=0.075, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-4-hydrogen": Price(
        input=1.5, output=7.5, cache_read=0.075, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-3.1-flash-lite": Price(
        input=0.25, output=1.5, cache_read=0.025, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    # Gemini 4 Carbon/Neon, snapshot 2026-12-31: input/output from the official
    # aistudio.google.com/docs/choosing-a-model table ($4/$20 and $3/$15); the
    # 0.05x cache-read rates ($0.20 / $0.15) are the family's implicit-caching
    # pattern (helium/hydrogen read at 0.05x today) as listed by
    # cloud.google.com/model-garden/pricing and independent trackers. Cache
    # writes start billing 1.25x input on 2027-01-12 per the official notice;
    # until then they price 0.
    "gemini-4-carbon": Price(
        input=4.0, output=20.0, cache_read=0.2, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gemini-4-neon": Price(
        input=3.0, output=15.0, cache_read=0.15, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    # OpenCode Zen, DeepSeek and OpenRouter-listed models, snapshot 2026-12-31.
    # Sources: the models.dev/pi.dev OpenCode Zen listings (subq-savant-1.4 at
    # $0.10/$0.50 with $0.01 cache reads; the "-free" variants are published at
    # $0.00/$0.00), https://api-docs.deepseek.com/quick_start/pricing (off-peak
    # direct-API rates; peak hours 01:00-04:00 and 06:00-10:00 UTC on weekdays
    # bill 2x, and OpenCode Zen lists deepseek-v4.1-flash at $0.12/$0.48), and
    # the openrouter.ai listed routing price for glm-5.3-flash. Free variants
    # price at $0 because that is their published price: this table estimates
    # list-price cost, and those requests genuinely cost nothing. Deliberately
    # unpriced: NVIDIA NIM models (nemotron/qwen4/inkling/kimi on
    # integrate.api.nvidia.com) and other models without a verified per-token
    # price for their exact hosting path - override with --pricing instead.
    "subq-savant-1.4-free": Price(
        input=0.0, output=0.0, cache_read=0.0, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "subq-savant-1.4": Price(
        input=0.1, output=0.5, cache_read=0.01, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    # subq-savant-1.5: the SubQ release post lists $0.10 input / $0.01 cached /
    # $0.50 output per 1M, matching the OpenCode Zen base rates. Resellers route
    # cheaper (OpenRouter lists $0.05/$0.005/$0.25); override with --pricing.
    "subq-savant-1.5": Price(
        input=0.1, output=0.5, cache_read=0.01, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "deepseek-v4.1-flash-free": Price(
        input=0.0, output=0.0, cache_read=0.0, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "deepseek-v4.1-flash": Price(
        input=0.15, output=0.6, cache_read=0.003, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "deepseek-flash": Price(
        input=0.15, output=0.6, cache_read=0.003, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    # deepseek-v4-pro, same official source and off-peak convention as above
    # ($0.66 miss / $1.98 output / $0.022 cache hit; peak hours bill 2x).
    "deepseek-v4-pro": Price(
        input=0.66, output=1.98, cache_read=0.022, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "glm-5.3-flash": Price(
        input=0.075, output=0.25, cache_read=0.015, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    # Moonshot Kimi, snapshot 2026-12-31 from the platform.kimi.ai pricing docs
    # as tabulated by independent trackers (embeddings.au, llmlearner verified
    # 2026-11-13): flat pay-as-you-go, no context-length tiering. No cache-write
    # charge is published, so writes price 0. The -highspeed variant has its own
    # entry so the longest fragment wins instead of matching the pro rates.
    "kimi-k3.1-pro": Price(
        input=2.0, output=10.0, cache_read=0.2, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "kimi-k3.1-pro-highspeed": Price(
        input=4.0, output=20.0, cache_read=0.2, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    # OpenAI, snapshot 2027-01-01 from the official pricing page
    # (https://developers.openai.com/api/docs/pricing.md), standard tier,
    # short-context rates (requests up to 272,000 input tokens). Not modeled:
    # long-context rates (>272K), the Batch/Flex/Priority tiers, audio and
    # embedding prices - override with --pricing for those. OpenAI bills cache
    # writes per retention, so the 30-minute write rate maps to
    # ``cache_write_5m`` and the 12-hour rate to ``cache_write_1h``; the field
    # names follow the Anthropic TTLs. Models whose published table lists no
    # cache prices (the pro variants, and the 5.5/5.4/5.2 non-write rows) price
    # cache reads and writes at 0 because no cache charge is published for them.
    "gpt-6.3-astra": Price(
        input=8.0, output=40.0, cache_read=0.4, cache_write_5m=10.0, cache_write_1h=20.0
    ),
    "gpt-6.2-astra": Price(
        input=8.0, output=40.0, cache_read=0.4, cache_write_5m=10.0, cache_write_1h=20.0
    ),
    "gpt-6-astra": Price(
        input=10.0, output=50.0, cache_read=1.0, cache_write_5m=12.5, cache_write_1h=25.0
    ),
    "gpt-6.2-sol": Price(
        input=2.0, output=10.0, cache_read=0.1, cache_write_5m=2.5, cache_write_1h=5.0
    ),
    "gpt-6.1-sol": Price(
        input=2.0, output=10.0, cache_read=0.1, cache_write_5m=2.5, cache_write_1h=5.0
    ),
    "gpt-6-sol": Price(
        input=2.0, output=10.0, cache_read=0.2, cache_write_5m=2.5, cache_write_1h=5.0
    ),
    "gpt-6.1-terra": Price(
        input=1.0, output=5.0, cache_read=0.05, cache_write_5m=1.25, cache_write_1h=2.5
    ),
    "gpt-6-luna": Price(
        input=0.1, output=0.5, cache_read=0.01, cache_write_5m=0.125, cache_write_1h=0.25
    ),
    "gpt-5.6-sol": Price(
        input=5.0, output=30.0, cache_read=0.5, cache_write_5m=6.25, cache_write_1h=12.5
    ),
    "gpt-5.6-terra": Price(
        input=2.0, output=12.0, cache_read=0.2, cache_write_5m=2.5, cache_write_1h=5.0
    ),
    "gpt-5.6-luna": Price(
        input=0.2, output=1.2, cache_read=0.02, cache_write_5m=0.25, cache_write_1h=0.5
    ),
    "gpt-5.5": Price(
        input=5.0, output=30.0, cache_read=0.5, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.5-pro": Price(
        input=30.0, output=180.0, cache_read=0.0, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.4": Price(
        input=2.5, output=15.0, cache_read=0.25, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.4-pro": Price(
        input=30.0, output=180.0, cache_read=0.0, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.4-mini": Price(
        input=0.75, output=4.5, cache_read=0.075, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.4-nano": Price(
        input=0.2, output=1.25, cache_read=0.02, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.3-codex": Price(
        input=1.75, output=14.0, cache_read=0.175, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5-search-api": Price(
        input=1.25, output=10.0, cache_read=0.125, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.2": Price(
        input=1.75, output=14.0, cache_read=0.175, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.2-pro": Price(
        input=21.0, output=168.0, cache_read=0.0, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-5.1": Price(
        input=1.25, output=10.0, cache_read=0.125, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-4.1": Price(
        input=2.0, output=8.0, cache_read=0.5, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-4.1-mini": Price(
        input=0.4, output=1.6, cache_read=0.1, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-4o": Price(
        input=2.5, output=10.0, cache_read=1.25, cache_write_5m=0.0, cache_write_1h=0.0
    ),
    "gpt-4o-mini": Price(
        input=0.15, output=0.6, cache_read=0.075, cache_write_5m=0.0, cache_write_1h=0.0
    ),
}


class Pricing:
    """Resolve a model string to a :class:`Price`."""

    def __init__(
        self,
        prices: dict[str, Price] | None = None,
        override_keys: frozenset[str] = frozenset(),
    ) -> None:
        self._prices: dict[str, Price] = dict(DEFAULT_PRICES if prices is None else prices)
        kept = override_keys & frozenset(self._prices)
        self._override_order = sorted(kept, key=len, reverse=True)
        self._builtin_order = sorted(
            (key for key in self._prices if key not in kept), key=len, reverse=True
        )
        # Memoises price_for per resolved model string. A transcript reuses a
        # handful of models across many requests, so the substring scan runs
        # once per distinct model instead of once per request. Safe because
        # _prices/_override_order/_builtin_order are fixed at construction.
        self._price_cache: dict[str, Price | None] = {}

    @property
    def entries(self) -> dict[str, Price]:
        """The configured price table."""
        return dict(self._prices)

    def price_for(self, model: str) -> Price | None:
        """Return the price for ``model`` or None when it is unknown.

        Override fragments are tried first, then built-in ones; within each
        group fragments match as case-insensitive substrings, longest first,
        so a specific ``opus-4`` entry beats a generic ``opus`` one.

        The resolved price is memoised per lowercased model string, so the
        substring scan runs once per distinct model rather than once per
        request; repeated models (the common case) hit the cache.
        """
        needle = model.lower()
        cache = self._price_cache
        if needle in cache:
            return cache[needle]
        resolved: Price | None = None
        for order in (self._override_order, self._builtin_order):
            for fragment in order:
                if fragment.lower() in needle:
                    resolved = self._prices[fragment]
                    break
            if resolved is not None:
                break
        cache[needle] = resolved
        return resolved

    def cost(self, model: str, usage: Usage) -> float | None:
        """Dollar cost of one request, or None when the model has no price."""
        price = self.price_for(model)
        if price is None:
            return None
        return (
            _clamp_token_count(usage.input_tokens) * price.input
            + _clamp_token_count(usage.cache_read) * price.cache_read
            + _clamp_token_count(usage.cache_write_5m) * price.cache_write_5m
            + _clamp_token_count(usage.cache_write_1h) * price.cache_write_1h
            + _clamp_token_count(usage.output_tokens) * price.output
        ) / 1_000_000

    @classmethod
    def from_file(cls, path: Path) -> Pricing:
        """Load a pricing override file on top of the defaults.

        Raises:
            FileNotFoundError: If ``path`` does not exist.
            ValueError: If the file is not a JSON object of price objects.
        """
        raw: object = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"{path}: expected a JSON object of model -> price")
        prices = dict(DEFAULT_PRICES)
        valid = {field.name for field in fields(Price)}
        for fragment, override in raw.items():
            if not isinstance(override, dict):
                raise ValueError(f"{path}: price for {fragment!r} must be an object")
            unknown = set(override) - valid
            if unknown:
                raise ValueError(
                    f"{path}: unknown price fields for {fragment!r}: {sorted(unknown)}"
                )
            base = prices.get(fragment)
            if base is None:
                for candidate in sorted(prices, key=len, reverse=True):
                    if candidate.lower() in fragment.lower():
                        base = prices[candidate]
                        break
            missing = valid - set(override)
            if base is None and missing:
                raise ValueError(
                    f"{path}: new price {fragment!r} must define every field "
                    f"(missing {sorted(missing)}) or reuse an existing model name"
                )
            merged: dict[str, float] = {}
            for name in valid:
                if name in override:
                    merged[name] = _price_value(path, fragment, name, override[name])
                elif base is not None:
                    merged[name] = getattr(base, name)
                else:  # pragma: no cover - rejected as missing above
                    merged[name] = 0.0
            prices[fragment] = Price(**merged)
        return cls(prices, override_keys=frozenset(raw))


def _short_repr(value: object, limit: int = 80) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


def _price_value(path: Path, fragment: str, name: str, value: object) -> float:
    """Validate one override value and return it as a finite float.

    Raises:
        ValueError: If ``value`` is not a finite, non-negative JSON number.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"{path}: price for {fragment!r} field {name!r} must be a number, "
            f"got {_short_repr(value)}"
        )
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(
            f"{path}: price for {fragment!r} field {name!r} is too large, "
            f"got {_short_repr(value)}"
        ) from error
    if not math.isfinite(number):
        raise ValueError(
            f"{path}: price for {fragment!r} field {name!r} must be finite, "
            f"got {_short_repr(value)}"
        )
    if number < 0:
        raise ValueError(
            f"{path}: price for {fragment!r} field {name!r} must be zero or greater, "
            f"got {number}"
        )
    return number


def _clamp_token_count(value: object) -> int:
    """Clamp one usage counter into ``0..MAX_TOKEN_COUNT``.

    Ints are compared directly (a huge int would overflow a float
    conversion), floats must be finite first, and anything else counts as 0.
    """
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, min(value, MAX_TOKEN_COUNT))
    if isinstance(value, float) and math.isfinite(value):
        return max(0, min(int(value), MAX_TOKEN_COUNT))
    return 0
