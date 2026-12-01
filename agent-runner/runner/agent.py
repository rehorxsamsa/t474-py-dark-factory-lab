"""Variant B: one agent run with the Claude Agent SDK (the Claude Code harness).

Compared with variant A we write no loop at all: the SDK drives the tool use,
we only choose the tools, the limits and the working directory.
"""

import json
import subprocess
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any, Literal

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookMatcher,
    Message,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from claude_agent_sdk.types import HookContext, HookInput, HookJSONOutput, McpSdkServerConfig
from pydantic import BaseModel, ConfigDict, Field

from runner.policy import BUILTIN_TOOLS, FORBIDDEN_TOOLS, Role, allowed_tool_names, decide

QueryFn = Callable[[str, ClaudeAgentOptions], AsyncIterator[Message]]

TOOL_NOTES: dict[Role, str] = {
    "reviewer": (
        "Pro čtení repozitáře máš nástroje Read, Glob a Grep; nic neměníš a nic nespouštíš."
    ),
    "triage": (
        "Pro čtení repozitáře máš nástroje Read, Glob a Grep; pracovní adresář je jeho kořen."
    ),
    "reproducer": (
        "Repozitář čteš nástroji Read, Glob a Grep, nový test zapíšeš nástrojem Write "
        "(jen nový soubor tests/test_*.py). Testy spouštěj nástrojem mcp__factory__run_pytest "
        "(parametr path = cesta k testu). Shell k dispozici není."
    ),
    "programmer": (
        "Repozitář čteš nástroji Read, Glob a Grep, opravu zapíšeš nástroji Edit nebo Write "
        "(jen v shop/). Testy spouštěj nástrojem mcp__factory__run_pytest (prázdný path = celá "
        "sada), statickou analýzu nástroji mcp__factory__run_ruff a mcp__factory__run_mypy. "
        "Shell k dispozici není."
    ),
}


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: int = Field(gt=0)
    role: Role
    system_prompt: str
    task: str
    output_schema: dict[str, Any]
    model: str
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    max_turns: int = Field(default=30, ge=1, le=200)
    max_budget_usd: float = Field(default=5.0, gt=0)


class RunResponse(BaseModel):
    ok: bool
    structured_output: dict[str, Any] | None
    subtype: str
    num_turns: int
    duration_ms: int
    total_cost_usd: float
    usage: dict[str, int]
    transcript: str
    errors: list[str]
    api_error_status: int | None = None


async def client_query(task: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
    """Default QueryFn: a ClaudeSDKClient session (needed for in-process MCP tools)."""
    async with ClaudeSDKClient(options=options) as client:
        await client.query(task)
        async for message in client.receive_response():
            yield message


def git_tracker(workspace: Path) -> Callable[[str], bool]:
    """Was `path` part of the original repository (tag factory-baseline)?"""

    def tracked(path: str) -> bool:
        result = subprocess.run(  # noqa: S603 – fixed argv, no shell
            ["git", "-C", str(workspace), "cat-file", "-e", f"factory-baseline:{path}"],  # noqa: S607
            capture_output=True,
            check=False,
        )
        return result.returncode == 0

    return tracked


def build_options(
    request: RunRequest,
    workspace: Path,
    mcp_server: McpSdkServerConfig,
    tracked_at_baseline: Callable[[str], bool],
) -> ClaudeAgentOptions:
    async def pre_tool_use(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        tool_name = str(hook_input.get("tool_name", ""))
        raw_input = hook_input.get("tool_input", {})
        tool_input = raw_input if isinstance(raw_input, dict) else {}
        reason = decide(request.role, tool_name, tool_input, workspace, tracked_at_baseline)
        if reason is None:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }

    return ClaudeAgentOptions(
        system_prompt=f"{request.system_prompt}\n\n## Nástroje\n\n{TOOL_NOTES[request.role]}",
        tools=list(BUILTIN_TOOLS[request.role]),
        allowed_tools=allowed_tool_names(request.role),
        disallowed_tools=list(FORBIDDEN_TOOLS),
        permission_mode="dontAsk",
        setting_sources=[],  # no user/project settings, CLAUDE.md or hooks from disk
        mcp_servers={"factory": mcp_server},
        hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[pre_tool_use])]},
        cwd=str(workspace),
        model=request.model,
        effort=request.effort,
        max_turns=request.max_turns,
        max_budget_usd=request.max_budget_usd,
        output_format={"type": "json_schema", "schema": request.output_schema},
    )


async def run_agent(
    request: RunRequest, options: ClaudeAgentOptions, query: QueryFn = client_query
) -> RunResponse:
    log: list[str] = []
    result: ResultMessage | None = None
    async for message in query(request.task, options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    log.append(
                        f"→ {block.name} {_short(json.dumps(block.input, ensure_ascii=False))}"
                    )
                elif isinstance(block, TextBlock) and block.text.strip():
                    log.append(f"[text] {_short(block.text)}")
        elif isinstance(message, UserMessage) and isinstance(message.content, list):
            for item in message.content:
                if isinstance(item, ToolResultBlock):
                    status = "CHYBA" if item.is_error else "ok"
                    log.append(f"    {status}: {_short(_content_text(item.content))}")
        elif isinstance(message, ResultMessage):
            result = message

    if result is None:
        return _failed(log, "Agent skončil bez výsledku.")
    usage = {
        key: int(value) for key, value in (result.usage or {}).items() if isinstance(value, int)
    }
    structured = result.structured_output if isinstance(result.structured_output, dict) else None
    ok = not result.is_error and structured is not None
    log.append(
        f"[výsledek] {result.subtype}, {result.num_turns} kol, "
        f"{result.total_cost_usd or 0:.6f} USD, usage {usage}"
    )
    return RunResponse(
        ok=ok,
        structured_output=structured,
        subtype=result.subtype,
        num_turns=result.num_turns,
        duration_ms=result.duration_ms,
        total_cost_usd=float(result.total_cost_usd or 0),
        usage=usage,
        transcript="\n".join(log),
        errors=[str(error) for error in (result.errors or [])],
        api_error_status=result.api_error_status,
    )


def _failed(log: list[str], reason: str) -> RunResponse:
    log.append(f"[konec] {reason}")
    return RunResponse(
        ok=False,
        structured_output=None,
        subtype="error_no_result",
        num_turns=0,
        duration_ms=0,
        total_cost_usd=0.0,
        usage={},
        transcript="\n".join(log),
        errors=[reason],
    )


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""


def _short(text: str, limit: int = 400) -> str:
    flat = text.replace("\n", "⏎ ")
    return flat if len(flat) <= limit else flat[:limit] + f"… (+{len(flat) - limit} znaků)"
