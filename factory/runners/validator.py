"""Validator: deterministic code, not an LLM – runs the hidden scenarios against staging.

Only this module reads `holdout/`; the scenarios never reach a prompt, the
sandbox or the agent runner.
"""

import time
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx
import yaml
from pydantic import TypeAdapter

from core.agents import AgentOutcome, AgentResult, AgentRole, RunContext
from core.holdout import Scenario, ScenarioResult, Verdict, compare_body, evaluate

SCENARIO_LIST = TypeAdapter(list[Scenario])


def load_scenarios(directory: Path) -> list[Scenario]:
    """All `*.yaml` files in sorted order; ids must be unique."""
    scenarios: list[Scenario] = []
    for file in sorted(directory.glob("*.yaml")):
        scenarios.extend(SCENARIO_LIST.validate_python(yaml.safe_load(file.read_text("utf-8"))))
    ids = [scenario.id for scenario in scenarios]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"Duplicitní id holdout scénářů: {', '.join(duplicates)}")
    return scenarios


class Builds(Protocol):
    """Where the original and the patched build come from (the sandbox)."""

    def release(self, run_id: int, ref: str) -> str: ...


class Staging(Protocol):
    def deploy(self, path: str) -> None: ...


class StagingClient:
    """Deploys builds into one staging slot (D104)."""

    def __init__(self, http: httpx.Client, slot: int = 0) -> None:
        self._http = http
        self._slot = slot

    def deploy(self, path: str) -> None:
        response = self._http.post(f"/slots/{self._slot}/deploy", json={"path": path})
        if response.status_code != 200:
            raise RuntimeError(f"Staging nenasadil {path}: {response.text[:500]}")


@dataclass(frozen=True, slots=True)
class StagingSlot:
    """One staging slot reserved for one validation: where to deploy, where the shop answers."""

    staging: Staging
    shop: httpx.Client


def shop_url_for_slot(base_url: str, slot: int) -> str:
    """Slot n serves the shop on the base port + n (http://staging:8000 → :8001 …)."""
    parts = urlsplit(base_url)
    port = (parts.port or 80) + slot
    return urlunsplit(parts._replace(netloc=f"{parts.hostname}:{port}"))


def pick_free_slot(try_lock: Callable[[int], bool], count: int) -> int | None:
    """The first slot whose lock could be taken, or None when all are busy."""
    return next((slot for slot in range(count) if try_lock(slot)), None)


def run_scenario(shop: httpx.Client, scenario: Scenario) -> ScenarioResult:
    for number, step in enumerate(scenario.steps, start=1):
        label = f"krok {number} {step.method} {step.path}"
        try:
            response = shop.request(step.method, step.path, json=step.json_body)
        except httpx.HTTPError as exc:
            return _result(scenario, False, f"{label}: {type(exc).__name__}")
        if step.status is not None and response.status_code != step.status:
            detail = f"{label}: status čekán {step.status}, vrácen {response.status_code}"
            return _result(scenario, False, detail)
        if step.expect:
            try:
                body = response.json()
            except ValueError:
                return _result(scenario, False, f"{label}: odpověď není JSON")
            problems = compare_body(step.expect, body)
            if problems:
                return _result(scenario, False, f"{label}: {'; '.join(problems)}")
    return _result(scenario, True)


def _result(scenario: Scenario, passed: bool, detail: str = "") -> ScenarioResult:
    return ScenarioResult(scenario.id, scenario.group, scenario.title, passed, detail)


class HoldoutValidator:
    """`AgentRunner` for the Validator role."""

    def __init__(
        self,
        scenarios: Sequence[Scenario],
        builds: Builds,
        slot: Callable[[], AbstractContextManager[StagingSlot]],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._scenarios = list(scenarios)
        self._builds = builds
        self._slot = slot
        self._clock = clock

    def run(self, role: AgentRole, ctx: RunContext) -> AgentResult:
        if role is not AgentRole.VALIDATOR:
            raise KeyError(role)
        started = self._clock()
        with self._slot() as slot:  # a free staging slot; other validations use the others
            baseline = self._run_all(slot, self._builds.release(ctx.run_id, "baseline"))
            current = self._run_all(slot, self._builds.release(ctx.run_id, "current"))
        verdict: Verdict = evaluate(baseline, current)
        return AgentResult(
            outcome=AgentOutcome.PASSED if verdict.passed else AgentOutcome.SCENARIO_FAILED,
            summary=verdict.summary,
            feedback=verdict.feedback,
            tools=("staging",),
            duration_ms=int((self._clock() - started) * 1000),
            output=f"{verdict.summary}\n\n{verdict.report}",
        )

    def _run_all(self, slot: StagingSlot, build: str) -> list[ScenarioResult]:
        results = []
        for scenario in self._scenarios:
            slot.staging.deploy(build)  # fresh process = clean global state per scenario
            results.append(run_scenario(slot.shop, scenario))
        return results
