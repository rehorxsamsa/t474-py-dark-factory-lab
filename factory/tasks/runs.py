"""Celery task for one pipeline step; the logic lives in `core.orchestrator`."""

from contextlib import suppress

from celery import Task
from django.db import transaction
from redis.exceptions import LockError

from config.celery import app
from core.git_hosting import CiStatus
from web.container import build_stop_switch, orchestrator_for_run, run_lock

LOCKED = "locked"
STOPPED = "stopped"
TASK_NAME = "factory.advance_run"
POST_MERGE_CI_DELAY_SECONDS = 15  # CI on main takes about 12 s
POST_MERGE_CI_ATTEMPTS = 20


@app.task(name=TASK_NAME)
def advance_run(run_id: int) -> str:
    """Advance a run by one step and schedule the next one while work remains."""
    if build_stop_switch().is_stopped():
        return STOPPED  # kill switch: no step and no follow-up task
    lock = run_lock(run_id)
    if not lock.acquire(blocking=False):
        return LOCKED
    try:
        run = orchestrator_for_run(run_id).advance(run_id)
    finally:
        # the lock may have expired meanwhile; then there is nothing to release
        with suppress(LockError):
            lock.release()
    if run.state.needs_agent and not build_stop_switch().is_stopped():
        advance_run.delay(run_id)
    return run.state.value


def dispatch_run(run_id: int) -> None:
    """Start processing a run once the current database transaction commits."""
    transaction.on_commit(lambda: advance_run.delay(run_id))


@app.task(name="factory.check_post_merge_ci", bind=True, max_retries=POST_MERGE_CI_ATTEMPTS)
def check_post_merge_ci(self: "Task[[int], str]", run_id: int) -> str:
    """Regression metric: wait until CI on `main` after a merge finishes, then store it."""
    from web.services import record_post_merge_ci  # services import this module

    status = record_post_merge_ci(run_id)
    if status is CiStatus.PENDING:
        raise self.retry(countdown=POST_MERGE_CI_DELAY_SECONDS)
    return status.value


def dispatch_post_merge_ci(run_id: int) -> None:
    transaction.on_commit(
        lambda: check_post_merge_ci.apply_async((run_id,), countdown=POST_MERGE_CI_DELAY_SECONDS)
    )


def purge_queue() -> int:
    """Kill switch: drop every task waiting in the broker; returns how many."""
    return int(app.control.purge() or 0)


def revoke_running_steps() -> int:
    """Kill switch: terminate pipeline steps that workers are executing right now."""
    active = app.control.inspect(timeout=1.0).active() or {}
    revoked = 0
    for tasks in active.values():
        for task in tasks:
            if task.get("name") == TASK_NAME:
                app.control.revoke(task["id"], terminate=True, signal="SIGTERM")
                revoked += 1
    return revoked
