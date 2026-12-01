"""run_agent, build_options and the HTTP wrapper with a fake query – no SDK process, no API."""

import json
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from claude_agent_sdk.types import HookContext, HookInput
from fastapi.testclient import TestClient

from runner.agent import RunRequest, build_options, run_agent
from runner.app import create_app
from runner.sandbox_tools import build_server, call_sandbox

SCHEMA = {
    "type": "object",
    "properties": {"status": {"type": "string"}},
    "required": ["status"],
    "additionalProperties": False,
}


def request(role: str = "programmer") -> RunRequest:
    return RunRequest.model_validate(
        {
            "run_id": 1,
            "role": role,
            "system_prompt": "Jsi Programátor.",
            "task": "Oprav chybu.",
            "output_schema": SCHEMA,
            "model": "claude-opus-5-5",
        }
    )


def result_message(**overrides: Any) -> ResultMessage:
    fields: dict[str, Any] = {
        "subtype": "success",
        "duration_ms": 1234,
        "duration_api_ms": 1000,
        "is_error": False,
        "num_turns": 4,
        "session_id": "s1",
        "total_cost_usd": 0.0421,
        "usage": {"input_tokens": 10, "output_tokens": 300, "cache_read_input_tokens": 9000},
        "structured_output": {"status": "patch_ready"},
    }
    fields.update(overrides)
    return ResultMessage(**fields)


def scripted(messages: Sequence[Message]) -> Any:
    async def query(task: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        for message in messages:
            yield message

    return query


CONVERSATION: list[Message] = [
    AssistantMessage(
        content=[
            TextBlock(text="Podívám se na pricing."),
            ToolUseBlock(id="t1", name="Read", input={"file_path": "shop/pricing.py"}),
        ],
        model="claude-opus-5-5",
    ),
    UserMessage(content=[ToolResultBlock(tool_use_id="t1", content="def with_vat(a): ...")]),
    UserMessage(
        content=[
            ToolResultBlock(
                tool_use_id="t2", content=[{"type": "text", "text": "boom"}], is_error=True
            )
        ]
    ),
]


async def test_run_agent_returns_structured_output_and_transcript(tmp_path: Path) -> None:
    response = await run_agent(
        request(), ClaudeAgentOptions(), scripted([*CONVERSATION, result_message()])
    )

    assert response.ok is True
    assert response.structured_output == {"status": "patch_ready"}
    assert response.num_turns == 4
    assert response.total_cost_usd == pytest.approx(0.0421)
    assert response.usage["cache_read_input_tokens"] == 9000
    assert "→ Read" in response.transcript and "shop/pricing.py" in response.transcript
    assert "CHYBA: boom" in response.transcript


@pytest.mark.parametrize(
    "overrides",
    [
        {"is_error": True, "subtype": "error_max_turns", "structured_output": None},
        {"subtype": "error_max_structured_output_retries", "structured_output": None},
        {"structured_output": "not a dict"},
    ],
)
async def test_run_agent_failures(overrides: dict[str, Any]) -> None:
    response = await run_agent(
        request(), ClaudeAgentOptions(), scripted([result_message(**overrides)])
    )

    assert response.ok is False
    assert response.structured_output is None


async def test_run_agent_without_result() -> None:
    response = await run_agent(request(), ClaudeAgentOptions(), scripted(CONVERSATION))

    assert response.ok is False
    assert response.subtype == "error_no_result"


async def test_options_lock_down_the_harness(tmp_path: Path) -> None:
    async with httpx.AsyncClient(base_url="http://sandbox") as http:
        server = build_server(http, 1, "programmer")
        options = build_options(request(), tmp_path, server, lambda path: False)

    assert options.tools == ["Read", "Glob", "Grep", "Write", "Edit"]
    assert "Bash" in options.disallowed_tools and "WebFetch" in options.disallowed_tools
    assert "mcp__factory__run_pytest" in options.allowed_tools
    assert options.permission_mode == "dontAsk"
    assert options.setting_sources == []
    assert options.cwd == str(tmp_path)
    assert options.output_format == {"type": "json_schema", "schema": SCHEMA}
    assert isinstance(options.system_prompt, str)
    assert options.system_prompt.startswith("Jsi Programátor.")
    assert "mcp__factory__run_pytest" in options.system_prompt


async def test_pre_tool_use_hook_denies_by_policy(tmp_path: Path) -> None:
    async with httpx.AsyncClient(base_url="http://sandbox") as http:
        options = build_options(
            request(), tmp_path, build_server(http, 1, "programmer"), lambda p: False
        )
    assert options.hooks is not None
    hook = options.hooks["PreToolUse"][0].hooks[0]

    def hook_input(tool: str, path: str) -> HookInput:
        raw = {
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": {"file_path": path},
        }
        return cast(HookInput, raw)

    context = cast(HookContext, {"signal": None})
    denied: dict[str, Any] = dict(await hook(hook_input("Write", "tests/test_x.py"), "t1", context))
    allowed = await hook(hook_input("Edit", "shop/cart.py"), "t2", context)

    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "jen do shop/" in denied["hookSpecificOutput"]["permissionDecisionReason"]
    assert allowed == {}


async def test_sandbox_tool_calls_the_sandbox() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"ok": False, "output": "exit code 1\n1 failed"})

    async with httpx.AsyncClient(
        base_url="http://sandbox", transport=httpx.MockTransport(handler)
    ) as http:
        result = await call_sandbox(
            http, 7, "reproducer", "run_pytest", {"path": "tests/test_x.py"}
        )

    assert seen[0].url.path == "/workspaces/7/tools/run_pytest"
    assert json.loads(seen[0].content) == {
        "role": "reproducer",
        "input": {"path": "tests/test_x.py"},
    }
    assert result == {
        "content": [{"type": "text", "text": "exit code 1\n1 failed"}],
        "is_error": True,
    }


async def test_unreachable_sandbox_is_tool_error() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    async with httpx.AsyncClient(
        base_url="http://sandbox", transport=httpx.MockTransport(handler)
    ) as http:
        result = await call_sandbox(http, 7, "programmer", "run_mypy", {})

    assert result["is_error"] is True


def test_http_run_needs_existing_workspace(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path, "http://sandbox", scripted([result_message()])))

    response = client.post("/run", json=request().model_dump())

    assert response.status_code == 409


def test_http_run_end_to_end_with_fake_query(tmp_path: Path) -> None:
    (tmp_path / "run-1" / ".git").mkdir(parents=True)
    app = create_app(
        tmp_path, "http://sandbox", scripted([result_message()]), tracker=lambda ws: lambda p: False
    )
    client = TestClient(app)

    response = client.post("/run", json=request().model_dump())

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert client.get("/health").json() == {"status": "ok"}


def test_http_run_rejects_unknown_role(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path, "http://sandbox", scripted([])))

    body = {**request().model_dump(), "role": "validator"}

    assert client.post("/run", json=body).status_code == 422
