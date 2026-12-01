"""Celery task for one pipeline step; the logic lives in `core.orchestrator`."""

from contextlib import suppress

from django.db import transaction
from redis.exceptions import LockError

from config.celery import app
from web.container import orchestrator_for_run, run_lock

LOCKED = "locked"


@app.task(name="factory.advance_run")
def advance_run(run_id: int) -> str:
    """Advance a run by one step and schedule the next one while work remains."""
    lock = run_lock(run_id)
    if not lock.acquire(blocking=False):
        return LOCKED
    try:
        run = orchestrator_for_run(run_id).advance(run_id)
    finally:
        # the lock may have expired meanwhile; then there is nothing to release
        with suppress(LockError):
            lock.release()
    if run.state.needs_agent:
        advance_run.delay(run_id)
    return run.state.value


def dispatch_run(run_id: int) -> None:
    """Start processing a run once the current database transaction commits."""
    transaction.on_commit(lambda: advance_run.delay(run_id))
