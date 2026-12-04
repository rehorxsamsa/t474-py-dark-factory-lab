"""Celery tasks around the run: CI check after merge, kill switch helpers, staging slots."""

from typing import Any

import pytest
import redis
from celery.exceptions import Retry
from pytest_django.fixtures import DjangoCaptureOnCommitCallbacks, Settings

from config.celery import app
from core.git_hosting import CiStatus
from tasks import runs as tasks_runs
from web import container, services
from web.container import staging_slot


class FakeInspect:
    def __init__(self, active: dict[str, list[dict[str, str]]] | None) -> None:
        self._active = active

    def active(self) -> dict[str, list[dict[str, str]]] | None:
        return self._active


class FakeControl:
    def __init__(self, active: dict[str, list[dict[str, str]]] | None = None) -> None:
        self.revoked: list[tuple[str, dict[str, Any]]] = []
        self._active = active
        self.purged = 0

    def purge(self) -> int | None:
        return self.purged or None

    def inspect(self, timeout: float) -> FakeInspect:
        return FakeInspect(self._active)

    def revoke(self, task_id: str, **options: Any) -> None:
        self.revoked.append((task_id, options))


def test_post_merge_ci_retries_while_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services, "record_post_merge_ci", lambda run_id: CiStatus.PENDING)

    with pytest.raises(Retry):
        tasks_runs.check_post_merge_ci.apply(args=(1,), throw=True)


@pytest.mark.parametrize("status", [CiStatus.SUCCESS, CiStatus.FAILURE])
def test_post_merge_ci_returns_final_status(
    monkeypatch: pytest.MonkeyPatch, status: CiStatus
) -> None:
    monkeypatch.setattr(services, "record_post_merge_ci", lambda run_id: status)

    assert tasks_runs.check_post_merge_ci.apply(args=(1,)).get() == status.value


@pytest.mark.django_db
def test_post_merge_ci_is_scheduled_only_after_commit(
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: DjangoCaptureOnCommitCallbacks,
) -> None:
    scheduled: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        tasks_runs.check_post_merge_ci,
        "apply_async",
        lambda args, countdown: scheduled.append((args, countdown)),
    )

    with django_capture_on_commit_callbacks(execute=True):
        tasks_runs.dispatch_post_merge_ci(7)

    assert scheduled == [((7,), tasks_runs.POST_MERGE_CI_DELAY_SECONDS)]


def test_purge_queue_counts_dropped_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    control = FakeControl()
    monkeypatch.setattr(app, "control", control)

    assert tasks_runs.purge_queue() == 0  # Celery answers None for an empty queue
    control.purged = 3
    assert tasks_runs.purge_queue() == 3


def test_revoke_terminates_only_pipeline_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    control = FakeControl(
        {
            "worker@a": [
                {"id": "t1", "name": tasks_runs.TASK_NAME},
                {"id": "t2", "name": "factory.check_post_merge_ci"},
            ],
            "worker@b": [{"id": "t3", "name": tasks_runs.TASK_NAME}],
        }
    )
    monkeypatch.setattr(app, "control", control)

    assert tasks_runs.revoke_running_steps() == 2
    assert [task_id for task_id, _ in control.revoked] == ["t1", "t3"]
    assert control.revoked[0][1] == {"terminate": True, "signal": "SIGTERM"}


def test_revoke_without_any_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "control", FakeControl(None))

    assert tasks_runs.revoke_running_steps() == 0


# ---------------------------------------------------------------- staging slots (real Redis)


@pytest.fixture
def free_slots(settings: Settings) -> Any:
    settings.STAGING_SLOTS = 2
    client = redis.Redis.from_url(settings.REDIS_URL)
    keys = [f"factory:staging-slot:{slot}" for slot in range(3)]
    client.delete(*keys)
    yield client
    client.delete(*keys)


def test_parallel_validations_get_different_slots(free_slots: redis.Redis) -> None:
    with staging_slot() as first, staging_slot() as second:
        urls = {str(first.shop.base_url), str(second.shop.base_url)}
        assert free_slots.exists("factory:staging-slot:0", "factory:staging-slot:1") == 2

    assert len(urls) == 2
    assert free_slots.exists("factory:staging-slot:0", "factory:staging-slot:1") == 0


def test_slot_is_released_even_when_validation_fails(free_slots: redis.Redis) -> None:
    with pytest.raises(RuntimeError), staging_slot():
        raise RuntimeError("validation crashed")

    assert free_slots.exists("factory:staging-slot:0") == 0


def test_busy_staging_times_out(free_slots: redis.Redis, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(container, "STAGING_LOCK_SECONDS", 0.2)
    monkeypatch.setattr(container, "STAGING_POLL_SECONDS", 0.05)

    for slot in range(2):  # other validations hold both slots (no expiry within the test)
        free_slots.set(f"factory:staging-slot:{slot}", "busy")

    with pytest.raises(TimeoutError, match="obsazené"), staging_slot():
        pass  # pragma: no cover – the slot is never granted
