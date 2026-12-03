"""Agent roles, the context they receive, their result and the `AgentRunner` protocol."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class AgentRole(StrEnum):
    TRIAGE = "triage"
    REPRODUCER = "reproducer"
    PROGRAMMER = "programmer"
    REVIEWER = "reviewer"
    VALIDATOR = "validator"


class AgentOutcome(StrEnum):
    # Triage
    SPEC_READY = "spec_ready"
    REJECTED = "rejected"
    TOO_COMPLEX = "too_complex"
    # Reproducer
    TEST_RED = "test_red"
    # Programmer
    PATCH_READY = "patch_ready"
    # Reviewer
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    # Validator
    PASSED = "passed"
    SCENARIO_FAILED = "scenario_failed"
    # Any role: the agent could not finish its job
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class TicketData:
    title: str
    description: str
    steps_to_reproduce: str
    expected_behavior: str


@dataclass(frozen=True, slots=True)
class RunContext:
    """Everything an agent may know about the run – holdout scenarios are never part of it."""

    run_id: int
    ticket: TicketData
    attempt: int
    spec: str = ""
    test_file: str = ""
    diff: str = ""
    feedback: str = ""


class Usage(BaseModel):
    model_config = ConfigDict(frozen=True)

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: Decimal = Field(default=Decimal("0"), ge=0)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class AgentResult(BaseModel):
    """Output of one agent call; the audit fields are stored with every call."""

    model_config = ConfigDict(frozen=True)

    outcome: AgentOutcome
    summary: str = ""
    spec: str = ""
    test_file: str = ""
    changed_files: tuple[str, ...] = ()
    diff: str = ""
    feedback: str = ""
    usage: Usage = Usage()
    duration_ms: int = Field(default=0, ge=0)
    prompt: str = ""
    tools: tuple[str, ...] = ()
    output: str = ""
    model: str = ""  # the model that answered (after a fallback it differs from the configured one)


class AgentRunner(Protocol):
    """One way of running an agent (fake, Messages API loop, Agent SDK)."""

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult: ...


class AgentConfigurationError(Exception):
    """The agent cannot work at all (invalid API key, missing permission).

    Retrying is pointless, so the orchestrator escalates right away.
    """
