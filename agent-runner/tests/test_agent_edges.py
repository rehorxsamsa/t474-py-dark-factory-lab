"""Edge cases of the runner: real git baseline checks, sandbox refusals, transcript details."""

import subprocess
from pathlib import Path

import httpx
import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    TextBlock,
    ToolResultBlock,
    UserMessage,
)
from fastapi.testclient import TestClient

from runner.agent import _content_text, _short, git_tracker, run_agent
from runner.app import create_default_app
from runner.sandbox_tools import call_sandbox
from tests.test_agent import request, result_message, scripted


def git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 – fixed argv, no shell
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],  # noqa: S607
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def test_git_tracker_knows_files_of_the_original_repository(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_basic.py").write_text("def test_ok(): ...\n")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "initial")
    git(tmp_path, "tag", "factory-baseline")
    (tmp_path / "tests" / "test_new.py").write_text("def test_new(): ...\n")  # added by an agent

    tracked = git_tracker(tmp_path)

    assert tracked("tests/test_basic.py") is True
    assert tracked("tests/test_new.py") is False
    assert tracked("../etc/passwd") is False


def test_git_tracker_without_repository_tracks_nothing(tmp_path: Path) -> None:
    assert git_tracker(tmp_path)("tests/test_basic.py") is False


async def test_sandbox_refusal_is_a_tool_error_with_status() -> None:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(403, json={"detail": "Nástroj není povolen."})
    )
    async with httpx.AsyncClient(base_url="http://sandbox", transport=transport) as http:
        result = await call_sandbox(http, 1, "reviewer", "write_file", {"path": "x"})

    assert result["is_error"] is True
    assert "403" in result["content"][0]["text"]


async def test_empty_sandbox_output_is_marked() -> None:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"ok": True, "output": ""})
    )
    async with httpx.AsyncClient(base_url="http://sandbox", transport=transport) as http:
        result = await call_sandbox(http, 1, "triage", "list_files", {})

    assert result["content"][0]["text"] == "(prázdný výstup)"
    assert result["is_error"] is False


async def test_transcript_skips_empty_text_and_plain_user_messages() -> None:
    messages: list[Message] = [
        AssistantMessage(content=[TextBlock(text="   ")], model="m"),
        UserMessage(content="plain prompt text"),
        UserMessage(content=[ToolResultBlock(tool_use_id="t", content=None)]),
        result_message(),
    ]

    response = await run_agent(request(), ClaudeAgentOptions(), scripted(messages))

    assert "[text]" not in response.transcript
    assert "plain prompt text" not in response.transcript
    assert "    ok: " in response.transcript


def test_content_text_and_shortening() -> None:
    assert _content_text("a") == "a"
    assert _content_text([{"text": "a"}, "junk", {"text": "b"}]) == "a b"
    assert _content_text(None) == ""
    assert _short("x\ny") == "x⏎ y"
    assert _short("x" * 500, limit=10) == "x" * 10 + "… (+490 znaků)"


def test_default_app_reads_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SANDBOX_ROOT", str(tmp_path))
    monkeypatch.setenv("SANDBOX_URL", "http://sandbox:8000")

    client = TestClient(create_default_app())

    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/run", json=request().model_dump()).status_code == 409  # no run-1/
