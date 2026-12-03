"""Django implementation of the domain `RunRepository` port."""

from datetime import datetime
from decimal import Decimal

from django.db import transaction

from core.agents import AgentRole, TicketData
from core.git_hosting import PullRequest
from core.run_machine import RunState
from core.runs import RunNotFoundError, RunSnapshot, StepRecord
from web.models import AgentCall, Run, Step, Ticket


def ticket_data(ticket: Ticket) -> TicketData:
    return TicketData(
        title=ticket.title,
        description=ticket.description,
        steps_to_reproduce=ticket.steps_to_reproduce,
        expected_behavior=ticket.expected_behavior,
    )


def to_snapshot(run: Run) -> RunSnapshot:
    pull_request = None
    if run.pr_number is not None:
        pull_request = PullRequest(number=run.pr_number, url=run.pr_url, branch=run.pr_branch)
    return RunSnapshot(
        id=run.pk,
        ticket_id=run.ticket_id,
        ticket=ticket_data(run.ticket),
        state=RunState(run.state),
        started_at=run.started_at,
        agent_runner=run.agent_runner,
        spec=run.spec,
        test_file=run.test_file,
        diff=run.diff,
        feedback=run.feedback,
        failed_attempts=run.failed_attempts,
        review_rounds=run.review_rounds,
        holdout_failures=run.holdout_failures,
        tokens=run.tokens,
        cost_usd=Decimal(run.cost_usd),
        pull_request=pull_request,
        end_reason=run.end_reason,
        finished_at=run.finished_at,
    )


class DjangoRunRepository:
    """Stores runs, steps and agent calls; mirrors the run state onto its ticket."""

    def create(self, ticket_id: int, started_at: datetime, agent_runner: str) -> RunSnapshot:
        with transaction.atomic():
            ticket = Ticket.objects.select_for_update().get(pk=ticket_id)
            run = Run.objects.create(
                ticket=ticket,
                state=RunState.TRIAGE,
                started_at=started_at,
                agent_runner=agent_runner,
            )
            ticket.status = RunState.TRIAGE.value
            ticket.save(update_fields=["status"])
        return to_snapshot(run)

    def get(self, run_id: int) -> RunSnapshot:
        run = Run.objects.select_related("ticket").filter(pk=run_id).first()
        if run is None:
            raise RunNotFoundError(run_id)
        return to_snapshot(run)

    def save(self, run: RunSnapshot) -> None:
        pr = run.pull_request
        with transaction.atomic():
            Run.objects.filter(pk=run.id).update(
                state=run.state.value,
                spec=run.spec,
                test_file=run.test_file,
                diff=run.diff,
                feedback=run.feedback,
                failed_attempts=run.failed_attempts,
                review_rounds=run.review_rounds,
                holdout_failures=run.holdout_failures,
                tokens=run.tokens,
                cost_usd=run.cost_usd,
                pr_number=pr.number if pr else None,
                pr_url=pr.url if pr else "",
                pr_branch=pr.branch if pr else "",
                end_reason=run.end_reason,
                finished_at=run.finished_at,
            )
            latest = Run.objects.filter(ticket_id=run.ticket_id).order_by("-id").first()
            if latest is not None and latest.pk == run.id:
                Ticket.objects.filter(pk=run.ticket_id).update(status=run.state.value)

    def agent_calls_of(self, run_id: int, role: AgentRole) -> int:
        """How many times `role` was already called in the run (the replay cursor)."""
        return AgentCall.objects.filter(step__run_id=run_id, role=role.value).count()

    def add_step(self, run_id: int, step: StepRecord) -> None:
        with transaction.atomic():
            record = Step.objects.create(
                run_id=run_id,
                role=step.role.value if step.role else "",
                actor=step.actor,
                attempt=step.attempt,
                state_before=step.state_before.value,
                state_after=step.state_after.value,
                outcome=step.outcome,
                note=step.note,
                started_at=step.started_at,
                finished_at=step.finished_at,
            )
            result = step.result
            if result is not None and step.role is not None:
                AgentCall.objects.create(
                    step=record,
                    role=step.role.value,
                    prompt=result.prompt,
                    tools=list(result.tools),
                    output=result.output,
                    summary=result.summary,
                    result=result.model_dump(
                        mode="json", exclude={"prompt", "output", "tools", "usage", "model"}
                    ),
                    input_tokens=result.usage.input_tokens,
                    output_tokens=result.usage.output_tokens,
                    cost_usd=result.usage.cost_usd,
                    duration_ms=result.duration_ms,
                    model=result.model,
                )
