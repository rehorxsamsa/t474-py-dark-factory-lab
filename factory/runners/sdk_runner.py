"""Variant B: the agent runs in agent-runner (Claude Agent SDK); we call its POST /run.

The role's prompt, task message and output schema are the same as in variant A
(`runners.roles`), so the two variants differ only in who drives the tool loop.
"""

import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from core.agents import (
    AgentConfigurationError,
    AgentOutcome,
    AgentResult,
    AgentRole,
    RunContext,
    Usage,
)
from runners.roles import OUTPUTS, Audit, output_schema, task_message


class AgentSdkRunner:
    def __init__(
        self,
        http: httpx.Client,
        prompts_dir: Path,
        model: str,
        effort: str,
        max_turns: int,
        max_budget_usd: Decimal,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = http
        self._prompts_dir = prompts_dir
        self._model = model
        self._effort = effort
        self._max_turns = max_turns
        self._max_budget_usd = max_budget_usd
        self._clock = clock

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
        output_model = OUTPUTS[role]  # KeyError: this role has no SDK agent yet
        system = (self._prompts_dir / f"{role.value}.md").read_text(encoding="utf-8")
        task = task_message(role, ctx)
        payload = {
            "run_id": ctx.run_id,
            "role": role.value,
            "system_prompt": system,
            "task": task,
            "output_schema": output_schema(output_model),
            "model": self._model,
            "effort": self._effort,
            "max_turns": self._max_turns,
            "max_budget_usd": float(self._max_budget_usd),
        }
        prompt = f"{system}\n\n---\n\n{task}"
        started = self._clock()
        try:
            response = self._http.post("/run", json=payload)
        except httpx.HTTPError as exc:
            return _failed(f"agent-runner je nedostupný: {exc}", prompt, started, self._clock)
        if response.status_code != 200:
            detail = response.text[:500]
            reason = f"agent-runner vrátil {response.status_code}: {detail}"
            return _failed(reason, prompt, started, self._clock)

        body: dict[str, Any] = response.json()
        audit = Audit(
            usage=_usage(body),
            duration_ms=int(body.get("duration_ms") or (self._clock() - started) * 1000),
            prompt=prompt,
            tools=_tools_used(str(body.get("transcript", ""))),
            output=str(body.get("transcript", "")),
            model=self._model,
        )
        if body.get("api_error_status") in (401, 403):
            raise AgentConfigurationError(
                f"API odmítlo klíč agent-runneru ({body['api_error_status']})."
            )
        if not body.get("ok"):
            errors = "; ".join(str(e) for e in body.get("errors", [])) or "bez podrobností"
            summary = f"Agent SDK skončil neúspěšně ({body.get('subtype')}): {errors}"
            return AgentResult(outcome=AgentOutcome.FAILED, summary=summary, **audit.fields())
        try:
            parsed = output_model.model_validate(body.get("structured_output"))
        except ValidationError as exc:
            summary = f"Neplatný strukturovaný výstup: {exc.error_count()} chyb."
            return AgentResult(outcome=AgentOutcome.FAILED, summary=summary, **audit.fields())
        return parsed.to_result(audit)


def _usage(body: dict[str, Any]) -> Usage:
    usage = body.get("usage") or {}
    total_input = sum(
        int(usage.get(key, 0))
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    return Usage(
        input_tokens=total_input,
        output_tokens=int(usage.get("output_tokens", 0)),
        cost_usd=Decimal(str(body.get("total_cost_usd") or 0)),
    )


def _tools_used(transcript: str) -> tuple[str, ...]:
    names = [line[2:].split(" ", 1)[0] for line in transcript.splitlines() if line.startswith("→ ")]
    return tuple(dict.fromkeys(names))


def _failed(reason: str, prompt: str, started: float, clock: Callable[[], float]) -> AgentResult:
    return AgentResult(
        outcome=AgentOutcome.FAILED,
        summary=reason,
        prompt=prompt,
        duration_ms=int((clock() - started) * 1000),
        output=f"[konec] {reason}",
    )
