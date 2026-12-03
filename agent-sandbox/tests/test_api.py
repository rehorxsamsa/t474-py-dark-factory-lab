from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sandbox.workspace import Workspaces
from tests.conftest import FIXED_PRICING, RED_TEST


def tool(client: TestClient, role: str, name: str, **args: Any) -> Any:
    return client.post(f"/workspaces/1/tools/{name}", json={"role": role, "input": args})


def write(client: TestClient, role: str, path: str, content: str) -> dict[str, Any]:
    response = tool(client, role, "write_file", path=path, content=content)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_prepare_is_idempotent(prepared: TestClient) -> None:
    assert prepared.post("/workspaces/1").json() == {"created": False}


def test_unknown_workspace_is_404(client: TestClient) -> None:
    assert tool(client, "triage", "list_files").status_code == 404
    assert client.get("/workspaces/9/changed").status_code == 404


def test_triage_can_read(prepared: TestClient) -> None:
    listing = tool(prepared, "triage", "list_files").json()
    content = tool(prepared, "triage", "read_file", path="shop/pricing.py").json()

    assert listing["ok"] and "shop/pricing.py" in listing["output"].splitlines()
    assert content == {"ok": True, "output": "def with_vat(amount):\n    return amount * 1.2\n"}


@pytest.mark.parametrize(
    ("role", "name"),
    [
        ("triage", "write_file"),
        ("triage", "run_pytest"),
        ("reproducer", "run_mypy"),
        ("programmer", "run_shell"),
    ],
)
def test_tools_outside_role_allowlist_are_denied(
    prepared: TestClient, role: str, name: str
) -> None:
    response = tool(prepared, role, name, path="x", content="y")

    assert response.status_code == 403


def test_unknown_role_is_rejected(prepared: TestClient) -> None:
    assert tool(prepared, "root", "list_files").status_code == 422


@pytest.mark.parametrize(
    "path", ["../etc/passwd", "/etc/passwd", ".git/config", "shop/../../x", "", "a\\b"]
)
def test_paths_outside_workspace_are_refused(prepared: TestClient, path: str) -> None:
    body = tool(prepared, "triage", "read_file", path=path).json()

    assert body["ok"] is False


def test_invalid_tool_input_is_an_error_result(prepared: TestClient) -> None:
    body = tool(prepared, "triage", "read_file", file="shop/pricing.py").json()

    assert body["ok"] is False
    assert "Neplatný vstup" in body["output"]


def test_reproducer_writes_only_new_test_files(prepared: TestClient) -> None:
    assert write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)["ok"] is True
    assert write(prepared, "reproducer", "shop/pricing.py", "x")["ok"] is False
    assert write(prepared, "reproducer", "tests/helper.py", "x")["ok"] is False
    existing = write(prepared, "reproducer", "tests/test_basic.py", "x")
    assert existing["ok"] is False
    assert "nesmí měnit" in existing["output"]


def test_programmer_writes_only_production_code(prepared: TestClient) -> None:
    assert write(prepared, "programmer", "shop/pricing.py", FIXED_PRICING)["ok"] is True
    assert write(prepared, "programmer", "tests/test_basic.py", "x")["ok"] is False
    assert write(prepared, "programmer", "shop/tests/test_x.py", "x")["ok"] is False
    assert write(prepared, "programmer", "shop/conftest.py", "x")["ok"] is False
    assert write(prepared, "programmer", "pyproject.toml", "x")["ok"] is False


def test_run_pytest_reports_exit_code(prepared: TestClient) -> None:
    write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)

    body = tool(prepared, "reproducer", "run_pytest", path="tests/test_vat.py").json()

    assert body["ok"] is True
    assert body["output"].startswith("exit code 1")
    assert "1 failed" in body["output"]


def test_full_fix_cycle(prepared: TestClient) -> None:
    write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)

    red = prepared.post("/workspaces/1/verify-red", json={"test_file": "tests/test_vat.py"})
    assert red.json()["red"] is True
    assert prepared.post("/workspaces/1/checkpoint").status_code == 204
    assert prepared.get("/workspaces/1/changed").json() == {"files": []}

    write(prepared, "programmer", "shop/pricing.py", FIXED_PRICING)
    tool(prepared, "programmer", "run_ruff")
    tool(prepared, "programmer", "run_mypy")
    assert prepared.get("/workspaces/1/changed").json() == {"files": ["shop/pricing.py"]}
    assert prepared.post("/workspaces/1/suite").json()["passed"] is True

    diff = prepared.get("/workspaces/1/diff").json()["diff"]
    assert "tests/test_vat.py" in diff
    assert "+    return amount * 1.21" in diff


def test_lint_checks_tests_like_ci(prepared: TestClient) -> None:
    assert prepared.post("/workspaces/1/lint").json()["passed"] is True

    write(prepared, "reproducer", "tests/test_style.py", 'def test_x():\n    assert "%d" % 1\n')

    lint = prepared.post("/workspaces/1/lint").json()
    assert lint["passed"] is False
    assert "tests/test_style.py" in lint["detail"]


