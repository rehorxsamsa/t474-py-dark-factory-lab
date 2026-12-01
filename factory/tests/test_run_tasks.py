from collections.abc import Iterator

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.celery import app
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting
from tasks.runs import LOCKED, advance_run
from tests.test_repositories import make_ticket
from web.container import build_agent_runner, build_git_hosting, build_orchestrator, run_lock
from web.models import Run, Step


@pytest.fixture
def eager() -> Iterator[None]:
    app.conf.task_always_eager = True
    try:
        yield
    finally:
        app.conf.task_always_eager = False


@pytest.mark.django_db
def test_advance_task_drives_run_to_pull_request(eager: None) -> None:
    run = build_orchestrator().start(make_ticket().pk)

    state = advance_run.delay(run.id).get(timeout=10)

    assert state == "reproducing"  # eager: each step runs nested, the outer call reports step 1
    stored = Run.objects.get(pk=run.id)
    assert stored.state == "pr_open"
    assert Step.objects.filter(run=stored).count() == 5


@pytest.mark.django_db
def test_advance_task_skips_locked_run(eager: None) -> None:
    run = build_orchestrator().start(make_ticket().pk)
    lock = run_lock(run.id)
    assert lock.acquire(blocking=False)
    try:
        assert advance_run.delay(run.id).get(timeout=10) == LOCKED
    finally:
        lock.release()

    assert Run.objects.get(pk=run.id).state == "triage"


def test_container_builds_fakes() -> None:
    assert isinstance(build_agent_runner("fake"), FakeAgentRunner)
    assert isinstance(build_git_hosting("fake"), FakeGitHosting)


@pytest.mark.parametrize(
    ("builder", "value", "message"),
    [
        (build_agent_runner, "api", "milníku 3"),
        (build_agent_runner, "sdk", "milníku 4"),
        (build_agent_runner, "nonsense", "Neznámá"),
        (build_git_hosting, "gitea", "milníku 5"),
    ],
)
def test_container_rejects_unavailable_adapters(builder: object, value: str, message: str) -> None:
    assert callable(builder)
    with pytest.raises(ImproperlyConfigured, match=message):
        builder(value)
