"""A minimal HTTPS egress proxy (HTTP CONNECT) with an allowlist of host:port.

Clients set `HTTPS_PROXY=http://egress:3128`; the proxy opens a TCP tunnel only
to the allowed destinations (by default the model API) and logs every decision.
It never sees the encrypted traffic inside the tunnel, so the API key stays
end-to-end between the client and the model API.
"""

import asyncio
import logging
import os
from collections.abc import Iterable

log = logging.getLogger("egress")

MAX_HEADER_BYTES = 16 * 1024
CONNECT_TIMEOUT_SECONDS = 10.0


def parse_allowlist(raw: str) -> frozenset[tuple[str, int]]:
    """`api.anthropic.com:443, other:443` → {("api.anthropic.com", 443), …}."""
    entries: set[tuple[str, int]] = set()
    for item in raw.split(","):
        item = item.strip().lower()
        if not item:
            continue
        host, _, port = item.rpartition(":")
        if not host or not port.isdigit():
            raise ValueError(f"Neplatná položka allowlistu: {item!r} (čeká se host:port)")
        entries.add((host, int(port)))
    return frozenset(entries)


def parse_target(target: str) -> tuple[str, int] | None:
    host, _, port = target.strip().lower().rpartition(":")
    if not host or not port.isdigit():
        return None
    return host.strip("[]"), int(port)


class EgressProxy:
    def __init__(self, allowlist: Iterable[tuple[str, int]]) -> None:
        self._allowlist = frozenset(allowlist)

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, TimeoutError):
            await self._reply(writer, 400, "Bad Request")
            return
        request_line = head.split(b"\r\n", 1)[0].decode("latin-1")
        parts = request_line.split()
        if len(parts) != 3 or parts[0] != "CONNECT":
            log.warning("ODMÍTNUTO %s: jen CONNECT (HTTPS), požadavek %r", peer, request_line[:80])
            await self._reply(writer, 405, "Only CONNECT allowed")
            return
        target = parse_target(parts[1])
        if target is None:
            await self._reply(writer, 400, "Bad Request")
            return
        if target not in self._allowlist:
            log.warning("ODMÍTNUTO %s → %s:%s (není v allowlistu)", peer, *target)
            await self._reply(writer, 403, "Forbidden by egress allowlist")
            return
        try:
            upstream_reader, upstream_writer = await asyncio.wait_for(
                asyncio.open_connection(*target), timeout=CONNECT_TIMEOUT_SECONDS
            )
        except (OSError, TimeoutError) as exc:
            log.warning("CHYBA %s → %s:%s: %s", peer, *target, exc)
            await self._reply(writer, 502, "Bad Gateway")
            return
        log.info("POVOLENO %s → %s:%s", peer, *target)
        writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await writer.drain()
        await asyncio.gather(
            _pipe(reader, upstream_writer), _pipe(upstream_reader, writer), return_exceptions=True
        )

    @staticmethod
    async def _reply(writer: asyncio.StreamWriter, status: int, reason: str) -> None:
        body = f"{status} {reason}\n".encode()
        writer.write(
            f"HTTP/1.1 {status} {reason}\r\nContent-Length: {len(body)}\r\n"
            f"Connection: close\r\n\r\n".encode()
            + body
        )
        try:
            await writer.drain()
        finally:
            writer.close()


async def _pipe(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
    try:
        while chunk := await source.read(65536):
            target.write(chunk)
            await target.drain()
    finally:
        target.close()


async def serve(allowlist: Iterable[tuple[str, int]], host: str, port: int) -> asyncio.Server:
    proxy = EgressProxy(allowlist)
    return await asyncio.start_server(proxy.handle, host, port, limit=MAX_HEADER_BYTES)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    allowlist = parse_allowlist(os.environ.get("EGRESS_ALLOWLIST", "api.anthropic.com:443"))
    port = int(os.environ.get("EGRESS_PORT", "3128"))
    server = await serve(allowlist, "0.0.0.0", port)
    log.info("Egress proxy na portu %s, allowlist: %s", port, sorted(allowlist))
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
