"""Composition root: builds the orchestrator and its adapters from settings.

This is the only place that decides which `AgentRunner`, `Workspace` and
`GitHosting` implementation the factory uses; everything else receives them
as arguments.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

import anthropic
import httpx
import redis
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from redis.exceptions import LockError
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
from runners.gitea import GiteaHosting
from runners.replay import RecordedAgentRunner, Recording, load_recordings
from runners.sandbox_client import SandboxClient
from runners.sdk_runner import AgentSdkRunner
from runners.tools import ToolExecutor
from runners.validator import (
    Builds,
    HoldoutValidator,
    StagingClient,
    StagingSlot,
    load_scenarios,
    pick_free_slot,
    shop_url_for_slot,
)
from web.kill_switch import RedisStopSwitch
from web.repositories import DjangoRunRepository

LOCK_TIMEOUT_SECONDS = 1200  # longer than the slowest agent call (AGENT_RUNNER_TIMEOUT_SECONDS)
SANDBOX_TIMEOUT_SECONDS = 180  # longer than the sandbox's own 120 s command limit
AGENT_RUNNER_TIMEOUT_SECONDS = 900  # one whole SDK agent run (many turns)
STAGING_POLL_SECONDS = 1.0
STAGING_LOCK_SECONDS = 900  # one validation: ~25 scenarios × 2 builds × a fresh deploy each

# Roles with a real LLM agent in variants A and B (the Validator is deterministic code).
API_ROLES = (AgentRole.TRIAGE, AgentRole.REPRODUCER, AgentRole.PROGRAMMER, AgentRole.REVIEWER)

# Variants that can run right now (fake = scripted, api = variant A, sdk = variant B,
# replay = recorded answers of real or scripted runs, for the demo).
AVAILABLE_RUNNERS = ("fake", "api", "sdk", "replay")


def _unknown(setting: str, value: str) -> ImproperlyConfigured:
    return ImproperlyConfigured(f"Neznámá hodnota {setting}={value!r}.")


def _effort(value: str) -> Effort:
    match value:
        case "low" | "medium" | "high" | "xhigh" | "max":
            return value
    raise ImproperlyConfigured(f"Neznámá hodnota ANTHROPIC_EFFORT={value!r}.")


def build_sandbox_client() -> SandboxClient:
    http = httpx.Client(base_url=settings.SANDBOX_URL, timeout=SANDBOX_TIMEOUT_SECONDS)
    return SandboxClient(http)


def role_model(role: AgentRole) -> str:
    """ANTHROPIC_MODEL_<ROLE>, or the common ANTHROPIC_MODEL."""
    return str(settings.ROLE_MODELS.get(role.value) or settings.ANTHROPIC_MODEL)


def role_effort(role: AgentRole) -> Effort:
    """ANTHROPIC_EFFORT_<ROLE>, or the common ANTHROPIC_EFFORT."""
    return _effort(str(settings.ROLE_EFFORTS.get(role.value) or settings.ANTHROPIC_EFFORT))


def build_api_runners(tools: ToolExecutor) -> dict[AgentRole, AgentRunner]:
    """Variant A: one runner per role, so each role can use its own model and effort."""
    if not settings.ANTHROPIC_API_KEY:
        raise ImproperlyConfigured("AGENT_RUNNER=api potřebuje ANTHROPIC_API_KEY v .env.")
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    runners: dict[AgentRole, AgentRunner] = {}
    for role in API_ROLES:
        sender = AnthropicSender(
            client,
            model=role_model(role),
            effort=role_effort(role),
            fallbacks=settings.ANTHROPIC_FALLBACKS,
        )
        runners[role] = ApiAgentRunner(
            sender,
            tools,
            prompts_dir=Path(settings.PROMPTS_DIR),
            model=role_model(role),
            max_turns=settings.AGENT_MAX_TURNS,
        )
    return runners


def build_agents(name: str) -> tuple[AgentRunner, Workspace]:
    """The agent runner and the workspace it works in always come as a pair."""
    if name == "fake":
        return FakeAgentRunner(), FakeWorkspace()
    if name in ("api", "sdk", "replay"):
        sandbox = build_sandbox_client()
        roles: dict[AgentRole, AgentRunner]
        if name == "api":
            roles = build_api_runners(sandbox)
        elif name == "sdk":
            roles = build_sdk_runners()
        else:
            replay = build_replay_runner(sandbox)
            roles = {role: replay for role in API_ROLES}
        # Stand-ins for roles without a real agent yet must not add made-up usage to real runs.
        stand_in = FakeAgentRunner(usage=Usage())
        roles[AgentRole.VALIDATOR] = build_validator(sandbox)
        runner = CompositeRunner(roles, default=stand_in)
        return runner, sandbox
    raise _unknown("AGENT_RUNNER", name)


def build_replay_runner(tools: ToolExecutor) -> RecordedAgentRunner:
    return RecordedAgentRunner(
        load_recordings(Path(settings.RECORDINGS_DIR)),
        tools,
        DjangoRunRepository().agent_calls_of,
        pause_seconds=settings.REPLAY_STEP_SECONDS,
    )


def recording_for(ticket_title: str) -> Recording | None:
    """The recording a replay of this ticket would use (shown in the run detail)."""
    return load_recordings(Path(settings.RECORDINGS_DIR)).get(ticket_title)


def build_validator(builds: Builds) -> HoldoutValidator:
    """Deterministic Validator: hidden scenarios (holdout/) against staging."""
    return HoldoutValidator(
        scenarios=load_scenarios(Path(settings.HOLDOUT_DIR)),
        builds=builds,
        slot=staging_slot,
    )


@contextmanager
def staging_slot() -> Iterator[StagingSlot]:
    """Reserve a free staging slot (a Redis lock per slot); waits while all are busy."""
    client = redis.Redis.from_url(settings.REDIS_URL)
    locks: dict[int, Lock] = {}

    def try_lock(slot: int) -> bool:
        lock: Lock = client.lock(f"factory:staging-slot:{slot}", timeout=STAGING_LOCK_SECONDS)
        if lock.acquire(blocking=False):
            locks[slot] = lock
            return True
        return False

    deadline = time.monotonic() + STAGING_LOCK_SECONDS
    while (slot := pick_free_slot(try_lock, settings.STAGING_SLOTS)) is None:
        if time.monotonic() > deadline:
            raise TimeoutError("Všechny sloty stagingu jsou dlouho obsazené jinými validacemi.")
        time.sleep(STAGING_POLL_SECONDS)
    try:
        yield StagingSlot(
            staging=StagingClient(httpx.Client(base_url=settings.STAGING_URL, timeout=60), slot),
            shop=httpx.Client(
                base_url=shop_url_for_slot(settings.STAGING_SHOP_URL, slot), timeout=10
            ),
        )
    finally:
        with suppress(LockError):
            locks[slot].release()


def build_sdk_runners() -> dict[AgentRole, AgentRunner]:
    """Variant B: the SDK agent lives in agent-runner, which holds its own API key."""
    http = httpx.Client(base_url=settings.AGENT_RUNNER_URL, timeout=AGENT_RUNNER_TIMEOUT_SECONDS)
    return {
        role: AgentSdkRunner(
            http,
            prompts_dir=Path(settings.PROMPTS_DIR),
            model=role_model(role),
            effort=role_effort(role),
            max_turns=settings.AGENT_MAX_TURNS,
            max_budget_usd=settings.RUN_LIMITS.max_cost_usd,
        )
        for role in API_ROLES
    }


def build_git_hosting(name: str) -> GitHosting:
    if name == "fake":
        return FakeGitHosting()
    if name == "gitea":
        api = settings.GITEA_URL.rstrip("/") + "/api/v1"
        maintainer = httpx.Client(
            base_url=api, auth=(settings.GITEA_USER, settings.GITEA_PASSWORD), timeout=30
        )
        token = bot_token(Path(settings.GITEA_BOT_TOKEN_FILE))
        bot = httpx.Client(base_url=api, headers={"Authorization": f"token {token}"}, timeout=30)
        return GiteaHosting(
            bot,
            settings.GITEA_REPO,
            internal_url=settings.GITEA_URL,
            public_url=settings.GITEA_PUBLIC_URL,
            merge_http=maintainer,
        )
    raise _unknown("GIT_HOSTING", name)


def bot_token(path: Path) -> str:
    """The Integrator works as factory-bot (no admin rights); gitea-init writes its token."""
    try:
        token = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ImproperlyConfigured(f"Chybí token robota Gitea ({path}): {exc}") from exc
    if not token:
        raise ImproperlyConfigured(f"Token robota Gitea ({path}) je prázdný.")
    return token


def build_orchestrator(
    agent_runner: str | None = None, git_hosting: str | None = None
) -> Orchestrator:
    """Orchestrator for a variant; without arguments, the configuration in `.env`."""
    variant = agent_runner or settings.AGENT_RUNNER
    runner, workspace = build_agents(variant)
    # Scripted agents produce no real change, so they never publish to a real Git server.
    hosting = "fake" if variant == "fake" else (git_hosting or settings.GIT_HOSTING)
    return Orchestrator(
        runs=DjangoRunRepository(),
        runner=runner,
        git=build_git_hosting(hosting),
        workspace=workspace,
        guard=LimitGuard(settings.RUN_LIMITS),
        clock=SystemClock(),
        run_url_template=settings.FACTORY_PUBLIC_URL + "/runs/{run_id}",
        stop_switch=build_stop_switch(),
    )


def orchestrator_for_run(run_id: int) -> Orchestrator:
    """A run keeps its variant – and a merge goes to where its PR was opened –
    even if `.env` changes meanwhile."""
    run = DjangoRunRepository().get(run_id)
    hosting = None
    if run.pull_request is not None:
        hosting = "fake" if run.pull_request.url.startswith("fake://") else "gitea"
    return build_orchestrator(run.agent_runner or None, hosting)


def run_lock(run_id: int) -> Lock:
    """Redis lock so that two workers never advance the same run at once."""
    database = settings.DATABASES["default"]["NAME"]
    client = redis.Redis.from_url(settings.REDIS_URL)
    lock: Lock = client.lock(f"factory:run-lock:{database}:{run_id}", timeout=LOCK_TIMEOUT_SECONDS)
    return lock


def build_stop_switch() -> RedisStopSwitch:
    """Kill switch flag; the key includes the database so tests never touch the real one."""
    database = settings.DATABASES["default"]["NAME"]
    return RedisStopSwitch(redis.Redis.from_url(settings.REDIS_URL), f"factory:{database}:stopped")
