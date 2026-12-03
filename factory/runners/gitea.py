"""GiteaHosting: the Integrator's view of the self-hosted Gitea (REST API v1 via httpx).

The whole change is published as one commit on a new branch with Gitea's
"change files" endpoint, so no git working copy is needed on this side.
"""

import base64
from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

import httpx

from core.git_hosting import CiStatus, FileChange, GitHostingError, PullRequest


class GiteaHosting:
    def __init__(
        self,
        http: httpx.Client,
        repository: str,
        base_branch: str = "main",
        internal_url: str = "",
        public_url: str = "",
        merge_http: httpx.Client | None = None,
    ) -> None:
        """`http` points at `<gitea>/api/v1` with the bot's token (branches, pull requests);
        `merge_http` with the maintainer's credentials – only the human gate merges into main.
        `repository` is `owner/name`."""
        self._http = http
        self._merge_http = merge_http or http
        self._repo = repository
        self._base = base_branch
        self._internal_url = internal_url.rstrip("/")
        self._public_url = public_url.rstrip("/")

    def publish_branch(self, branch: str, files: Sequence[FileChange], message: str) -> None:
        if not files:
            raise GitHostingError("Změna neobsahuje žádné soubory.")
        operations = [self._operation(change) for change in files]
        self._call(
            "POST",
            f"/repos/{self._repo}/contents",
            {
                "branch": self._base,
                "new_branch": branch,
                "message": message,
                "files": operations,
            },
        )

    def open_pull_request(self, branch: str, title: str, body: str) -> PullRequest:
        payload = {"head": branch, "base": self._base, "title": title, "body": body}
        data = self._call("POST", f"/repos/{self._repo}/pulls", payload)
        return PullRequest(
            number=int(data["number"]), url=self._public(str(data["html_url"])), branch=branch
        )

    def ci_status(self, pr: PullRequest) -> CiStatus:
        return self.branch_ci_status(pr.branch)

    def branch_ci_status(self, branch: str) -> CiStatus:
        ref = quote(branch, safe="")
        state = str(self._call("GET", f"/repos/{self._repo}/commits/{ref}/status").get("state"))
        if state == "success":
            return CiStatus.SUCCESS
        if state in {"failure", "error"}:
            return CiStatus.FAILURE
        return CiStatus.PENDING

    def merge(self, pr: PullRequest) -> None:
        """Human gate: merge only with green CI (the protected main enforces it too)."""
        status = self.ci_status(pr)
        if status is not CiStatus.SUCCESS:
            raise GitHostingError(
                f"CI pull requestu #{pr.number} ještě není zelená ({status.value})."
            )
        response = self._send(
            "POST",
            f"/repos/{self._repo}/pulls/{pr.number}/merge",
            {"Do": "merge", "delete_branch_after_merge": True},
            client=self._merge_http,
        )
        self._raise_for(response)

    # --- internals -----------------------------------------------------------------

    def _public(self, url: str) -> str:
        """Gitea answers with the address we called (gitea:3000); people need the public one."""
        if self._internal_url and self._public_url and url.startswith(self._internal_url):
            return self._public_url + url[len(self._internal_url) :]
        return url

    def _operation(self, change: FileChange) -> dict[str, Any]:
        sha = self._sha_on_base(change.path)
        if change.content is None:
            if sha is None:
                raise GitHostingError(f"Mazaný soubor {change.path} na {self._base} neexistuje.")
            return {"operation": "delete", "path": change.path, "sha": sha}
        content = base64.b64encode(change.content).decode()
        if sha is None:
            return {"operation": "create", "path": change.path, "content": content}
        return {"operation": "update", "path": change.path, "content": content, "sha": sha}

    def _sha_on_base(self, path: str) -> str | None:
        response = self._send(
            "GET", f"/repos/{self._repo}/contents/{quote(path)}", None, {"ref": self._base}
        )
        if response.status_code == 404:
            return None
        self._raise_for(response)
        return str(response.json()["sha"])

    def _call(self, method: str, path: str, payload: Any = None) -> dict[str, Any]:
        response = self._send(method, path, payload)
        self._raise_for(response)
        if not response.content:
            return {}
        body: dict[str, Any] = response.json()
        return body

    def _send(
        self,
        method: str,
        path: str,
        payload: Any,
        params: dict[str, str] | None = None,
        client: httpx.Client | None = None,
    ) -> httpx.Response:
        try:
            return (client or self._http).request(method, path, json=payload, params=params)
        except httpx.HTTPError as exc:
            raise GitHostingError(f"Gitea je nedostupná: {exc}") from exc

    @staticmethod
    def _raise_for(response: httpx.Response) -> None:
        if response.status_code >= 400:
            raise GitHostingError(
                f"Gitea vrátila {response.status_code} pro {response.request.method} "
                f"{response.request.url.path}: {response.text[:300]}"
            )
