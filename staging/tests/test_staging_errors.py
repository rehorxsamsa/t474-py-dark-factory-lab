"""Staging failure modes: incomplete builds, builds that never get healthy, shutdown."""

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from stage.app import create_app, create_default_app
from stage.shop_process import DeployError, ShopProcess
from tests.test_staging import make_release

UNHEALTHY_SHOP = """
from flask import Flask

app = Flask(__name__)


@app.route("/health")
def health():
    return "starting", 503
"""


def test_build_without_shop_app_is_refused(tmp_path: Path) -> None:
    release = tmp_path / "releases" / "empty"
    release.mkdir(parents=True)
    shop = ShopProcess(tmp_path / "releases", port=18_770)

    with pytest.raises(DeployError, match=r"neobsahuje shop/app\.py"):
        shop.deploy(str(release))
    assert shop.current is None


def test_releases_root_itself_is_not_a_build(tmp_path: Path) -> None:
    (tmp_path / "releases").mkdir()
    shop = ShopProcess(tmp_path / "releases", port=18_770)

    with pytest.raises(DeployError, match="neexistuje"):
        shop.deploy(str(tmp_path / "releases"))


def test_build_that_never_gets_healthy_is_stopped(tmp_path: Path) -> None:
    release = make_release(tmp_path / "releases", "slow", "v1")
    (release / "shop" / "app.py").write_text(UNHEALTHY_SHOP)
    shop = ShopProcess(tmp_path / "releases", port=18_771, start_timeout_seconds=1.5)

    with pytest.raises(DeployError, match="neodpovědělo"):
        shop.deploy(str(release))
    assert shop.current is None  # the Gunicorn process was stopped, not left running


def test_process_ignoring_terminate_is_killed(tmp_path: Path) -> None:
    shop = ShopProcess(tmp_path, port=18_772)
    stubborn = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            "print('ready', flush=True); time.sleep(60)",
        ],
        stdout=subprocess.PIPE,
    )
    assert stubborn.stdout is not None and stubborn.stdout.readline() == b"ready\n"
    shop._process = stubborn  # a deploy that started a process

    shop.stop()

    assert stubborn.returncode is not None  # SIGKILL after the 5 s grace period
    assert shop.current is None


def test_controller_rejects_unknown_fields(tmp_path: Path) -> None:
    client = TestClient(create_app([ShopProcess(tmp_path, port=18_773)]))

    response = client.post("/deploy", json={"path": "x", "command": "rm -rf /"})

    assert response.status_code == 422


def test_shutdown_stops_every_slot(tmp_path: Path) -> None:
    slots = [ShopProcess(tmp_path / "releases", port=18_774 + n) for n in range(2)]
    release = make_release(tmp_path / "releases", "ok", "v1")

    with TestClient(create_app(slots)) as client:
        assert client.post("/slots/1/deploy", json={"path": str(release)}).status_code == 200
        assert slots[1].current is not None

    assert all(slot.current is None for slot in slots)


def test_default_app_reads_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RELEASES_ROOT", str(tmp_path))
    monkeypatch.setenv("SHOP_PORT", "18800")
    monkeypatch.setenv("SHOP_SLOTS", "0")  # at least one slot, whatever the setting says

    health = TestClient(create_default_app()).get("/health").json()

    assert health == {"status": "ok", "slots": 1, "current": [None]}
