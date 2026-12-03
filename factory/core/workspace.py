"""The run's working copy of the target repository, as seen by the orchestrator.

The orchestrator never trusts an agent's own claims about tests: whether a test
really fails on the original code (FR4) and which files a patch really touched
(FR5) are facts it asks the workspace for.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from core.git_hosting import FileChange


class WorkspaceError(Exception):
    """The workspace could not answer (sandbox down, git failure, …)."""


@dataclass(frozen=True, slots=True)
class RedCheck:
    red: bool
    detail: str


@dataclass(frozen=True, slots=True)
class SuiteResult:
    passed: bool
    detail: str


class Workspace(Protocol):
    def prepare(self, run_id: int) -> None:
        """Create the run's working copy if it does not exist yet (idempotent)."""
        ...

    def verify_red(self, run_id: int, test_file: str) -> RedCheck:
        """Does `test_file` fail on the original, unmodified production code?"""
        ...

    def checkpoint(self, run_id: int) -> None:
        """Remember the current state; `changed_files` and `revert` are relative to it."""
        ...

    def changed_files(self, run_id: int) -> tuple[str, ...]: ...

    def revert(self, run_id: int) -> None:
        """Throw away every change made since the last checkpoint."""
        ...

    def run_suite(self, run_id: int) -> SuiteResult: ...

    def lint(self, run_id: int) -> SuiteResult:
        """`ruff check` of code and tests, the same as the repository's CI."""
        ...

    def changes(self, run_id: int) -> tuple[FileChange, ...]:
        """Every file that differs from the original repository, for the pull request."""
        ...

    def discard(self, run_id: int) -> None:
        """Delete the working copy and its exported builds (the run needs no agent any more)."""
        ...

    def diff(self, run_id: int) -> str:
        """Complete diff against the original repository (new test + fix)."""
        ...


class FakeWorkspace:
    """Scripted workspace for tests and the offline demo; succeeds when a script runs out."""

    def __init__(
        self,
        *,
        red: Sequence[bool] = (),
        changed: Sequence[tuple[str, ...]] = (),
        suite: Sequence[bool] = (),
        lint: Sequence[bool] = (),
        fail: bool = False,
    ) -> None:
        self._red = list(red)
        self._changed = list(changed)
        self._suite = list(suite)
        self._lint = list(lint)
        self._fail = fail
        self.prepared: set[int] = set()
        self.checkpoints = 0
        self.reverts = 0
        self.discarded: list[int] = []

    def prepare(self, run_id: int) -> None:
        self._maybe_fail()
        self.prepared.add(run_id)

    def verify_red(self, run_id: int, test_file: str) -> RedCheck:
        self._maybe_fail()
        red = self._red.pop(0) if self._red else True
        return RedCheck(red, "1 failed" if red else "1 passed")

    def checkpoint(self, run_id: int) -> None:
        self._maybe_fail()
        self.checkpoints += 1

    def changed_files(self, run_id: int) -> tuple[str, ...]:
        self._maybe_fail()
        return self._changed.pop(0) if self._changed else ("shop/pricing.py",)

    def revert(self, run_id: int) -> None:
        self._maybe_fail()
        self.reverts += 1

    def run_suite(self, run_id: int) -> SuiteResult:
        self._maybe_fail()
        passed = self._suite.pop(0) if self._suite else True
        return SuiteResult(passed, "all passed" if passed else "1 failed")

    def lint(self, run_id: int) -> SuiteResult:
        self._maybe_fail()
        passed = self._lint.pop(0) if self._lint else True
        return SuiteResult(passed, "All checks passed!" if passed else "UP031 percent format")

    def diff(self, run_id: int) -> str:
        self._maybe_fail()
        return "--- a/shop/pricing.py\n+++ b/shop/pricing.py\n"

    def changes(self, run_id: int) -> tuple[FileChange, ...]:
        self._maybe_fail()
        return (
            FileChange("shop/pricing.py", b"def discount_amount(subtotal, percent): ...\n"),
            FileChange("tests/test_regression_fake.py", b"def test_bug(): ...\n"),
        )

    def discard(self, run_id: int) -> None:
        self._maybe_fail()
        self.discarded.append(run_id)

    def _maybe_fail(self) -> None:
        if self._fail:
            raise WorkspaceError("Fake workspace is configured to fail.")
