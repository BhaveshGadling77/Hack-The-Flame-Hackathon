"""Host names to addresses, quickly.

On a busy network a lookup packet is often lost, and the system then waits 1 to 3 seconds before it asks again. That is
longer than reading most pages takes. So the same name servers are asked directly as well, and asked again much sooner.
"""
import asyncio
import ipaddress
import re
import secrets
import socket
import struct
import time

import httpcore

PORT = 53
ASK_AGAIN = (0.08, 0.12, 0.2, 0.3, 0.5, 0.8, 1.5)  # seconds between repeats
ONE_MORE = 0.6  # seconds without an answer before another connection is tried next to the first
ORDINARY = re.compile(r"(?=.{4,250}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+(?!local$|localhost$|test$|internal$|lan$|home$|corp$)[a-z][a-z0-9-]*[a-z0-9]", re.I)


def _servers() -> list[str]:
    try:
        with open("/etc/resolv.conf") as f:
            found = re.findall(r"^\s*nameserver\s+([\d.]+)\s*$", f.read(), re.M)
    except OSError:
        return []
    return [s for s in found if s != "0.0.0.0"][:3]


def _question(name: str, number: int) -> bytes:
    labels = b"".join(bytes([len(p)]) + p for p in name.encode("ascii").split(b"."))
    return struct.pack(">HHHHHH", number, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack(">HH", 1, 1)


def _skip(data: bytes, at: int) -> int:
    while data[at]:
        if data[at] >= 0xC0:
            return at + 2
        at += data[at] + 1
    return at + 1


def _answer(data: bytes, asked: bytes) -> tuple[list[str], int] | None:
    """The addresses in a reply and how long they hold. None if it is not a good reply to what was asked."""
    try:
        number, flags, _, count = struct.unpack(">HHHH", data[:8])
        if data[:2] != asked[:2] or not flags & 0x8000 or flags & 0x000F or flags & 0x0200 or data[12:len(asked)].lower() != asked[12:].lower():
            return None
        at, out, ttl = len(asked), [], 600
        for _ in range(count):
            at = _skip(data, at)
            kind, _, keep, size = struct.unpack(">HHIH", data[at:at + 10])
            at += 10
            if kind == 1 and size == 4:
                out.append(str(ipaddress.IPv4Address(data[at:at + 4])))
                ttl = min(ttl, keep)
            at += size
        return (out, ttl) if out else None
    except (struct.error, IndexError, ValueError):
        return None


class _Listener(asyncio.DatagramProtocol):
    def __init__(self, asked: bytes, found: asyncio.Future):
        self.asked, self.found = asked, found

    def datagram_received(self, data, addr):
        if (got := _answer(data, self.asked)) and not self.found.done():
            self.found.set_result(got)

    def error_received(self, exc):
        pass


class Names:
    def __init__(self):
        self.known: dict[str, tuple[float, list[str]]] = {}  # name -> (good until, addresses)
        self.asking: dict[str, asyncio.Task] = {}

    async def find(self, name: str) -> list[str]:
        """Every address of this name, or socket.gaierror if there is none."""
        name = name.rstrip(".").lower()
        if (hit := self.known.get(name)) and time.monotonic() < hit[0]:
            return hit[1]
        task = self.asking.get(name)
        if task is None:
            task = self.asking[name] = asyncio.create_task(self._find(name))
            task.add_done_callback(lambda t: (self.asking.pop(name, None), t.cancelled() or t.exception()))
        return await asyncio.shield(task)

    async def _find(self, name: str) -> list[str]:
        system = asyncio.create_task(asyncio.get_running_loop().getaddrinfo(name, None, type=socket.SOCK_STREAM))
        quick = asyncio.create_task(self._quick(name))
        try:
            await asyncio.wait({system, quick}, return_when=asyncio.FIRST_COMPLETED)
            if not (system.done() and not system.exception()):
                await asyncio.wait({quick}) if system.done() else None
                if quick.done() and not quick.exception() and quick.result():
                    addresses, ttl = quick.result()
                    self.known[name] = (time.monotonic() + min(max(ttl, 30), 600), addresses)
                    return addresses
            infos = await system
            addresses = list(dict.fromkeys(i[4][0].split("%")[0] for i in sorted(infos, key=lambda i: i[0] != socket.AF_INET)))
            self.known[name] = (time.monotonic() + 60, addresses)
            return addresses
        finally:
            quick.cancel()
            if not system.done():
                system.add_done_callback(lambda t: t.cancelled() or t.exception())  # it can't be stopped, so let it finish quietly

    async def _quick(self, name: str) -> tuple[list[str], int] | None:
        if not ORDINARY.fullmatch(name) or not (servers := _servers()):
            return None
        loop = asyncio.get_running_loop()
        asked, found, lines = _question(name, secrets.randbelow(65536)), loop.create_future(), []
        try:
            for s in servers:
                line, _ = await loop.create_datagram_endpoint(lambda: _Listener(asked, found), remote_addr=(s, PORT))
                lines.append(line)
            for wait in ASK_AGAIN:
                for line in lines:
                    line.sendto(asked)
                done, _ = await asyncio.wait({found}, timeout=wait)
                if done:
                    return found.result()
            return None
        except OSError:
            return None
        finally:
            for line in lines:
                line.close()


def _drop(connecting):
    """Give up on these connections, and close the ones that are made after all."""
    def close(t):
        if not t.cancelled() and not t.exception():
            asyncio.ensure_future(t.result().aclose())
    for t in connecting:
        t.add_done_callback(close)
        t.cancel()


class Backend(httpcore.AsyncNetworkBackend):
    """Opens connections to the address that was looked up and checked, so a name can't point elsewhere a moment later.
    When the first packet gets lost, the system asks again after one second, then after three. So a second connection is started much sooner, as browsers do."""

    def __init__(self, inner: httpcore.AsyncNetworkBackend, names: Names):
        self.inner, self.names = inner, names

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            addresses = (await self.names.find(host))[:3]
        except (OSError, UnicodeError) as e:
            raise httpcore.ConnectError(str(e)) from e
        if not addresses:
            raise httpcore.ConnectError(f"No address for {host}")
        now = asyncio.get_running_loop().time
        end, order, trying, failed = now() + (timeout or 60), [*addresses, *addresses[:1] * (3 - len(addresses))], {}, None
        while order or trying:
            if order:
                address = order.pop(0)
                trying[asyncio.ensure_future(self.inner.connect_tcp(address, port, timeout=max(0.1, end - now()), local_address=local_address, socket_options=socket_options))] = address
            try:
                done, _ = await asyncio.wait(trying, timeout=min(ONE_MORE * len(trying), end - now()) if order else max(0, end - now()), return_when=asyncio.FIRST_COMPLETED)
            except asyncio.CancelledError:
                _drop(trying)
                raise
            for t in done:
                address = trying.pop(t)
                if not t.exception():
                    _drop(trying)
                    return t.result()
                failed = t.exception()
                if isinstance(failed, httpcore.ConnectError):  # it said no, so there is no point in asking the same address again
                    order = [a for a in order if a != address]
            if now() >= end:
                break
        _drop(trying)
        raise failed or httpcore.ConnectTimeout(f"{host} does not answer")

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        return await self.inner.connect_unix_socket(path, timeout=timeout, socket_options=socket_options)

    async def sleep(self, seconds):
        await self.inner.sleep(seconds)
