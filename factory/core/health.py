"""Health checking of the factory's dependencies, independent of any framework."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class HealthCheck(Protocol):
    """A single dependency probe (database, broker, …)."""

    @property
    def name(self) -> str: ...

    def check(self) -> None:
        """Return normally when healthy, raise any exception otherwise."""
        ...


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True, slots=True)
class HealthReport:
    results: tuple[CheckResult, ...]

    @property
    def ok(self) -> bool:
        return all(result.ok for result in self.results)


class HealthService:
    """Runs all probes and collects their results; never raises."""

    def __init__(self, checks: Sequence[HealthCheck]) -> None:
        self._checks = tuple(checks)

    def run(self) -> HealthReport:
        results: list[CheckResult] = []
        for probe in self._checks:
            try:
                probe.check()
            except Exception as exc:  # any failure means "unhealthy"
                results.append(CheckResult(probe.name, ok=False, detail=type(exc).__name__))
            else:
                results.append(CheckResult(probe.name, ok=True, detail="ok"))
        return HealthReport(tuple(results))
