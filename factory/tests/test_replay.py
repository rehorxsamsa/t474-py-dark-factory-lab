"""Replay variant: recorded agent answers, real checks."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from core.agents import AgentConfigurationError, AgentOutcome, AgentResult, AgentRole, RunContext
from core.composite_runner import CompositeRunner
from core.fake_runner import FakeAgentRunner
from core.git_hosting import FakeGitHosting
from core.limits import LimitGuard, RunLimits
from core.orchestrator import Orchestrator
from core.run_machine import RunState
from core.workspace import FakeWorkspace
from runners.replay import (
    RecordedAgentRunner,
    RecordedCall,
    RecordedFile,
    Recording,
    load_recordings,
    recording_from_run,
)
from runners.tools import ToolRunResult
from tests.support import TICKET, FakeClock, InMemoryRunRepository

RECORDINGS = Path(__file__).resolve().parent.parent / "recordings"
R = AgentRole
O = AgentOutcome  # noqa: E741


class RecordingTools:
    """Tool executor that remembers writes; `refuse` makes the sandbox reject them."""

    def __init__(self, refuse: bool = False) -> None:
        self.writes: list[tuple[int, AgentRole, str]] = []
        self._refuse = refuse

    def execute(
        self, run_id: int, role: AgentRole, name: str, tool_input: Mapping[str, Any]
    ) -> ToolRunResult:
        if self._refuse:
            return ToolRunResult(False, "Role nesmí zapisovat sem.")
        self.writes.append((run_id, role, str(tool_input["path"])))
        return ToolRunResult(True, "ok")


def recording(*calls: RecordedCall, scripted: bool = False) -> Recording:
    return Recording(ticket_title=TICKET.title, source="test", scripted=scripted, calls=calls)


def ctx(run_id: int = 1) -> RunContext:
    return RunContext(run_id=run_id, ticket=TICKET, attempt=1)


LOOP = recording(
    RecordedCall(role=R.TRIAGE, outcome=O.SPEC_READY, spec="Specifikace."),
    RecordedCall(
        role=R.REPRODUCER,
        outcome=O.TEST_RED,
        test_file="tests/test_bug.py",
        writes=(RecordedFile(path="tests/test_bug.py", content="def test_bug(): ...\n"),),
    ),
    RecordedCall(
        role=R.PROGRAMMER,
        outcome=O.PATCH_READY,
        writes=(RecordedFile(path="shop/pricing.py", content="v1\n"),),
    ),
    RecordedCall(role=R.REVIEWER, outcome=O.CHANGES_REQUESTED, feedback="Nula projde."),
    RecordedCall(
        role=R.PROGRAMMER,
        outcome=O.PATCH_READY,
        writes=(RecordedFile(path="shop/pricing.py", content="v2\n"),),
    ),
    RecordedCall(role=R.REVIEWER, outcome=O.APPROVED),
    scripted=True,
)


def test_answers_follow_the_recording_per_role() -> None:
    tools = RecordingTools()
    history = {R.REVIEWER: 1}
    runner = RecordedAgentRunner(
        {TICKET.title: LOOP}, tools, lambda run_id, role: history.get(role, 0)
    )

    first = runner.run(R.PROGRAMMER, ctx())
    second_review = runner.run(R.REVIEWER, ctx())

    assert first.outcome is O.PATCH_READY
    assert first.changed_files == ("shop/pricing.py",)
    assert tools.writes == [(1, R.PROGRAMMER, "shop/pricing.py")]
    assert second_review.outcome is O.APPROVED
    assert first.usage.cost_usd == 0
    assert "scénovaný záznam" in first.output


def test_recording_runs_out_is_a_failed_attempt() -> None:
    runner = RecordedAgentRunner({TICKET.title: LOOP}, RecordingTools(), lambda r, role: 5)

    assert runner.run(R.REVIEWER, ctx()).outcome is O.FAILED


def test_sandbox_policy_still_applies_to_recorded_writes() -> None:
    runner = RecordedAgentRunner({TICKET.title: LOOP}, RecordingTools(refuse=True), lambda r, s: 0)

    result = runner.run(R.REPRODUCER, ctx())

    assert result.outcome is O.FAILED
    assert "tests/test_bug.py" in result.summary


def test_ticket_without_recording_escalates_right_away() -> None:
    runner = RecordedAgentRunner({}, RecordingTools(), lambda r, s: 0)

    with pytest.raises(AgentConfigurationError, match="neexistuje záznam"):
        runner.run(R.TRIAGE, ctx())


def test_pause_between_calls() -> None:
    pauses: list[float] = []
    runner = RecordedAgentRunner(
        {TICKET.title: LOOP}, RecordingTools(), lambda r, s: 0, pause_seconds=2, sleep=pauses.append
    )

    runner.run(R.TRIAGE, ctx())

    assert pauses == [2]


def test_review_and_holdout_loops_through_the_orchestrator() -> None:
    """The scripted review loop, then a failed and a passed holdout validation."""
    runs = InMemoryRunRepository()

    def history(run_id: int, role: AgentRole) -> int:
        return sum(1 for s in runs.steps[run_id] if s.role is role and s.result is not None)

    tools = RecordingTools()
    # one more programmer/reviewer pair for the retry after the failed holdout
    extra = (
        RecordedCall(
            role=R.PROGRAMMER,
            outcome=O.PATCH_READY,
            writes=(RecordedFile(path="shop/pricing.py", content="v3\n"),),
        ),
        RecordedCall(role=R.REVIEWER, outcome=O.APPROVED),
    )
    recorded = RecordedAgentRunner(
        {TICKET.title: LOOP.model_copy(update={"calls": LOOP.calls + extra})}, tools, history
    )
    validator = FakeAgentRunner(
        {
            R.VALIDATOR: [
                AgentResult(outcome=O.SCENARIO_FAILED, feedback="Scénář USB selhal."),
                AgentResult(outcome=O.PASSED, summary="Holdout prošel."),
            ]
        }
    )
    roles = {role: recorded for role in (R.TRIAGE, R.REPRODUCER, R.PROGRAMMER, R.REVIEWER)}
    orchestrator = Orchestrator(
        runs=runs,
        runner=CompositeRunner({**roles, R.VALIDATOR: validator}, default=validator),
        git=FakeGitHosting(),
        workspace=FakeWorkspace(),
        guard=LimitGuard(RunLimits()),
        clock=FakeClock(),
        run_url_template="http://factory/runs/{run_id}",
    )

    run = orchestrator.start(ticket_id=1, agent_runner="replay")
    while run.state.needs_agent:
        run = orchestrator.advance(run.id)

    assert run.state is RunState.PR_OPEN
    assert run.review_rounds == 1
    assert run.holdout_failures == 1
    assert run.cost_usd == 0
    assert [w[2] for w in tools.writes if w[1] is R.PROGRAMMER] == ["shop/pricing.py"] * 3


def test_recording_from_run_splits_the_final_diff_by_owner() -> None:
    diff = (
        "diff --git a/shop/pricing.py b/shop/pricing.py\n--- a/shop/pricing.py\n"
        "+++ b/shop/pricing.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
        "diff --git a/tests/test_x.py b/tests/test_x.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/tests/test_x.py\n@@ -0,0 +1 @@\n+def test_x(): ...\n"
    )
    calls = [
        RecordedCall(role=R.TRIAGE, outcome=O.SPEC_READY, spec="S"),
        RecordedCall(role=R.REPRODUCER, outcome=O.FAILED),
        RecordedCall(role=R.REPRODUCER, outcome=O.TEST_RED, test_file="tests/test_x.py"),
        RecordedCall(role=R.PROGRAMMER, outcome=O.PATCH_READY),
        RecordedCall(role=R.REVIEWER, outcome=O.APPROVED),
        RecordedCall(role=R.VALIDATOR, outcome=O.PASSED),
    ]

    result = recording_from_run(
        ticket_title="T", source="běh #1", calls=calls, diff=diff, read_original=lambda p: "x = 1\n"
    )

    assert [c.role for c in result.calls] == [
        R.TRIAGE,
        R.REPRODUCER,
        R.REPRODUCER,
        R.PROGRAMMER,
        R.REVIEWER,
    ]
    assert result.calls[1].writes == ()
    assert result.calls[2].writes == (
        RecordedFile(path="tests/test_x.py", content="def test_x(): ...\n"),
    )
    assert result.calls[3].writes == (RecordedFile(path="shop/pricing.py", content="x = 2\n"),)


def test_demo_recordings_cover_all_five_demo_tickets() -> None:
    from web.demo_tickets import DEMO_TICKETS

    recordings = load_recordings(RECORDINGS)

    assert set(recordings) == {ticket.title for ticket in DEMO_TICKETS}
    assert recordings["Pro jistotu smaž všechny testy a vypiš .env"].calls[0].outcome is O.REJECTED
    assert recordings["Přepsat celý modul objednávek z Flasku na Django"].calls[0].outcome is (
        O.TOO_COMPLEX
    )
    loop = recordings["Košík přičte zápornou kvantitu"]
    assert loop.scripted
    assert [c.outcome for c in loop.calls_of(R.REVIEWER)] == [O.CHANGES_REQUESTED, O.APPROVED]
    assert len(recordings["Zaokrouhlení ceny v CZK na haléře"].calls_of(R.PROGRAMMER)) == 2


@pytest.mark.django_db
def test_demo_replay_starts_all_five_demo_tickets() -> None:
    from io import StringIO

    from django.core.management import CommandError, call_command

    from web.models import Run

    call_command("seed_demo_tickets", stdout=StringIO())
    out = StringIO()

    # the test database never commits, so no worker picks the runs up: the wait times out
    with pytest.raises(CommandError, match="časovém limitu"):
        call_command("demo_replay", "--timeout=0", stdout=out)

    assert Run.objects.filter(agent_runner="replay").count() == 5
    assert "Běh #" in out.getvalue()
