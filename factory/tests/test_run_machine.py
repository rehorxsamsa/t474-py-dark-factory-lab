import pytest

from core.run_machine import InvalidTransitionError, RunEvent, RunState, next_state
from core.tickets import TicketStatus

S = RunState
E = RunEvent


@pytest.mark.parametrize(
    ("state", "event", "expected"),
    [
        (S.TRIAGE, E.SPEC_READY, S.REPRODUCING),
        (S.TRIAGE, E.REJECT, S.REJECTED),
        (S.REPRODUCING, E.TEST_RED, S.FIXING),
        (S.FIXING, E.PATCH_READY, S.REVIEWING),
        (S.REVIEWING, E.CHANGES_REQUESTED, S.FIXING),
        (S.REVIEWING, E.APPROVED, S.VALIDATING),
        (S.VALIDATING, E.HOLDOUT_FAILED, S.FIXING),
        (S.VALIDATING, E.HOLDOUT_PASSED, S.PR_OPEN),
        (S.PR_OPEN, E.MERGE, S.MERGED),
    ],
)
def test_allowed_transitions(state: RunState, event: RunEvent, expected: RunState) -> None:
    assert next_state(state, event) is expected


@pytest.mark.parametrize("state", [S.TRIAGE, S.REPRODUCING, S.FIXING, S.REVIEWING, S.VALIDATING])
def test_any_working_state_can_escalate(state: RunState) -> None:
    assert next_state(state, E.ESCALATE) is S.ESCALATED


@pytest.mark.parametrize(
    ("state", "event"),
    [
        (S.TRIAGE, E.TEST_RED),
        (S.REPRODUCING, E.PATCH_READY),
        (S.FIXING, E.APPROVED),
        (S.REVIEWING, E.HOLDOUT_PASSED),
        (S.VALIDATING, E.MERGE),
        (S.PR_OPEN, E.ESCALATE),
        (S.MERGED, E.MERGE),
        (S.REJECTED, E.SPEC_READY),
        (S.ESCALATED, E.ESCALATE),
    ],
)
def test_forbidden_transitions_raise(state: RunState, event: RunEvent) -> None:
    with pytest.raises(InvalidTransitionError) as error:
        next_state(state, event)

    assert error.value.state is state
    assert error.value.event is event


def test_state_flags() -> None:
    assert {s for s in RunState if s.is_terminal} == {S.MERGED, S.REJECTED, S.ESCALATED}
    assert {s for s in RunState if not s.needs_agent} == {
        S.PR_OPEN,
        S.MERGED,
        S.REJECTED,
        S.ESCALATED,
    }


def test_every_run_state_is_a_ticket_status() -> None:
    assert {s.value for s in RunState} <= {s.value for s in TicketStatus}
