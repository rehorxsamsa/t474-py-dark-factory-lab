"""Malformed and hostile requests: the proxy must refuse them and never open a tunnel."""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable

import pytest

from proxy import server
from proxy.server import MAX_HEADER_BYTES
from tests.test_proxy import ask, start_proxy


async def raw(proxy_port: int, request: bytes, close_after: bool = False) -> bytes:
    reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
    writer.write(request)
    await writer.drain()
    if close_after:
        writer.write_eof()
    answer = await asyncio.wait_for(reader.read(), timeout=5)
    writer.close()
    return answer


async def test_request_cut_off_before_headers_end_is_bad_request(upstream: int) -> None:
    server_, port = await start_proxy(upstream)
    async with server_:
        answer = await raw(port, b"CONNECT 127.0.0.1:443 HTTP/1.1\r\n", close_after=True)

    assert answer.startswith(b"HTTP/1.1 400")


async def test_oversized_headers_are_bad_request(upstream: int) -> None:
    server_, port = await start_proxy(upstream)
    flood = b"CONNECT 127.0.0.1:443 HTTP/1.1\r\nX: " + b"a" * (MAX_HEADER_BYTES * 2)
    async with server_:
        answer = await raw(port, flood)

    assert answer.startswith(b"HTTP/1.1 400")


async def test_silent_client_times_out(upstream: int, monkeypatch: pytest.MonkeyPatch) -> None:
    real_wait_for = asyncio.wait_for

    async def quick(awaitable: Awaitable[bytes], timeout: float) -> bytes:
        # only the proxy's 10 s header timeout is shortened, the client keeps its own
        return await real_wait_for(awaitable, timeout=0.2 if timeout == 10 else timeout)

    monkeypatch.setattr("proxy.server.asyncio.wait_for", quick)
    server_, port = await start_proxy(upstream)
    async with server_:
        answer = await raw(port, b"")  # connects, sends nothing

    assert answer.startswith(b"HTTP/1.1 400")


@pytest.mark.parametrize(
    "target",
    [
        "127.0.0.1",  # no port
        "127.0.0.1:https",  # port is not a number
        ":443",  # no host
    ],
)
async def test_unparsable_target_is_bad_request(upstream: int, target: str) -> None:
    server_, port = await start_proxy(upstream)
    async with server_:
        head, _, writer = await ask(port, f"CONNECT {target} HTTP/1.1\r\n\r\n".encode())
        writer.close()

    assert head.startswith(b"HTTP/1.1 400")


@pytest.mark.parametrize(
    "target_template",
    [
        "127.0.0.1:{port}@evil.example.com",  # userinfo trick
        "evil.example.com#127.0.0.1:{port}",  # fragment trick
        "127.0.0.1.evil.example.com:{port}",  # allowed name as a prefix
        "127.0.0.2:{port}",  # other loopback address
    ],
)
async def test_allowlist_bypass_attempts_are_refused(upstream: int, target_template: str) -> None:
    server_, port = await start_proxy(upstream)
    target = target_template.format(port=upstream)
    async with server_:
        head, _, writer = await ask(port, f"CONNECT {target} HTTP/1.1\r\n\r\n".encode())
        writer.close()

    assert head.startswith((b"HTTP/1.1 400", b"HTTP/1.1 403"))


@pytest.mark.parametrize("method", ["GET", "POST", "connect", "CONNECT2"])
async def test_only_exact_connect_method_opens_tunnels(upstream: int, method: str) -> None:
    server_, port = await start_proxy(upstream)
    async with server_:
        head, _, writer = await ask(
            port, f"{method} 127.0.0.1:{upstream} HTTP/1.1\r\n\r\n".encode()
        )
        writer.close()

    assert head.startswith(b"HTTP/1.1 405")


async def test_ipv6_literal_target_is_parsed() -> None:
    assert server.parse_target("[::1]:443") == ("::1", 443)


async def test_main_serves_the_allowlist_from_environment(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("EGRESS_ALLOWLIST", "api.anthropic.com:443,gitea:3000")
    monkeypatch.setenv("EGRESS_PORT", "0")
    caplog.set_level(logging.INFO, logger="egress")

    task = asyncio.create_task(server.main())
    for _ in range(50):
        if "allowlist" in caplog.text:
            break
        await asyncio.sleep(0.02)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    assert "('api.anthropic.com', 443)" in caplog.text
    assert "('gitea', 3000)" in caplog.text
