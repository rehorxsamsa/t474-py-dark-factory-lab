import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sandbox.app import create_app
from sandbox.workspace import Workspaces

ORIGIN_FILES = {
    "pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["."]\ntestpaths = ["tests"]\n',
    "shop/__init__.py": "",
    "shop/pricing.py": "def with_vat(amount):\n    return amount * 1.2\n",
    "tests/test_basic.py": (
        "from shop.pricing import with_vat\n\n\ndef test_zero():\n    assert with_vat(0) == 0\n"
    ),
}

RED_TEST = (
    "from shop.pricing import with_vat\n\n\n"
    "def test_vat_is_21_percent():\n    assert round(with_vat(100), 2) == 121\n"
)
FIXED_PRICING = "def with_vat(amount):\n    return amount * 1.21\n"


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    repo = tmp_path / "origin"
    for name, content in ORIGIN_FILES.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(content)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    return repo


@pytest.fixture
def workspaces(tmp_path: Path, origin: Path) -> Workspaces:
    return Workspaces(root=tmp_path / "work", repo_url=str(origin), timeout_seconds=60)


@pytest.fixture
def client(workspaces: Workspaces) -> TestClient:
    return TestClient(create_app(workspaces))


@pytest.fixture
def prepared(client: TestClient) -> TestClient:
    assert client.post("/workspaces/1").json() == {"created": True}
    return client
