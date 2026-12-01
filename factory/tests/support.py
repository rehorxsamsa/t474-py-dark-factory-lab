"""In-memory adapters for domain tests (no database, no network)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from core.agents import TicketData
from core.run_machine import RunState
from core.runs import RunNotFoundError, RunSnapshot, StepRecord

TICKET = TicketData(
    title="Sleva 10 % se počítá z ceny s DPH",
    description="Kód SLEVA10 odečte slevu z ceny s DPH.",
    steps_to_reproduce="Klávesnice 1×, kód SLEVA10.",
    expected_behavior="Sleva je 10 % z ceny bez DPH.",
)


class FakeClock:
    def __init__(self, start: datetime | None = None, step: timedelta | None = None) -> None:
        self.current = start or datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
        self.step = step or timedelta(seconds=1)

    def now(self) -> datetime:
        value = self.current
        self.current = self.current + self.step
        return value


class InMemoryRunRepository:
    def __init__(self) -> None:
        self.runs: dict[int, RunSnapshot] = {}
        self.steps: dict[int, list[StepRecord]] = {}

    def create(self, ticket_id: int, started_at: datetime, agent_runner: str) -> RunSnapshot:
        run = RunSnapshot(
            id=len(self.runs) + 1,
            ticket_id=ticket_id,
            ticket=TICKET,
            state=RunState.TRIAGE,
            started_at=started_at,
            agent_runner=agent_runner,
        )
        self.runs[run.id] = run
        self.steps[run.id] = []
        return run

    def get(self, run_id: int) -> RunSnapshot:
        try:
            return self.runs[run_id]
        except KeyError as exc:
            raise RunNotFoundError(run_id) from exc

    def save(self, run: RunSnapshot) -> None:
        self.runs[run.id] = replace(run)

    def add_step(self, run_id: int, step: StepRecord) -> None:
        self.steps[run_id].append(step)
