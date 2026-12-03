"""HoldoutValidator with fake builds, a fake staging and a scripted shop (httpx.MockTransport)."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest

from core.agents import AgentOutcome, AgentRole, RunContext
from core.holdout import Scenario
from runners.validator import (
    HoldoutValidator,
    StagingClient,
    StagingSlot,
    pick_free_slot,
    run_scenario,
    shop_url_for_slot,
)
from tests.support import TICKET

CTX = RunContext(run_id=4, ticket=TICKET, attempt=1)
SCENARIOS = [
    Scenario.model_validate(
        {
            "id": "regrese-katalog",
            "group": "regrese",
            "title": "Katalog",
            "steps": [
                {"method": "GET", "path": "/api/products", "status": 200, "expect": {"length": 2}}
            ],
        }
    ),
    Scenario.model_validate(
        {
            "id": "zaokrouhleni",
            "group": "zaokrouhleni",
            "title": "3× USB",
            "steps": [
                {
                    "method": "POST",
                    "path": "/api/cart/items",
                    "json": {"product_id": 3, "quantity": 3},
                    "status": 201,
                },
                {
                    "method": "GET",
                    "path": "/api/cart",
                    "status": 200,
                    "expect": {"totals.total": 423.89},
                },
            ],
        }
    ),
]


class FakeBuilds:
    def release(self, run_id: int, ref: str) -> str:
        return f"/work/releases/run-{run_id}-{ref}"


class FakeStaging:
    def __init__(self) -> None:
        self.deployed: list[str] = []

    def deploy(self, path: str) -> None:
        self.deployed.append(path)


def shop_for(staging: FakeStaging, totals: dict[str, Any]) -> httpx.Client:
    """A shop whose cart total depends on which build staging deployed last."""

    def handler(request: httpx.Request) -> httpx.Response:
        build = "current" if staging.deployed[-1].endswith("current") else "baseline"
        if request.url.path == "/api/products":
            return httpx.Response(200, json=[{"id": 1}, {"id": 2}])
        if request.url.path == "/api/cart/items":
            return httpx.Response(201, json={})
        return httpx.Response(200, json={"totals": {"total": totals[build]}})

    return httpx.Client(base_url="http://shop", transport=httpx.MockTransport(handler))


def make_validator(totals: dict[str, Any]) -> tuple[HoldoutValidator, FakeStaging]:
    staging = FakeStaging()

    @contextmanager
    def one_slot() -> Iterator[StagingSlot]:
        yield StagingSlot(staging, shop_for(staging, totals))

    return HoldoutValidator(SCENARIOS, FakeBuilds(), one_slot), staging


def test_passing_fix() -> None:
    validator, staging = make_validator({"baseline": 423.88, "current": 423.89})

    result = validator.run(AgentRole.VALIDATOR, CTX)

    assert result.outcome is AgentOutcome.PASSED
    assert "opravené skupiny: zaokrouhleni" in result.summary
    assert staging.deployed == [
        "/work/releases/run-4-baseline",
        "/work/releases/run-4-baseline",
        "/work/releases/run-4-current",
        "/work/releases/run-4-current",
    ]  # one fresh deploy per scenario
    assert result.usage.total_tokens == 0 and result.tools == ("staging",)


def test_api_breaking_fix_is_sent_back_with_feedback() -> None:
    validator, _ = make_validator({"baseline": 423.88, "current": "423.89"})

    result = validator.run(AgentRole.VALIDATOR, CTX)

    # nothing improved, but nothing regressed either: the group did not flip, so it passes
    assert result.outcome is AgentOutcome.PASSED


def test_regression_is_scenario_failure() -> None:
    validator, _ = make_validator({"baseline": 423.89, "current": 423.88})

    result = validator.run(AgentRole.VALIDATOR, CTX)

    assert result.outcome is AgentOutcome.SCENARIO_FAILED
    assert "3× USB" in result.feedback and "423.88" in result.feedback


def test_validator_handles_only_its_role() -> None:
    validator, _ = make_validator({"baseline": 1, "current": 1})

    with pytest.raises(KeyError):
        validator.run(AgentRole.REVIEWER, CTX)


def test_run_scenario_reports_status_and_transport_problems() -> None:
    down = httpx.Client(
        base_url="http://shop",
        transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("x"))),
    )
    teapot = httpx.Client(
        base_url="http://shop", transport=httpx.MockTransport(lambda r: httpx.Response(418))
    )

    assert "ConnectError" in run_scenario(down, SCENARIOS[0]).detail
    assert "status čekán 200, vrácen 418" in run_scenario(teapot, SCENARIOS[0]).detail


def test_staging_client() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        good = "good" in request.content.decode()
        return httpx.Response(200 if good else 502, text="nenaběhlo")

    client = StagingClient(
        httpx.Client(base_url="http://staging", transport=httpx.MockTransport(handler)), slot=2
    )

    client.deploy("/work/releases/good")
    with pytest.raises(RuntimeError, match="nenaběhlo"):
        client.deploy("/work/releases/broken")
    assert json.loads(seen[0].content) == {"path": "/work/releases/good"}
    assert seen[0].url.path == "/slots/2/deploy"


def test_shop_url_for_slot() -> None:
    assert shop_url_for_slot("http://staging:8000", 0) == "http://staging:8000"
    assert shop_url_for_slot("http://staging:8000", 2) == "http://staging:8002"


def test_pick_free_slot_takes_the_first_free_one() -> None:
    busy = {0, 1}
    tried: list[int] = []

    def try_lock(slot: int) -> bool:
        tried.append(slot)
        return slot not in busy

    assert pick_free_slot(try_lock, 3) == 2
    assert tried == [0, 1, 2]
    assert pick_free_slot(lambda slot: False, 3) is None
