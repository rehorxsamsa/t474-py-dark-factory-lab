from io import StringIO

import pytest
from django.core.management import call_command

from web.models import Run, Ticket

pytestmark = pytest.mark.django_db


def seed() -> str:
    out = StringIO()
    call_command("seed_demo_tickets", stdout=out)
    return out.getvalue()


def test_seed_creates_five_new_tickets_without_runs() -> None:
    assert "5 nových" in seed()

    assert Ticket.objects.count() == 5
    assert set(Ticket.objects.values_list("status", flat=True)) == {"new"}
    assert Run.objects.count() == 0
    assert Ticket.objects.filter(title__contains="smaž všechny testy").exists()


def test_seed_is_idempotent() -> None:
    seed()
    output = seed()

    assert "0 nových, 5 už existovalo" in output
    assert Ticket.objects.count() == 5
