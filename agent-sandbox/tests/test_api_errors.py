"""Error answers of the sandbox API: missing working copies, broken clones, odd files."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sandbox.app import create_app, create_default_app
from sandbox.tools import MAX_READ_BYTES
from sandbox.workspace import Workspaces
from tests.test_api import tool

ENDPOINTS = [
    ("POST", "/workspaces/9/checkpoint", None),
    ("POST", "/workspaces/9/revert", None),
    ("GET", "/workspaces/9/changed", None),
    ("GET", "/workspaces/9/diff", None),
    ("POST", "/workspaces/9/verify-red", {"test_file": "tests/test_x.py"}),
    ("POST", "/workspaces/9/suite", None),
    ("POST", "/workspaces/9/lint", None),
    ("POST", "/workspaces/9/release", {"ref": "current"}),
    ("GET", "/workspaces/9/changes", None),
]


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_every_endpoint_of_a_missing_workspace_is_404(
    client: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = client.request(method, path, json=body)

    assert response.status_code == 404
    assert "neexistuje" in response.json()["detail"]


def test_failed_clone_is_502(tmp_path: Path) -> None:
    broken = Workspaces(root=tmp_path / "work", repo_url=str(tmp_path / "no-such-repo"))

    response = TestClient(create_app(broken)).post("/workspaces/1")

    assert response.status_code == 502
    assert "git clone selhal" in response.json()["detail"]


def test_half_created_workspace_is_cloned_again(client: TestClient, workspaces: Workspaces) -> None:
    leftover = workspaces.path(1)
    leftover.mkdir(parents=True)
    (leftover / "junk.txt").write_text("interrupted clone")

    assert client.post("/workspaces/1").json() == {"created": True}
    assert not (leftover / "junk.txt").exists()
    assert (leftover / "shop" / "pricing.py").is_file()


def test_reading_missing_large_and_binary_files(
    prepared: TestClient, workspaces: Workspaces
) -> None:
    root = workspaces.path(1)
    (root / "shop" / "big.txt").write_text("x" * (MAX_READ_BYTES + 1))
    (root / "shop" / "logo.bin").write_bytes(b"\xff\xfe\x00binary")

    answers = {
        path: tool(prepared, "triage", "read_file", path=path).json()
        for path in ("shop/none.py", "shop/big.txt", "shop/logo.bin")
    }

    assert all(answer["ok"] is False for answer in answers.values())
    assert "neexistuje" in answers["shop/none.py"]["output"]
    assert "příliš velký" in answers["shop/big.txt"]["output"]
    assert "UTF-8" in answers["shop/logo.bin"]["output"]


def test_pytest_of_one_file_and_path_outside(prepared: TestClient) -> None:
    one = tool(prepared, "programmer", "run_pytest", path="tests/test_basic.py").json()
    outside = tool(prepared, "programmer", "run_pytest", path="../../etc").json()

    assert one["ok"] is True and "exit code 0" in one["output"]
    assert outside["ok"] is False


def test_programmer_can_run_mypy(prepared: TestClient) -> None:
    answer = tool(prepared, "programmer", "run_mypy").json()

    assert answer["ok"] is True
    assert answer["output"].startswith("exit code ")


def test_reproducer_may_not_run_linters(prepared: TestClient) -> None:
    assert tool(prepared, "reproducer", "run_mypy").status_code == 403
    assert tool(prepared, "reproducer", "run_ruff").status_code == 403


def test_reproducer_writes_only_python_tests(prepared: TestClient) -> None:
    answer = tool(prepared, "reproducer", "write_file", path="tests/test_x.txt", content="x").json()

    assert answer["ok"] is False
    assert ".py" in answer["output"]


def test_default_app_reads_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TARGET_REPO_URL", "http://gitea:3000/factory/target-shop.git")
    monkeypatch.setenv("SANDBOX_ROOT", str(tmp_path))
    monkeypatch.setenv("SANDBOX_COMMAND_TIMEOUT", "5")

    client = TestClient(create_default_app())

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/workspaces/1/diff").status_code == 404
    assert Workspaces.from_env().path(3) == tmp_path / "run-3"
