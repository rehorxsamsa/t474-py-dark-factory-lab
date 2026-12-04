"""Management commands record_run and demo_replay, without a sandbox and without a worker."""

import json
from collections.abc import Mapping
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone
from pytest_django.fixtures import Settings

from core.agents import AgentRole
from runners.tools import ToolRunResult
from tests.test_repositories import make_ticket
from web import services
from web.container import build_stop_switch
from web.demo_tickets import DEMO_TICKETS
from web.management.commands import record_run
from web.models import AgentCall, Run, Step, Ticket

pytestmark = pytest.mark.django_db

ORIGINAL = "def with_vat(amount):\n    return amount * 1.2\n"
DIFF = (
    "diff --git a/shop/pricing.py b/shop/pricing.py\n"
    "--- a/shop/pricing.py\n+++ b/shop/pricing.py\n"
    "@@ -1,2 +1,2 @@\n def with_vat(amount):\n-    return amount * 1.2\n+    return amount * 1.21\n"
    "diff --git a/tests/test_vat.py b/tests/test_vat.py\n"
    "new file mode 100644\n--- /dev/null\n+++ b/tests/test_vat.py\n"
    "@@ -0,0 +1 @@\n+def test_vat(): ...\n"
)


class FakeSandbox:
    """Answers read_file with the original repository contents."""

    def __init__(self, files: Mapping[str, str]) -> None:
        self.files = dict(files)
        self.prepared: list[int] = []
        self.discarded: list[int] = []

    def prepare(self, run_id: int) -> None:
        self.prepared.append(run_id)

    def execute(
        self, run_id: int, role: AgentRole, name: str, tool_input: Mapping[str, Any]
    ) -> ToolRunResult:
        path = str(tool_input["path"])
        if path in self.files:
            return ToolRunResult(ok=True, output=self.files[path])
        return ToolRunResult(ok=False, output=f"Soubor {path} neexistuje.")

    def discard(self, run_id: int) -> None:
        self.discarded.append(run_id)


def finished_run(state: str = "pr_open", diff: str = DIFF) -> Run:
    now = timezone.now()
    run = Run.objects.create(
        ticket=make_ticket("DPH 21 %"), state=state, agent_runner="api", diff=diff, started_at=now
    )
    for role, result in (
        ("triage", {"outcome": "spec_ready", "spec": "DPH je 21 %."}),
        ("reproducer", {"outcome": "test_red", "test_file": "tests/test_vat.py"}),
        ("programmer", {"outcome": "patch_ready"}),
        ("reviewer", {"outcome": "approved"}),
        ("validator", {"outcome": "approved"}),
    ):
        step = Step.objects.create(
            run=run,
            role=role,
            actor=role,
            attempt=1,
            state_before="x",
            state_after="y",
            started_at=now,
            finished_at=now,
        )
        AgentCall.objects.create(step=step, role=role, summary=f"{role} ok", result=result)
    return run


@pytest.fixture
def sandbox(monkeypatch: pytest.MonkeyPatch) -> FakeSandbox:
    fake = FakeSandbox({"shop/pricing.py": ORIGINAL})
    monkeypatch.setattr(record_run, "build_sandbox_client", lambda: fake)
    return fake


def test_record_run_writes_a_replayable_recording(
    sandbox: FakeSandbox, settings: Settings, tmp_path: Path
) -> None:
    settings.RECORDINGS_DIR = str(tmp_path)
    run = finished_run()
    out = StringIO()

    call_command("record_run", str(run.pk), "--name", "dph", stdout=out)

    data = json.loads((tmp_path / "dph.json").read_text())
    assert data["ticket_title"] == "DPH 21 %"
    roles = [call["role"] for call in data["calls"]]
    assert roles == ["triage", "reproducer", "programmer", "reviewer"]  # no validator
    writes = {w["path"]: w["content"] for call in data["calls"] for w in call["writes"]}
    assert writes["shop/pricing.py"].endswith("amount * 1.21\n")
    assert writes["tests/test_vat.py"] == "def test_vat(): ...\n"
    scratch = record_run.SCRATCH_WORKSPACE_OFFSET + run.pk
    assert sandbox.prepared == [scratch] and sandbox.discarded == [scratch]
    assert "4 volání" in out.getvalue()


