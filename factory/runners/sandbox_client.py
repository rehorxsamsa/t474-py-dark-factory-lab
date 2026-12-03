"""HTTP client of the agent sandbox: executes tools and answers workspace questions."""

import base64
from collections.abc import Mapping
from typing import Any

import httpx

from core.agents import AgentRole
from core.git_hosting import FileChange
from core.workspace import RedCheck, SuiteResult, WorkspaceError
from runners.tools import ToolRunResult

MAX_DETAIL_CHARS = 3000


def _tail(text: str, limit: int = MAX_DETAIL_CHARS) -> str:
    return text if len(text) <= limit else "…" + text[-limit:]


class SandboxClient:
    """Implements both `runners.tools.ToolExecutor` and `core.workspace.Workspace`."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    # --- ToolExecutor --------------------------------------------------------------

    def execute(
        self, run_id: int, role: AgentRole, name: str, tool_input: Mapping[str, Any]
    ) -> ToolRunResult:
        try:
            response = self._http.post(
                f"/workspaces/{run_id}/tools/{name}",
                json={"role": role.value, "input": dict(tool_input)},
            )
        except httpx.HTTPError as exc:
            return ToolRunResult(False, f"Sandbox je nedostupný: {exc}")
        if response.status_code == 200:
            body = response.json()
            return ToolRunResult(bool(body["ok"]), str(body["output"]))
        return ToolRunResult(
            False, f"Sandbox odmítl volání ({response.status_code}): {_detail(response)}"
        )

    # --- Workspace -------------------------------------------------------------------

    def prepare(self, run_id: int) -> None:
        self._request("POST", f"/workspaces/{run_id}")

    def verify_red(self, run_id: int, test_file: str) -> RedCheck:
        body = self._request("POST", f"/workspaces/{run_id}/verify-red", {"test_file": test_file})
        return RedCheck(bool(body["red"]), _tail(str(body["detail"])))

    def checkpoint(self, run_id: int) -> None:
        self._request("POST", f"/workspaces/{run_id}/checkpoint")

    def changed_files(self, run_id: int) -> tuple[str, ...]:
        body = self._request("GET", f"/workspaces/{run_id}/changed")
        return tuple(str(name) for name in body["files"])

    def revert(self, run_id: int) -> None:
        self._request("POST", f"/workspaces/{run_id}/revert")

    def run_suite(self, run_id: int) -> SuiteResult:
        body = self._request("POST", f"/workspaces/{run_id}/suite")
        return SuiteResult(bool(body["passed"]), _tail(str(body["detail"])))

    def lint(self, run_id: int) -> SuiteResult:
        body = self._request("POST", f"/workspaces/{run_id}/lint")
        return SuiteResult(bool(body["passed"]), _tail(str(body["detail"])))

    def discard(self, run_id: int) -> None:
        self._request("DELETE", f"/workspaces/{run_id}")

    def changes(self, run_id: int) -> tuple[FileChange, ...]:
        files = self._request("GET", f"/workspaces/{run_id}/changes")["files"]
        return tuple(
            FileChange(
                path=str(item["path"]),
                content=None
                if item["content_b64"] is None
                else base64.b64decode(item["content_b64"]),
            )
            for item in files
        )

    def release(self, run_id: int, ref: str) -> str:
        """Export a build for staging: `baseline` (original) or `current` (patched)."""
        return str(self._request("POST", f"/workspaces/{run_id}/release", {"ref": ref})["path"])

    def diff(self, run_id: int) -> str:
        return str(self._request("GET", f"/workspaces/{run_id}/diff")["diff"])

    def _request(
        self, method: str, path: str, payload: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        try:
            response = self._http.request(method, path, json=payload)
        except httpx.HTTPError as exc:
            raise WorkspaceError(f"Sandbox je nedostupný: {exc}") from exc
        if response.status_code >= 400:
            raise WorkspaceError(f"Sandbox vrátil {response.status_code}: {_detail(response)}")
        if response.status_code == 204 or not response.content:
            return {}
        body: dict[str, Any] = response.json()
        return body


def _detail(response: httpx.Response) -> str:
    try:
        return str(response.json().get("detail", response.text))
    except ValueError:
        return response.text
