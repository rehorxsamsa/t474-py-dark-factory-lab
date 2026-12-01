import pytest
from django.test import Client
from pytest_django.fixtures import Settings

from core.git_hosting import FakeGitHosting, GitHosting
from tests.test_repositories import make_ticket
from web import container
from web.container import build_orchestrator
from web.models import Run

pytestmark = pytest.mark.django_db


def run_to_pull_request() -> int:
    orchestrator = build_orchestrator()
    run = orchestrator.start(make_ticket().pk)
    while run.state.needs_agent:
        run = orchestrator.advance(run.id)
    return run.id


def test_run_detail_contains_timeline_and_audit(client: Client) -> None:
    run_id = run_to_pull_request()

    body = client.get(f"/api/runs/{run_id}").json()

    assert body["state"] == "pr_open"
    assert body["pr_number"] == 1
    assert [s["state_after"] for s in body["steps"]] == [
        "reproducing",
        "fixing",
        "reviewing",
        "validating",
        "pr_open",
    ]
    call = body["steps"][0]["agent_call"]
    assert call["role"] == "triage"
    assert call["input_tokens"] + call["output_tokens"] == 1200
    assert call["result"]["outcome"] == "spec_ready"


def test_list_runs(client: Client) -> None:
    run_id = run_to_pull_request()

    runs = client.get("/api/runs").json()

    assert [r["id"] for r in runs] == [run_id]
    assert runs[0]["ticket_title"] == "Záporná kvantita"


def test_unknown_run_is_404(client: Client) -> None:
    assert client.get("/api/runs/999999").status_code == 404
    assert client.post("/api/runs/999999/merge").status_code == 404


def test_merge_requires_open_pull_request(client: Client) -> None:
    run = build_orchestrator().start(make_ticket().pk)

    response = client.post(f"/api/runs/{run.id}/merge")

    assert response.status_code == 409
    assert Run.objects.get(pk=run.id).state == "triage"


def test_human_gate_merges(client: Client) -> None:
    run_id = run_to_pull_request()

    response = client.post(f"/api/runs/{run_id}/merge")

    assert response.status_code == 200
    assert response.json()["state"] == "merged"
    assert Run.objects.get(pk=run_id).ticket.status == "merged"


def test_replay_creates_new_run_only_when_none_is_active(client: Client) -> None:
    ticket = make_ticket()
    build_orchestrator().start(ticket.pk)

    assert client.post(f"/api/tickets/{ticket.pk}/runs").status_code == 409

    Run.objects.filter(ticket=ticket).update(state="escalated")
    response = client.post(f"/api/tickets/{ticket.pk}/runs")

    assert response.status_code == 201
    assert response.json()["state"] == "triage"
    assert Run.objects.filter(ticket=ticket).count() == 2


def test_replay_of_unknown_ticket_is_404(client: Client) -> None:
    assert client.post("/api/tickets/999999/runs").status_code == 404


def test_replay_records_requested_variant(client: Client, settings: Settings) -> None:
    settings.ANTHROPIC_API_KEY = (
        "sk-ant-test-not-a-real-key"  # building clients never calls the API
    )
    ticket = make_ticket()

    response = client.post(f"/api/tickets/{ticket.pk}/runs?runner=api")

    assert response.status_code == 201
    assert response.json()["agent_runner"] == "api"
    assert Run.objects.get(ticket=ticket).agent_runner == "api"


def test_replay_without_variant_uses_configured_one(client: Client) -> None:
    ticket = make_ticket()

    body = client.post(f"/api/tickets/{ticket.pk}/runs").json()

    assert body["agent_runner"] == "fake"


@pytest.mark.parametrize("runner", ["nonsense", "SDK"])
def test_replay_rejects_unknown_or_unavailable_variant(client: Client, runner: str) -> None:
    ticket = make_ticket()

    response = client.post(f"/api/tickets/{ticket.pk}/runs?runner={runner}")

    assert response.status_code == 422
    assert not Run.objects.filter(ticket=ticket).exists()


def test_replay_with_variant_b(client: Client) -> None:
    ticket = make_ticket()

    response = client.post(f"/api/tickets/{ticket.pk}/runs?runner=sdk")

    assert response.status_code == 201
    assert response.json()["agent_runner"] == "sdk"


def test_merge_goes_to_the_hosting_where_the_pr_was_opened(
    client: Client, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = run_to_pull_request()  # opened with the fake hosting (fake:// URL)
    settings.GIT_HOSTING = "gitea"  # .env changed afterwards
    used: list[str] = []
    original = container.build_git_hosting

    def spy(name: str) -> GitHosting:
        used.append(name)
        return original(name)

    monkeypatch.setattr(container, "build_git_hosting", spy)

    assert client.post(f"/api/runs/{run_id}/merge").status_code == 200
    assert used == ["fake"]


def test_gitea_pr_is_merged_in_gitea_even_if_env_says_fake(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = run_to_pull_request()
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    Run.objects.filter(pk=run_id).update(
        pr_url="http://localhost:3000/factory/target-shop/pulls/1", agent_runner="api"
    )
    used: list[str] = []

    def spy(name: str) -> GitHosting:
        used.append(name)
        return FakeGitHosting()

    monkeypatch.setattr(container, "build_git_hosting", spy)

    container.orchestrator_for_run(run_id)

    assert used == ["gitea"]
