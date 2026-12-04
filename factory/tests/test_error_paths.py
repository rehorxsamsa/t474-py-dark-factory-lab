"""Error paths the happy-path tests do not reach: failing adapters, bad input, odd data."""

import httpx
import pytest
from django.test import Client, RequestFactory
from django.utils import timezone
from redis.exceptions import ConnectionError as RedisConnectionError

from core.agents import AgentOutcome, Usage
from core.diffs import PatchError, apply_patch, split_diff
from core.git_hosting import GitHostingError
from core.holdout import Scenario
from core.run_machine import RunState
from core.workspace import FakeWorkspace, RedCheck, WorkspaceError
from runners.roles import Audit, ProgrammerOutput, RoleOutput
from runners.sandbox_client import SandboxClient
from runners.validator import run_scenario
from tests.test_orchestrator import make_factory
from tests.test_repositories import make_ticket
from tests.test_runs_api import run_to_pull_request
from web import services, views
from web.context import factory_state
from web.models import AgentCall, Run, Step

# ---------------------------------------------------------------- dashboard and API


@pytest.mark.django_db
def test_dashboard_merge_shows_git_hosting_failure(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = run_to_pull_request()

    def broken(run_id: int) -> None:
        raise GitHostingError("Gitea neodpovídá")

    monkeypatch.setattr(services, "approve_merge", broken)

    response = client.post(f"/runs/{run_id}/merge")

    assert response.status_code == 409  # the run detail is shown again with the error
    assert "Git hosting selhal: Gitea neodpovídá" in response.content.decode()
    assert Run.objects.get(pk=run_id).state == "pr_open"


@pytest.mark.django_db
def test_api_merge_reports_git_hosting_failure_as_502(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = run_to_pull_request()

    def broken(run_id: int) -> None:
        raise GitHostingError("Gitea neodpovídá")

    monkeypatch.setattr(services, "approve_merge", broken)

    response = client.post(f"/api/runs/{run_id}/merge")

    assert response.status_code == 502
    assert "Gitea neodpovídá" in response.json()["detail"]


@pytest.mark.django_db
def test_dashboard_replay_of_stopped_factory_is_409(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stopped(ticket: object, runner: object) -> None:
        raise services.FactoryStoppedError

    monkeypatch.setattr(services, "replay_ticket", stopped)

    response = client.post(f"/tickets/{make_ticket().pk}/replay")

    assert response.status_code == 409
    assert "kill switch" in response.content.decode()


@pytest.mark.django_db
def test_ci_status_of_unreachable_gitea_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    run = Run(state="pr_open", pr_number=3, pr_url="http://gitea/pulls/3", pr_branch="fix/3")

    class Broken:
        def ci_status(self, pr: object) -> None:
            raise GitHostingError("down")

    monkeypatch.setattr(views, "build_git_hosting", lambda name: Broken())

    assert views.ci_status_of(run) == "unknown"
    assert views.ci_status_of(Run(state="pr_open", pr_number=1, pr_url="fake://pulls/1")) is None
    assert views.ci_status_of(Run(state="merged", pr_number=1, pr_url="http://x")) is None


def test_banner_hides_when_redis_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    def down() -> bool:
        raise RedisConnectionError("redis unreachable")

    monkeypatch.setattr(services, "factory_stopped", down)

    assert factory_state(RequestFactory().get("/")) == {"factory_stopped": False}


@pytest.mark.django_db
def test_model_labels_for_admin_and_logs() -> None:
    ticket = make_ticket()
    run = Run.objects.create(ticket=ticket, state="fixing", started_at=timezone.now())
    step = Step.objects.create(
        run=run,
        actor="programmer",
        attempt=1,
        state_before="fixing",
        state_after="reviewing",
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )
    call = AgentCall.objects.create(step=step, role="programmer", input_tokens=7, output_tokens=3)

    assert str(ticket) == f"#{ticket.pk} Záporná kvantita"
    assert str(run) == f"běh #{run.pk} (fixing)"
    assert str(step) == "programmer: fixing → reviewing"
    assert str(call) == "programmer (10 tokenů)"


# ---------------------------------------------------------------- sandbox client


def test_sandbox_client_remaining_calls() -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        match request.url.path:
            case "/workspaces/2/lint":
                return httpx.Response(200, json={"passed": False, "detail": "E501"})
            case "/workspaces/2/diff":
                return httpx.Response(200, json={"diff": "--- a/x\n"})
            case _:
                return httpx.Response(204)

    client = SandboxClient(
        httpx.Client(base_url="http://s", transport=httpx.MockTransport(handler))
    )

    lint = client.lint(2)
    assert (lint.passed, lint.detail) == (False, "E501")
    assert client.diff(2) == "--- a/x\n"
    client.discard(2)
    assert ("DELETE", "/workspaces/2") in seen


def test_sandbox_error_without_json_body_keeps_the_text() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(502, text="Bad Gateway"))
    client = SandboxClient(httpx.Client(base_url="http://s", transport=transport))

    with pytest.raises(WorkspaceError, match="502: Bad Gateway"):
        client.prepare(1)


# ---------------------------------------------------------------- orchestrator guard rails


class FailingAt(FakeWorkspace):
    """Works until the named operation, which raises WorkspaceError."""

    def __init__(self, operation: str) -> None:
        super().__init__()
        self._operation = operation

    def verify_red(self, run_id: int, test_file: str) -> RedCheck:
        if self._operation == "verify_red":
            raise WorkspaceError("sandbox down")
        return super().verify_red(run_id, test_file)

    def changed_files(self, run_id: int) -> tuple[str, ...]:
        if self._operation == "changed_files":
            raise WorkspaceError("sandbox down")
        return super().changed_files(run_id)


@pytest.mark.parametrize(
    ("operation", "note"),
    [
        ("verify_red", "Ověření reprodukčního testu selhalo"),
        ("changed_files", "Kontrola patche selhala"),
    ],
)
def test_workspace_failure_is_a_failed_attempt_not_a_crash(operation: str, note: str) -> None:
    factory = make_factory(workspace=FailingAt(operation))

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED  # attempts run out, never a pull request
    assert any(note in text for text in factory.notes())
    assert factory.git.pull_requests == []


def test_halt_leaves_a_finished_run_alone() -> None:
    factory = make_factory()
    run = factory.run_to_end()
    assert run.state is RunState.PR_OPEN

    assert factory.orchestrator.halt(run.id, "kill switch") == run


# ---------------------------------------------------------------- role outputs and validator

AUDIT = Audit(usage=Usage(), duration_ms=5, prompt="p", tools=("Read",), output="o")


def test_programmer_output_maps_status_to_outcome() -> None:
    ready = ProgrammerOutput(status="patch_ready", summary="opraveno").to_result(AUDIT)
    failed = ProgrammerOutput(status="failed", summary="nejde").to_result(AUDIT)

    assert ready.outcome is AgentOutcome.PATCH_READY and ready.summary == "opraveno"
    assert failed.outcome is AgentOutcome.FAILED
    assert ready.tools == ("Read",)


def test_base_role_output_is_abstract() -> None:
    with pytest.raises(NotImplementedError):
        RoleOutput().to_result(AUDIT)


def test_scenario_expecting_json_fails_on_html_answer() -> None:
    scenario = Scenario.model_validate(
        {
            "id": "json",
            "group": "api",
            "title": "Košík jako JSON",
            "steps": [
                {"method": "GET", "path": "/api/cart", "status": 200, "expect": {"total": 0}}
            ],
        }
    )
    shop = httpx.Client(
        base_url="http://shop",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text="<html>")),
    )

    result = run_scenario(shop, scenario)

    assert result.passed is False
    assert "odpověď není JSON" in result.detail


