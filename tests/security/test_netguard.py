"""M0-T05: network guard (REQ-3-10, REQ-3-12, REQ-15-10, REQ-14.1-09).

The guard is installed for the whole pytest session by tests/conftest.py, so every
test in the suite runs with outbound connections blocked.
"""

from __future__ import annotations

import socket
import threading
from pathlib import Path

import pytest

from ecw import _netguard
from ecw._netguard import OutboundBlocked

pytestmark = [pytest.mark.security, pytest.mark.netguard_probe]


def test_guard_is_active_for_the_test_session() -> None:
    assert _netguard.is_installed()


def test_outbound_connect_is_blocked() -> None:
    # 192.0.2.0/24 is TEST-NET-1: never routed, so nothing could leave even if the guard failed.
    with pytest.raises(OutboundBlocked):
        socket.create_connection(("192.0.2.1", 80), timeout=0.1)


def test_ipv6_outbound_is_blocked() -> None:
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    try:
        with pytest.raises(OutboundBlocked):
            s.connect(("2001:db8::1", 80, 0, 0))
    finally:
        s.close()


def test_dns_lookup_is_blocked() -> None:
    with pytest.raises(OutboundBlocked):
        socket.getaddrinfo("example.com", 80)


def test_udp_sendto_is_blocked() -> None:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(OutboundBlocked):
            s.sendto(b"x", ("192.0.2.1", 53))
    finally:
        s.close()


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_allowed(host: str) -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    accepted: list[socket.socket] = []
    t = threading.Thread(target=lambda: accepted.append(server.accept()[0]))
    t.start()
    try:
        with socket.create_connection((host, port), timeout=2):
            pass
        t.join(timeout=2)
        assert accepted
    finally:
        for c in accepted:
            c.close()
        server.close()


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        (("127.0.0.1", 80), True),
        (("127.255.0.9", 80), True),
        (("::1", 80, 0, 0), True),
        (("localhost", 80), True),
        (("10.0.0.1", 80), False),
        (("192.0.2.1", 80), False),
        (("::ffff:192.0.2.1", 80, 0, 0), False),
        (("example.com", 80), False),
    ],
)
def test_address_policy(address: tuple[object, ...], allowed: bool) -> None:
    assert _netguard.is_loopback_address(address) is allowed


def test_guard_records_attempts(tmp_path: Path) -> None:
    before = len(_netguard.attempts())
    with pytest.raises(OutboundBlocked):
        socket.getaddrinfo("blocked.invalid", 443)
    recorded = _netguard.attempts()[before:]
    assert any("blocked.invalid" in a for a in recorded)


def test_guard_appends_to_log_file(tmp_path: Path) -> None:
    log = tmp_path / "guard.log"
    _netguard.set_log_path(log)
    try:
        with pytest.raises(OutboundBlocked):
            socket.getaddrinfo("logged.invalid", 443)
    finally:
        _netguard.set_log_path(None)
    assert "logged.invalid" in log.read_text(encoding="utf-8")


def test_install_is_idempotent() -> None:
    _netguard.install()
    _netguard.install()
    assert _netguard.hook_count() == 1


# --- Review fixes: paths the first version of the guard did not see -----------------


@pytest.mark.parametrize(
    "call",
    [
        lambda: socket.gethostbyname("leak.invalid"),
        lambda: socket.gethostbyname_ex("leak.invalid"),
        lambda: socket.gethostbyaddr("192.0.2.1"),
        lambda: socket.getnameinfo(("192.0.2.1", 80), 0),
    ],
    ids=["gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo"],
)
def test_legacy_resolver_calls_are_blocked(call: object) -> None:
    with pytest.raises(OutboundBlocked):
        call()  # type: ignore[operator]


def test_loopback_reverse_lookup_allowed() -> None:
    socket.getnameinfo(("127.0.0.1", 80), socket.NI_NUMERICHOST | socket.NI_NUMERICSERV)


@pytest.mark.skipif(not hasattr(socket.socket, "sendmsg"), reason="no sendmsg on this OS")
def test_sendmsg_is_blocked() -> None:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(OutboundBlocked):
            s.sendmsg([b"x"], [], 0, ("192.0.2.1", 53))
    finally:
        s.close()


def _run(coro: object) -> None:
    import asyncio

    asyncio.run(asyncio.wait_for(coro, timeout=3))  # type: ignore[arg-type]


def test_asyncio_tcp_to_ip_literal_is_blocked() -> None:
    import asyncio

    # On Windows the default Proactor loop connects with ConnectEx, which raises no
    # socket.connect audit event. A guard miss shows up here as a TimeoutError.
    with pytest.raises(OutboundBlocked):
        _run(asyncio.open_connection("192.0.2.1", 80))


def test_asyncio_udp_remote_is_blocked() -> None:
    import asyncio

    async def go() -> None:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            asyncio.DatagramProtocol, remote_addr=("192.0.2.1", 53)
        )
        transport.close()

    with pytest.raises(OutboundBlocked):
        _run(go())


def test_asyncio_unconnected_udp_sendto_is_blocked() -> None:
    import asyncio

    async def go() -> None:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            asyncio.DatagramProtocol, local_addr=("127.0.0.1", 0)
        )
        try:
            transport.sendto(b"x", ("192.0.2.1", 53))
            await asyncio.sleep(0.2)
        finally:
            transport.close()

    before = len(_netguard.attempts())
    try:
        _run(go())
    except OutboundBlocked:
        pass
    assert len(_netguard.attempts()) > before


def test_asyncio_loopback_still_works() -> None:
    import asyncio

    async def go() -> None:
        server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.close()
        server.close()
        await server.wait_closed()

    _run(go())
