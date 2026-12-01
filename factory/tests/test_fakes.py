import pytest
from pydantic import ValidationError

from core.agents import AgentOutcome, AgentResult, AgentRole, RunContext, TicketData, Usage
from core.fake_runner import FakeAgentRunner
from core.git_hosting import CiStatus, FakeGitHosting, FileChange, GitHostingError

CTX = RunContext(run_id=1, ticket=TicketData("t", "d", "s", "e"), attempt=1)


def test_fake_runner_plays_script_then_succeeds() -> None:
    rejected = AgentResult(outcome=AgentOutcome.REJECTED, summary="mimo rozsah")
    runner = FakeAgentRunner({AgentRole.TRIAGE: [rejected]})

    assert runner.run(AgentRole.TRIAGE, CTX) is rejected
    assert runner.run(AgentRole.TRIAGE, CTX).outcome is AgentOutcome.SPEC_READY
    assert runner.roles_called() == [AgentRole.TRIAGE, AgentRole.TRIAGE]


@pytest.mark.parametrize(
    ("role", "outcome"),
    [
        (AgentRole.TRIAGE, AgentOutcome.SPEC_READY),
        (AgentRole.REPRODUCER, AgentOutcome.TEST_RED),
        (AgentRole.PROGRAMMER, AgentOutcome.PATCH_READY),
        (AgentRole.REVIEWER, AgentOutcome.APPROVED),
        (AgentRole.VALIDATOR, AgentOutcome.PASSED),
    ],
)
def test_fake_runner_default_results(role: AgentRole, outcome: AgentOutcome) -> None:
    result = FakeAgentRunner().run(role, CTX)

    assert result.outcome is outcome
    assert result.usage.total_tokens > 0


def test_agent_result_is_validated_and_immutable() -> None:
    with pytest.raises(ValidationError):
        AgentResult.model_validate({"outcome": "nonsense"})
    with pytest.raises(ValidationError):
        Usage(input_tokens=-1)

    result = AgentResult(outcome=AgentOutcome.FAILED)
    with pytest.raises(ValidationError):
        result.summary = "změna"  # type: ignore[misc]


def test_fake_git_hosting_records_operations() -> None:
    hosting = FakeGitHosting()

    files = [FileChange("shop/cart.py", b"x"), FileChange("old.py", None)]
    hosting.publish_branch("factory/run-1", files, "Oprava")
    pr = hosting.open_pull_request("factory/run-1", "Oprava", "popis")
    hosting.merge(pr)

    assert hosting.branches == ["factory/run-1"]
    assert hosting.published["factory/run-1"][1].content is None
    assert pr.number == 1
    assert hosting.pull_requests[0].title == "Oprava"
    assert hosting.ci_status(pr) is CiStatus.SUCCESS
    assert hosting.merged == [pr]


def test_fake_git_hosting_can_fail() -> None:
    with pytest.raises(GitHostingError):
        FakeGitHosting(fail=True).publish_branch("x", [], "m")
