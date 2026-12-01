"""Application services shared by the REST API and the server-rendered dashboard."""

from dataclasses import dataclass

from django.conf import settings
from django.db import transaction

from core.run_machine import RunState
from core.runs import RunSnapshot
from tasks.runs import dispatch_run
from web.container import AVAILABLE_RUNNERS, build_orchestrator, orchestrator_for_run
from web.models import Run, Ticket


class ActiveRunError(Exception):
    """The ticket already has a run the factory is still working on."""


class UnknownRunnerError(ValueError):
    """The requested agent variant does not exist or is not available yet."""


@dataclass(frozen=True, slots=True)
class TicketInput:
    title: str
    description: str
    steps_to_reproduce: str
    expected_behavior: str


def submit_ticket(data: TicketInput) -> tuple[Ticket, RunSnapshot]:
    """Store a new ticket (status `new`) and immediately start its first run."""
    with transaction.atomic():
        ticket = Ticket.objects.create(
            title=data.title,
            description=data.description,
            steps_to_reproduce=data.steps_to_reproduce,
            expected_behavior=data.expected_behavior,
        )
        run = _start(ticket, settings.AGENT_RUNNER)
    ticket.refresh_from_db()
    return ticket, run


def replay_ticket(ticket: Ticket, agent_runner: str | None = None) -> RunSnapshot:
    """Start another run of the same ticket (FR10), optionally with another variant (A/B)."""
    variant = agent_runner or settings.AGENT_RUNNER
    if variant not in AVAILABLE_RUNNERS:
        raise UnknownRunnerError(variant)
    with transaction.atomic():
        working = [s.value for s in RunState if s.needs_agent]
        if Run.objects.filter(ticket=ticket, state__in=working).exists():
            raise ActiveRunError(ticket.pk)
        return _start(ticket, variant)


def approve_merge(run_id: int) -> RunSnapshot:
    """Human gate – raises `InvalidTransitionError` unless the run is in `pr_open`."""
    return orchestrator_for_run(run_id).approve_merge(run_id)


def _start(ticket: Ticket, agent_runner: str) -> RunSnapshot:
    run = build_orchestrator(agent_runner).start(ticket.pk, agent_runner)
    dispatch_run(run.id)
    return run
