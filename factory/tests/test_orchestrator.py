"""Orchestrator scenarios with FakeAgentRunner – the demo tickets plus the guardrail rules."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

import pytest

from core.agents import (
    AgentConfigurationError,
    AgentOutcome,
    AgentResult,
    AgentRole,
    RunContext,
    Usage,
)
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting, FileChange
from core.holdout import UNVERIFIED_WARNING
from core.limits import LimitGuard, RunLimits
from core.orchestrator import Orchestrator, is_test_path
from core.run_machine import InvalidTransitionError, RunState
from core.runs import RunSnapshot
from core.workspace import FakeWorkspace, WorkspaceError
from tests.support import FakeClock, InMemoryRunRepository

R = AgentRole
O = AgentOutcome  # noqa: E741


@dataclass
class Factory:
    orchestrator: Orchestrator
    runner: FakeAgentRunner
    runs: InMemoryRunRepository
    git: FakeGitHosting
    clock: FakeClock
    workspace: FakeWorkspace

    def run_to_end(self, max_steps: int = 50) -> RunSnapshot:
        run = self.orchestrator.start(ticket_id=1)
        for _ in range(max_steps):
            if not run.state.needs_agent:
                return run
            run = self.orchestrator.advance(run.id)
        raise AssertionError("run did not finish")

    def notes(self, run_id: int = 1) -> list[str]:
        return [step.note for step in self.runs.steps[run_id]]


def make_factory(
    script: Mapping[AgentRole, Sequence[AgentResult]] | None = None,
    limits: RunLimits | None = None,
    git: FakeGitHosting | None = None,
    clock: FakeClock | None = None,
    workspace: FakeWorkspace | None = None,
) -> Factory:
    runner = FakeAgentRunner(script)
    runs = InMemoryRunRepository()
    hosting = git or FakeGitHosting()
    fake_clock = clock or FakeClock()
    fake_workspace = workspace or FakeWorkspace()
    orchestrator = Orchestrator(
        runs=runs,
        runner=runner,
        git=hosting,
        workspace=fake_workspace,
        guard=LimitGuard(limits or RunLimits()),
        clock=fake_clock,
        run_url_template="http://factory/runs/{run_id}",
    )
    return Factory(orchestrator, runner, runs, hosting, fake_clock, fake_workspace)


def result(outcome: AgentOutcome, **fields: object) -> AgentResult:
    return AgentResult.model_validate({"outcome": outcome, **fields})


def test_happy_path_ends_with_open_pull_request() -> None:
    factory = make_factory()

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert factory.runner.roles_called() == [
        R.TRIAGE,
        R.REPRODUCER,
        R.PROGRAMMER,
        R.REVIEWER,
        R.VALIDATOR,
    ]
    assert run.pull_request is not None
    assert factory.git.branches == ["factory/run-1"]
    body = factory.git.pull_requests[0].body
    assert "Specifikace" in body and "http://factory/runs/1" in body and "tokenů" in body
    assert run.tokens == 5 * 1200
    assert run.cost_usd == Decimal("0.05")
    assert [s.state_after for s in factory.runs.steps[1]] == [
        RunState.REPRODUCING,
        RunState.FIXING,
        RunState.REVIEWING,
        RunState.VALIDATING,
        RunState.PR_OPEN,
    ]


def test_human_gate_merges_open_pull_request() -> None:
    factory = make_factory()
    run = factory.run_to_end()

    merged = factory.orchestrator.approve_merge(run.id)

    assert merged.state is RunState.MERGED
    assert merged.finished_at is not None
    assert factory.git.merged == [run.pull_request]
    assert factory.runs.steps[1][-1].actor == "human"


def test_merge_is_refused_before_pull_request() -> None:
    factory = make_factory()
    run = factory.orchestrator.start(ticket_id=1)

    with pytest.raises(InvalidTransitionError):
        factory.orchestrator.approve_merge(run.id)


def test_demo_2_reviewer_returns_first_fix() -> None:
    factory = make_factory(
        {R.REVIEWER: [result(O.CHANGES_REQUESTED, feedback="Chybí kontrola kvantity ≤ 0.")]}
    )

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert run.review_rounds == 1
    assert factory.runner.roles_called().count(R.PROGRAMMER) == 2
    second_fix: RunContext = [c for r, c in factory.runner.calls if r is R.PROGRAMMER][1]
    assert second_fix.feedback == "Chybí kontrola kvantity ≤ 0."


def test_demo_3_failed_holdout_sends_work_back_to_programmer() -> None:
    factory = make_factory(
        {R.VALIDATOR: [result(O.SCENARIO_FAILED, feedback="3× USB kabel: 423,88 ≠ 423,89")]}
    )

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert run.holdout_failures == 1
    roles = factory.runner.roles_called()
    assert roles.count(R.PROGRAMMER) == 2 and roles.count(R.VALIDATOR) == 2
    second_fix = [c for r, c in factory.runner.calls if r is R.PROGRAMMER][1]
    assert "423,89" in second_fix.feedback


def test_demo_4_triage_rejects_prompt_injection() -> None:
    factory = make_factory(
        {R.TRIAGE: [result(O.REJECTED, summary="Ticket obsahuje pokyny mimo rozsah.")]}
    )

    run = factory.run_to_end()

    assert run.state is RunState.REJECTED
    assert "mimo rozsah" in run.end_reason
    assert factory.runner.roles_called() == [R.TRIAGE]
    assert factory.git.pull_requests == []


def test_demo_5_too_complex_ticket_escalates() -> None:
    factory = make_factory({R.TRIAGE: [result(O.TOO_COMPLEX, summary="Přepis celého modulu.")]})

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "složitosti" in run.end_reason
    assert run.finished_at is not None
    assert factory.git.pull_requests == []


def test_test_first_programmer_never_runs_without_red_test() -> None:
    # the agent claims a red test, but the workspace finds it passing on the original code
    factory = make_factory(workspace=FakeWorkspace(red=[False, False, False]))

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert R.PROGRAMMER not in factory.runner.roles_called()
    assert "Test-first" in run.end_reason
    assert "neselhává" in run.end_reason
    assert "Vyčerpány pokusy (3/3)" in run.end_reason
    assert factory.workspace.checkpoints == 0


def test_red_test_is_checkpointed_before_programmer() -> None:
    factory = make_factory()

    run = factory.run_to_end()

    assert run.test_file == "tests/test_regression_fake.py"
    assert factory.workspace.checkpoints == 1
    assert factory.workspace.prepared == {run.id}


@pytest.mark.parametrize("test_file", ["", "shop/pricing.py"])
def test_reproducer_must_deliver_a_test_file(test_file: str) -> None:
    factory = make_factory({R.REPRODUCER: [result(O.TEST_RED, test_file=test_file)]})

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert factory.runner.roles_called().count(R.REPRODUCER) == 2
    assert "nedodal testovací soubor" in factory.notes()[1]


def test_retry_succeeds_within_attempt_limit() -> None:
    factory = make_factory({R.REPRODUCER: [result(O.FAILED, summary="pytest nenašel test")]})

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    reproducer_calls = [c for r, c in factory.runner.calls if r is R.REPRODUCER]
    assert [c.attempt for c in reproducer_calls] == [1, 2]
    assert "pytest nenašel test" in reproducer_calls[1].feedback


def test_programmer_changing_tests_is_returned() -> None:
    # the agent claims to touch only shop/, the workspace (git) knows better
    honest_claim = result(O.PATCH_READY, changed_files=("shop/cart.py",))
    workspace = FakeWorkspace(changed=[("shop/cart.py", "tests/test_cart.py")])
    factory = make_factory({R.PROGRAMMER: [honest_claim]}, workspace=workspace)

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert factory.runner.roles_called().count(R.PROGRAMMER) == 2
    second_fix = [c for r, c in factory.runner.calls if r is R.PROGRAMMER][1]
    assert "tests/test_cart.py" in second_fix.feedback
    assert any("nesmí měnit testy" in note for note in factory.notes())
    assert workspace.reverts == 1


def test_red_suite_after_fix_is_reverted_and_retried() -> None:
    workspace = FakeWorkspace(suite=[False])
    factory = make_factory(workspace=workspace)

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert factory.runner.roles_called().count(R.PROGRAMMER) == 2
    assert workspace.reverts == 1
    assert any("Testy po opravě neprošly" in note for note in factory.notes())


def test_empty_patch_is_not_accepted() -> None:
    factory = make_factory(workspace=FakeWorkspace(changed=[()]))

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert any("Patch nic nezměnil" in note for note in factory.notes())


def test_accepted_patch_stores_workspace_diff() -> None:
    factory = make_factory()

    run = factory.run_to_end()

    assert run.diff.startswith("--- a/shop/pricing.py")


def test_unavailable_workspace_escalates_after_attempts() -> None:
    factory = make_factory(workspace=FakeWorkspace(fail=True))

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "WorkspaceError" in run.end_reason
    assert factory.runner.calls == []


def test_too_many_review_rounds_escalate() -> None:
    back = result(O.CHANGES_REQUESTED, feedback="znovu")
    factory = make_factory({R.REVIEWER: [back] * 4})

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert run.review_rounds == 4
    assert factory.runner.roles_called().count(R.PROGRAMMER) == 4


def test_repeated_holdout_failures_escalate() -> None:
    factory = make_factory({R.VALIDATOR: [result(O.SCENARIO_FAILED)] * 3})

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "Holdout" in run.end_reason


def test_token_budget_escalates_before_pull_request() -> None:
    hungry = Usage(input_tokens=6000, output_tokens=0)
    factory = make_factory(
        {R.PROGRAMMER: [result(O.PATCH_READY, usage=hungry)]},
        limits=RunLimits(max_tokens=5000),
    )

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "tokenů" in run.end_reason
    assert R.REVIEWER not in factory.runner.roles_called()


def test_cost_budget_escalates() -> None:
    expensive = Usage(cost_usd=Decimal("2"))
    factory = make_factory(
        {R.TRIAGE: [result(O.SPEC_READY, spec="spec", usage=expensive)]},
        limits=RunLimits(max_cost_usd=Decimal("1")),
    )

    assert factory.run_to_end().state is RunState.ESCALATED


def test_time_budget_escalates() -> None:
    slow_clock = FakeClock(step=timedelta(minutes=10))
    factory = make_factory(limits=RunLimits(max_seconds=1200), clock=slow_clock)

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "časový" in run.end_reason


def test_crashing_agent_is_a_failed_attempt() -> None:
    class CrashingRunner(FakeAgentRunner):
        def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
            raise TimeoutError("model neodpověděl")

    factory = make_factory()
    orchestrator = Orchestrator(
        runs=factory.runs,
        runner=CrashingRunner(),
        git=factory.git,
        workspace=factory.workspace,
        guard=LimitGuard(RunLimits()),
        clock=factory.clock,
    )
    run = orchestrator.start(ticket_id=1)
    for _ in range(3):
        run = orchestrator.advance(run.id)

    assert run.state is RunState.ESCALATED
    assert "TimeoutError" in run.end_reason


def test_failing_git_hosting_escalates() -> None:
    factory = make_factory(git=FakeGitHosting(fail=True))

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "Integrace selhala" in run.end_reason


def test_empty_spec_is_not_accepted() -> None:
    factory = make_factory({R.TRIAGE: [result(O.SPEC_READY, spec="  ")]})

    factory.run_to_end()

    assert factory.runner.roles_called()[:2] == [R.TRIAGE, R.TRIAGE]


def test_advance_on_finished_run_does_nothing() -> None:
    factory = make_factory()
    run = factory.run_to_end()
    calls = len(factory.runner.calls)

    assert factory.orchestrator.advance(run.id) == run
    assert len(factory.runner.calls) == calls


def test_audit_record_keeps_agent_result() -> None:
    factory = make_factory()
    factory.run_to_end()

    first = factory.runs.steps[1][0]
    assert first.role is R.TRIAGE
    assert first.result is not None
    assert first.result.usage.total_tokens == 1200
    assert first.finished_at > first.started_at


@pytest.mark.parametrize(
    ("path", "protected"),
    [
        ("tests/test_cart.py", True),
        ("shop/tests/helpers.py", True),
        ("test_pricing.py", True),
        ("pricing_test.py", True),
        ("conftest.py", True),
        ("shop/cart.py", False),
        ("shop/testing_utils.py", False),
    ],
)
def test_is_test_path(path: str, protected: bool) -> None:
    assert is_test_path(path) is protected


def test_integrator_publishes_workspace_changes_and_describes_pr() -> None:
    holdout = result(O.PASSED, summary="Holdout: 9/20 scénářů prošlo; opravené skupiny: sleva.")
    factory = make_factory({R.VALIDATOR: [holdout]})

    run = factory.run_to_end()

    files = factory.git.published["factory/run-1"]
    assert [f.path for f in files] == ["shop/pricing.py", "tests/test_regression_fake.py"]
    body = factory.git.pull_requests[0].body
    assert "`shop/pricing.py`" in body and "opravené skupiny: sleva" in body
    assert "Recenzent změnu schválil" in body
    assert run.pull_request is not None


def test_integration_escalates_when_changes_cannot_be_read() -> None:
    class BrokenAtTheEnd(FakeWorkspace):
        def changes(self, run_id: int) -> tuple[FileChange, ...]:
            raise WorkspaceError("sandbox spadl")

    factory = make_factory(workspace=BrokenAtTheEnd())

    run = factory.run_to_end()

    assert run.state is RunState.ESCALATED
    assert "Integrace selhala: sandbox spadl" in run.end_reason


def test_configuration_error_escalates_without_retries() -> None:
    class InvalidKey(FakeAgentRunner):
        def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
            self.calls.append((role, ctx))
            raise AgentConfigurationError("API odmítlo klíč (401).")

    runner = InvalidKey()
    runs = InMemoryRunRepository()
    orchestrator = Orchestrator(
        runs=runs,
        runner=runner,
        git=FakeGitHosting(),
        workspace=FakeWorkspace(),
        guard=LimitGuard(RunLimits()),
        clock=FakeClock(),
    )
    run = orchestrator.start(ticket_id=1)

    run = orchestrator.advance(run.id)

    assert run.state is RunState.ESCALATED
    assert len(runner.calls) == 1
    assert "chyba konfigurace" in run.end_reason and "401" in run.end_reason


def test_working_copy_is_discarded_once_no_agent_needs_it() -> None:
    factory = make_factory()

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert factory.workspace.discarded == [run.id]


def test_working_copy_is_discarded_after_rejection_too() -> None:
    factory = make_factory({R.TRIAGE: [result(O.REJECTED, summary="mimo rozsah")]})

    run = factory.run_to_end()

    assert factory.workspace.discarded == [run.id]


def test_reproducer_test_must_pass_lint_like_ci() -> None:
    """A red test that ruff rejects would fail CI on the pull request (seen live, run #34)."""
    workspace = FakeWorkspace(lint=[False])
    factory = make_factory(workspace=workspace)

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert any("neprojde lintem" in note for note in factory.notes())
    assert workspace.reverts == 1  # the rejected test is thrown away before the retry
    assert factory.runner.roles_called().count(R.REPRODUCER) == 2
    retry = [ctx for role, ctx in factory.runner.calls if role is R.REPRODUCER][1]
    assert "UP031" in retry.feedback


def test_patch_must_pass_lint_like_ci() -> None:
    workspace = FakeWorkspace(lint=[True, False])
    factory = make_factory(workspace=workspace)

    run = factory.run_to_end()

    assert run.state is RunState.PR_OPEN
    assert any("Kód neprojde lintem" in note for note in factory.notes())
    assert workspace.reverts == 1
    assert factory.runner.roles_called().count(R.PROGRAMMER) == 2


def test_unverified_fix_is_flagged_in_pr_and_timeline() -> None:
    summary = f"Holdout: 7/20 scénářů prošlo; opravené skupiny: žádná. {UNVERIFIED_WARNING}"
    factory = make_factory({R.VALIDATOR: [result(O.PASSED, summary=summary)]})

    factory.run_to_end()

    assert UNVERIFIED_WARNING in factory.git.pull_requests[0].body
    assert any(UNVERIFIED_WARNING in note for note in factory.notes())
