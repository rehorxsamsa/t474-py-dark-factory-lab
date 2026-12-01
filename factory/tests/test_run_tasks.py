from collections.abc import Iterator

import pytest
from django.core.exceptions import ImproperlyConfigured
from pytest_django.fixtures import Settings

from config.celery import app
from core.agents import AgentRole, RunContext
from core.composite_runner import CompositeRunner
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting
from core.workspace import FakeWorkspace
from runners.sandbox_client import SandboxClient
from tasks.runs import LOCKED, advance_run
from tests.support import TICKET
from tests.test_repositories import make_ticket
from web.container import (
    API_ROLES,
    build_agents,
    build_git_hosting,
    build_orchestrator,
    run_lock,
)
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
    runner, workspace = build_agents("fake")

    assert isinstance(runner, FakeAgentRunner)
    assert isinstance(workspace, FakeWorkspace)
    assert isinstance(build_git_hosting("fake"), FakeGitHosting)


def test_api_variant_needs_a_key(settings: Settings) -> None:
    settings.ANTHROPIC_API_KEY = ""

    with pytest.raises(ImproperlyConfigured, match="ANTHROPIC_API_KEY"):
        build_agents("api")


def test_api_variant_uses_sandbox_and_real_agents_for_three_roles(settings: Settings) -> None:
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    settings.SANDBOX_URL = "http://sandbox.invalid"

    runner, workspace = build_agents("api")

    assert isinstance(runner, CompositeRunner)
    assert isinstance(workspace, SandboxClient)
    assert API_ROLES == (AgentRole.TRIAGE, AgentRole.REPRODUCER, AgentRole.PROGRAMMER)


def test_api_variant_rejects_unknown_effort(settings: Settings) -> None:
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    settings.ANTHROPIC_EFFORT = "turbo"

    with pytest.raises(ImproperlyConfigured, match="ANTHROPIC_EFFORT"):
        build_agents("api")


@pytest.mark.parametrize(
    ("builder", "value", "message"),
    [
        (build_agents, "nonsense", "Neznámá"),
        (build_git_hosting, "gitea", "milníku 5"),
    ],
)
def test_container_rejects_unavailable_adapters(builder: object, value: str, message: str) -> None:
    assert callable(builder)
    with pytest.raises(ImproperlyConfigured, match=message):
        builder(value)


def test_api_variant_stand_ins_add_no_usage(settings: Settings) -> None:
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    runner, _ = build_agents("api")
    ctx = RunContext(run_id=1, ticket=TICKET, attempt=1)

    for role in (AgentRole.REVIEWER, AgentRole.VALIDATOR):
        usage = runner.run(role, ctx).usage
        assert usage.total_tokens == 0
        assert usage.cost_usd == 0


@pytest.mark.django_db
def test_run_keeps_its_variant_when_env_changes(eager: None, settings: Settings) -> None:
    run = build_orchestrator("fake").start(make_ticket().pk, "fake")
    settings.AGENT_RUNNER = "api"  # without a key, building variant A would fail

    advance_run.delay(run.id).get(timeout=10)

    assert Run.objects.get(pk=run.id).state == "pr_open"


def test_sdk_variant_uses_agent_runner_and_sandbox(settings: Settings) -> None:
    settings.AGENT_RUNNER_URL = "http://runner.invalid"
    settings.SANDBOX_URL = "http://sandbox.invalid"

    runner, workspace = build_agents("sdk")

    assert isinstance(runner, CompositeRunner)
    assert isinstance(workspace, SandboxClient)
    ctx = RunContext(run_id=1, ticket=TICKET, attempt=1)
    assert runner.run(AgentRole.REVIEWER, ctx).usage.total_tokens == 0