def test_revert_discards_changes_since_checkpoint(prepared: TestClient) -> None:
    write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)
    prepared.post("/workspaces/1/checkpoint")
    write(prepared, "programmer", "shop/pricing.py", FIXED_PRICING)
    write(prepared, "programmer", "shop/extra.py", "X = 1\n")

    assert prepared.post("/workspaces/1/revert").status_code == 204

    assert prepared.get("/workspaces/1/changed").json() == {"files": []}
    assert prepared.post("/workspaces/1/suite").json()["passed"] is False  # red test is back


def test_passing_test_is_not_red(prepared: TestClient) -> None:
    write(prepared, "reproducer", "tests/test_ok.py", "def test_ok():\n    assert True\n")

    body = prepared.post("/workspaces/1/verify-red", json={"test_file": "tests/test_ok.py"}).json()

    assert body["red"] is False
    assert "kódem 0" in body["detail"]


def test_red_check_needs_original_production_code(prepared: TestClient) -> None:
    write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)
    write(prepared, "programmer", "shop/pricing.py", "def with_vat(amount):\n    1/0\n")

    body = prepared.post("/workspaces/1/verify-red", json={"test_file": "tests/test_vat.py"}).json()

    assert body["red"] is False
    assert "není původní" in body["detail"]


@pytest.mark.parametrize("test_file", ["tests/test_missing.py", "../outside.py"])
def test_red_check_of_missing_or_unsafe_file(prepared: TestClient, test_file: str) -> None:
    body = prepared.post("/workspaces/1/verify-red", json={"test_file": test_file}).json()

    assert body["red"] is False


def test_delete_workspace(prepared: TestClient) -> None:
    assert prepared.delete("/workspaces/1").status_code == 204
    assert prepared.get("/workspaces/1/changed").status_code == 404


def test_reviewer_reads_but_never_writes_or_runs(prepared: TestClient) -> None:
    assert tool(prepared, "reviewer", "read_file", path="shop/pricing.py").json()["ok"] is True
    for name in ("write_file", "run_pytest", "run_ruff", "run_mypy"):
        assert tool(prepared, "reviewer", name, path="x", content="y").status_code == 403


def test_release_exports_original_and_patched_trees(prepared: TestClient, tmp_path: Path) -> None:
    write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)
    write(prepared, "programmer", "shop/pricing.py", FIXED_PRICING)

    baseline = Path(prepared.post("/workspaces/1/release", json={"ref": "baseline"}).json()["path"])
    current = Path(prepared.post("/workspaces/1/release", json={"ref": "current"}).json()["path"])

    assert baseline.name == "run-1-baseline" and baseline.parent.name == "releases"
    assert (baseline / "shop" / "pricing.py").read_text().endswith("amount * 1.2\n")
    assert not (baseline / "tests" / "test_vat.py").exists()
    assert (current / "shop" / "pricing.py").read_text() == FIXED_PRICING
    assert (current / "tests" / "test_vat.py").exists()
    assert not (current / ".git").exists()


def test_release_rejects_unknown_ref(prepared: TestClient) -> None:
    assert prepared.post("/workspaces/1/release", json={"ref": "main"}).status_code == 422


def test_changes_lists_new_modified_and_deleted_files(prepared: TestClient) -> None:
    import base64

    write(prepared, "reproducer", "tests/test_vat.py", RED_TEST)
    write(prepared, "programmer", "shop/pricing.py", FIXED_PRICING)
    prepared.post("/workspaces/1/checkpoint")  # changes are always against the original

    files = {
        f["path"]: f["content_b64"] for f in prepared.get("/workspaces/1/changes").json()["files"]
    }

    assert set(files) == {"shop/pricing.py", "tests/test_vat.py"}
    assert base64.b64decode(files["shop/pricing.py"]).decode() == FIXED_PRICING


def test_changes_reports_deletion(prepared: TestClient, workspaces: Workspaces) -> None:
    (workspaces.path(1) / "tests" / "test_basic.py").unlink()

    files = prepared.get("/workspaces/1/changes").json()["files"]

    assert files == [{"path": "tests/test_basic.py", "content_b64": None}]


def test_delete_removes_exported_builds_too(prepared: TestClient) -> None:
    baseline = Path(prepared.post("/workspaces/1/release", json={"ref": "baseline"}).json()["path"])
    current = Path(prepared.post("/workspaces/1/release", json={"ref": "current"}).json()["path"])
    prepared.post("/workspaces/11")  # another run with a similar id stays untouched
    other = Path(prepared.post("/workspaces/11/release", json={"ref": "current"}).json()["path"])

    prepared.delete("/workspaces/1")

    assert not baseline.exists() and not current.exists()
    assert other.exists()
