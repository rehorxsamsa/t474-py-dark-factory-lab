"""Business metrics of the factory (zadání, „Metriky a dashboard“), split by agent variant.

Pure functions over `RunFacts`: the Django layer only collects the facts. Only runs
with a real model (variant A `api`, variant B `sdk`) count; scripted (`fake`) and
recorded (`replay`) runs would distort cost and success rate.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from core.git_hosting import CiStatus
from core.run_machine import RunState

MEASURED_VARIANTS = ("api", "sdk")
ALL = "all"  # key of the combined metrics of every measured variant

_WITH_PR = frozenset({RunState.PR_OPEN, RunState.MERGED})


@dataclass(frozen=True, slots=True)
class RunFacts:
    """What the metrics need to know about one run."""

    variant: str
    state: RunState
    started_at: datetime
    pr_opened_at: datetime | None = None
    tokens: int = 0
    cost_usd: Decimal = Decimal("0")
    review_rounds: int = 0
    reviewed: bool = False  # the Reviewer looked at the run at least once
    holdout_first_pass: bool | None = None  # None: the run never reached validation
    post_merge_ci: CiStatus | None = None  # CI of `main` after the merge


@dataclass(frozen=True, slots=True)
class Metrics:
    """The seven metrics of the assignment; `None` where there is nothing to measure yet."""

    runs: int
    finished: int
    pull_requests: int
    merged: int
    rejected: int
    escalated: int
    autonomous_success: float | None  # share of finished runs that opened a PR
    pr_approval: float | None  # share of opened PRs merged by the human
    lead_time: timedelta | None  # mean run start → PR opened
    cost_per_merge: Decimal | None  # all spend of the variant / merged PRs
    tokens_per_merge: int | None
    cost_per_pr: Decimal | None  # all spend / opened PRs (useful before any merge)
    total_cost: Decimal
    total_tokens: int
    holdout_pass_rate: float | None  # first validation passed / runs validated
    regressions: int  # merged PRs after which CI on `main` failed
    review_rounds: float | None  # mean returns by the Reviewer per reviewed run


@dataclass(frozen=True, slots=True)
class DailyPoint:
    day: date
    variant: str
    runs: int
    tokens: int
    cost_usd: Decimal


def measured(facts: Iterable[RunFacts]) -> list[RunFacts]:
    return [f for f in facts if f.variant in MEASURED_VARIANTS]


def compute(facts: Sequence[RunFacts]) -> Metrics:
    finished = [f for f in facts if not f.state.needs_agent]
    with_pr = [f for f in facts if f.state in _WITH_PR]
    merged = [f for f in facts if f.state is RunState.MERGED]
    lead_times = [f.pr_opened_at - f.started_at for f in with_pr if f.pr_opened_at is not None]
    validated = [f for f in facts if f.holdout_first_pass is not None]
    reviewed = [f for f in facts if f.reviewed]
    first_passes = sum(bool(f.holdout_first_pass) for f in validated)
    rounds = sum(f.review_rounds for f in reviewed)
    total_cost = sum((f.cost_usd for f in facts), Decimal("0"))
    total_tokens = sum(f.tokens for f in facts)
    return Metrics(
        runs=len(facts),
        finished=len(finished),
        pull_requests=len(with_pr),
        merged=len(merged),
        rejected=sum(f.state is RunState.REJECTED for f in facts),
        escalated=sum(f.state is RunState.ESCALATED for f in facts),
        autonomous_success=_share(len(with_pr), len(finished)),
        pr_approval=_share(len(merged), len(with_pr)),
        lead_time=_mean_duration(lead_times),
        cost_per_merge=_per(total_cost, len(merged)),
        tokens_per_merge=total_tokens // len(merged) if merged else None,
        cost_per_pr=_per(total_cost, len(with_pr)),
        total_cost=total_cost,
        total_tokens=total_tokens,
        holdout_pass_rate=_share(first_passes, len(validated)),
        regressions=sum(f.post_merge_ci is CiStatus.FAILURE for f in merged),
        review_rounds=rounds / len(reviewed) if reviewed else None,
    )


def by_variant(facts: Iterable[RunFacts]) -> dict[str, Metrics]:
    """Metrics of variant A, variant B and both together (key `ALL`)."""
    runs = measured(facts)
    result = {v: compute([f for f in runs if f.variant == v]) for v in MEASURED_VARIANTS}
    result[ALL] = compute(runs)
    return result


def outcomes(facts: Iterable[RunFacts]) -> dict[str, Counter[RunState]]:
    """How the runs of each measured variant ended (or where they are now)."""
    result: dict[str, Counter[RunState]] = {v: Counter() for v in MEASURED_VARIANTS}
    for f in measured(facts):
        result[f.variant][f.state] += 1
    return result


def daily(facts: Iterable[RunFacts]) -> list[DailyPoint]:
    """Runs, tokens and cost per day and variant, ordered by day."""
    runs: Counter[tuple[date, str]] = Counter()
    tokens: Counter[tuple[date, str]] = Counter()
    cost: dict[tuple[date, str], Decimal] = {}
    for f in measured(facts):
        key = (f.started_at.date(), f.variant)
        runs[key] += 1
        tokens[key] += f.tokens
        cost[key] = cost.get(key, Decimal("0")) + f.cost_usd
    return [
        DailyPoint(
            day=day,
            variant=variant,
            runs=runs[(day, variant)],
            tokens=tokens[(day, variant)],
            cost_usd=cost[(day, variant)],
        )
        for day, variant in sorted(runs)
    ]


def _share(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def _per(total: Decimal, count: int) -> Decimal | None:
    return total / count if count else None


def _mean_duration(values: Sequence[timedelta]) -> timedelta | None:
    if not values:
        return None
    return sum(values, timedelta()) / len(values)
