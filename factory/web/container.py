"""Composition root: builds the orchestrator and its adapters from settings.

This is the only place that decides which `AgentRunner`, `Workspace` and
`GitHosting` implementation the factory uses; everything else receives them
as arguments.
"""

from pathlib import Path

import anthropic
import httpx
import redis
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from redis.lock import Lock

from core.agents import AgentRole, AgentRunner, Usage
from core.composite_runner import CompositeRunner
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting, GitHosting
from core.limits import LimitGuard
from core.orchestrator import Orchestrator
from core.runs import SystemClock
from core.workspace import FakeWorkspace, Workspace
from runners.api_runner import AnthropicSender, ApiAgentRunner, Effort
from runners.sandbox_client import SandboxClient
from runners.sdk_runner import AgentSdkRunner
from runners.tools import ToolExecutor
from web.repositories import DjangoRunRepository

LOCK_TIMEOUT_SECONDS = 1200  # longer than the slowest agent call (AGENT_RUNNER_TIMEOUT_SECONDS)
SANDBOX_TIMEOUT_SECONDS = 180  # longer than the sandbox's own 120 s command limit
AGENT_RUNNER_TIMEOUT_SECONDS = 900  # one whole SDK agent run (many turns)

# Roles with a real LLM agent in variants A and B (the Validator is deterministic code).
API_ROLES = (AgentRole.TRIAGE, AgentRole.REPRODUCER, AgentRole.PROGRAMMER, AgentRole.REVIEWER)

# Variants that can run right now (fake = scripted, api = variant A, sdk = variant B).
AVAILABLE_RUNNERS = ("fake", "api", "sdk")

_PLANNED = {
    ("GIT_HOSTING", "gitea"): "milníku 5",
}


def _not_yet(setting: str, value: str) -> ImproperlyConfigured:
    planned = _PLANNED.get((setting, value))
    if planned:
        return ImproperlyConfigured(f"{setting}={value} bude k dispozici od {planned}.")
    return ImproperlyConfigured(f"Neznámá hodnota {setting}={value!r}.")


def _effort(value: str) -> Effort:
    match value:
        case "low" | "medium" | "high" | "xhigh" | "max":
            return value
    raise ImproperlyConfigured(f"Neznámá hodnota ANTHROPIC_EFFORT={value!r}.")


def build_sandbox_client() -> SandboxClient:
    http = httpx.Client(base_url=settings.SANDBOX_URL, timeout=SANDBOX_TIMEOUT_SECONDS)
    return SandboxClient(http)


def build_api_runner(tools: ToolExecutor) -> ApiAgentRunner:
    if not settings.ANTHROPIC_API_KEY:
        raise ImproperlyConfigured("AGENT_RUNNER=api potřebuje ANTHROPIC_API_KEY v .env.")
    sender = AnthropicSender(
        anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY),
        model=settings.ANTHROPIC_MODEL,
        effort=_effort(settings.ANTHROPIC_EFFORT),
        fallbacks=settings.ANTHROPIC_FALLBACKS,
    )
    return ApiAgentRunner(
        sender,
        tools,
        prompts_dir=Path(settings.PROMPTS_DIR),
        model=settings.ANTHROPIC_MODEL,
        max_turns=settings.AGENT_MAX_TURNS,
    )


def build_agents(name: str) -> tuple[AgentRunner, Workspace]:
    """The agent runner and the workspace it works in always come as a pair."""
    if name == "fake":
        return FakeAgentRunner(), FakeWorkspace()
    if name in ("api", "sdk"):
        sandbox = build_sandbox_client()
        real: AgentRunner = build_api_runner(sandbox) if name == "api" else build_sdk_runner()
        # Stand-ins for roles without a real agent yet must not add made-up usage to real runs.
        stand_in = FakeAgentRunner(usage=Usage())
        runner = CompositeRunner({role: real for role in API_ROLES}, default=stand_in)
        return runner, sandbox
    raise _not_yet("AGENT_RUNNER", name)


def build_sdk_runner() -> AgentSdkRunner:
    """Variant B: the SDK agent lives in agent-runner, which holds its own API key."""
    http = httpx.Client(base_url=settings.AGENT_RUNNER_URL, timeout=AGENT_RUNNER_TIMEOUT_SECONDS)
    return AgentSdkRunner(
        http,
        prompts_dir=Path(settings.PROMPTS_DIR),
        model=settings.ANTHROPIC_MODEL,
        effort=_effort(settings.ANTHROPIC_EFFORT),
        max_turns=settings.AGENT_MAX_TURNS,
        max_budget_usd=settings.RUN_LIMITS.max_cost_usd,
    )


def build_git_hosting(name: str) -> GitHosting:
    if name == "fake":
        return FakeGitHosting()
    raise _not_yet("GIT_HOSTING", name)


def build_orchestrator(agent_runner: str | None = None) -> Orchestrator:
    """Orchestrator for a variant; without one, the variant configured in `.env`."""
    runner, workspace = build_agents(agent_runner or settings.AGENT_RUNNER)
    return Orchestrator(
        runs=DjangoRunRepository(),
        runner=runner,
        git=build_git_hosting(settings.GIT_HOSTING),
        workspace=workspace,
        guard=LimitGuard(settings.RUN_LIMITS),
        clock=SystemClock(),
        run_url_template=settings.FACTORY_PUBLIC_URL + "/runs/{run_id}",
    )


def orchestrator_for_run(run_id: int) -> Orchestrator:
    """A run keeps the variant it started with, even if `.env` changes meanwhile."""
    return build_orchestrator(DjangoRunRepository().get(run_id).agent_runner or None)


def run_lock(run_id: int) -> Lock:
    """Redis lock so that two workers never advance the same run at once."""
    database = settings.DATABASES["default"]["NAME"]
    client = redis.Redis.from_url(settings.REDIS_URL)
    lock: Lock = client.lock(f"factory:run-lock:{database}:{run_id}", timeout=LOCK_TIMEOUT_SECONDS)
    return lock
