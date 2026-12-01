import pytest
from pytest_django.fixtures import Settings


@pytest.fixture(autouse=True)
def offline_adapters(settings: Settings) -> None:
    """Tests never touch a real model or Git server, whatever `.env` says."""
    settings.ANTHROPIC_API_KEY = ""
    settings.AGENT_RUNNER = "fake"
    settings.GIT_HOSTING = "fake"
