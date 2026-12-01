"""Allowlist of tools per agent role and the tools themselves.

The model never gets a shell: it can only call these named tools, each one
validated here, with write access limited to one directory per role.
"""

from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sandbox.workspace import PRODUCTION_DIR, UnsafePathError, Workspaces, resolve_inside

MAX_READ_BYTES = 200_000
MAX_WRITE_CHARS = 200_000
TEST_DIR = "tests"


class Role(StrEnum):
    TRIAGE = "triage"
    REPRODUCER = "reproducer"
    PROGRAMMER = "programmer"
    REVIEWER = "reviewer"


ROLE_TOOLS: dict[Role, frozenset[str]] = {
    Role.TRIAGE: frozenset({"list_files", "read_file"}),
    Role.REVIEWER: frozenset({"list_files", "read_file"}),
    Role.REPRODUCER: frozenset({"list_files", "read_file", "write_file", "run_pytest"}),
    Role.PROGRAMMER: frozenset(
        {"list_files", "read_file", "write_file", "run_pytest", "run_ruff", "run_mypy"}
    ),
}


class ToolDeniedError(Exception):
    """The role may not use this tool at all (HTTP 403)."""


class ToolError(Exception):
    """The tool ran into a problem the model should see and fix (is_error result)."""


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListFilesInput(_Input):
    directory: str = ""


class ReadFileInput(_Input):
    path: str


class WriteFileInput(_Input):
    path: str
    content: Annotated[str, Field(max_length=MAX_WRITE_CHARS)]


class RunPytestInput(_Input):
    path: str = ""


class NoInput(_Input):
    pass


INPUTS: dict[str, type[_Input]] = {
    "list_files": ListFilesInput,
    "read_file": ReadFileInput,
    "write_file": WriteFileInput,
    "run_pytest": RunPytestInput,
    "run_ruff": NoInput,
    "run_mypy": NoInput,
}


def execute(workspaces: Workspaces, run_id: int, role: Role, tool: str, raw: dict[str, Any]) -> str:
    """Run one tool call; raises ToolDeniedError or ToolError, returns text for the model."""
    if tool not in ROLE_TOOLS[role]:
        raise ToolDeniedError(f"Nástroj {tool!r} není pro roli {role.value} povolen.")
    try:
        args = INPUTS[tool].model_validate(raw)
    except ValidationError as exc:
        raise ToolError(f"Neplatný vstup nástroje {tool}: {exc.errors()}") from exc
    try:
        return _dispatch(workspaces, run_id, role, tool, args)
    except UnsafePathError as exc:
        raise ToolError(str(exc)) from exc


def _dispatch(workspaces: Workspaces, run_id: int, role: Role, tool: str, args: _Input) -> str:
    path = workspaces.require(run_id)
    match args:
        case ListFilesInput(directory=directory):
            prefix = directory.strip("/")
            files = workspaces.list_files(run_id)
            selected = [f for f in files if not prefix or f.startswith(prefix + "/")]
            return "\n".join(selected) or "(žádné soubory)"
        case ReadFileInput(path=relative):
            target = resolve_inside(path, relative)
            if not target.is_file():
                raise ToolError(f"Soubor {relative} neexistuje.")
            data = target.read_bytes()
            if len(data) > MAX_READ_BYTES:
                raise ToolError(f"Soubor {relative} je příliš velký ({len(data)} B).")
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ToolError(f"Soubor {relative} není text v UTF-8.") from exc
        case WriteFileInput(path=relative, content=content):
            _check_write(workspaces, run_id, role, relative)
            target = resolve_inside(path, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Zapsáno {len(content)} znaků do {relative}."
        case RunPytestInput(path=relative):
            if relative:
                resolve_inside(path, relative)
            result = workspaces.pytest(run_id, relative)
            return f"exit code {result.exit_code}\n{result.output}"
        case NoInput() if tool == "run_ruff":
            result = workspaces.ruff(run_id)
            return f"exit code {result.exit_code}\n{result.output}"
        case NoInput() if tool == "run_mypy":
            result = workspaces.mypy(run_id)
            return f"exit code {result.exit_code}\n{result.output}"
    raise ToolError(f"Neznámý nástroj {tool!r}.")  # pragma: no cover – INPUTS covers all


def _check_write(workspaces: Workspaces, run_id: int, role: Role, relative: str) -> None:
    pure = PurePosixPath(relative)
    if role is Role.REPRODUCER:
        if pure.parts[:1] != (TEST_DIR,) or not pure.name.startswith("test_"):
            raise ToolError("Reproduktor smí zapisovat jen nové soubory tests/test_*.py.")
        if pure.suffix != ".py":
            raise ToolError("Reproduktor smí zapisovat jen soubory .py.")
        if workspaces.tracked_at_baseline(run_id, relative):
            raise ToolError(f"Existující test {relative} se nesmí měnit – vytvoř nový soubor.")
        return
    if role is Role.PROGRAMMER:
        if pure.parts[:1] != (PRODUCTION_DIR,) or pure.suffix not in {".py", ".html"}:
            raise ToolError("Programátor smí zapisovat jen do shop/ (soubory .py a .html).")
        if "tests" in pure.parts or pure.name.startswith("test_") or pure.name == "conftest.py":
            raise ToolError("Programátor nesmí vytvářet ani měnit testy.")
        return
    raise ToolDeniedError(f"Role {role.value} nesmí zapisovat.")  # pragma: no cover
