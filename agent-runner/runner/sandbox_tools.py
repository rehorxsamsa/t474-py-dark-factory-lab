"""pytest, ruff and mypy as MCP tools that execute in agent-sandbox, not here.

Model-written test code therefore never runs in this container, which holds
the API key. The sandbox works on the same shared working copy.
"""

from typing import Any

import httpx
from claude_agent_sdk import SdkMcpTool, create_sdk_mcp_server, tool
from claude_agent_sdk.types import McpSdkServerConfig

from runner.policy import MCP_SERVER, SANDBOX_TOOLS, Role

DESCRIPTIONS = {
    "run_pytest": (
        "Spustí pytest v pracovní kopii. `path` vybere jeden testovací soubor, prázdný řetězec "
        "celou sadu. Vrátí návratový kód (0 = vše prošlo, 1 = některý test selhal) a výstup."
    ),
    "run_ruff": "Spustí `ruff check` nad adresářem shop/.",
    "run_mypy": "Spustí `mypy` nad adresářem shop/.",
}
SCHEMAS: dict[str, dict[str, Any]] = {
    "run_pytest": {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
        "additionalProperties": False,
    },
    "run_ruff": {"type": "object", "properties": {}, "additionalProperties": False},
    "run_mypy": {"type": "object", "properties": {}, "additionalProperties": False},
}


async def call_sandbox(
    http: httpx.AsyncClient, run_id: int, role: Role, name: str, args: dict[str, Any]
) -> dict[str, Any]:
    """One tool call in the sandbox, as an MCP tool result."""
    try:
        response = await http.post(
            f"/workspaces/{run_id}/tools/{name}", json={"role": role, "input": args}
        )
    except httpx.HTTPError as exc:
        return _text(f"Sandbox je nedostupný: {exc}", error=True)
    if response.status_code != 200:
        return _text(f"Sandbox odmítl volání ({response.status_code}): {response.text}", True)
    body = response.json()
    return _text(str(body["output"]) or "(prázdný výstup)", error=not body["ok"])


def build_server(http: httpx.AsyncClient, run_id: int, role: Role) -> McpSdkServerConfig:
    tools: list[SdkMcpTool[Any]] = []
    for name in SANDBOX_TOOLS[role]:

        async def handler(args: dict[str, Any], name: str = name) -> dict[str, Any]:
            return await call_sandbox(http, run_id, role, name, args)

        tools.append(tool(name, DESCRIPTIONS[name], SCHEMAS[name])(handler))
    return create_sdk_mcp_server(MCP_SERVER, tools=tools)


def _text(text: str, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "is_error": error}
