"""Save a finished run as a recording for the replay variant (`AGENT_RUNNER=replay`)."""

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.agents import AgentOutcome, AgentRole
from core.diffs import PatchError
from runners.replay import RecordedCall, recording_from_run
from web.container import build_sandbox_client
from web.models import AgentCall, Run

# The sandbox makes a fresh copy of the original repository under this id,
# so that the command can read the files the run's diff starts from.
SCRATCH_WORKSPACE_OFFSET = 1_000_000


class Command(BaseCommand):
    help = "Uloží dokončený běh jako záznam pro replay (factory/recordings/<soubor>.json)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("run_id", type=int)
        parser.add_argument("--name", help="název souboru bez .json (výchozí run-<id>)")

    def handle(self, *args: Any, **options: Any) -> None:
        run = Run.objects.select_related("ticket").filter(pk=options["run_id"]).first()
        if run is None:
            raise CommandError(f"Běh #{options['run_id']} neexistuje.")
        if run.state not in ("pr_open", "merged", "rejected", "escalated"):
            raise CommandError(f"Běh #{run.pk} ještě neskončil ({run.state}).")
        calls = [
            RecordedCall(
                role=AgentRole(call.role),
                outcome=AgentOutcome(call.result.get("outcome", "failed")),
                summary=call.summary,
                spec=str(call.result.get("spec", "")),
                test_file=str(call.result.get("test_file", "")),
                feedback=str(call.result.get("feedback", "")),
                tools=tuple(call.tools),
                prompt=call.prompt,
                output=call.output,
                duration_ms=call.duration_ms,
            )
            for call in AgentCall.objects.filter(step__run=run).order_by("step_id")
            if call.role != AgentRole.VALIDATOR.value
        ]
        sandbox = build_sandbox_client()
        scratch = SCRATCH_WORKSPACE_OFFSET + run.pk
        sandbox.prepare(scratch)

        def read_original(path: str) -> str:
            result = sandbox.execute(scratch, AgentRole.TRIAGE, "read_file", {"path": path})
            if not result.ok:
                raise CommandError(f"Původní {path} nejde přečíst: {result.output}")
            return result.output

        try:
            recording = recording_from_run(
                ticket_title=run.ticket.title,
                source=f"běh #{run.pk}, varianta {run.get_agent_runner_display()}",
                calls=calls,
                diff=run.diff,
                read_original=read_original,
            )
        except PatchError as exc:
            raise CommandError(str(exc)) from exc
        finally:
            sandbox.discard(scratch)
        target = Path(settings.RECORDINGS_DIR) / f"{options['name'] or f'run-{run.pk}'}.json"
        target.write_text(recording.model_dump_json(indent=2) + "\n", encoding="utf-8")
        self.stdout.write(f"Záznam běhu #{run.pk} uložen do {target} ({len(calls)} volání).")
