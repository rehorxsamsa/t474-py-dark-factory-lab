"""Scripted `AgentRunner` – no model, no network. Used by tests and the offline demo."""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from core.agents import AgentOutcome, AgentResult, AgentRole, RunContext, Usage

FAKE_USAGE = Usage(input_tokens=1000, output_tokens=200, cost_usd=Decimal("0.01"))


def happy_result(role: AgentRole, usage: Usage = FAKE_USAGE) -> AgentResult:
    """A successful result of `role`, as if a perfect agent did the job."""
    match role:
        case AgentRole.TRIAGE:
            return AgentResult(
                outcome=AgentOutcome.SPEC_READY,
                spec="Specifikace odvozená z ticketu (fake).",
                usage=usage,
            )
        case AgentRole.REPRODUCER:
            return AgentResult(
                outcome=AgentOutcome.TEST_RED,
                test_file="tests/test_regression_fake.py",
                usage=usage,
            )
        case AgentRole.PROGRAMMER:
            return AgentResult(
                outcome=AgentOutcome.PATCH_READY,
                changed_files=("shop/pricing.py",),
                diff="--- a/shop/pricing.py\n+++ b/shop/pricing.py\n",
                usage=usage,
            )
        case AgentRole.REVIEWER:
            return AgentResult(outcome=AgentOutcome.APPROVED, usage=usage)
        case AgentRole.VALIDATOR:
            return AgentResult(outcome=AgentOutcome.PASSED, usage=usage)


class FakeAgentRunner:
    """Returns scripted results per role in order; when a script runs out, succeeds."""

    def __init__(
        self,
        script: Mapping[AgentRole, Sequence[AgentResult]] | None = None,
        *,
        usage: Usage = FAKE_USAGE,
    ) -> None:
        self._usage = usage
        self._queues: dict[AgentRole, list[AgentResult]] = {
            role: list(results) for role, results in (script or {}).items()
        }
        self.calls: list[tuple[AgentRole, RunContext]] = []

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
        self.calls.append((role, ctx))
        queue = self._queues.get(role)
        if queue:
            return queue.pop(0)
        return happy_result(role, self._usage)

    def roles_called(self) -> list[AgentRole]:
        return [role for role, _ in self.calls]
