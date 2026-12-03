"""Deployment controller of staging (port 9000).

Staging has several independent slots, so several validations can run at once (D104):
slot `n` serves its shop on port `SHOP_PORT + n`. `POST /deploy` is slot 0.
"""

import os
from collections.abc import AsyncIterator, Sequence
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


def create_app(shops: Sequence[ShopProcess]) -> FastAPI:
    slots = list(shops)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        for shop in slots:
            shop.stop()  # never leave an orphaned Gunicorn behind

    app = FastAPI(title="Dark Factory – staging", version="2", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, object]:
        current = [str(shop.current) if shop.current else None for shop in slots]
        return {"status": "ok", "slots": len(slots), "current": current}

    @app.post("/slots/{slot}/deploy")
    def deploy_slot(slot: int, request: DeployRequest) -> Deployed:
        if not 0 <= slot < len(slots):
            raise HTTPException(404, f"Slot {slot} neexistuje (staging má {len(slots)}).")
        try:
            return Deployed(path=str(slots[slot].deploy(request.path)))
        except DeployError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.post("/deploy")
    def deploy(request: DeployRequest) -> Deployed:
        return deploy_slot(0, request)

    return app


def create_default_app() -> FastAPI:
    """Entry point for `uvicorn --factory`."""
    root = Path(os.environ.get("RELEASES_ROOT", "/work/releases"))
    port = int(os.environ.get("SHOP_PORT", "8000"))
    count = max(1, int(os.environ.get("SHOP_SLOTS", "1")))
    return create_app([ShopProcess(root, port=port + slot) for slot in range(count)])
