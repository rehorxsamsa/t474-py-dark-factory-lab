from datetime import timedelta

import pytest
from django.utils import timezone

from core.git_hosting import CiStatus
from core.run_machine import RunState
from tests.test_runs_api import run_to_pull_request
from web import services
from web.metrics import collect_facts
from web.models import Run

pytestmark = pytest.mark.django_db


def measured_run_to_pull_request(variant: str = "api") -> Run:
    """A fake run relabelled as a measured variant (tests never call a real model)."""
    run_id = run_to_pull_request()
    Run.objects.filter(pk=run_id).update(agent_runner=variant)
    return Run.objects.get(pk=run_id)


def test_collect_facts_reads_steps_of_measured_runs() -> None:
    run = measured_run_to_pull_request("sdk")
    run_to_pull_request()  # stays `fake`: not measured

    [facts] = collect_facts()

    assert facts.variant == "sdk"
    assert facts.state is RunState.PR_OPEN
    assert facts.pr_opened_at is not None
    assert facts.pr_opened_at > facts.started_at
    assert facts.reviewed is True
    assert facts.holdout_first_pass is True
    assert facts.tokens == run.tokens
    assert facts.post_merge_ci is None


def test_collect_facts_filters_by_period() -> None:
    run = measured_run_to_pull_request()
    Run.objects.filter(pk=run.pk).update(started_at=timezone.now() - timedelta(days=40))

    assert collect_facts(timezone.now() - timedelta(days=30)) == []
    assert len(collect_facts()) == 1


def test_merge_records_ci_of_main() -> None:
    run_id = run_to_pull_request()  # fake hosting: CI is green
    services.approve_merge(run_id)

    assert services.record_post_merge_ci(run_id) is CiStatus.SUCCESS
    assert Run.objects.get(pk=run_id).post_merge_ci == "success"


def test_post_merge_ci_is_not_checked_before_merge() -> None:
    run_id = run_to_pull_request()

    services.record_post_merge_ci(run_id)

    assert Run.objects.get(pk=run_id).post_merge_ci == ""
