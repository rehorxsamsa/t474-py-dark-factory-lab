"""Tool definitions the model sees, and the port that executes them.

The definitions are deterministic (fixed order, no timestamps) so that the
tools + system prompt prefix stays byte-identical and prompt caching works.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from anthropic.types.beta import BetaToolParam

from core.agents import AgentRole


def _tool(name: str, description: str, properties: dict[str, Any]) -> BetaToolParam:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


_TEXT = {"type": "string"}

TOOL_DEFINITIONS: dict[str, BetaToolParam] = {
    "list_files": _tool(
        "list_files",
        "Vypíše soubory repozitáře e-shopu. `directory` omezí výpis na adresář "
        "(např. `shop`); prázdný řetězec vypíše vše.",
        {"directory": _TEXT},
    ),
    "read_file": _tool(
        "read_file",
        "Vrátí celý obsah textového souboru repozitáře, cesta je relativní ke kořeni repa.",
        {"path": _TEXT},
    ),
    "write_file": _tool(
        "write_file",
        "Zapíše celý obsah souboru (přepíše ho). Kam smíš zapisovat, určuje tvoje role.",
        {"path": _TEXT, "content": _TEXT},
    ),
    "run_pytest": _tool(
        "run_pytest",
        "Spustí pytest. `path` vybere jeden testovací soubor, prázdný řetězec celou sadu. "
        "Vrátí návratový kód (0 = vše prošlo, 1 = některý test selhal) a výstup.",
        {"path": _TEXT},
    ),
    "run_ruff": _tool("run_ruff", "Spustí `ruff check` nad adresářem shop/.", {}),
    "run_mypy": _tool("run_mypy", "Spustí `mypy` nad adresářem shop/.", {}),
}

ROLE_TOOLS: dict[AgentRole, tuple[str, ...]] = {
    AgentRole.TRIAGE: ("list_files", "read_file"),
    AgentRole.REVIEWER: ("list_files", "read_file"),
    AgentRole.REPRODUCER: ("list_files", "read_file", "write_file", "run_pytest"),
    AgentRole.PROGRAMMER: (
        "list_files",
        "read_file",
        "write_file",
        "run_pytest",
        "run_ruff",
        "run_mypy",
    ),
}


def tools_for(role: AgentRole) -> list[BetaToolParam]:
    return [TOOL_DEFINITIONS[name] for name in ROLE_TOOLS[role]]


@dataclass(frozen=True, slots=True)
class ToolRunResult:
    ok: bool
    output: str


class ToolExecutor(Protocol):
    """Runs a tool the model asked for (the sandbox in production)."""

    def execute(
        self, run_id: int, role: AgentRole, name: str, tool_input: Mapping[str, Any]
    ) -> ToolRunResult: ...
