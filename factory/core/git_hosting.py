"""Git hosting abstraction (Gitea now, GitHub after the MVP)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class CiStatus(StrEnum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILURE = "failure"


@dataclass(frozen=True, slots=True)
class PullRequest:
    number: int
    url: str
    branch: str


class GitHostingError(Exception):
    pass


class GitHosting(Protocol):
    def create_branch(self, name: str) -> None: ...

    def open_pull_request(self, branch: str, title: str, body: str) -> PullRequest: ...

    def ci_status(self, pr: PullRequest) -> CiStatus: ...

    def merge(self, pr: PullRequest) -> None: ...


@dataclass(frozen=True, slots=True)
class OpenedPullRequest:
    pr: PullRequest
    title: str
    body: str


class FakeGitHosting:
    """In-memory hosting for tests and for the demo before `GiteaHosting` exists."""

    def __init__(self, *, fail: bool = False, ci: CiStatus = CiStatus.SUCCESS) -> None:
        self._fail = fail
        self._ci = ci
        self.branches: list[str] = []
        self.pull_requests: list[OpenedPullRequest] = []
        self.merged: list[PullRequest] = []

    def create_branch(self, name: str) -> None:
        self._maybe_fail()
        self.branches.append(name)

    def open_pull_request(self, branch: str, title: str, body: str) -> PullRequest:
        self._maybe_fail()
        pr = PullRequest(
            number=len(self.pull_requests) + 1, url=f"fake://pulls/{branch}", branch=branch
        )
        self.pull_requests.append(OpenedPullRequest(pr, title, body))
        return pr

    def ci_status(self, pr: PullRequest) -> CiStatus:
        return self._ci

    def merge(self, pr: PullRequest) -> None:
        self._maybe_fail()
        self.merged.append(pr)

    def _maybe_fail(self) -> None:
        if self._fail:
            raise GitHostingError("Fake hosting is configured to fail.")
