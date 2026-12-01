from decimal import Decimal

import pytest

from core.limits import LimitGuard, RunLimits, RunUsage

GUARD = LimitGuard(RunLimits(max_tokens=1000, max_seconds=60, max_cost_usd=Decimal("1.00")))


def usage(tokens: int = 0, cost: str = "0", seconds: float = 0) -> RunUsage:
    return RunUsage(tokens=tokens, cost_usd=Decimal(cost), elapsed_seconds=seconds)


def test_within_budget() -> None:
    assert GUARD.budget_violation(usage(1000, "1.00", 60)) is None


@pytest.mark.parametrize(
    ("over", "fragment"),
    [
        (usage(tokens=1001), "tokenů"),
        (usage(cost="1.01"), "ceny"),
        (usage(seconds=61), "časový"),
    ],
)
def test_budget_violations(over: RunUsage, fragment: str) -> None:
    reason = GUARD.budget_violation(over)

    assert reason is not None
    assert fragment in reason


def test_attempts_and_review_rounds() -> None:
    assert not GUARD.attempts_exhausted(2)
    assert GUARD.attempts_exhausted(3)
    assert not GUARD.review_rounds_exhausted(3)
    assert GUARD.review_rounds_exhausted(4)


@pytest.mark.parametrize(
    "kwargs",
    [{"max_attempts_per_step": 0}, {"max_tokens": 0}, {"max_cost_usd": Decimal("0")}],
)
def test_invalid_limits_are_rejected(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        RunLimits(**kwargs)  # type: ignore[arg-type]
