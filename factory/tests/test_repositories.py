from decimal import Decimal

import pytest

from core.agents import AgentOutcome, AgentResult, AgentRole
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting
from core.limits import LimitGuard, RunLimits
from core.orchestrator import Orchestrator
from core.run_machine import RunState
from core.runs import RunNotFoundError
from core.workspace import FakeWorkspace
from tests.support import FakeClock
from web.models import AgentCall, Run, Step, Ticket
from web.repositories import DjangoRunRepository

pytestmark = pytest.mark.django_db


def make_ticket(title: str = "Záporná kvantita") -> Ticket:
    return Ticket.objects.create(
        title=title,
        description="Košík přičte zápornou kvantitu.",
        steps_to_reproduce="Přidej Klávesnici s kvantitou -2.",
        expected_behavior="Kvantita musí být alespoň 1.",
    )


def make_orchestrator(runner: FakeAgentRunner | None = None) -> Orchestrator:
    return Orchestrator(
        runs=DjangoRunRepository(),
        runner=runner or FakeAgentRunner(),
        git=FakeGitHosting(),
        workspace=FakeWorkspace(),
        guard=LimitGuard(RunLimits()),
        clock=FakeClock(),
    )


def test_create_and_get_round_trip() -> None:
    ticket = make_ticket()
    repo = DjangoRunRepository()

    run = repo.create(ticket.pk, FakeClock().now(), "api")

    loaded = repo.get(run.id)
    assert loaded == run
    assert loaded.state is RunState.TRIAGE
    assert loaded.agent_runner == "api"
    assert loaded.ticket.title == "Záporná kvantita"
    ticket.refresh_from_db()
    assert ticket.status == "triage"


def test_get_unknown_run_raises() -> None:
    with pytest.raises(RunNotFoundError):
        DjangoRunRepository().get(999_999)


def test_full_run_is_persisted_with_audit() -> None:
    ticket = make_ticket()
    orchestrator = make_orchestrator(
        FakeAgentRunner(
            {
                AgentRole.REVIEWER: [
                    AgentResult(outcome=AgentOutcome.CHANGES_REQUESTED, feedback="kontrola ≤ 0")
                ]
            }
        )
    )

    run = orchestrator.start(ticket.pk)
    while run.state.needs_agent:
        run = orchestrator.advance(run.id)

    stored = Run.objects.get(pk=run.id)
    assert stored.state == "pr_open"
    assert stored.review_rounds == 1
    assert stored.pr_number == 1
    assert stored.tokens == 6 * 1200  # the scripted reviewer result carries no usage
    assert stored.cost_usd == Decimal("0.06")
    assert Step.objects.filter(run=stored).count() == 7
    assert AgentCall.objects.filter(step__run=stored).count() == 7
    call = AgentCall.objects.filter(step__run=stored, role="reviewer").first()
    assert call is not None
    assert call.result["feedback"] == "kontrola ≤ 0"
    ticket.refresh_from_db()
    assert ticket.status == "pr_open"

    merged = orchestrator.approve_merge(run.id)

    assert merged.state is RunState.MERGED
    last = Step.objects.filter(run=stored).last()
    assert last is not None and last.actor == "human"
    assert not AgentCall.objects.filter(step=last).exists()
    ticket.refresh_from_db()
    assert ticket.status == "merged"


def test_only_latest_run_updates_ticket_status() -> None:
    ticket = make_ticket()
    orchestrator = make_orchestrator()
    old = orchestrator.start(ticket.pk)
    orchestrator.start(ticket.pk)

    orchestrator.advance(old.id)

    ticket.refresh_from_db()
    assert ticket.status == "triage"
    assert Run.objects.get(pk=old.id).state == "reproducing"
