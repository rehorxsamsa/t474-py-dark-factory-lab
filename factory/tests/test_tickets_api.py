import json
from typing import Any

import pytest
from django.test import Client

from web.models import Ticket

VALID_TICKET: dict[str, str] = {
    "title": "Sleva 10 % se počítá z ceny s DPH",
    "description": "Kód SLEVA10 odečte slevu z ceny s DPH místo z ceny bez DPH.",
    "steps_to_reproduce": "Vlož do košíku zboží za 1000 Kč bez DPH, použij kód SLEVA10.",
    "expected_behavior": "Sleva je 10 % z ceny bez DPH.",
}

pytestmark = pytest.mark.django_db


def post_ticket(client: Client, payload: dict[str, Any]) -> Any:
    return client.post("/api/tickets", data=json.dumps(payload), content_type="application/json")


def test_create_ticket_returns_201_with_status_new(client: Client) -> None:
    response = post_ticket(client, VALID_TICKET)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "new"
    assert body["title"] == VALID_TICKET["title"]
    assert Ticket.objects.filter(pk=body["id"], status="new").exists()


@pytest.mark.parametrize("missing", sorted(VALID_TICKET))
def test_missing_field_is_rejected_with_422(client: Client, missing: str) -> None:
    payload = {key: value for key, value in VALID_TICKET.items() if key != missing}

    response = post_ticket(client, payload)

    assert response.status_code == 422
    assert Ticket.objects.count() == 0


def test_blank_field_is_rejected_with_422(client: Client) -> None:
    response = post_ticket(client, {**VALID_TICKET, "title": "   "})

    assert response.status_code == 422


def test_unknown_field_is_rejected_with_422(client: Client) -> None:
    response = post_ticket(client, {**VALID_TICKET, "status": "merged"})

    assert response.status_code == 422


def test_list_tickets_returns_newest_first(client: Client) -> None:
    post_ticket(client, {**VALID_TICKET, "title": "první"})
    post_ticket(client, {**VALID_TICKET, "title": "druhý"})

    response = client.get("/api/tickets")

    assert response.status_code == 200
    assert [ticket["title"] for ticket in response.json()] == ["druhý", "první"]


def test_get_ticket_detail_and_404(client: Client) -> None:
    created = post_ticket(client, VALID_TICKET).json()

    assert client.get(f"/api/tickets/{created['id']}").json()["id"] == created["id"]
    assert client.get("/api/tickets/999999").status_code == 404


def test_home_page_lists_tickets(client: Client) -> None:
    post_ticket(client, VALID_TICKET)

    response = client.get("/")

    assert response.status_code == 200
    assert VALID_TICKET["title"] in response.content.decode()
