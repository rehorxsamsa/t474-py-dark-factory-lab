"""Create the five demo tickets once (idempotent; runs on every container start)."""

from typing import Any

from django.core.management.base import BaseCommand

from web.demo_tickets import DEMO_TICKETS
from web.models import Ticket


class Command(BaseCommand):
    help = "Založí demo tickety 1–5 ze zadání ve stavu new (bez spuštění běhu)."

    def handle(self, *args: Any, **options: Any) -> None:
        created = 0
        for demo in DEMO_TICKETS:
            _, was_created = Ticket.objects.get_or_create(
                title=demo.title,
                defaults={
                    "description": demo.description,
                    "steps_to_reproduce": demo.steps_to_reproduce,
                    "expected_behavior": demo.expected_behavior,
                },
            )
            created += int(was_created)
        self.stdout.write(
            f"Demo tickety: {created} nových, {len(DEMO_TICKETS) - created} už existovalo."
        )
