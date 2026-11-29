"""Block every non-loopback network operation in this process (spec §3, §14.1, §15).

ECW must never send data off the machine. This guard is the enforcement behind the
"zero outbound requests" tests: it is installed for the whole test session and, when
``ECW_NETGUARD=1``, inside the server process. It uses a :func:`sys.addaudithook` hook,
so it sees every connect, sendto, sendmsg and name-resolution call that raises an
audit event, before any packet is sent. Audit hooks
cannot be removed once added, which is the point.

One path raises no audit event: on Windows, asyncio's default Proactor loop connects
with ``ConnectEx`` and sends datagrams with ``WSASendTo`` directly. :func:`install`
therefore also wraps ``IocpProactor.connect`` and ``IocpProactor.sendto``.
"""

from __future__ import annotations

import ipaddress
import sys
import threading
from pathlib import Path
from typing import Any

_ALLOWED_NAMES = frozenset({"localhost", "localhost.", ""})

_lock = threading.Lock()
_installed = False
_hooks = 0
_attempts: list[str] = []
_log_path: Path | None = None


class OutboundBlocked(ConnectionRefusedError):
    """Raised instead of opening a non-loopback connection or resolving a remote name."""


def _host_is_loopback(host: object) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return False
    name = host.strip().lower()
    if name in _ALLOWED_NAMES:
        return True
    try:
        ip = ipaddress.ip_address(name.split("%", 1)[0])
    except ValueError:
        return False
    return ip.is_loopback


def is_loopback_address(address: object) -> bool:
    """True for a socket address that stays on this machine.

    Tuple addresses (IPv4/IPv6) are checked by host; anything else (an AF_UNIX path,
    for example) is local by construction.
    """
    if isinstance(address, tuple):
        return bool(address) and _host_is_loopback(address[0])
    return isinstance(address, str | bytes)


def _record(event: str, detail: str) -> None:
    line = f"{event} {detail}"
    with _lock:
        _attempts.append(line)
        path = _log_path
    if path is not None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def _check_address(event: str, address: object) -> None:
    if address is not None and not is_loopback_address(address):
        _record(event, repr(address))
        raise OutboundBlocked(f"ECW blocks outbound network access ({event} {address!r})")


def _check_host(event: str, host: object) -> None:
    if not _host_is_loopback(host):
        _record(event, repr(host))
        raise OutboundBlocked(f"ECW blocks name resolution ({event} {host!r})")


_ADDRESS_EVENTS = frozenset({"socket.connect", "socket.sendto", "socket.sendmsg"})
_HOST_EVENTS = frozenset({"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"})


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if event in _ADDRESS_EVENTS:
        _check_address(event, args[1])
    elif event in _HOST_EVENTS:
        _check_host(event, args[0])
    elif event == "socket.getnameinfo":
        _check_address(event, args[0])


def _guard_windows_proactor() -> None:
    """Wrap the Proactor's connect/sendto, which bypass socket audit events."""
    if sys.platform != "win32":
        return
    from asyncio import windows_events

    proactor = windows_events.IocpProactor
    original_connect = proactor.connect
    original_sendto = proactor.sendto

    def connect(self: Any, conn: Any, address: Any) -> Any:
        _check_address("proactor.connect", address)
        return original_connect(self, conn, address)

    def sendto(self: Any, conn: Any, buf: Any, flags: int = 0, addr: Any = None) -> Any:
        _check_address("proactor.sendto", addr)
        return original_sendto(self, conn, buf, flags, addr)

    proactor.connect = connect  # type: ignore[method-assign]
    proactor.sendto = sendto  # type: ignore[method-assign]


def install(log_path: Path | None = None) -> None:
    """Install the guard once per process. Later calls only update the log path."""
    global _installed, _hooks
    with _lock:
        if not _installed:
            sys.addaudithook(_hook)
            _guard_windows_proactor()
            _installed = True
            _hooks += 1
    if log_path is not None:
        set_log_path(log_path)


def installed() -> bool:
    """Whether the guard is active in this process."""
    return _installed


def set_log_path(path: Path | None) -> None:
    """Append blocked attempts to ``path`` (``None`` stops file logging)."""
    global _log_path
    with _lock:
        _log_path = path


def is_installed() -> bool:
    return _installed


def hook_count() -> int:
    return _hooks


def attempts() -> list[str]:
    """Blocked attempts so far in this process, oldest first."""
    with _lock:
        return list(_attempts)
