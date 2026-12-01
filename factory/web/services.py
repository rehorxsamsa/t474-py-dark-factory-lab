"""Application services shared by the REST API and the server-rendered dashboard."""

from dataclasses import dataclass

from django.db import transaction

from core.run_machine import RunState
from core.runs import RunSnapshot
from tasks.runs import dispatch_run
from web.container import build_orchestrator
from web.models import Run, Ticket


class ActiveRunError(Exception):
    """The ticket already has a run the factory is still working on."""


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
        run = _start(ticket)
    ticket.refresh_from_db()
    return ticket, run


def replay_ticket(ticket: Ticket) -> RunSnapshot:
    """Start another run of the same ticket (zadání, funkční požadavek 10)."""
    with transaction.atomic():
        working = [s.value for s in RunState if s.needs_agent]
        if Run.objects.filter(ticket=ticket, state__in=working).exists():
            raise ActiveRunError(ticket.pk)
        return _start(ticket)


def approve_merge(run_id: int) -> RunSnapshot:
    """Human gate – raises `InvalidTransitionError` unless the run is in `pr_open`."""
    return build_orchestrator().approve_merge(run_id)


def _start(ticket: Ticket) -> RunSnapshot:
    run = build_orchestrator().start(ticket.pk)
    dispatch_run(run.id)
    return run
