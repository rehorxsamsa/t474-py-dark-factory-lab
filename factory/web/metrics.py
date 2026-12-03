"""Collects `RunFacts` for the domain metrics from the database."""

from datetime import datetime
from decimal import Decimal

from core.agents import AgentOutcome, AgentRole
from core.git_hosting import CiStatus
from core.metrics import MEASURED_VARIANTS, RunFacts
from core.run_machine import RunState
from web.models import Run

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
