"""State machine of a single factory run (zadání, funkční požadavek 2).

The `python-statemachine` library stays behind `next_state()`; the rest of the
domain works only with the `RunState` and `RunEvent` enums.
"""

from enum import StrEnum

from statemachine import State, StateMachine
from statemachine.exceptions import TransitionNotAllowed


class RunState(StrEnum):
    TRIAGE = "triage"
    REPRODUCING = "reproducing"
    FIXING = "fixing"
    REVIEWING = "reviewing"
    VALIDATING = "validating"
    PR_OPEN = "pr_open"
    MERGED = "merged"
    REJECTED = "rejected"
    ESCALATED = "escalated"

    @property
    def is_terminal(self) -> bool:
        return self in {RunState.MERGED, RunState.REJECTED, RunState.ESCALATED}

    @property
    def needs_agent(self) -> bool:
        """True while the orchestrator still has automatic work to do."""
        return not self.is_terminal and self is not RunState.PR_OPEN


class RunEvent(StrEnum):
    SPEC_READY = "spec_ready"
    REJECT = "reject"
    TEST_RED = "test_red"
    PATCH_READY = "patch_ready"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    HOLDOUT_FAILED = "holdout_failed"
    HOLDOUT_PASSED = "holdout_passed"
    MERGE = "merge"
    ESCALATE = "escalate"


class InvalidTransitionError(Exception):
    def __init__(self, state: RunState, event: RunEvent) -> None:
        super().__init__(f"Event {event.value!r} is not allowed in state {state.value!r}.")
        self.state = state
        self.event = event


class RunStateMachine(StateMachine):
    triage = State(initial=True)
    reproducing = State()
    fixing = State()
    reviewing = State()
    validating = State()
    pr_open = State()
    merged = State(final=True)
    rejected = State(final=True)
    escalated = State(final=True)

    spec_ready = triage.to(reproducing)
    reject = triage.to(rejected)
    test_red = reproducing.to(fixing)
    patch_ready = fixing.to(reviewing)
    changes_requested = reviewing.to(fixing)
    approved = reviewing.to(validating)
    holdout_failed = validating.to(fixing)
    holdout_passed = validating.to(pr_open)
    merge = pr_open.to(merged)
    escalate = (
        triage.to(escalated)
        | reproducing.to(escalated)
        | fixing.to(escalated)
        | reviewing.to(escalated)
        | validating.to(escalated)
    )


def next_state(current: RunState, event: RunEvent) -> RunState:
    """Return the state reached by `event`, or raise `InvalidTransitionError`."""
    machine = RunStateMachine(start_value=current.value)
    try:
        machine.send(event.value)
    except TransitionNotAllowed as exc:
        raise InvalidTransitionError(current, event) from exc
    return RunState(machine.current_state_value)