# ---------------------------------------------------------------- diffs


def test_split_diff_with_two_hunks_in_one_file() -> None:
    diff = (
        "diff --git a/f.py b/f.py\n--- a/f.py\n+++ b/f.py\n"
        "@@ -1 +1 @@\n-a\n+A\n@@ -3 +3 @@\n-c\n+C\n"
    )

    [patch] = split_diff(diff)

    assert len(patch.hunks) == 2
    assert apply_patch("a\nb\nc\n", patch) == "A\nb\nC\n"


@pytest.mark.parametrize(
    ("diff", "message"),
    [
        ("diff --git a/f.py b/f.py\nindex 1..2\n", "bez cesty"),
        ("diff --git a/f.py b/f.py\n--- a/f.py\n+++ b/f.py\n@@ nonsense @@\n x\n", "hlavička"),
        (
            "diff --git a/f.py b/f.py\n--- a/f.py\n+++ b/f.py\n"
            "@@ -2 +2 @@\n-b\n+B\n@@ -1 +1 @@\n-a\n+A\n",
            "překrývají",
        ),
        ("diff --git a/f.py b/f.py\n--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n?a\n", "Neznámý řádek"),
    ],
)
def test_broken_diffs_are_rejected(diff: str, message: str) -> None:
    with pytest.raises(PatchError, match=message):
        for patch in split_diff(diff):
            apply_patch("a\nb\n", patch)
