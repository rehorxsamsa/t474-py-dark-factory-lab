"""Real Gunicorn processes on a spare port; the running controller's port 8000 is untouched."""

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from stage.app import create_app
from stage.shop_process import ShopProcess

SHOP = """
from flask import Flask, jsonify

app = Flask(__name__)
COUNTER = []


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/count", methods=["POST"])
def count():
    COUNTER.append(1)
    return jsonify({"count": len(COUNTER), "version": VERSION})


VERSION = "{version}"
"""


def make_release(root: Path, name: str, version: str, broken: bool = False) -> Path:
    release = root / name
    (release / "shop").mkdir(parents=True)
    (release / "shop" / "__init__.py").write_text("")
    source = "this is not python" if broken else SHOP.replace("{version}", version)
    (release / "shop" / "app.py").write_text(source)
    return release


@pytest.fixture
def shop(tmp_path: Path) -> Iterator[ShopProcess]:
    process = ShopProcess(tmp_path / "releases", port=18_765, start_timeout_seconds=10)
    yield process
    process.stop()


def test_deploy_serves_the_build_with_fresh_state(shop: ShopProcess, tmp_path: Path) -> None:
    release = make_release(tmp_path / "releases", "run-1-current", "v1")

    shop.deploy(str(release))
    httpx.post(f"{shop.url}/count")
    second = httpx.post(f"{shop.url}/count").json()
    shop.deploy(str(release))
    after_redeploy = httpx.post(f"{shop.url}/count").json()

    assert second == {"count": 2, "version": "v1"}
    assert after_redeploy == {"count": 1, "version": "v1"}  # redeploy = clean global state


def test_switching_builds(shop: ShopProcess, tmp_path: Path) -> None:
    shop.deploy(str(make_release(tmp_path / "releases", "a", "baseline")))
    shop.deploy(str(make_release(tmp_path / "releases", "b", "current")))

    assert httpx.post(f"{shop.url}/count").json()["version"] == "current"
    assert shop.current is not None and shop.current.name == "b"


def test_controller_api(shop: ShopProcess, tmp_path: Path) -> None:
    client = TestClient(create_app([shop]))
    good = make_release(tmp_path / "releases", "ok", "v1")
    broken = make_release(tmp_path / "releases", "broken", "v1", broken=True)
    outside = make_release(tmp_path, "outside", "v1")

    assert client.post("/deploy", json={"path": str(good)}).status_code == 200
    assert client.get("/health").json()["current"] == [str(good.resolve())]
    failed = client.post("/deploy", json={"path": str(broken)})
    assert failed.status_code == 502 and "nenaběhlo" in failed.json()["detail"]
    for path in (str(outside), str(tmp_path / "releases" / ".." / "outside"), "/etc"):
        assert client.post("/deploy", json={"path": path}).status_code == 502


def test_slots_are_independent(tmp_path: Path) -> None:
    """Two validations at once: each slot runs its own build on its own port."""
    slots = [
        ShopProcess(tmp_path / "releases", port=18_766 + n, start_timeout_seconds=10)
        for n in range(2)
    ]
    client = TestClient(create_app(slots))
    a = make_release(tmp_path / "releases", "run-1-current", "a")
    b = make_release(tmp_path / "releases", "run-2-current", "b")
    try:
        assert client.post("/slots/0/deploy", json={"path": str(a)}).status_code == 200
        assert client.post("/slots/1/deploy", json={"path": str(b)}).status_code == 200
        httpx.post(f"{slots[0].url}/count")

        assert httpx.post(f"{slots[0].url}/count").json() == {"count": 2, "version": "a"}
        assert httpx.post(f"{slots[1].url}/count").json() == {"count": 1, "version": "b"}
        assert client.get("/health").json()["slots"] == 2
        assert client.post("/slots/2/deploy", json={"path": str(a)}).status_code == 404
    finally:
        for shop in slots:
            shop.stop()
