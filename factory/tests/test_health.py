import pytest
from django.test import Client

from core.health import HealthService


class PassingCheck:
    name = "passing"

    def check(self) -> None:
        return None


class FailingCheck:
    name = "failing"

    def check(self) -> None:
        raise ConnectionError("down")


def test_service_reports_ok_when_all_checks_pass() -> None:
    report = HealthService([PassingCheck()]).run()

    assert report.ok
    assert report.results[0].detail == "ok"


def test_service_reports_failure_without_raising() -> None:
    report = HealthService([PassingCheck(), FailingCheck()]).run()

    assert not report.ok
    assert [(r.name, r.ok, r.detail) for r in report.results] == [
        ("passing", True, "ok"),
        ("failing", False, "ConnectionError"),
    ]


@pytest.mark.django_db
def test_health_endpoint_sees_database_and_redis(client: Client) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert {check["name"] for check in body["checks"]} == {"database", "redis"}
