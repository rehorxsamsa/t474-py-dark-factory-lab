from collections.abc import Iterator
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from pytest_django.fixtures import Settings

from config.celery import app
from core.agents import AgentRole
from core.composite_runner import CompositeRunner
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting
from core.workspace import FakeWorkspace
from runners.gitea import GiteaHosting
from runners.sandbox_client import SandboxClient
from runners.validator import HoldoutValidator
from tasks.runs import LOCKED, advance_run
from tests.test_repositories import make_ticket
from web.container import (
    API_ROLES,
    bot_token,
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
    assert AgentRole.REVIEWER in API_ROLES and AgentRole.VALIDATOR not in API_ROLES


def test_api_variant_rejects_unknown_effort(settings: Settings) -> None:
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    settings.ANTHROPIC_EFFORT = "turbo"

    with pytest.raises(ImproperlyConfigured, match="ANTHROPIC_EFFORT"):
        build_agents("api")


@pytest.mark.parametrize(
    ("builder", "value", "message"),
    [
        (build_agents, "nonsense", "Neznámá"),
        (build_git_hosting, "github", "Neznámá"),
    ],
)
def test_container_rejects_unavailable_adapters(builder: object, value: str, message: str) -> None:
    assert callable(builder)
    with pytest.raises(ImproperlyConfigured, match=message):
        builder(value)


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


@pytest.mark.parametrize("variant", ["api", "sdk"])
def test_real_variants_use_holdout_validator_and_real_reviewer(
    settings: Settings, variant: str
) -> None:
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"

    runner, _ = build_agents(variant)

    assert isinstance(runner, CompositeRunner)
    assert isinstance(runner.runner_for(AgentRole.VALIDATOR), HoldoutValidator)
    assert not isinstance(runner.runner_for(AgentRole.REVIEWER), FakeAgentRunner)


def test_fake_agents_never_publish_to_real_gitea(settings: Settings) -> None:
    settings.GIT_HOSTING = "gitea"

    orchestrator = build_orchestrator("fake")

    assert isinstance(orchestrator._git, FakeGitHosting)


def test_gitea_hosting_uses_bot_token_from_file(settings: Settings, tmp_path: Path) -> None:
    token_file = tmp_path / "gitea-bot-token"
    token_file.write_text("abc123\n")
    settings.GITEA_BOT_TOKEN_FILE = str(token_file)

    assert bot_token(token_file) == "abc123"
    assert isinstance(build_git_hosting("gitea"), GiteaHosting)


@pytest.mark.parametrize("content", [None, "  \n"])
def test_missing_or_empty_bot_token_is_a_clear_error(tmp_path: Path, content: str | None) -> None:
    token_file = tmp_path / "token"
    if content is not None:
        token_file.write_text(content)

    with pytest.raises(ImproperlyConfigured, match="robota Gitea"):
        bot_token(token_file)


def test_each_role_can_have_its_own_model_and_effort(settings: Settings) -> None:
    from core.agents import AgentRole
    from web.container import role_effort, role_model

    settings.ANTHROPIC_MODEL = "claude-opus-5-5"
    settings.ANTHROPIC_EFFORT = "medium"
    settings.ROLE_MODELS = {"triage": "claude-haiku-5-5", "reviewer": ""}
    settings.ROLE_EFFORTS = {"programmer": "high"}

    assert role_model(AgentRole.TRIAGE) == "claude-haiku-5-5"
    assert role_model(AgentRole.REVIEWER) == "claude-opus-5-5"
    assert role_effort(AgentRole.PROGRAMMER) == "high"
    assert role_effort(AgentRole.TRIAGE) == "medium"


def test_unknown_role_effort_is_a_configuration_error(settings: Settings) -> None:
    from core.agents import AgentRole
    from web.container import role_effort

    settings.ROLE_EFFORTS = {"reviewer": "turbo"}

    with pytest.raises(ImproperlyConfigured, match="ANTHROPIC_EFFORT"):
        role_effort(AgentRole.REVIEWER)
