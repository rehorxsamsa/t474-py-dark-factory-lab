from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from core.git_hosting import CiStatus
from core.metrics import ALL, RunFacts, by_variant, compute, daily, outcomes
from core.run_machine import RunState

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def facts(
    state: RunState,
    *,
    variant: str = "api",
    minutes_to_pr: int | None = None,
    cost: str = "0.20",
    tokens: int = 1000,
    review_rounds: int = 0,
    reviewed: bool = False,
    holdout_first_pass: bool | None = None,
    post_merge_ci: CiStatus | None = None,
    started_at: datetime = T0,
) -> RunFacts:
    pr_opened_at = None
    if minutes_to_pr is not None:
        pr_opened_at = started_at + timedelta(minutes=minutes_to_pr)
    return RunFacts(
        variant=variant,
        state=state,
        started_at=started_at,
        pr_opened_at=pr_opened_at,
        tokens=tokens,
        cost_usd=Decimal(cost),
        review_rounds=review_rounds,
        reviewed=reviewed,
        holdout_first_pass=holdout_first_pass,
        post_merge_ci=post_merge_ci,
    )


def test_empty_input_has_nothing_to_measure() -> None:
    metrics = compute([])

    assert metrics.runs == 0
    assert metrics.autonomous_success is None
    assert metrics.pr_approval is None
    assert metrics.lead_time is None
    assert metrics.cost_per_merge is None
    assert metrics.holdout_pass_rate is None
    assert metrics.review_rounds is None
    assert metrics.regressions == 0
    assert metrics.total_cost == Decimal("0")


def test_autonomous_success_counts_only_finished_runs() -> None:
    metrics = compute(
        [
            facts(RunState.MERGED, minutes_to_pr=2),
            facts(RunState.PR_OPEN, minutes_to_pr=4),
            facts(RunState.ESCALATED),
            facts(RunState.REJECTED),
            facts(RunState.FIXING),  # still running: not part of the share
        ]
    )

    assert metrics.runs == 5
    assert metrics.finished == 4
    assert metrics.autonomous_success == 0.5
    assert metrics.escalated == 1
    assert metrics.rejected == 1


def test_pr_approval_and_lead_time() -> None:
    metrics = compute(
        [
            facts(RunState.MERGED, minutes_to_pr=2),
            facts(RunState.PR_OPEN, minutes_to_pr=4),
        ]
    )

    assert metrics.pull_requests == 2
    assert metrics.merged == 1
    assert metrics.pr_approval == 0.5
    assert metrics.lead_time == timedelta(minutes=3)


def test_cost_per_merge_includes_spend_of_failed_runs() -> None:
    metrics = compute(
        [
            facts(RunState.MERGED, minutes_to_pr=2, cost="0.20", tokens=1000),
            facts(RunState.ESCALATED, cost="0.30", tokens=3000),
        ]
    )

    assert metrics.total_cost == Decimal("0.50")
    assert metrics.cost_per_merge == Decimal("0.50")
    assert metrics.tokens_per_merge == 4000
    assert metrics.cost_per_pr == Decimal("0.50")


def test_holdout_pass_rate_counts_runs_that_reached_validation() -> None:
    metrics = compute(
        [
            facts(RunState.PR_OPEN, holdout_first_pass=True),
            facts(RunState.PR_OPEN, holdout_first_pass=False),
            facts(RunState.ESCALATED),  # never validated
        ]
    )

    assert metrics.holdout_pass_rate == 0.5


def test_regressions_are_merges_with_failed_ci_on_main() -> None:
    metrics = compute(
        [
            facts(RunState.MERGED, post_merge_ci=CiStatus.FAILURE),
            facts(RunState.MERGED, post_merge_ci=CiStatus.SUCCESS),
            facts(RunState.MERGED),  # CI not known yet
        ]
    )

    assert metrics.regressions == 1


def test_review_rounds_average_over_reviewed_runs() -> None:
    metrics = compute(
        [
            facts(RunState.PR_OPEN, reviewed=True, review_rounds=0),
            facts(RunState.PR_OPEN, reviewed=True, review_rounds=2),
            facts(RunState.ESCALATED),  # never reviewed
        ]
    )

    assert metrics.review_rounds == 1.0


def test_by_variant_splits_and_ignores_unmeasured_variants() -> None:
    runs = [
        facts(RunState.PR_OPEN, variant="api"),
        facts(RunState.ESCALATED, variant="sdk"),
        facts(RunState.PR_OPEN, variant="sdk"),
        facts(RunState.PR_OPEN, variant="fake"),
        facts(RunState.PR_OPEN, variant="replay"),
    ]

    result = by_variant(runs)

    assert result["api"].runs == 1
    assert result["sdk"].runs == 2
    assert result[ALL].runs == 3
    assert result["sdk"].autonomous_success == 0.5


def test_outcomes_count_states_per_variant() -> None:
    result = outcomes(
        [
            facts(RunState.PR_OPEN, variant="api"),
            facts(RunState.PR_OPEN, variant="api"),
            facts(RunState.ESCALATED, variant="sdk"),
            facts(RunState.MERGED, variant="fake"),
        ]
    )

    assert result["api"][RunState.PR_OPEN] == 2
    assert result["sdk"][RunState.ESCALATED] == 1
    assert RunState.MERGED not in result["api"]


def test_daily_groups_by_day_and_variant() -> None:
    next_day = T0 + timedelta(days=1)
    points = daily(
        [
            facts(RunState.PR_OPEN, variant="api", cost="0.10", tokens=10),
            facts(RunState.PR_OPEN, variant="api", cost="0.20", tokens=20),
            facts(RunState.PR_OPEN, variant="sdk", cost="0.30", tokens=30, started_at=next_day),
            facts(RunState.PR_OPEN, variant="fake", started_at=next_day),
        ]
    )

    assert [(p.day, p.variant, p.runs, p.tokens, p.cost_usd) for p in points] == [
        (date(2026, 12, 1), "api", 2, 30, Decimal("0.30")),
        (date(2026, 12, 2), "sdk", 1, 30, Decimal("0.30")),
    ]
