"""Smoke-test task proving that the worker receives and executes jobs."""

from config.celery import app


@app.task(name="factory.ping")
def ping() -> str:
    return "pong"
