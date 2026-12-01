"""Token prices (USD per million tokens) and the cost of one response.

Source: Anthropic price list as of 2026-11. Cache writes (5 min TTL) cost
1.25× the input price; cache reads have their own price.
"""

from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)
CACHE_WRITE_MULTIPLIER = Decimal("1.25")


@dataclass(frozen=True, slots=True)
class Price:
    input: Decimal
    output: Decimal
    cache_read: Decimal


PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(Decimal("4"), Decimal("20"), Decimal("0.20")),
    "claude-opus-5": Price(Decimal("5"), Decimal("25"), Decimal("0.50")),
    "claude-opus-4-8": Price(Decimal("5"), Decimal("25"), Decimal("0.50")),
    "claude-sonnet-5-5": Price(Decimal("2"), Decimal("10"), Decimal("0.10")),
    "claude-sonnet-5": Price(Decimal("2"), Decimal("10"), Decimal("0.20")),
    "claude-haiku-5-5": Price(Decimal("0.10"), Decimal("0.50"), Decimal("0.01")),
    "claude-fable-5-2": Price(Decimal("8"), Decimal("40"), Decimal("0.20")),
}


@dataclass(frozen=True, slots=True)
class TokenCounts:
    input: int  # uncached input tokens
    cache_write: int
    cache_read: int
    output: int

    def __add__(self, other: "TokenCounts") -> "TokenCounts":
        return TokenCounts(
            self.input + other.input,
            self.cache_write + other.cache_write,
            self.cache_read + other.cache_read,
            self.output + other.output,
        )

    @property
    def total_input(self) -> int:
        return self.input + self.cache_write + self.cache_read


def price_for(model: str, default_model: str) -> Price:
    """Price of `model`; an unknown model (e.g. a new fallback) is priced as the default."""
    return PRICES.get(model) or PRICES.get(default_model) or PRICES["claude-opus-5-5"]


def cost_usd(tokens: TokenCounts, price: Price) -> Decimal:
    return (
        tokens.input * price.input
        + tokens.cache_write * price.input * CACHE_WRITE_MULTIPLIER
        + tokens.cache_read * price.cache_read
        + tokens.output * price.output
    ) / MILLION
