"""AgentSdkRunner against a mocked agent-runner – no SDK process, no API call."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

from core.agents import AgentOutcome, AgentRole, RunContext
from runners.sdk_runner import AgentSdkRunner
from tests.support import TICKET

PROMPTS = Path(__file__).resolve().parent.parent.parent / "prompts"
CTX = RunContext(run_id=9, ticket=TICKET, attempt=1)
TRIAGE = {
    "decision": "spec_ready",
    "complexity": "small",
    "spec": "Sleva z ceny bez DPH.",
    "reason": "Chyba v discount_amount.",
}


def body(**overrides: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "ok": True,
        "structured_output": TRIAGE,
        "subtype": "success",
        "num_turns": 5,
        "duration_ms": 15_000,
        "total_cost_usd": 0.0731,
        "usage": {
            "input_tokens": 20,
            "cache_creation_input_tokens": 3000,
            "cache_read_input_tokens": 12_000,
            "output_tokens": 900,
        },
        "transcript": "→ Glob {}\n    ok: shop/x.py\n→ Read {}\n→ Glob {}",
        "errors": [],
    }
    result.update(overrides)
    return result


def make_runner(handler: Any) -> tuple[AgentSdkRunner, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        response: httpx.Response = handler(request)
        return response

    http = httpx.Client(base_url="http://runner", transport=httpx.MockTransport(recording))
    runner = AgentSdkRunner(http, PROMPTS, "claude-opus-5-5", "medium", 30, Decimal("5"))
    return runner, seen


def test_successful_run_maps_to_agent_result() -> None:
    runner, seen = make_runner(lambda r: httpx.Response(200, json=body()))

    result = runner.run(AgentRole.TRIAGE, CTX)

    assert result.outcome is AgentOutcome.SPEC_READY
    assert result.spec == "Sleva z ceny bez DPH."
    assert result.usage.input_tokens == 15_020
    assert result.usage.output_tokens == 900
    assert result.usage.cost_usd == Decimal("0.0731")
    assert result.duration_ms == 15_000
    assert result.tools == ("Glob", "Read")
    assert result.prompt.startswith("Jsi Triage")
    payload = json.loads(seen[0].content)
    assert seen[0].url.path == "/run"
    assert payload["run_id"] == 9 and payload["role"] == "triage"
    assert payload["model"] == "claude-opus-5-5" and payload["effort"] == "medium"
    assert payload["max_turns"] == 30 and payload["max_budget_usd"] == 5.0
    assert "<ticket>" in payload["task"]
    assert payload["output_schema"]["additionalProperties"] is False
    assert payload["system_prompt"].startswith("Jsi Triage")


def test_unsuccessful_sdk_run_is_failed_attempt_with_usage() -> None:
    reply = body(ok=False, subtype="error_max_turns", structured_output=None, errors=["limit"])
    runner, _ = make_runner(lambda r: httpx.Response(200, json=reply))

    result = runner.run(AgentRole.PROGRAMMER, CTX)

    assert result.outcome is AgentOutcome.FAILED
    assert "error_max_turns" in result.summary and "limit" in result.summary
    assert result.usage.cost_usd == Decimal("0.0731")  # spent money is still accounted


def test_invalid_structured_output_is_failed() -> None:
    reply = body(structured_output={"decision": "maybe"})
    runner, _ = make_runner(lambda r: httpx.Response(200, json=reply))

    result = runner.run(AgentRole.TRIAGE, CTX)

    assert result.outcome is AgentOutcome.FAILED
    assert "Neplatný strukturovaný výstup" in result.summary


def test_http_error_and_unreachable_runner_are_failed() -> None:
    conflict, _ = make_runner(lambda r: httpx.Response(409, json={"detail": "chybí kopie"}))

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    down, _ = make_runner(refuse)

    assert "409" in conflict.run(AgentRole.TRIAGE, CTX).summary
    assert "nedostupný" in down.run(AgentRole.TRIAGE, CTX).summary


def test_reproducer_output_maps_test_file() -> None:
    reply = body(
        structured_output={"status": "test_red", "test_file": "tests/test_x.py", "summary": "s"}
    )
    runner, _ = make_runner(lambda r: httpx.Response(200, json=reply))

    result = runner.run(AgentRole.REPRODUCER, CTX)

    assert result.outcome is AgentOutcome.TEST_RED
    assert result.test_file == "tests/test_x.py"


def test_rejected_key_in_agent_runner_is_a_configuration_error() -> None:
    import pytest

    from core.agents import AgentConfigurationError

    reply = body(
        ok=False, subtype="error_during_execution", structured_output=None, api_error_status=401
    )
    runner, _ = make_runner(lambda r: httpx.Response(200, json=reply))

    with pytest.raises(AgentConfigurationError, match="401"):
        runner.run(AgentRole.TRIAGE, CTX)
