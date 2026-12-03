from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from core.git_hosting import CiStatus
from core.run_machine import RunState
from tests.test_runs_api import run_to_pull_request
from web import services
from web.metrics import collect_facts, role_model_usage
from web.models import AgentCall, Run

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


def test_metrics_api_splits_variants(client: Client) -> None:
    measured_run_to_pull_request("api")
    measured_run_to_pull_request("sdk")

    body = client.get("/api/metrics?period=all").json()

    assert body["period"] == "all"
    assert body["variants"]["api"]["pull_requests"] == 1
    assert body["variants"]["sdk"]["pull_requests"] == 1
    assert body["variants"]["all"]["runs"] == 2
    assert body["variants"]["all"]["autonomous_success"] == 1.0
    assert body["outcomes"]["api"] == {"pr_open": 1}
    assert len(body["daily"]) == 2


def test_metrics_api_rejects_unknown_period(client: Client) -> None:
    assert client.get("/api/metrics?period=year").status_code == 422


def test_metrics_page_shows_table_and_charts(client: Client) -> None:
    measured_run_to_pull_request("api")

    page = client.get("/metrics").content.decode()

    assert "Autonomní úspěšnost" in page
    assert "A – Messages API" in page
    assert 'id="chart-outcomes"' in page
    assert 'id="chart-data"' in page


def test_metrics_page_without_measured_runs(client: Client) -> None:
    run_to_pull_request()  # fake: not measured

    page = client.get("/metrics?period=bogus").content.decode()

    assert "zatím neproběhl žádný běh" in page
    assert 'id="chart-outcomes"' not in page


def test_role_model_usage_groups_calls_by_role_and_model(client: Client) -> None:
    run = measured_run_to_pull_request("api")
    AgentCall.objects.filter(step__run=run, role="triage").update(
        model="claude-haiku-5-5", cost_usd="0.002"
    )
    AgentCall.objects.filter(step__run=run).exclude(role="triage").update(model="claude-opus-5-5")

    usage = role_model_usage()
    body = client.get("/api/metrics?period=all").json()
    page = client.get("/metrics").content.decode()

    triage = next(u for u in usage if u.role == "triage")
    assert (triage.variant, triage.model, triage.calls) == ("api", "claude-haiku-5-5", 1)
    assert [u.role for u in usage][:2] == ["triage", "reproducer"]  # pipeline order
    assert "validator" not in {u.role for u in usage}  # deterministic code, not a model
    assert body["role_models"][0]["model"] == "claude-haiku-5-5"
    assert "Podle role a modelu" in page and "claude-haiku-5-5" in page
