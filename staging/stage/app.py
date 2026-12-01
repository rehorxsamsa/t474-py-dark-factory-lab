"""Deployment controller of staging (port 9000); the shop itself listens on port 8000."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from stage.shop_process import DeployError, ShopProcess


class DeployRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class Deployed(BaseModel):
    path: str


def create_app(shop: ShopProcess) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        shop.stop()  # never leave an orphaned Gunicorn behind

    app = FastAPI(title="Dark Factory – staging", version="1", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, str | None]:
        return {"status": "ok", "current": str(shop.current) if shop.current else None}

    @app.post("/deploy")
    def deploy(request: DeployRequest) -> Deployed:
        try:
            return Deployed(path=str(shop.deploy(request.path)))
        except DeployError as exc:
            raise HTTPException(502, str(exc)) from exc

    return app


def create_default_app() -> FastAPI:
    """Entry point for `uvicorn --factory`."""
    root = Path(os.environ.get("RELEASES_ROOT", "/work/releases"))
    return create_app(ShopProcess(root, port=int(os.environ.get("SHOP_PORT", "8000"))))
