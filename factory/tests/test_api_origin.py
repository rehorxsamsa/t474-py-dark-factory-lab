"""Cross-site requests must not reach the API (CSRF against a local service without login)."""

import pytest
from django.test import Client
from pytest_django.fixtures import Settings

from tests.test_runs_api import run_to_pull_request
from web.models import Run

pytestmark = pytest.mark.django_db


def test_foreign_origin_cannot_merge(client: Client) -> None:
    run_id = run_to_pull_request()

    response = client.post(f"/api/runs/{run_id}/merge", headers={"Origin": "http://evil.example"})

    assert response.status_code == 403
    assert Run.objects.get(pk=run_id).state == "pr_open"


def test_cross_site_fetch_without_origin_is_refused(client: Client) -> None:
    response = client.post("/api/kill-switch", headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403


def test_same_origin_and_command_line_clients_are_allowed(client: Client) -> None:
    run_id = run_to_pull_request()

    same = client.post("/api/kill-switch/release", headers={"Origin": "http://testserver"})
    cli = client.post(f"/api/runs/{run_id}/merge")

    assert same.status_code == 200
    assert cli.status_code == 200


def test_trusted_origin_is_allowed(client: Client, settings: Settings) -> None:
    settings.CSRF_TRUSTED_ORIGINS = ["http://dashboard.example"]

    response = client.post(
        "/api/kill-switch/release", headers={"Origin": "http://dashboard.example"}
    )

    assert response.status_code == 200


def test_reading_is_not_affected(client: Client) -> None:
    response = client.get("/api/runs", headers={"Origin": "http://evil.example"})

    assert response.status_code == 200
