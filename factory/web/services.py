"""Application services shared by the REST API and the server-rendered dashboard."""

from dataclasses import dataclass

from django.conf import settings
from django.db import transaction

from core.git_hosting import CiStatus
from core.run_machine import RunState
from core.runs import RunSnapshot
from tasks import runs as tasks_runs
from tasks.runs import dispatch_run
from web.container import (
    AVAILABLE_RUNNERS,
    build_git_hosting,
    build_orchestrator,
    build_stop_switch,
    orchestrator_for_run,
)
from web.models import Run, Ticket

MAIN_BRANCH = "main"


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
    _ensure_running()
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
    _ensure_running()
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
    run = orchestrator_for_run(run_id).approve_merge(run_id)
    tasks_runs.dispatch_post_merge_ci(run_id)
    return run


def record_post_merge_ci(run_id: int) -> CiStatus:
    """Store the CI state of `main` after the run's merge (the regression metric)."""
    run = Run.objects.get(pk=run_id)
    if run.state != RunState.MERGED.value or not run.pr_url:
        return CiStatus.SUCCESS  # nothing was merged: nothing to wait for
    hosting = "fake" if run.pr_url.startswith("fake://") else "gitea"
    status = build_git_hosting(hosting).branch_ci_status(MAIN_BRANCH)
    if status is not CiStatus.PENDING:
        Run.objects.filter(pk=run_id).update(post_merge_ci=status.value)
    return status


def _start(ticket: Ticket, agent_runner: str) -> RunSnapshot:
    run = build_orchestrator(agent_runner).start(ticket.pk, agent_runner)
    dispatch_run(run.id)
    return run


class FactoryStoppedError(Exception):
    """The kill switch is on: no new run may start until a human releases it."""


@dataclass(frozen=True, slots=True)
class KillReport:
    halted_runs: int
    purged_tasks: int
    revoked_tasks: int


KILL_REASON = "Zastaveno člověkem (kill switch)."


def kill_switch() -> KillReport:
    """Stop the whole factory: flag first, then empty the queue, stop running steps and
    end every run still being worked on (open pull requests stay for the human gate)."""
    build_stop_switch().stop()
    purged = tasks_runs.purge_queue()
    revoked = tasks_runs.revoke_running_steps()
    orchestrator = build_orchestrator("fake")  # halting needs no agents
    working = [s.value for s in RunState if s.needs_agent]
    halted = 0
    for run_id in Run.objects.filter(state__in=working).values_list("id", flat=True):
        orchestrator.halt(run_id, KILL_REASON)
        halted += 1
    return KillReport(halted_runs=halted, purged_tasks=purged, revoked_tasks=revoked)


def release_kill_switch() -> None:
    build_stop_switch().release()


def factory_stopped() -> bool:
    return build_stop_switch().is_stopped()


def _ensure_running() -> None:
    if factory_stopped():
        raise FactoryStoppedError
