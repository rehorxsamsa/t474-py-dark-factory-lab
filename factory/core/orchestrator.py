"""Orchestrator: plain Python (not an LLM) that leads a run through the agents.

One call of `advance()` = one step: pick the agent for the current state, run it,
interpret its result, enforce the rules and limits, move the state machine and
store an audit record. Retries and escalation are decided here, never by a model.
"""

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import PurePosixPath

from core.agents import (
    AgentConfigurationError,
    AgentOutcome,
    AgentResult,
    AgentRole,
    AgentRunner,
    RunContext,
)
from core.git_hosting import FileChange, GitHosting, GitHostingError
from core.holdout import UNVERIFIED_WARNING
from core.limits import LimitGuard, RunUsage
from core.run_machine import InvalidTransitionError, RunEvent, RunState, next_state
from core.runs import Clock, NeverStopped, RunRepository, RunSnapshot, StepRecord, StopSwitch
from core.workspace import Workspace, WorkspaceError

STATE_ROLES: dict[RunState, AgentRole] = {
    RunState.TRIAGE: AgentRole.TRIAGE,
    RunState.REPRODUCING: AgentRole.REPRODUCER,
    RunState.FIXING: AgentRole.PROGRAMMER,
    RunState.REVIEWING: AgentRole.REVIEWER,
    RunState.VALIDATING: AgentRole.VALIDATOR,
}


