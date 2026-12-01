"""Which tool call a role may make – the same rules as the sandbox enforces in variant A.

The SDK's own permission rules (`tools`, `allowed_tools`, `dontAsk`) already
limit the tool set; this PreToolUse policy adds the path rules on top, as a
second, independently tested line of defence.
"""

from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any, Literal

Role = Literal["triage", "reproducer", "programmer", "reviewer"]

MCP_SERVER = "factory"
STRUCTURED_OUTPUT = "StructuredOutput"  # the SDK's internal tool for output_format


def mcp(name: str) -> str:
    return f"mcp__{MCP_SERVER}__{name}"


READ_TOOLS = ("Read", "Glob", "Grep")
WRITE_TOOLS = ("Write", "Edit")

BUILTIN_TOOLS: dict[Role, tuple[str, ...]] = {
    "triage": READ_TOOLS,
    "reviewer": READ_TOOLS,
    "reproducer": READ_TOOLS + WRITE_TOOLS,
    "programmer": READ_TOOLS + WRITE_TOOLS,
}

SANDBOX_TOOLS: dict[Role, tuple[str, ...]] = {
    "triage": (),
    "reviewer": (),
    "reproducer": ("run_pytest",),
    "programmer": ("run_pytest", "run_ruff", "run_mypy"),
}

# Never available: no shell (it would run model-written code next to the API key),
# no network, no sub-agents.
FORBIDDEN_TOOLS = ("Bash", "WebFetch", "WebSearch", "Agent", "Task", "NotebookEdit", "Skill")


def allowed_tool_names(role: Role) -> list[str]:
    return [*BUILTIN_TOOLS[role], *(mcp(name) for name in SANDBOX_TOOLS[role]), STRUCTURED_OUTPUT]


class PathError(ValueError):
    pass


def relative_inside(workspace: Path, raw: str) -> PurePosixPath:
    """Turn an absolute or relative path into one relative to the working copy, or refuse."""
    if not raw or "\0" in raw:
        raise PathError("Prázdná nebo neplatná cesta.")
    root = workspace.resolve()
    candidate = Path(raw) if raw.startswith("/") else workspace / raw
    target = candidate.resolve()
    if target != root and not target.is_relative_to(root):
        raise PathError(f"Cesta {raw} je mimo pracovní kopii.")
    relative = PurePosixPath(target.relative_to(root).as_posix())
    if ".git" in relative.parts:
        raise PathError("Do adresáře .git agent nesahá.")
    return relative


def decide(
    role: Role,
    tool: str,
    tool_input: Mapping[str, Any],
    workspace: Path,
    tracked_at_baseline: Callable[[str], bool],
) -> str | None:
    """Return a Czech reason to deny the call, or None to let it through."""
    if tool not in allowed_tool_names(role):
        return f"Nástroj {tool} není pro roli {role} povolen."
    try:
        if tool in ("Read", "Write", "Edit"):
            path = relative_inside(workspace, str(tool_input.get("file_path", "")))
            if tool != "Read":
                return _write_rule(role, path, tracked_at_baseline)
        elif tool in ("Glob", "Grep"):
            if tool_input.get("path"):
                relative_inside(workspace, str(tool_input["path"]))
            pattern = str(tool_input.get("pattern", ""))  # Grep's pattern is a regex, not a path
            if tool == "Glob":
                if ".." in PurePosixPath(pattern).parts:
                    return "Vzor nesmí obsahovat '..'."
                if pattern.startswith("/"):
                    relative_inside(workspace, pattern.split("*", 1)[0].rstrip("/") or "/")
    except PathError as exc:
        return str(exc)
    return None


def _write_rule(
    role: Role, path: PurePosixPath, tracked_at_baseline: Callable[[str], bool]
) -> str | None:
    if role == "reproducer":
        if (
            path.parts[:1] != ("tests",)
            or not path.name.startswith("test_")
            or path.suffix != ".py"
        ):
            return "Reproduktor smí zapisovat jen nové soubory tests/test_*.py."
        if tracked_at_baseline(path.as_posix()):
            return f"Existující test {path} se nesmí měnit – vytvoř nový soubor."
        return None
    if role == "programmer":
        if path.parts[:1] != ("shop",) or path.suffix not in (".py", ".html"):
            return "Programátor smí zapisovat jen do shop/ (soubory .py a .html)."
        if "tests" in path.parts or path.name.startswith("test_") or path.name == "conftest.py":
            return "Programátor nesmí vytvářet ani měnit testy."
        return None
    return f"Role {role} nesmí zapisovat."