def test_record_run_default_file_name(
    sandbox: FakeSandbox, settings: Settings, tmp_path: Path
) -> None:
    settings.RECORDINGS_DIR = str(tmp_path)
    run = finished_run()

    call_command("record_run", str(run.pk), stdout=StringIO())

    assert (tmp_path / f"run-{run.pk}.json").is_file()


def test_record_run_refuses_unknown_and_unfinished_runs(sandbox: FakeSandbox) -> None:
    with pytest.raises(CommandError, match="neexistuje"):
        call_command("record_run", "999999")
    with pytest.raises(CommandError, match="ještě neskončil"):
        call_command("record_run", str(finished_run(state="fixing").pk))
    assert sandbox.prepared == []


def test_record_run_reports_unreadable_original(sandbox: FakeSandbox) -> None:
    sandbox.files.clear()

    with pytest.raises(CommandError, match="nejde přečíst"):
        call_command("record_run", str(finished_run().pk))
    assert len(sandbox.discarded) == 1  # the scratch copy is removed even on failure


def test_record_run_refuses_deleting_diff(sandbox: FakeSandbox) -> None:
    deleting = (
        "diff --git a/shop/pricing.py b/shop/pricing.py\ndeleted file mode 100644\n"
        "--- a/shop/pricing.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n"
        "-def with_vat(amount):\n-    return amount * 1.2\n"
    )

    with pytest.raises(CommandError, match="smazání"):
        call_command("record_run", str(finished_run(diff=deleting).pk))
    assert len(sandbox.discarded) == 1


# ---------------------------------------------------------------- demo_replay


def test_demo_replay_needs_seeded_tickets() -> None:
    with pytest.raises(CommandError, match="v databázi chybí"):
        call_command("demo_replay", stdout=StringIO())


def test_demo_replay_refuses_stopped_factory() -> None:
    call_command("seed_demo_tickets", stdout=StringIO())
    build_stop_switch().stop()

    with pytest.raises(CommandError, match="kill switch"):
        call_command("demo_replay", stdout=StringIO())


def test_demo_replay_refuses_ticket_with_active_run() -> None:
    call_command("seed_demo_tickets", stdout=StringIO())
    with pytest.raises(CommandError, match="časovém limitu"):
        call_command("demo_replay", "--timeout=0", stdout=StringIO())

    with pytest.raises(CommandError, match="rozpracovaný běh"):
        call_command("demo_replay", stdout=StringIO())


def test_demo_replay_waits_and_prints_results(monkeypatch: pytest.MonkeyPatch) -> None:
    call_command("seed_demo_tickets", stdout=StringIO())
    runs: list[Run] = []

    def replay(ticket: Ticket, runner: str) -> SimpleNamespace:
        run = Run.objects.create(ticket=ticket, state="fixing", started_at=timezone.now())
        runs.append(run)
        return SimpleNamespace(id=run.pk)

    def finish_all(seconds: float) -> None:  # the "worker" finishes every run while we sleep
        for index, run in enumerate(runs):
            if index == 0:
                Run.objects.filter(pk=run.pk).update(state="escalated", end_reason="limit tokenů")
            else:
                Run.objects.filter(pk=run.pk).update(
                    state="pr_open", pr_url=f"fake://pulls/{index}"
                )

    monkeypatch.setattr(services, "replay_ticket", replay)
    monkeypatch.setattr("web.management.commands.demo_replay.time.sleep", finish_all)
    out = StringIO()

    call_command("demo_replay", stdout=out)

    text = out.getvalue()
    assert len(runs) == len(DEMO_TICKETS)
    assert "Výsledek:" in text and "limit tokenů" in text and "fake://pulls/1" in text
    assert "vrácení od Recenzenta 0, selhání holdoutu 0" in text
