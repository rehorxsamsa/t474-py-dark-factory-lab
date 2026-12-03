import pytest
from django.test import Client
from pytest_django.fixtures import Settings

from tests.test_repositories import make_ticket
from tests.test_runs_api import run_to_pull_request
from web.container import build_orchestrator
from web.models import Run, Ticket

pytestmark = pytest.mark.django_db

FORM = {
    "title": "Košík přičte zápornou kvantitu",
    "description": "Kvantita -2 sníží cenu košíku.",
    "steps_to_reproduce": "Přidej Klávesnici s kvantitou -2.",
    "expected_behavior": "Kvantita musí být alespoň 1.",
}


def test_home_lists_tickets_and_runs(client: Client) -> None:
    run_id = run_to_pull_request()

    page = client.get("/").content.decode()

    assert "Záporná kvantita" in page
    assert f"/runs/{run_id}" in page


def test_ticket_form_renders(client: Client) -> None:
    page = client.get("/tickets/new").content.decode()

    assert "Kroky k reprodukci" in page
    assert "csrfmiddlewaretoken" in page


def test_ticket_form_creates_ticket_and_redirects_to_run(client: Client) -> None:
    response = client.post("/tickets/new", FORM)

    run = Run.objects.get(ticket__title=FORM["title"])
    assert response.status_code == 302
    assert response["Location"] == f"/runs/{run.pk}"


def test_ticket_form_shows_errors(client: Client) -> None:
    response = client.post("/tickets/new", {**FORM, "description": ""})

    assert response.status_code == 200
    assert "text-danger" in response.content.decode()
    assert Ticket.objects.count() == 0


def test_run_detail_offers_merge_and_merges(client: Client) -> None:
    run_id = run_to_pull_request()

    page = client.get(f"/runs/{run_id}").content.decode()
    assert "Schválit a mergnout" in page
    assert "Audit volání agenta" in page

    response = client.post(f"/runs/{run_id}/merge")

    assert response.status_code == 302
    assert Run.objects.get(pk=run_id).state == "merged"
    assert "Schválit a mergnout" not in client.get(f"/runs/{run_id}").content.decode()


def test_merge_of_unfinished_run_shows_error(client: Client) -> None:
    run = build_orchestrator().start(make_ticket().pk)

    response = client.post(f"/runs/{run.id}/merge")

    assert response.status_code == 409
    assert "otevřeným PR" in response.content.decode()


def test_merge_requires_post(client: Client) -> None:
    run_id = run_to_pull_request()

    assert client.get(f"/runs/{run_id}/merge").status_code == 405


def test_replay_from_dashboard(client: Client) -> None:
    ticket = make_ticket()

    response = client.post(f"/tickets/{ticket.pk}/replay")

    run = Run.objects.get(ticket=ticket)
    assert response.status_code == 302
    assert response["Location"] == f"/runs/{run.pk}"

    again = client.post(f"/tickets/{ticket.pk}/replay")
    assert again.status_code == 409


def test_unknown_run_page_is_404(client: Client) -> None:
    assert client.get("/runs/999999").status_code == 404


def test_dashboard_offers_variants_and_replays_with_chosen_one(
    client: Client, settings: Settings
) -> None:
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    ticket = make_ticket()

    page = client.get("/").content.decode()
    response = client.post(f"/tickets/{ticket.pk}/replay", {"runner": "api"})

    assert 'value="api"' in page and "A – Messages API" in page
    assert response.status_code == 302
    run = Run.objects.get(ticket=ticket)
    assert run.agent_runner == "api"
    assert "A – Messages API" in client.get(f"/runs/{run.pk}").content.decode()


def test_dashboard_replay_rejects_unknown_variant(client: Client) -> None:
    ticket = make_ticket()

    assert client.post(f"/tickets/{ticket.pk}/replay", {"runner": "x"}).status_code == 400


def test_run_detail_shows_ci_state_of_gitea_pr(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.git_hosting import CiStatus, FakeGitHosting
    from web import views

    run_id = run_to_pull_request()
    Run.objects.filter(pk=run_id).update(pr_url="http://localhost:3000/factory/target-shop/pulls/1")
    monkeypatch.setattr(
        views, "build_git_hosting", lambda name: FakeGitHosting(ci=CiStatus.PENDING)
    )

    page = client.get(f"/runs/{run_id}").content.decode()

    assert "CI:" in page and "běží" in page


def test_run_detail_hides_ci_for_fake_pr(client: Client) -> None:
    run_id = run_to_pull_request()

    assert "CI:" not in client.get(f"/runs/{run_id}").content.decode()


def test_run_detail_polls_while_agents_work(client: Client) -> None:
    run = build_orchestrator().start(make_ticket().pk)

    page = client.get(f"/runs/{run.id}").content.decode()
    fragment = client.get(f"/runs/{run.id}", HTTP_HX_REQUEST="true").content.decode()

    assert 'hx-trigger="every 3s"' in page
    assert "vendor/htmx-" in page
    assert 'id="run-live"' in fragment
    assert "<html" not in fragment


def test_run_detail_stops_polling_when_done(client: Client) -> None:
    run_id = run_to_pull_request()  # fake hosting: CI already green

    fragment = client.get(f"/runs/{run_id}", HTTP_HX_REQUEST="true").content.decode()

    assert 'id="run-live"' in fragment
    assert "hx-trigger" not in fragment


def test_home_polls_run_list_only_while_some_run_works(client: Client) -> None:
    run_id = run_to_pull_request()
    assert "hx-trigger" not in client.get("/", HTTP_HX_REQUEST="true").content.decode()

    build_orchestrator().start(make_ticket("Další").pk)
    fragment = client.get("/", HTTP_HX_REQUEST="true").content.decode()

    assert 'id="runs-live"' in fragment
    assert 'hx-trigger="every 3s"' in fragment
    assert f"/runs/{run_id}" in fragment
    assert "Tickety" not in fragment
