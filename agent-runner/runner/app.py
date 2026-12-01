"""Internal HTTP wrapper: the orchestrator calls POST /run, nobody else should."""

import os
from collections.abc import Callable
from pathlib import Path

import httpx
from claude_agent_sdk import ClaudeAgentOptions
from fastapi import FastAPI, HTTPException

from runner.agent import (
    QueryFn,
    RunRequest,
    RunResponse,
    build_options,
    client_query,
    git_tracker,
    run_agent,
)
from runner.sandbox_tools import build_server

TrackerFactory = Callable[[Path], Callable[[str], bool]]


def create_app(
    work_root: Path,
    sandbox_url: str,
    query: QueryFn = client_query,
    tracker: TrackerFactory = git_tracker,
) -> FastAPI:
    app = FastAPI(title="Dark Factory – agent runner (Claude Agent SDK)", version="1")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/run")
    async def run(request: RunRequest) -> RunResponse:
        workspace = work_root / f"run-{request.run_id}"
        if not (workspace / ".git").is_dir():
            raise HTTPException(409, f"Pracovní kopie běhu {request.run_id} neexistuje.")
        async with httpx.AsyncClient(base_url=sandbox_url, timeout=180) as http:
            server = build_server(http, request.run_id, request.role)
            options: ClaudeAgentOptions = build_options(
                request, workspace, server, tracker(workspace)
            )
            return await run_agent(request, options, query)

    return app


def create_default_app() -> FastAPI:
    """Entry point for `uvicorn --factory`."""
    return create_app(
        work_root=Path(os.environ.get("SANDBOX_ROOT", "/work")),
        sandbox_url=os.environ.get("SANDBOX_URL", "http://agent-sandbox:8000"),
    )
