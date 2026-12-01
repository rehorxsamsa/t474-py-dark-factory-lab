"""Composition root: builds the orchestrator and its adapters from settings.

This is the only place that decides which `AgentRunner` and `GitHosting`
implementation the factory uses; everything else receives them as arguments.
"""

import redis
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from redis.lock import Lock

from core.agents import AgentRunner
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting, GitHosting
from core.limits import LimitGuard
from core.orchestrator import Orchestrator
from core.runs import SystemClock
from core.workspace import FakeWorkspace, Workspace
from web.repositories import DjangoRunRepository

LOCK_TIMEOUT_SECONDS = 900

_PLANNED = {
    ("AGENT_RUNNER", "api"): "milníku 3",
    ("AGENT_RUNNER", "sdk"): "milníku 4",
    ("GIT_HOSTING", "gitea"): "milníku 5",
}


def _not_yet(setting: str, value: str) -> ImproperlyConfigured:
    planned = _PLANNED.get((setting, value))
    if planned:
        return ImproperlyConfigured(f"{setting}={value} bude k dispozici od {planned}.")
    return ImproperlyConfigured(f"Neznámá hodnota {setting}={value!r}.")


def build_agent_runner(name: str) -> AgentRunner:
    if name == "fake":
        return FakeAgentRunner()
    raise _not_yet("AGENT_RUNNER", name)


def build_git_hosting(name: str) -> GitHosting:
    if name == "fake":
        return FakeGitHosting()
    raise _not_yet("GIT_HOSTING", name)


def build_workspace(runner_name: str) -> Workspace:
    """The fake runner needs no real repository; real agents work in the sandbox."""
    if runner_name == "fake":
        return FakeWorkspace()
    raise _not_yet("AGENT_RUNNER", runner_name)


def build_orchestrator() -> Orchestrator:
    return Orchestrator(
        runs=DjangoRunRepository(),
        runner=build_agent_runner(settings.AGENT_RUNNER),
        git=build_git_hosting(settings.GIT_HOSTING),
        workspace=build_workspace(settings.AGENT_RUNNER),
        guard=LimitGuard(settings.RUN_LIMITS),
        clock=SystemClock(),
        run_url_template=settings.FACTORY_PUBLIC_URL + "/runs/{run_id}",
    )


def run_lock(run_id: int) -> Lock:
    """Redis lock so that two workers never advance the same run at once."""
    database = settings.DATABASES["default"]["NAME"]
    client = redis.Redis.from_url(settings.REDIS_URL)
    lock: Lock = client.lock(f"factory:run-lock:{database}:{run_id}", timeout=LOCK_TIMEOUT_SECONDS)
    return lock
