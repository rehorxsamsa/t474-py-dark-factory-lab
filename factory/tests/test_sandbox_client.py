import json

import httpx
import pytest

from core.agents import AgentRole
from core.workspace import WorkspaceError
from runners.sandbox_client import SandboxClient


def client_for(handler: httpx.MockTransport) -> SandboxClient:
    return SandboxClient(httpx.Client(base_url="http://sandbox", transport=handler))


def test_execute_sends_role_and_input() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True, "output": "shop/cart.py"})

    result = client_for(httpx.MockTransport(handler)).execute(
        3, AgentRole.TRIAGE, "list_files", {"directory": "shop"}
    )

    assert result.ok and result.output == "shop/cart.py"
    assert seen[0].url.path == "/workspaces/3/tools/list_files"
    assert json.loads(seen[0].content) == {"role": "triage", "input": {"directory": "shop"}}


def test_denied_tool_becomes_error_result() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(403, json={"detail": "Nástroj není povolen."})
    )

    result = client_for(transport).execute(3, AgentRole.TRIAGE, "write_file", {})

    assert result.ok is False
    assert "403" in result.output and "není povolen" in result.output


def test_unreachable_sandbox_is_error_result_and_workspace_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = client_for(httpx.MockTransport(handler))

    assert client.execute(1, AgentRole.TRIAGE, "list_files", {}).ok is False
    with pytest.raises(WorkspaceError, match="nedostupný"):
        client.prepare(1)


def test_workspace_calls() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        match request.method, request.url.path:
            case "POST", "/workspaces/5":
                return httpx.Response(200, json={"created": True})
            case "POST", "/workspaces/5/verify-red":
                assert json.loads(request.content) == {"test_file": "tests/test_x.py"}
                return httpx.Response(200, json={"red": True, "detail": "1 failed"})
            case "GET", "/workspaces/5/changed":
                return httpx.Response(200, json={"files": ["shop/pricing.py"]})
            case "POST", "/workspaces/5/suite":
                return httpx.Response(200, json={"passed": False, "detail": "x" * 5000})
            case "GET", "/workspaces/5/diff":
                return httpx.Response(200, json={"diff": "+fix"})
            case "POST", "/workspaces/5/checkpoint" | "/workspaces/5/revert":
                return httpx.Response(204)
        return httpx.Response(500)

    client = client_for(httpx.MockTransport(handler))

    client.prepare(5)
    assert client.verify_red(5, "tests/test_x.py").red is True
    client.checkpoint(5)
    assert client.changed_files(5) == ("shop/pricing.py",)
    client.revert(5)
    suite = client.run_suite(5)
    assert suite.passed is False and len(suite.detail) <= 3001
    assert client.diff(5) == "+fix"


def test_workspace_http_error_raises() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(404, json={"detail": "neexistuje"})
    )

    with pytest.raises(WorkspaceError, match="404"):
        client_for(transport).changed_files(9)


def test_changes_are_decoded() -> None:
    import base64

    payload = {
        "files": [
            {"path": "shop/a.py", "content_b64": base64.b64encode(b"x = 1\n").decode()},
            {"path": "old.py", "content_b64": None},
        ]
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))

    changes = client_for(transport).changes(3)

    assert [(c.path, c.content) for c in changes] == [("shop/a.py", b"x = 1\n"), ("old.py", None)]
