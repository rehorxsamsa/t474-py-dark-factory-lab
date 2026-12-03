"""Replay variant: agents answer from a recording instead of a model (demo without cost).

Only the model is replaced. Recorded file writes go through the same sandbox tool
(`write_file`, with the role's write policy), and the orchestrator checks the red
test, test protection, the green suite, hidden scenarios on staging and the pull
request exactly as in variants A and B. A recording therefore has to hold up for
real; it cannot just claim success.
"""

import json
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from core.agents import (
    AgentConfigurationError,
    AgentOutcome,
    AgentResult,
    AgentRole,
    RunContext,
)
from core.diffs import PatchError, apply_patch, split_diff
from core.orchestrator import is_test_path
from runners.tools import ToolExecutor

RECORDED_ROLES = (AgentRole.TRIAGE, AgentRole.REPRODUCER, AgentRole.PROGRAMMER, AgentRole.REVIEWER)


class RecordedFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str
    content: str


class RecordedCall(BaseModel):
    """One agent call as it happened (or, for a scripted recording, as written for the demo)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: AgentRole
    outcome: AgentOutcome
    summary: str = ""
    spec: str = ""
    test_file: str = ""
    feedback: str = ""
    writes: tuple[RecordedFile, ...] = ()
    tools: tuple[str, ...] = ()
    prompt: str = ""
    output: str = ""
    duration_ms: int = Field(default=0, ge=0)


class Recording(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ticket_title: str
    source: str  # where the recording comes from, shown in the dashboard
    scripted: bool = False  # True: written by hand for the demo, not captured from a model
    calls: tuple[RecordedCall, ...]

    def calls_of(self, role: AgentRole) -> list[RecordedCall]:
        return [call for call in self.calls if call.role is role]


def load_recordings(directory: Path) -> dict[str, Recording]:
    """Recordings keyed by ticket title; a broken file is a configuration error."""
    recordings: dict[str, Recording] = {}
    for path in sorted(directory.glob("*.json")):
        recording = Recording.model_validate(json.loads(path.read_text(encoding="utf-8")))
        recordings[recording.ticket_title] = recording
    return recordings


# How many times the role was already called in the run (from the audit log).
CallHistory = Callable[[int, AgentRole], int]


class RecordedAgentRunner:
    def __init__(
        self,
        recordings: Mapping[str, Recording],
        tools: ToolExecutor,
        history: CallHistory,
        *,
        pause_seconds: float = 0.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._recordings = recordings
        self._tools = tools
        self._history = history
        self._pause = pause_seconds
        self._sleep = sleep

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
        recording = self._recordings.get(ctx.ticket.title)
        if recording is None:
            raise AgentConfigurationError(
                f"Pro ticket „{ctx.ticket.title}“ neexistuje záznam pro replay."
            )
        calls = recording.calls_of(role)
        index = self._history(ctx.run_id, role)
        if index >= len(calls):
            return AgentResult(
                outcome=AgentOutcome.FAILED,
                summary=f"Záznam už nemá další volání role {role.value}.",
            )
        call = calls[index]
        for file in call.writes:
            result = self._tools.execute(
                ctx.run_id, role, "write_file", {"path": file.path, "content": file.content}
            )
            if not result.ok:
                return AgentResult(
                    outcome=AgentOutcome.FAILED,
                    summary=f"Zápis {file.path} ze záznamu selhal: {result.output}",
                )
        if self._pause:
            self._sleep(self._pause)  # lets people follow the demo in the dashboard
        kind = "scénovaný záznam (napsaný pro demo)" if recording.scripted else "záznam"
        header = f"[Přehráno bez modelu – {kind}: {recording.source}]"
        return AgentResult(
            outcome=call.outcome,
            summary=call.summary,
            spec=call.spec,
            test_file=call.test_file,
            feedback=call.feedback,
            changed_files=tuple(f.path for f in call.writes),
            duration_ms=call.duration_ms,
            prompt=f"{header}\n\n{call.prompt}".strip(),
            tools=call.tools or (("write_file",) if call.writes else ()),
            output=f"{header}\n\n{call.output}".strip(),
        )


def recording_from_run(
    *,
    ticket_title: str,
    source: str,
    calls: Sequence[RecordedCall],
    diff: str,
    read_original: Callable[[str], str],
) -> Recording:
    """Turn a finished run (its audited calls and final diff) into a recording.

    The audit keeps no intermediate file versions, so the final diff is split by
    owner: test files go to the Reproducer's successful call, the rest to every
    successful Programmer call.
    """
    tests: list[RecordedFile] = []
    code: list[RecordedFile] = []
    for patch in split_diff(diff):
        original = "" if patch.is_new else read_original(patch.path)
        content = apply_patch(original, patch)
        if content is None:
            raise PatchError(f"Záznam neumí smazání souboru ({patch.path}).")
        target = tests if is_test_path(patch.path) else code
        target.append(RecordedFile(path=patch.path, content=content))
    red = [i for i, c in enumerate(calls) if c.outcome is AgentOutcome.TEST_RED]
    result: list[RecordedCall] = []
    for index, call in enumerate(calls):
        if call.role not in RECORDED_ROLES:
            continue
        if red and index == red[-1]:
            call = call.model_copy(update={"writes": tuple(tests)})
        elif call.outcome is AgentOutcome.PATCH_READY:
            call = call.model_copy(update={"writes": tuple(code)})
        result.append(call)
    return Recording(ticket_title=ticket_title, source=source, calls=tuple(result))
