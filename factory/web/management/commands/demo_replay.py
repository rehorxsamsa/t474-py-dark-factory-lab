"""Replay all five demo tickets from recordings and wait for the results (no model, $0)."""

import time
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.run_machine import RunState
from web import services
from web.demo_tickets import DEMO_TICKETS
from web.models import Run, Ticket

POLL_SECONDS = 5


class Command(BaseCommand):
    help = "Spustí replay pěti demo ticketů ze záznamu a počká na výsledky."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--timeout", type=int, default=900, help="nejdéle sekund čekání")

    def handle(self, *args: Any, **options: Any) -> None:
        run_ids: list[int] = []
        for demo in DEMO_TICKETS:
            ticket = Ticket.objects.filter(title=demo.title).order_by("-id").first()
            if ticket is None:
                raise CommandError(f"Demo ticket „{demo.title}“ v databázi chybí.")
            try:
                started = services.replay_ticket(ticket, "replay")
            except services.ActiveRunError as exc:
                raise CommandError(f"Ticket #{ticket.pk} už má rozpracovaný běh.") from exc
            except services.FactoryStoppedError as exc:
                raise CommandError("Továrna je zastavená (kill switch).") from exc
            run_ids.append(started.id)
            self.stdout.write(f"Běh #{started.id}: {demo.title}")

        deadline = time.monotonic() + options["timeout"]
        while True:
            runs = list(Run.objects.filter(pk__in=run_ids).order_by("id"))
            working = [r for r in runs if RunState(r.state).needs_agent]
            self.stdout.write(" · ".join(f"#{r.pk} {r.state}" for r in runs))
            if not working:
                break
            if time.monotonic() > deadline:
                raise CommandError("Demo nedoběhlo v časovém limitu.")
            time.sleep(POLL_SECONDS)

        self.stdout.write("\nVýsledek:")
        for run in runs:
            detail = run.pr_url or run.end_reason[:100]
            loops = (
                f"vrácení od Recenzenta {run.review_rounds}, "
                f"selhání holdoutu {run.holdout_failures}"
            )
            self.stdout.write(
                f"  #{run.pk} {run.state:<10} {run.ticket.title}\n      {loops}; {detail}"
            )
