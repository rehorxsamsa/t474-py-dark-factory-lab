"""GiteaHosting against a mocked Gitea API (httpx.MockTransport)."""

import base64
import json
from typing import Any

import httpx
import pytest

from core.git_hosting import CiStatus, FileChange, GitHostingError, PullRequest
from runners.gitea import GiteaHosting

EXISTING = {"shop/pricing.py": "sha-pricing", "tests/test_old.py": "sha-old"}


class FakeGitea:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.status: dict[str, Any] = {"state": "success"}
        self.merge_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api/v1/repos/factory/target-shop")
        if request.method == "GET" and path.startswith("/contents/"):
            name = path.removeprefix("/contents/")
            sha = EXISTING.get(name)
            return httpx.Response(200, json={"sha": sha}) if sha else httpx.Response(404)
        if request.method == "POST" and path == "/contents":
            return httpx.Response(201, json={"commit": {"sha": "abc"}})
        if request.method == "POST" and path == "/pulls":
            return httpx.Response(
                201,
                json={"number": 7, "html_url": "http://localhost:3000/factory/target-shop/pulls/7"},
            )
        if path.startswith("/commits/"):
            return httpx.Response(200, json=self.status)
        if path == "/pulls/7/merge":
            return httpx.Response(
                self.merge_status, text="" if self.merge_status == 200 else "not mergeable"
            )
        return httpx.Response(500)

    def bodies(self, method: str, suffix: str) -> list[Any]:
        return [
            json.loads(r.content)
            for r in self.requests
            if r.method == method and r.url.path.endswith(suffix)
        ]


@pytest.fixture
def gitea() -> FakeGitea:
    return FakeGitea()


def hosting(gitea: FakeGitea) -> GiteaHosting:
    http = httpx.Client(base_url="http://gitea:3000/api/v1", transport=httpx.MockTransport(gitea))
    return GiteaHosting(http, "factory/target-shop")


def test_publish_branch_sends_one_commit_with_create_update_delete(gitea: FakeGitea) -> None:
    files = [
        FileChange("shop/pricing.py", b"fixed\n"),
        FileChange("tests/test_new.py", b"def test(): ...\n"),
        FileChange("tests/test_old.py", None),
    ]

    hosting(gitea).publish_branch("factory/run-5", files, "Oprava (běh #5)")

    [body] = gitea.bodies("POST", "/contents")
    assert body["branch"] == "main" and body["new_branch"] == "factory/run-5"
    assert body["message"] == "Oprava (běh #5)"
    ops = {f["path"]: f for f in body["files"]}
    assert (
        ops["shop/pricing.py"]["operation"] == "update"
        and ops["shop/pricing.py"]["sha"] == "sha-pricing"
    )
    assert base64.b64decode(ops["shop/pricing.py"]["content"]) == b"fixed\n"
    assert (
        ops["tests/test_new.py"]["operation"] == "create" and "sha" not in ops["tests/test_new.py"]
    )
    assert ops["tests/test_old.py"] == {
        "operation": "delete",
        "path": "tests/test_old.py",
        "sha": "sha-old",
    }


def test_publish_rejects_empty_change_and_missing_deleted_file(gitea: FakeGitea) -> None:
    with pytest.raises(GitHostingError, match="žádné soubory"):
        hosting(gitea).publish_branch("b", [], "m")
    with pytest.raises(GitHostingError, match="neexistuje"):
        hosting(gitea).publish_branch("b", [FileChange("nope.py", None)], "m")


def test_open_pull_request(gitea: FakeGitea) -> None:
    pr = hosting(gitea).open_pull_request("factory/run-5", "Oprava", "popis")

    assert pr == PullRequest(
        7, "http://localhost:3000/factory/target-shop/pulls/7", "factory/run-5"
    )
    assert gitea.bodies("POST", "/pulls") == [
        {"head": "factory/run-5", "base": "main", "title": "Oprava", "body": "popis"}
    ]


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("success", CiStatus.SUCCESS),
        ("failure", CiStatus.FAILURE),
        ("pending", CiStatus.PENDING),
        ("", CiStatus.PENDING),
    ],
)
def test_ci_status(gitea: FakeGitea, state: str, expected: CiStatus) -> None:
    gitea.status = {"state": state}

    assert hosting(gitea).ci_status(PullRequest(7, "u", "factory/run-5")) is expected
    assert gitea.requests[-1].url.raw_path.endswith(b"/commits/factory%2Frun-5/status")
    assert hosting(gitea).branch_ci_status("main") is expected
    assert gitea.requests[-1].url.raw_path.endswith(b"/commits/main/status")


def test_merge_and_merge_failure(gitea: FakeGitea) -> None:
    pr = PullRequest(7, "u", "factory/run-5")
    hosting(gitea).merge(pr)
    assert gitea.bodies("POST", "/merge") == [{"Do": "merge", "delete_branch_after_merge": True}]

    gitea.merge_status = 405
    with pytest.raises(GitHostingError, match="405"):
        hosting(gitea).merge(pr)


def test_unreachable_gitea() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    http = httpx.Client(base_url="http://gitea:3000/api/v1", transport=httpx.MockTransport(refuse))

    with pytest.raises(GitHostingError, match="nedostupná"):
        GiteaHosting(http, "factory/target-shop").open_pull_request("b", "t", "x")


def test_pull_request_link_uses_public_address(gitea: FakeGitea) -> None:
    def internal(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            201, json={"number": 3, "html_url": "http://gitea:3000/factory/target-shop/pulls/3"}
        )

    http = httpx.Client(
        base_url="http://gitea:3000/api/v1", transport=httpx.MockTransport(internal)
    )
    git = GiteaHosting(
        http,
        "factory/target-shop",
        internal_url="http://gitea:3000/",
        public_url="http://localhost:3000",
    )

    pr = git.open_pull_request("factory/run-3", "t", "b")

    assert pr.url == "http://localhost:3000/factory/target-shop/pulls/3"


@pytest.mark.parametrize("state", ["pending", "failure", ""])
def test_merge_is_refused_without_green_ci(gitea: FakeGitea, state: str) -> None:
    gitea.status = {"state": state}

    with pytest.raises(GitHostingError, match="ještě není zelená"):
        hosting(gitea).merge(PullRequest(7, "u", "factory/run-5"))

    assert gitea.bodies("POST", "/merge") == []


def test_bot_publishes_and_maintainer_merges(gitea: FakeGitea) -> None:
    maintainer = FakeGitea()
    bot_http = httpx.Client(
        base_url="http://gitea:3000/api/v1", transport=httpx.MockTransport(gitea)
    )
    maintainer_http = httpx.Client(
        base_url="http://gitea:3000/api/v1", transport=httpx.MockTransport(maintainer)
    )
    git = GiteaHosting(bot_http, "factory/target-shop", merge_http=maintainer_http)

    git.publish_branch("factory/run-5", [FileChange("shop/a.py", b"x")], "m")
    git.merge(PullRequest(7, "u", "factory/run-5"))

    assert gitea.bodies("POST", "/contents") and not gitea.bodies("POST", "/merge")
    assert maintainer.bodies("POST", "/merge") == [
        {"Do": "merge", "delete_branch_after_merge": True}
    ]