def is_test_path(path: str) -> bool:
    """Files the Programmer must never touch (zadání, funkční požadavek 5)."""
    pure = PurePosixPath(path)
    name = pure.name
    return (
        "tests" in pure.parts
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


@dataclass(frozen=True, slots=True)
class _Decision:
    """`event=None` means the attempt failed and the step will be retried."""

    event: RunEvent | None
    run: RunSnapshot
    note: str
    feedback: str = ""


class Orchestrator:
    def __init__(
        self,
        runs: RunRepository,
        runner: AgentRunner,
        git: GitHosting,
        workspace: Workspace,
        guard: LimitGuard,
        clock: Clock,
        run_url_template: str = "/runs/{run_id}",
        stop_switch: StopSwitch | None = None,
    ) -> None:
        self._runs = runs
        self._runner = runner
        self._git = git
        self._workspace = workspace
        self._guard = guard
        self._clock = clock
        self._run_url_template = run_url_template
        self._stop: StopSwitch = stop_switch or NeverStopped()

    def start(self, ticket_id: int, agent_runner: str = "") -> RunSnapshot:
        """Create a run; `agent_runner` records which variant (fake, api, sdk) will work on it."""
        return self._runs.create(ticket_id, self._clock.now(), agent_runner)

    def advance(self, run_id: int) -> RunSnapshot:
        run = self._runs.get(run_id)
        if not run.state.needs_agent or self._stop.is_stopped():
            return run

        started_at = self._clock.now()
        violation = self._guard.budget_violation(self._usage(run, started_at))
        if violation is not None:
            decision = _Decision(RunEvent.ESCALATE, replace(run, end_reason=violation), violation)
            return self._apply(run, decision, None, "orchestrator", started_at, None)

        role = STATE_ROLES[run.state]
        try:
            result = self._call_agent(role, run)
        except AgentConfigurationError as exc:
            reason = f"Agent nemůže pracovat (chyba konfigurace): {exc}"
            decision = _Decision(RunEvent.ESCALATE, replace(run, end_reason=reason), reason)
            return self._apply(run, decision, role, role.value, started_at)
        if self._stop.is_stopped():  # the kill switch fired while the agent was working
            return self._runs.get(run_id)
        spent = replace(
            run,
            tokens=run.tokens + result.usage.total_tokens,
            cost_usd=run.cost_usd + result.usage.cost_usd,
        )

        violation = self._guard.budget_violation(self._usage(spent, self._clock.now()))
        if violation is not None:
            decision = _Decision(RunEvent.ESCALATE, replace(spent, end_reason=violation), violation)
        else:
            decision = self._interpret(spent, result)
        return self._apply(run, decision, role, role.value, started_at, result)

    def approve_merge(self, run_id: int) -> RunSnapshot:
        """Human gate: merge an open pull request (raises if the run is not in `pr_open`)."""
        run = self._runs.get(run_id)
        if run.state is not RunState.PR_OPEN or run.pull_request is None:
            raise InvalidTransitionError(run.state, RunEvent.MERGE)
        started_at = self._clock.now()
        self._git.merge(run.pull_request)
        note = f"Člověk schválil a mergnul PR #{run.pull_request.number}."
        return self._apply(run, _Decision(RunEvent.MERGE, run, note), None, "human", started_at)

    def halt(self, run_id: int, reason: str) -> RunSnapshot:
        """Kill switch: end a run that is still being worked on (escalation to a human)."""
        run = self._runs.get(run_id)
        if not run.state.needs_agent:
            return run
        decision = _Decision(RunEvent.ESCALATE, replace(run, end_reason=reason), reason)
        return self._apply(run, decision, None, "kill-switch", self._clock.now())

    # --- internals -------------------------------------------------------------

    def _call_agent(self, role: AgentRole, run: RunSnapshot) -> AgentResult:
        ctx = RunContext(
            run_id=run.id,
            ticket=run.ticket,
            attempt=run.failed_attempts + 1,
            spec=run.spec,
            test_file=run.test_file,
            diff=run.diff,
            feedback=run.feedback,
        )
        try:
            self._workspace.prepare(run.id)
            return self._runner.run(role, ctx)
        except AgentConfigurationError:
            raise  # e.g. an invalid API key: no retry will help, escalate right away
        except Exception as exc:  # a crashing agent or workspace is just a failed attempt
            return AgentResult(outcome=AgentOutcome.FAILED, summary=f"{type(exc).__name__}: {exc}")

    def _interpret(self, run: RunSnapshot, result: AgentResult) -> _Decision:
        outcome = result.outcome
        match run.state, outcome:
            case RunState.TRIAGE, AgentOutcome.SPEC_READY if result.spec.strip():
                return _Decision(
                    RunEvent.SPEC_READY, replace(run, spec=result.spec), "Specifikace připravena."
                )
            case RunState.TRIAGE, AgentOutcome.REJECTED:
                reason = f"Triage ticket odmítla: {result.summary or 'bez udání důvodu'}"
                return _Decision(RunEvent.REJECT, replace(run, end_reason=reason), reason)
            case RunState.TRIAGE, AgentOutcome.TOO_COMPLEX:
                reason = f"Odhad složitosti nad limit továrny: {result.summary or '—'}"
                return _Decision(RunEvent.ESCALATE, replace(run, end_reason=reason), reason)

            case RunState.REPRODUCING, AgentOutcome.TEST_RED:
                return self._check_red_test(run, result.test_file.strip())

            case RunState.FIXING, AgentOutcome.PATCH_READY:
                return self._check_patch(run)

            case RunState.REVIEWING, AgentOutcome.APPROVED:
                return _Decision(RunEvent.APPROVED, run, "Recenzent schválil změnu.")
            case RunState.REVIEWING, AgentOutcome.CHANGES_REQUESTED:
                rounds = run.review_rounds + 1
                updated = replace(run, review_rounds=rounds)
                if self._guard.review_rounds_exhausted(rounds):
                    reason = f"Recenzent vrátil práci už {rounds}×, limit vyčerpán."
                    return _Decision(RunEvent.ESCALATE, replace(updated, end_reason=reason), reason)
                return _Decision(
                    RunEvent.CHANGES_REQUESTED,
                    updated,
                    f"Recenzent vrátil práci (kolo {rounds}).",
                    feedback=result.feedback,
                )

            case RunState.VALIDATING, AgentOutcome.PASSED:
                return self._integrate(run, result.summary)
            case RunState.VALIDATING, AgentOutcome.SCENARIO_FAILED:
                failures = run.holdout_failures + 1
                updated = replace(run, holdout_failures=failures)
                if self._guard.attempts_exhausted(failures):
                    reason = f"Holdout scénáře selhaly {failures}×, limit vyčerpán."
                    return _Decision(RunEvent.ESCALATE, replace(updated, end_reason=reason), reason)
                return _Decision(
                    RunEvent.HOLDOUT_FAILED,
                    updated,
                    f"Holdout scénář selhal ({failures}×), oprava se opakuje.",
                    feedback=result.feedback,
                )

        detail = f": {result.summary}" if result.summary else ""
        return _Decision(None, run, f"Neúspěšný pokus ({outcome.value}){detail}")

    def _check_red_test(self, run: RunSnapshot, test_file: str) -> _Decision:
        """Test-first (FR4): the workspace, not the agent, says whether the test is red."""
        if not test_file or not is_test_path(test_file):
            return _Decision(None, run, "Test-first: Reproduktor nedodal testovací soubor.")
        try:
            check = self._workspace.verify_red(run.id, test_file)
            lint = self._workspace.lint(run.id) if check.red else None
            if lint is not None and not lint.passed:
                self._workspace.revert(run.id)  # the next attempt starts from a clean copy
            elif check.red:
                self._workspace.checkpoint(run.id)
        except WorkspaceError as exc:
            return _Decision(None, run, f"Ověření reprodukčního testu selhalo: {exc}")
        if not check.red:
            note = f"Test-first: {test_file} na původním kódu neselhává ({check.detail})."
            return _Decision(None, run, note)
        if lint is not None and not lint.passed:
            note = f"Test {test_file} neprojde lintem jako v CI (ruff check): {lint.detail}"
            return _Decision(None, run, note)
        note = f"Červený test {test_file} dokazuje chybu ({check.detail})."
        return _Decision(RunEvent.TEST_RED, replace(run, test_file=test_file), note)

    def _check_patch(self, run: RunSnapshot) -> _Decision:
        """Test protection (FR5) and a green suite, both checked in the workspace."""
        try:
            changed = self._workspace.changed_files(run.id)
            touched = [path for path in changed if is_test_path(path)]
            if touched:
                self._workspace.revert(run.id)
                note = f"Programátor nesmí měnit testy, patch vrácen: {', '.join(touched)}."
                return _Decision(None, run, note)
            if not changed:
                return _Decision(None, run, "Patch nic nezměnil.")
            suite = self._workspace.run_suite(run.id)
            if not suite.passed:
                self._workspace.revert(run.id)
                return _Decision(
                    None, run, f"Testy po opravě neprošly, patch vrácen: {suite.detail}"
                )
            lint = self._workspace.lint(run.id)
            if not lint.passed:
                self._workspace.revert(run.id)
                return _Decision(
                    None,
                    run,
                    f"Kód neprojde lintem jako v CI (ruff check), patch vrácen: {lint.detail}",
                )
            diff = self._workspace.diff(run.id)
        except WorkspaceError as exc:
            return _Decision(None, run, f"Kontrola patche selhala: {exc}")
        note = f"Patch připraven, celá sada testů je zelená ({', '.join(changed)})."
        return _Decision(RunEvent.PATCH_READY, replace(run, diff=diff), note)

    def _integrate(self, run: RunSnapshot, holdout_summary: str) -> _Decision:
        """Integrator: publish the change as a branch and open a pull request (FR7)."""
        branch = f"factory/run-{run.id}"
        title = f"Oprava: {run.ticket.title}"
        try:
            files = self._workspace.changes(run.id)
            self._git.publish_branch(branch, files, f"{title} (běh #{run.id})")
            pr = self._git.open_pull_request(
                branch, title, self._pr_body(run, files, holdout_summary)
            )
        except (GitHostingError, WorkspaceError) as exc:
            reason = f"Integrace selhala: {exc}"
            return _Decision(RunEvent.ESCALATE, replace(run, end_reason=reason), reason)
        note = f"Holdout scénáře prošly, otevřen PR #{pr.number}."
        if UNVERIFIED_WARNING in holdout_summary:
            note = f"{note} {UNVERIFIED_WARNING}"
        return _Decision(RunEvent.HOLDOUT_PASSED, replace(run, pull_request=pr), note)

    def _pr_body(self, run: RunSnapshot, files: Sequence[FileChange], holdout_summary: str) -> str:
        url = self._run_url_template.format(run_id=run.id)
        changed = "\n".join(
            f"- `{f.path}`{' (smazán)' if f.content is None else ''}" for f in files
        )
        return (
            f"Opravu připravila Dark Factory bez zásahu člověka; merge schvaluje člověk.\n\n"
            f"## Specifikace\n\n{run.spec}\n\n"
            f"## Změněné soubory\n\n{changed}\n\n"
            f"## Testy\n\n"
            f"- Reprodukční test `{run.test_file}` na původním kódu selhával, po opravě prochází.\n"
            f"- Celá sada testů je zelená, žádný existující test se nezměnil.\n"
            f"- Recenzent změnu schválil (kola review: {run.review_rounds}).\n"
            f"- {holdout_summary or 'Skryté scénáře prošly.'}\n\n"
            f"## Spotřeba\n\n{run.tokens} tokenů, {run.cost_usd} USD\n\n"
            f"Detail běhu: {url}\n"
        )

    def _apply(
        self,
        before: RunSnapshot,
        decision: _Decision,
        role: AgentRole | None,
        actor: str,
        started_at: datetime,
        result: AgentResult | None = None,
    ) -> RunSnapshot:
        run = decision.run
        event = decision.event
        note = decision.note
        attempt = before.failed_attempts + 1

        if event is None:
            failed = run.failed_attempts + 1
            if self._guard.attempts_exhausted(failed):
                limit = self._guard.limits.max_attempts_per_step
                note = f"{note} Vyčerpány pokusy ({failed}/{limit})."
                event = RunEvent.ESCALATE
                run = replace(run, failed_attempts=failed, end_reason=note)
            else:
                run = replace(run, failed_attempts=failed, feedback=note)

        if event is not None:
            new_state = next_state(run.state, event)
            run = replace(run, state=new_state)
            if event is not RunEvent.ESCALATE:
                run = replace(run, failed_attempts=0, feedback=decision.feedback)

        finished_at = self._clock.now()
        if run.state.is_terminal:
            run = replace(run, finished_at=finished_at)

        self._runs.save(run)
        self._runs.add_step(
            run.id,
            StepRecord(
                role=role,
                actor=actor,
                attempt=attempt,
                state_before=before.state,
                state_after=run.state,
                outcome=result.outcome.value if result else (event.value if event else ""),
                note=note,
                started_at=started_at,
                finished_at=finished_at,
                result=result,
            ),
        )
        if before.state.needs_agent and not run.state.needs_agent:
            # No agent will touch this run again: free the working copy and its builds.
            with suppress(WorkspaceError):
                self._workspace.discard(run.id)
        return run

    def _usage(self, run: RunSnapshot, now: datetime) -> RunUsage:
        return RunUsage(
            tokens=run.tokens,
            cost_usd=run.cost_usd,
            elapsed_seconds=(now - run.started_at).total_seconds(),
        )
