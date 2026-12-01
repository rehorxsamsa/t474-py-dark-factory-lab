"""The shop process: one Gunicorn serving one exported build.

Every deploy starts a fresh process, so each holdout scenario begins with the
shop's global in-memory state reset – the legacy shop has no other way to reset.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx


class DeployError(Exception):
    pass


class ShopProcess:
    def __init__(
        self, releases_root: Path, port: int = 8000, start_timeout_seconds: float = 15.0
    ) -> None:
        self._root = releases_root
        self._port = port
        self._timeout = start_timeout_seconds
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self.current: Path | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    def deploy(self, release: str) -> Path:
        """Stop the running build and start `release`; returns once /health answers."""
        path = Path(release).resolve()
        root = self._root.resolve()
        if not path.is_relative_to(root) or path == root or not path.is_dir():
            raise DeployError(f"Sestavení {release} neexistuje v {self._root}.")
        if not (path / "shop" / "app.py").is_file():
            raise DeployError(f"Sestavení {release} neobsahuje shop/app.py.")
        with self._lock:
            self._stop()
            self._process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "gunicorn",
                    "--chdir",
                    str(path),
                    "--bind",
                    f"0.0.0.0:{self._port}",
                    "--workers",
                    "1",
                    "--graceful-timeout",
                    "1",
                    "shop.app:app",
                ],
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            self._wait_healthy(self._process, path)
            self.current = path
            return path

    def stop(self) -> None:
        with self._lock:
            self._stop()

    def _stop(self) -> None:
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._process = None
        self.current = None

    def _wait_healthy(self, process: "subprocess.Popen[bytes]", path: Path) -> None:
        deadline = time.monotonic() + self._timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                stderr = process.stderr.read().decode(errors="replace") if process.stderr else ""
                self._process = None
                raise DeployError(f"Sestavení {path.name} nenaběhlo:\n{stderr[-2000:]}")
            try:
                if httpx.get(f"{self.url}/health", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        self._stop()
        raise DeployError(f"Sestavení {path.name} neodpovědělo do {self._timeout} s.")
