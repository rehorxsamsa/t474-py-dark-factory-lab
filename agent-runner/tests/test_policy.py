from pathlib import Path
from typing import Any

import pytest

from runner.policy import Role, allowed_tool_names, decide, mcp


def never_tracked(path: str) -> bool:
    return False


def tracked(path: str) -> bool:
    return path == "tests/test_basic.py"


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    workspace = tmp_path / "run-1"
    (workspace / "shop").mkdir(parents=True)
    (workspace / "tests").mkdir()
    (workspace / ".git").mkdir()
    return workspace


def check(ws: Path, role: Role, tool: str, **tool_input: Any) -> str | None:
    return decide(role, tool, tool_input, ws, tracked)


def test_allowed_tools_per_role() -> None:
    assert allowed_tool_names("triage") == ["Read", "Glob", "Grep", "StructuredOutput"]
    assert mcp("run_pytest") in allowed_tool_names("reproducer")
    assert mcp("run_mypy") not in allowed_tool_names("reproducer")
    assert mcp("run_mypy") in allowed_tool_names("programmer")
    assert all(
        "Bash" not in allowed_tool_names(role) for role in ("triage", "reproducer", "programmer")
    )


@pytest.mark.parametrize(
    ("role", "tool"),
    [
        ("triage", "Write"),
        ("triage", "Edit"),
        ("triage", mcp("run_pytest")),
        ("reproducer", "Bash"),
        ("programmer", "Bash"),
        ("programmer", "WebFetch"),
        ("programmer", "Agent"),
    ],
)
def test_tools_outside_role_are_denied(ws: Path, role: Role, tool: str) -> None:
    assert check(ws, role, tool, file_path="shop/cart.py", command="ls") is not None


@pytest.mark.parametrize(
    "path",
    ["/etc/passwd", "../outside.py", "shop/../../x", ".git/config", "", "/work/run-2/shop/a.py"],
)
def test_reads_outside_workspace_are_denied(ws: Path, path: str) -> None:
    assert check(ws, "triage", "Read", file_path=path) is not None


def test_reads_inside_workspace_absolute_or_relative(ws: Path) -> None:
    assert check(ws, "triage", "Read", file_path="shop/cart.py") is None
    assert check(ws, "triage", "Read", file_path=str(ws / "shop" / "cart.py")) is None
    assert check(ws, "triage", "Glob", pattern="**/*.py") is None
    assert check(ws, "triage", "Grep", pattern="def .*\\(", path="shop") is None


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("Glob", {"pattern": "../**/*.py"}),
        ("Glob", {"pattern": "/etc/*"}),
        ("Grep", {"pattern": "KEY", "path": "/proc/self"}),
    ],
)
def test_search_outside_workspace_is_denied(ws: Path, tool: str, args: dict[str, Any]) -> None:
    assert decide("triage", tool, args, ws, tracked) is not None


def test_symlink_escape_is_denied(ws: Path, tmp_path: Path) -> None:
    (ws / "shop" / "link").symlink_to(tmp_path)

    assert check(ws, "triage", "Read", file_path="shop/link/secret") is not None


def test_reproducer_writes_only_new_test_files(ws: Path) -> None:
    assert check(ws, "reproducer", "Write", file_path="tests/test_vat.py") is None
    assert check(ws, "reproducer", "Edit", file_path=str(ws / "tests/test_vat.py")) is None
    assert check(ws, "reproducer", "Write", file_path="shop/pricing.py") is not None
    assert check(ws, "reproducer", "Write", file_path="tests/helper.py") is not None
    assert "nesmí měnit" in str(check(ws, "reproducer", "Edit", file_path="tests/test_basic.py"))


def test_programmer_writes_only_production_code(ws: Path) -> None:
    assert check(ws, "programmer", "Edit", file_path="shop/pricing.py") is None
    assert check(ws, "programmer", "Write", file_path="shop/templates/index.html") is None
    for path in (
        "tests/test_basic.py",
        "shop/tests/test_x.py",
        "shop/conftest.py",
        "pyproject.toml",
    ):
        assert check(ws, "programmer", "Write", file_path=path) is not None


def test_sandbox_tools_and_structured_output_are_allowed(ws: Path) -> None:
    assert check(ws, "programmer", mcp("run_pytest"), path="") is None
    assert check(ws, "triage", "StructuredOutput", decision="rejected") is None


def test_untracked_files_are_new(ws: Path) -> None:
    assert (
        decide("reproducer", "Write", {"file_path": "tests/test_basic.py"}, ws, never_tracked)
        is None
    )


def test_reviewer_is_read_only(ws: Path) -> None:
    assert check(ws, "reviewer", "Read", file_path="shop/cart.py") is None
    assert check(ws, "reviewer", "Grep", pattern="quantity") is None
    for tool in ("Write", "Edit", mcp("run_pytest"), "Bash"):
        assert check(ws, "reviewer", tool, file_path="shop/cart.py") is not None
