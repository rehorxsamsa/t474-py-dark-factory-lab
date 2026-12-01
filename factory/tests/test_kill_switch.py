import json

import pytest
from django.test import Client

from core.agents import AgentResult, AgentRole, RunContext
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting
from core.limits import LimitGuard, RunLimits
from core.orchestrator import Orchestrator
from core.run_machine import RunState
from core.workspace import FakeWorkspace
from tasks import runs as tasks_runs
from tasks.runs import STOPPED, advance_run
from tests.support import FakeClock, InMemoryRunRepository
from tests.test_repositories import make_ticket
from tests.test_runs_api import run_to_pull_request
from web.container import build_orchestrator, build_stop_switch
from web.models import Run

pytestmark = pytest.mark.django_db


@pytest.fixture
def no_celery_control(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def purge() -> int:
        calls.append("purge")
        return 3

    def revoke() -> int:
        calls.append("revoke")
        return 1

    monkeypatch.setattr(tasks_runs, "purge_queue", purge)
    monkeypatch.setattr(tasks_runs, "revoke_running_steps", revoke)
    return calls


def test_kill_switch_halts_working_runs_but_keeps_open_prs(
    client: Client, no_celery_control: list[str]
) -> None:
    working = build_orchestrator("fake").start(make_ticket("a").pk, "fake")
    open_pr = run_to_pull_request()

    body = client.post("/api/kill-switch").json()

    assert body == {"stopped": True, "halted_runs": 1, "purged_tasks": 3, "revoked_tasks": 1}
    assert no_celery_control == ["purge", "revoke"]
    halted = Run.objects.get(pk=working.id)
    assert halted.state == "escalated" and "kill switch" in halted.end_reason
    last_step = halted.steps.last()
    assert last_step is not None and last_step.actor == "kill-switch"
    assert Run.objects.get(pk=open_pr).state == "pr_open"
    assert client.get("/api/kill-switch").json()["stopped"] is True


def test_stopped_factory_refuses_new_runs(client: Client, no_celery_control: list[str]) -> None:
    ticket = make_ticket()
    client.post("/api/kill-switch")
    payload = {
        "title": "t",
        "description": "d",
        "steps_to_reproduce": "s",
        "expected_behavior": "e",
    }

    created = client.post("/api/tickets", data=json.dumps(payload), content_type="application/json")
    replay = client.post(f"/api/tickets/{ticket.pk}/runs")
    form = client.post("/tickets/new", payload)

    assert created.status_code == replay.status_code == form.status_code == 409
    assert "kill switch" in created.json()["detail"]
    assert not Run.objects.filter(ticket=ticket).exists()


def test_release_lets_the_factory_work_again(client: Client, no_celery_control: list[str]) -> None:
    ticket = make_ticket()
    client.post("/api/kill-switch")

    assert client.post("/api/kill-switch/release").json()["stopped"] is False
    assert client.post(f"/api/tickets/{ticket.pk}/runs").status_code == 201


def test_task_does_nothing_while_stopped() -> None:
    run = build_orchestrator("fake").start(make_ticket().pk, "fake")
    build_stop_switch().stop()

    assert advance_run.run(run.id) == STOPPED
    assert Run.objects.get(pk=run.id).state == "triage"


def test_dashboard_buttons_and_banner(client: Client, no_celery_control: list[str]) -> None:
    assert "Zastavit továrnu" in client.get("/").content.decode()

    assert client.post("/kill-switch").status_code == 302
    page = client.get("/").content.decode()
    assert "Továrna je zastavená" in page and "Zastavit továrnu" not in page

    client.post("/kill-switch/release")
    assert "Továrna je zastavená" not in client.get("/").content.decode()


class FlagSwitch:
    def __init__(self) -> None:
        self.stopped = False

    def is_stopped(self) -> bool:
        return self.stopped


def test_result_of_an_agent_call_interrupted_by_the_kill_switch_is_discarded() -> None:
    switch = FlagSwitch()

    class StopsDuringCall(FakeAgentRunner):
        def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
            switch.stopped = True  # a human presses the button while the model is thinking
            return super().run(role, ctx)

    runs = InMemoryRunRepository()
    orchestrator = Orchestrator(
        runs=runs,
        runner=StopsDuringCall(),
        git=FakeGitHosting(),
        workspace=FakeWorkspace(),
        guard=LimitGuard(RunLimits()),
        clock=FakeClock(),
        stop_switch=switch,
    )
    run = orchestrator.start(ticket_id=1)

    after = orchestrator.advance(run.id)

    assert after.state is RunState.TRIAGE
    assert runs.steps[run.id] == []
