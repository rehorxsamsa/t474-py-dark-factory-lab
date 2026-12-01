from core.agents import AgentOutcome, AgentResult, AgentRole, RunContext
from core.composite_runner import CompositeRunner
from core.fake_runner import FakeAgentRunner
from tests.support import TICKET

CTX = RunContext(run_id=1, ticket=TICKET, attempt=1)


def test_roles_are_routed_to_their_runner() -> None:
    special = FakeAgentRunner({AgentRole.TRIAGE: [AgentResult(outcome=AgentOutcome.REJECTED)]})
    default = FakeAgentRunner()
    runner = CompositeRunner({AgentRole.TRIAGE: special}, default=default)

    assert runner.run(AgentRole.TRIAGE, CTX).outcome is AgentOutcome.REJECTED
    assert runner.run(AgentRole.REVIEWER, CTX).outcome is AgentOutcome.APPROVED
    assert special.roles_called() == [AgentRole.TRIAGE]
    assert default.roles_called() == [AgentRole.REVIEWER]
