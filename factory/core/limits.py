"""Limits of a run: attempts per step, review rounds and the token/time/cost budget."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class RunLimits:
    max_attempts_per_step: int = 3
    max_review_rounds: int = 3
    max_tokens: int = 500_000
    max_seconds: int = 1800
    max_cost_usd: Decimal = Decimal("5.00")

    def __post_init__(self) -> None:
        for name in ("max_attempts_per_step", "max_review_rounds", "max_tokens", "max_seconds"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be at least 1")
        if self.max_cost_usd <= 0:
            raise ValueError("max_cost_usd must be positive")


@dataclass(frozen=True, slots=True)
class RunUsage:
    tokens: int
    cost_usd: Decimal
    elapsed_seconds: float


class LimitGuard:
    """Decides whether a run may continue; returns a Czech reason when it may not."""

    def __init__(self, limits: RunLimits) -> None:
        self._limits = limits

    @property
    def limits(self) -> RunLimits:
        return self._limits

    def budget_violation(self, usage: RunUsage) -> str | None:
        limits = self._limits
        if usage.tokens > limits.max_tokens:
            return f"Překročen limit tokenů ({usage.tokens} > {limits.max_tokens})."
        if usage.cost_usd > limits.max_cost_usd:
            return f"Překročen limit ceny ({usage.cost_usd} USD > {limits.max_cost_usd} USD)."
        if usage.elapsed_seconds > limits.max_seconds:
            elapsed = f"{usage.elapsed_seconds:.0f} s"
            return f"Překročen časový limit ({elapsed} > {limits.max_seconds} s)."
        return None

    def attempts_exhausted(self, failed_attempts: int) -> bool:
        return failed_attempts >= self._limits.max_attempts_per_step

    def review_rounds_exhausted(self, review_rounds: int) -> bool:
        return review_rounds > self._limits.max_review_rounds
