"""Run snapshot, step records and the ports the orchestrator needs (repository, clock)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol

from core.agents import AgentResult, AgentRole, TicketData
from core.git_hosting import PullRequest
from core.run_machine import RunState


@dataclass(frozen=True, slots=True)
class RunSnapshot:
    id: int
    ticket_id: int
    ticket: TicketData
    state: RunState
    started_at: datetime
    agent_runner: str = ""
    spec: str = ""
    test_file: str = ""
    diff: str = ""
    feedback: str = ""
    failed_attempts: int = 0
    review_rounds: int = 0
    holdout_failures: int = 0
    tokens: int = 0
    cost_usd: Decimal = Decimal("0")
    pull_request: PullRequest | None = None
    end_reason: str = ""
    finished_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class StepRecord:
    """One orchestrator step; `role` is empty for steps done without an agent."""

    role: AgentRole | None
    actor: str
    attempt: int
    state_before: RunState
    state_after: RunState
    outcome: str
    note: str
    started_at: datetime
    finished_at: datetime
    result: AgentResult | None = None


class RunNotFoundError(Exception):
    pass


class RunRepository(Protocol):
    def create(self, ticket_id: int, started_at: datetime, agent_runner: str) -> RunSnapshot: ...

    def get(self, run_id: int) -> RunSnapshot: ...

    def save(self, run: RunSnapshot) -> None: ...

    def add_step(self, run_id: int, step: StepRecord) -> None: ...


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class StopSwitch(Protocol):
    """The kill switch: once stopped, the factory takes no further step until released."""

    def is_stopped(self) -> bool: ...


class NeverStopped:
    def is_stopped(self) -> bool:
        return False
