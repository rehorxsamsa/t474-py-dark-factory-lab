"""Pydantic v2 schemas of the REST API and their builders from Django models."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

from core.metrics import Metrics
from core.run_machine import RunState
from core.tickets import TicketStatus
from web.metrics import MetricsReport
from web.models import AgentCall, Run, Step, Ticket

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TicketIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: NonEmptyText
    steps_to_reproduce: NonEmptyText
    expected_behavior: NonEmptyText


class TicketOut(BaseModel):
    id: int
    title: str
    description: str
    steps_to_reproduce: str
    expected_behavior: str
    status: TicketStatus
    created_at: datetime
    latest_run_id: int | None


class RunOut(BaseModel):
    id: int
    ticket_id: int
    ticket_title: str
    state: RunState
    agent_runner: str
    spec: str
    test_file: str
    failed_attempts: int
    review_rounds: int
    holdout_failures: int
    tokens: int
    cost_usd: Decimal
    pr_number: int | None
    pr_url: str
    end_reason: str
    started_at: datetime
    finished_at: datetime | None


class AgentCallOut(BaseModel):
    role: str
    prompt: str
    tools: list[str]
    output: str
    summary: str
    result: dict[str, Any]
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    duration_ms: int


class StepOut(BaseModel):
    id: int
    role: str
    actor: str
    attempt: int
    state_before: str
    state_after: str
    outcome: str
    note: str
    started_at: datetime
    finished_at: datetime
    agent_call: AgentCallOut | None


class RunDetailOut(RunOut):
    steps: list[StepOut]


class CheckOut(BaseModel):
    name: str
    ok: bool
    detail: str


class HealthOut(BaseModel):
    ok: bool
    checks: list[CheckOut]


class ErrorOut(BaseModel):
    detail: str


# --- builders ------------------------------------------------------------------


def ticket_out(ticket: Ticket) -> TicketOut:
    latest = ticket.runs.order_by("-id").values_list("id", flat=True).first()
    return TicketOut(
        id=ticket.pk,
        title=ticket.title,
        description=ticket.description,
        steps_to_reproduce=ticket.steps_to_reproduce,
        expected_behavior=ticket.expected_behavior,
        status=TicketStatus(ticket.status),
        created_at=ticket.created_at,
        latest_run_id=latest,
    )


def _run_fields(run: Run) -> dict[str, Any]:
    return {
        "id": run.pk,
        "ticket_id": run.ticket_id,
        "ticket_title": run.ticket.title,
        "state": RunState(run.state),
        "agent_runner": run.agent_runner,
        "spec": run.spec,
        "test_file": run.test_file,
        "failed_attempts": run.failed_attempts,
        "review_rounds": run.review_rounds,
        "holdout_failures": run.holdout_failures,
        "tokens": run.tokens,
        "cost_usd": run.cost_usd,
        "pr_number": run.pr_number,
        "pr_url": run.pr_url,
        "end_reason": run.end_reason,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


def run_out(run: Run) -> RunOut:
    return RunOut(**_run_fields(run))


def _agent_call_out(call: AgentCall) -> AgentCallOut:
    return AgentCallOut(
        role=call.role,
        prompt=call.prompt,
        tools=list(call.tools),
        output=call.output,
        summary=call.summary,
        result=dict(call.result),
        input_tokens=call.input_tokens,
        output_tokens=call.output_tokens,
        cost_usd=call.cost_usd,
        duration_ms=call.duration_ms,
    )


def _step_out(step: Step, calls: dict[int, AgentCall]) -> StepOut:
    call = calls.get(step.pk)
    return StepOut(
        id=step.pk,
        role=step.role,
        actor=step.actor,
        attempt=step.attempt,
        state_before=step.state_before,
        state_after=step.state_after,
        outcome=step.outcome,
        note=step.note,
        started_at=step.started_at,
        finished_at=step.finished_at,
        agent_call=_agent_call_out(call) if call else None,
    )


def run_detail_out(run: Run) -> RunDetailOut:
    steps = list(run.steps.all())
    calls = {call.step_id: call for call in AgentCall.objects.filter(step__run=run)}
    return RunDetailOut(**_run_fields(run), steps=[_step_out(s, calls) for s in steps])


class KillSwitchOut(BaseModel):
    stopped: bool
    halted_runs: int = 0
    purged_tasks: int = 0
    revoked_tasks: int = 0


class VariantMetricsOut(BaseModel):
    """The seven metrics of one variant; `null` where there is nothing to measure yet."""

    runs: int
    finished: int
    pull_requests: int
    merged: int
    rejected: int
    escalated: int
    autonomous_success: float | None
    pr_approval: float | None
    lead_time_seconds: float | None
    cost_per_merge_usd: float | None
    tokens_per_merge: int | None
    cost_per_pr_usd: float | None
    total_cost_usd: float
    total_tokens: int
    holdout_pass_rate: float | None
    regressions: int
    review_rounds: float | None


class DailyPointOut(BaseModel):
    day: date
    variant: str
    runs: int
    tokens: int
    cost_usd: float


class RoleModelOut(BaseModel):
    variant: str
    role: str
    model: str
    calls: int
    succeeded: int
    tokens: int
    cost_usd: float
    avg_cost_usd: float
    avg_duration_ms: int


class MetricsOut(BaseModel):
    period: str
    variants: dict[str, VariantMetricsOut]
    outcomes: dict[str, dict[str, int]]
    daily: list[DailyPointOut]
    role_models: list[RoleModelOut]


def _float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def variant_metrics_out(m: Metrics) -> VariantMetricsOut:
    return VariantMetricsOut(
        runs=m.runs,
        finished=m.finished,
        pull_requests=m.pull_requests,
        merged=m.merged,
        rejected=m.rejected,
        escalated=m.escalated,
        autonomous_success=m.autonomous_success,
        pr_approval=m.pr_approval,
        lead_time_seconds=m.lead_time.total_seconds() if m.lead_time else None,
        cost_per_merge_usd=_float(m.cost_per_merge),
        tokens_per_merge=m.tokens_per_merge,
        cost_per_pr_usd=_float(m.cost_per_pr),
        total_cost_usd=float(m.total_cost),
        total_tokens=m.total_tokens,
        holdout_pass_rate=m.holdout_pass_rate,
        regressions=m.regressions,
        review_rounds=m.review_rounds,
    )


def metrics_out(report: MetricsReport) -> MetricsOut:
    return MetricsOut(
        period=report.period,
        variants={k: variant_metrics_out(m) for k, m in report.metrics.items()},
        outcomes={
            variant: {state.value: n for state, n in counts.items()}
            for variant, counts in report.outcomes.items()
        },
        daily=[
            DailyPointOut(
                day=p.day,
                variant=p.variant,
                runs=p.runs,
                tokens=p.tokens,
                cost_usd=float(p.cost_usd),
            )
            for p in report.daily
        ],
        role_models=[
            RoleModelOut(
                variant=u.variant,
                role=u.role,
                model=u.model,
                calls=u.calls,
                succeeded=u.succeeded,
                tokens=u.tokens,
                cost_usd=float(u.cost_usd),
                avg_cost_usd=float(u.avg_cost_usd),
                avg_duration_ms=u.avg_duration_ms,
            )
            for u in report.role_models
        ],
    )
