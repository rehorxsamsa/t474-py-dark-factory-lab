from collections.abc import Iterator

import pytest
from pytest_django.fixtures import Settings


@pytest.fixture(autouse=True)
def offline_adapters(settings: Settings) -> None:
    """Tests never touch a real model or Git server, whatever `.env` says."""
    settings.ANTHROPIC_API_KEY = ""
    settings.AGENT_RUNNER = "fake"
    settings.GIT_HOSTING = "fake"


@pytest.fixture(autouse=True)
def released_kill_switch(request: pytest.FixtureRequest) -> Iterator[None]:
    """Every test starts and ends with the (test-database scoped) kill switch released."""
    if "django_db" not in request.keywords and "db" not in request.fixturenames:
        yield
        return
    from web.container import build_stop_switch

    build_stop_switch().release()
    yield
    build_stop_switch().release()
