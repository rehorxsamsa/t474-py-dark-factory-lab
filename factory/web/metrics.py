"""Collects `RunFacts` for the domain metrics from the database."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from core.agents import AgentOutcome, AgentRole
from core.git_hosting import CiStatus
from core.metrics import (
    ALL,
    MEASURED_VARIANTS,
    DailyPoint,
    Metrics,
    RunFacts,
    by_variant,
    daily,
    outcomes,
)
from core.run_machine import RunState
from web.models import AgentCall, Run

_HOLDOUT_VERDICTS = (AgentOutcome.PASSED.value, AgentOutcome.SCENARIO_FAILED.value)


def collect_facts(since: datetime | None = None) -> list[RunFacts]:
    """Facts of every run with a real model (variants A and B), optionally from `since`."""
    runs = Run.objects.filter(agent_runner__in=MEASURED_VARIANTS).prefetch_related("steps")
    if since is not None:
        runs = runs.filter(started_at__gte=since)
    return [run_facts(run) for run in runs.order_by("started_at", "id")]


def run_facts(run: Run) -> RunFacts:
    steps = list(run.steps.all())  # ordered by id, i.e. in the order they happened
    pr_opened_at = next(
        (s.finished_at for s in steps if s.state_after == RunState.PR_OPEN.value), None
    )
    verdicts = [
        s.outcome
        for s in steps
        if s.role == AgentRole.VALIDATOR.value and s.outcome in _HOLDOUT_VERDICTS
    ]
    return RunFacts(
        variant=run.agent_runner,
        state=RunState(run.state),
        started_at=run.started_at,
        pr_opened_at=pr_opened_at,
        tokens=run.tokens,
        cost_usd=Decimal(run.cost_usd),
        review_rounds=run.review_rounds,
        reviewed=any(s.role == AgentRole.REVIEWER.value for s in steps),
        holdout_first_pass=(verdicts[0] == AgentOutcome.PASSED.value) if verdicts else None,
        post_merge_ci=CiStatus(run.post_merge_ci) if run.post_merge_ci else None,
    )


PERIODS = {"7d": timedelta(days=7), "30d": timedelta(days=30), "all": None}
DEFAULT_PERIOD = "30d"
VARIANT_LABELS = {"api": "A – Messages API", "sdk": "B – Agent SDK", ALL: "Celkem"}


class UnknownPeriodError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class MetricsReport:
    period: str
    metrics: dict[str, Metrics]
    outcomes: dict[str, Counter[RunState]]
    daily: list[DailyPoint]
    role_models: list["RoleModelUsage"]


@dataclass(frozen=True, slots=True)
class RoleModelUsage:
    """Agent calls of one role on one model (D105): what a cheaper model would save."""

    variant: str
    role: str
    model: str
    calls: int
    succeeded: int
    tokens: int
    cost_usd: Decimal
    avg_duration_ms: int

    @property
    def avg_cost_usd(self) -> Decimal:
        return (
            (self.cost_usd / self.calls).quantize(Decimal("0.0001")) if self.calls else Decimal(0)
        )


AGENT_ROLES = (
    AgentRole.TRIAGE.value,
    AgentRole.REPRODUCER.value,
    AgentRole.PROGRAMMER.value,
    AgentRole.REVIEWER.value,
)


def role_model_usage(since: datetime | None = None) -> list[RoleModelUsage]:
    calls = AgentCall.objects.filter(
        step__run__agent_runner__in=MEASURED_VARIANTS, role__in=AGENT_ROLES
    )
    if since is not None:
        calls = calls.filter(step__run__started_at__gte=since)
    rows = (
        calls.values("step__run__agent_runner", "role", "model")
        .annotate(
            calls=Count("id"),
            succeeded=Count("id", filter=~Q(step__outcome=AgentOutcome.FAILED.value)),
            input_tokens=Sum("input_tokens"),
            output_tokens=Sum("output_tokens"),
            cost=Sum("cost_usd"),
            duration=Avg("duration_ms"),
        )
        .order_by("step__run__agent_runner", "role", "model")
    )
    order = {role: n for n, role in enumerate(AGENT_ROLES)}
    usage = [
        RoleModelUsage(
            variant=row["step__run__agent_runner"],
            role=row["role"],
            model=row["model"],
            calls=row["calls"],
            succeeded=row["succeeded"],
            tokens=(row["input_tokens"] or 0) + (row["output_tokens"] or 0),
            cost_usd=row["cost"] or Decimal(0),
            avg_duration_ms=int(row["duration"] or 0),
        )
        for row in rows
    ]
    return sorted(usage, key=lambda u: (u.variant, order[u.role], u.model))


def metrics_report(period: str = DEFAULT_PERIOD, now: datetime | None = None) -> MetricsReport:
    if period not in PERIODS:
        raise UnknownPeriodError(period)
    length = PERIODS[period]
    since = None if length is None else (now or timezone.now()) - length
    facts = collect_facts(since)
    return MetricsReport(
        period=period,
        metrics=by_variant(facts),
        outcomes=outcomes(facts),
        daily=daily(facts),
        role_models=role_model_usage(since),
    )
