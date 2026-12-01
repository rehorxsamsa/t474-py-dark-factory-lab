from io import StringIO

import pytest
from django.core.management import call_command

from core.workspace import WorkspaceError
from tests.test_repositories import make_ticket
from tests.test_runs_api import run_to_pull_request
from web.container import build_orchestrator
from web.management.commands import cleanup_workspaces

pytestmark = pytest.mark.django_db


class RecordingSandbox:
    def __init__(self, fail_for: int | None = None) -> None:
        self.discarded: list[int] = []
        self._fail_for = fail_for

    def discard(self, run_id: int) -> None:
        if run_id == self._fail_for:
            raise WorkspaceError("sandbox spadl")
        self.discarded.append(run_id)


def test_cleanup_discards_only_runs_no_agent_needs(monkeypatch: pytest.MonkeyPatch) -> None:
    finished = run_to_pull_request()
    working = build_orchestrator("fake").start(make_ticket("b").pk, "fake")
    sandbox = RecordingSandbox()
    monkeypatch.setattr(cleanup_workspaces, "build_sandbox_client", lambda: sandbox)
    out = StringIO()

    call_command("cleanup_workspaces", stdout=out)

    assert sandbox.discarded == [finished]
    assert working.id not in sandbox.discarded
    assert "uklizeno 1, chyb 0" in out.getvalue()


def test_cleanup_reports_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    finished = run_to_pull_request()
    monkeypatch.setattr(
        cleanup_workspaces, "build_sandbox_client", lambda: RecordingSandbox(fail_for=finished)
    )
    out = StringIO()

    call_command("cleanup_workspaces", stdout=out)

    assert "uklizeno 0, chyb 1" in out.getvalue()
