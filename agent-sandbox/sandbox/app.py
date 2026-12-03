"""HTTP API of the sandbox. Only the orchestrator (factory/worker) talks to it."""

import base64
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from sandbox.tools import Role, ToolDeniedError, ToolError, execute
from sandbox.workspace import UnsafePathError, WorkspaceNotFoundError, Workspaces


class ReleaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: Literal["baseline", "current"]


class Release(BaseModel):
    path: str


class FileChange(BaseModel):
    path: str
    content_b64: str | None  # None = the file was deleted


class Changes(BaseModel):
    files: list[FileChange]


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role
    input: dict[str, Any]


class ToolOutcome(BaseModel):
    ok: bool
    output: str


class Prepared(BaseModel):
    created: bool


class ChangedFiles(BaseModel):
    files: list[str]


class Diff(BaseModel):
    diff: str


class RedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_file: str


class RedOutcome(BaseModel):
    red: bool
    detail: str


class SuiteOutcome(BaseModel):
    passed: bool
    detail: str


def create_app(workspaces: Workspaces) -> FastAPI:
    app = FastAPI(title="Dark Factory – agent sandbox", version="1")

    def missing(run_id: int) -> HTTPException:
        return HTTPException(404, f"Pracovní kopie běhu {run_id} neexistuje.")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/workspaces/{run_id}")
    def prepare(run_id: int) -> Prepared:
        with workspaces.locked(run_id):
            try:
                return Prepared(created=workspaces.prepare(run_id))
            except RuntimeError as exc:
                raise HTTPException(502, str(exc)) from exc

    @app.delete("/workspaces/{run_id}", status_code=204)
    def delete(run_id: int) -> None:
        with workspaces.locked(run_id):
            workspaces.delete(run_id)

    @app.post("/workspaces/{run_id}/tools/{tool}")
    def run_tool(run_id: int, tool: str, call: ToolCall) -> ToolOutcome:
        with workspaces.locked(run_id):
            try:
                output = execute(workspaces, run_id, call.role, tool, call.input)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc
            except ToolDeniedError as exc:
                raise HTTPException(403, str(exc)) from exc
            except ToolError as exc:
                return ToolOutcome(ok=False, output=str(exc))
            return ToolOutcome(ok=True, output=output)

    @app.post("/workspaces/{run_id}/checkpoint", status_code=204)
    def checkpoint(run_id: int) -> None:
        with workspaces.locked(run_id):
            try:
                workspaces.checkpoint(run_id)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc

    @app.post("/workspaces/{run_id}/revert", status_code=204)
    def revert(run_id: int) -> None:
        with workspaces.locked(run_id):
            try:
                workspaces.revert(run_id)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc

    @app.get("/workspaces/{run_id}/changed")
    def changed(run_id: int) -> ChangedFiles:
        with workspaces.locked(run_id):
            try:
                return ChangedFiles(files=workspaces.changed_files(run_id))
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc

    @app.get("/workspaces/{run_id}/diff")
    def diff(run_id: int) -> Diff:
        with workspaces.locked(run_id):
            try:
                return Diff(diff=workspaces.diff(run_id))
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc

    @app.post("/workspaces/{run_id}/verify-red")
    def verify_red(run_id: int, request: RedRequest) -> RedOutcome:
        with workspaces.locked(run_id):
            try:
                red, detail = workspaces.verify_red(run_id, request.test_file)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc
            except UnsafePathError as exc:
                return RedOutcome(red=False, detail=str(exc))
            return RedOutcome(red=red, detail=detail)

    @app.post("/workspaces/{run_id}/suite")
    def suite(run_id: int) -> SuiteOutcome:
        with workspaces.locked(run_id):
            try:
                result = workspaces.pytest(run_id)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc
            return SuiteOutcome(passed=result.exit_code == 0, detail=result.output)

    @app.post("/workspaces/{run_id}/lint")
    def lint(run_id: int) -> SuiteOutcome:
        """Lint of shop/ and tests/ exactly as in CI, so that a PR never fails on style."""
        with workspaces.locked(run_id):
            try:
                result = workspaces.lint(run_id)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc
            return SuiteOutcome(passed=result.exit_code == 0, detail=result.output)

    @app.post("/workspaces/{run_id}/release")
    def release(run_id: int, request: ReleaseRequest) -> Release:
        with workspaces.locked(run_id):
            try:
                return Release(path=str(workspaces.release(run_id, request.ref)))
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc

    @app.get("/workspaces/{run_id}/changes")
    def changes(run_id: int) -> Changes:
        with workspaces.locked(run_id):
            try:
                found = workspaces.changes(run_id)
            except WorkspaceNotFoundError as exc:
                raise missing(run_id) from exc
        return Changes(
            files=[
                FileChange(
                    path=path,
                    content_b64=None if data is None else base64.b64encode(data).decode(),
                )
                for path, data in found
            ]
        )

    return app


def create_default_app() -> FastAPI:
    """Entry point for `uvicorn --factory`."""
    return create_app(Workspaces.from_env())
