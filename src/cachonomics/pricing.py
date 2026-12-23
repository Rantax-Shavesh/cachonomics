"""Model pricing, in USD per million tokens.

The built-in table is a snapshot and provider prices change; pass
``--pricing prices.json`` to override any entry. The override file maps a
model name fragment (matched case-insensitively against the model string) to
a price object::

    {
      "sonnet": {"input": 3, "output": 15, "cache_read": 0.3,
                  "cache_write_5m": 3.75, "cache_write_1h": 6}
    }

Keys already in the defaults are merged field by field, new keys are added.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

from cachonomics.model import Usage


@dataclass(frozen=True, slots=True)
class Price:
    """Price of a model in USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write_5m: float
    cache_write_1h: float


DEFAULT_PRICES: dict[str, Price] = {
    # Snapshot only - check the provider's pricing page before trusting these.
    "opus": Price(input=15.0, output=75.0, cache_read=1.5, cache_write_5m=18.75, cache_write_1h=30.0),
    "sonnet": Price(input=3.0, output=15.0, cache_read=0.3, cache_write_5m=3.75, cache_write_1h=6.0),
    "haiku": Price(input=1.0, output=5.0, cache_read=0.1, cache_write_5m=1.25, cache_write_1h=2.0),
}


class Pricing:
    """Resolve a model string to a :class:`Price`."""

    def __init__(self, prices: dict[str, Price] | None = None) -> None:
        self._prices: dict[str, Price] = dict(DEFAULT_PRICES if prices is None else prices)

    @property
    def entries(self) -> dict[str, Price]:
        """The configured price table."""
        return dict(self._prices)

    def price_for(self, model: str) -> Price | None:
        """Return the price for ``model`` or None when it is unknown."""
        needle = model.lower()
        for fragment, price in self._prices.items():
            if fragment.lower() in needle:
                return price
        return None

    def cost(self, model: str, usage: Usage) -> float | None:
        """Dollar cost of one request, or None when the model has no price."""
        price = self.price_for(model)
        if price is None:
            return None
        return (
            usage.input_tokens * price.input
            + usage.cache_read * price.cache_read
            + usage.cache_write_5m * price.cache_write_5m
            + usage.cache_write_1h * price.cache_write_1h
            + usage.output_tokens * price.output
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
                raise ValueError(f"{path}: unknown price fields for {fragment!r}: {sorted(unknown)}")
            base = prices.get(fragment)
            merged = {
                name: float(override.get(name, getattr(base, name) if base else 0.0))
                for name in valid
            }
            prices[fragment] = Price(**merged)
        return cls(prices)
