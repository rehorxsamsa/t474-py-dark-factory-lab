"""Optional login (FACTORY_AUTH): off by default, on for shared use."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from pytest_django.fixtures import Settings

pytestmark = pytest.mark.django_db

TOKEN = "test-token-0123456789"


@pytest.fixture
def auth_on(settings: Settings) -> None:
    settings.FACTORY_AUTH = True
    settings.FACTORY_API_TOKEN = TOKEN


def test_without_auth_everything_stays_open(client: Client) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/api/runs").status_code == 200


@pytest.mark.usefixtures("auth_on")
def test_dashboard_redirects_to_login(client: Client) -> None:
    response = client.get("/metrics")

    assert response.status_code == 302
    assert response["Location"] == "/login?next=/metrics"


@pytest.mark.usefixtures("auth_on")
def test_api_needs_token_or_session(client: Client) -> None:
    assert client.get("/api/runs").status_code == 401
    assert client.get("/api/runs", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/runs", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200


@pytest.mark.usefixtures("auth_on")
def test_empty_token_never_matches(client: Client, settings: Settings) -> None:
    settings.FACTORY_API_TOKEN = ""

    assert client.get("/api/runs", headers={"Authorization": "Bearer "}).status_code == 401


@pytest.mark.usefixtures("auth_on")
def test_health_login_and_static_stay_public(client: Client) -> None:
    assert client.get("/api/health").status_code in {200, 503}
    assert client.get("/login").status_code == 200
    assert client.get("/static/vendor/htmx-2.0.11.min.js").status_code == 200


@pytest.mark.usefixtures("auth_on")
def test_login_and_logout(client: Client) -> None:
    get_user_model().objects.create_user("operator", password="s3cret-pass")

    login = client.post("/login", {"username": "operator", "password": "s3cret-pass"})
    page = client.get("/")
    logout = client.post("/logout")

    assert login.status_code == 302
    assert page.status_code == 200
    assert "operator" in page.content.decode()
    assert logout.status_code == 302
    assert client.get("/").status_code == 302


@pytest.mark.usefixtures("auth_on")
def test_wrong_password_is_rejected(client: Client) -> None:
    get_user_model().objects.create_user("operator", password="s3cret-pass")

    response = client.post("/login", {"username": "operator", "password": "nope"})

    assert response.status_code == 200
    assert "Neplatné jméno nebo heslo" in response.content.decode()
