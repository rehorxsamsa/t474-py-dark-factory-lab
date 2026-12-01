"""The proxy against a local echo server – no internet needed."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from proxy.server import parse_allowlist, parse_target, serve


async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while data := await reader.read(1024):
        writer.write(b"echo:" + data)
        await writer.drain()
    writer.close()


@pytest.fixture
async def upstream() -> AsyncIterator[int]:
    server = await asyncio.start_server(echo, "127.0.0.1", 0)
    async with server:
        yield server.sockets[0].getsockname()[1]


async def start_proxy(allowed_port: int) -> tuple[asyncio.Server, int]:
    server = await serve([("127.0.0.1", allowed_port)], "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def ask(
    proxy_port: int, request: bytes
) -> tuple[bytes, asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
    writer.write(request)
    await writer.drain()
    head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5)
    return head, reader, writer


async def test_allowed_destination_gets_a_tunnel(upstream: int) -> None:
    server, port = await start_proxy(upstream)
    async with server:
        head, reader, writer = await ask(
            port, f"CONNECT 127.0.0.1:{upstream} HTTP/1.1\r\nHost: x\r\n\r\n".encode()
        )
        writer.write(b"ping")
        await writer.drain()
        reply = await asyncio.wait_for(reader.read(100), timeout=5)
        writer.close()

    assert head.startswith(b"HTTP/1.1 200")
    assert reply == b"echo:ping"


@pytest.mark.parametrize("target", ["evil.example.com:443", "127.0.0.1:22", "api.anthropic.com:80"])
async def test_other_destinations_are_forbidden(upstream: int, target: str) -> None:
    server, port = await start_proxy(upstream)
    async with server:
        head, _, writer = await ask(port, f"CONNECT {target} HTTP/1.1\r\n\r\n".encode())
        writer.close()

    assert head.startswith(b"HTTP/1.1 403")


async def test_plain_http_requests_are_refused(upstream: int) -> None:
    server, port = await start_proxy(upstream)
    async with server:
        head, _, writer = await ask(
            port, b"GET http://example.com/ HTTP/1.1\r\nHost: example.com\r\n\r\n"
        )
        writer.close()

    assert head.startswith(b"HTTP/1.1 405")


async def test_unreachable_allowed_destination_is_bad_gateway() -> None:
    probe = await asyncio.start_server(echo, "127.0.0.1", 0)
    closed_port = probe.sockets[0].getsockname()[1]
    probe.close()
    await probe.wait_closed()
    server, port = await start_proxy(closed_port)
    async with server:
        head, _, writer = await ask(
            port, f"CONNECT 127.0.0.1:{closed_port} HTTP/1.1\r\n\r\n".encode()
        )
        writer.close()

    assert head.startswith(b"HTTP/1.1 502")


def test_allowlist_parsing() -> None:
    assert parse_allowlist(" API.anthropic.com:443, ,gitea:3000") == {
        ("api.anthropic.com", 443),
        ("gitea", 3000),
    }
    with pytest.raises(ValueError):
        parse_allowlist("api.anthropic.com")
    assert parse_target("Example.COM:443") == ("example.com", 443)
    assert parse_target("no-port") is None
