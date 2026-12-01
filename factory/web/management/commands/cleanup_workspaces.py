"""Delete working copies of runs that no agent will touch again (older runs, before M6)."""

from typing import Any

from django.core.management.base import BaseCommand

from core.run_machine import RunState
from core.workspace import WorkspaceError
from web.container import build_sandbox_client
from web.models import Run


class Command(BaseCommand):
    help = "Smaže pracovní kopie a sestavení běhů, které už skončily nebo otevřely PR."

    def handle(self, *args: Any, **options: Any) -> None:
        sandbox = build_sandbox_client()
        done = [s.value for s in RunState if not s.needs_agent]
        removed = failed = 0
        for run_id in Run.objects.filter(state__in=done).values_list("id", flat=True):
            try:
                sandbox.discard(run_id)
                removed += 1
            except WorkspaceError:
                failed += 1
        self.stdout.write(f"Pracovní kopie: uklizeno {removed}, chyb {failed}.")
