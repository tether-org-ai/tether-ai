"""Request checks that run before any route (SDD 19.2): Host allow-list, Origin check, trusted proxies.

They are plain ASGI middleware so they see every request, including those for the web app's files and for routes that
do not exist. They read `[server]` settings from the app's services on each request, because the app is built before
the settings are.
"""

import ipaddress
from collections.abc import Iterable
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import FastAPI
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from tether.api.errors import problem_response
from tether.infra.settings import ServerSettings

LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "[::1]"})
STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_PORTS = {"http": "80", "https": "443"}


def server_settings(scope: Scope) -> ServerSettings:
    """The `[server]` settings of the app handling this request (defaults before start-up built them)."""
    app = scope.get("app")
    services = getattr(getattr(app, "state", None), "services", None)
    if services is None:
        return ServerSettings()
    server: ServerSettings = services.settings.server
    return server


def split_host(value: str) -> tuple[str, str | None]:
    """'Localhost:8765' -> ('localhost', '8765'); '[::1]:80' -> ('[::1]', '80'); a bare name has no port."""
    value = value.strip().lower()
    if value.startswith("["):
        name, _, rest = value.partition("]")
        return f"{name}]", (rest[1:] or None) if rest.startswith(":") else None
    name, sep, port = value.partition(":")
    return name, (port or None) if sep else None


def host_allowed(host_header: str | None, allowed: Iterable[str]) -> bool:
    """Loopback names on any port, plus the `allowed_hosts` entries (an entry without a port allows any port).

    Any port is allowed for loopback names because the dev stack reaches the API through Vite on another port. The
    defence against DNS rebinding is the host name: a hostile page resolving to 127.0.0.1 still sends its own name.
    """
    if not host_header:
        return False
    name, port = split_host(host_header)
    if port is not None and not (port.isdigit() and 0 < int(port) < 65536):
        return False
    if name in LOOPBACK_NAMES:
        return True
    for entry in allowed:
        entry_name, entry_port = split_host(entry)
        if entry_name == name and entry_port in (None, port):
            return True
    return False


class HostGuard:
    """Answer 400 BAD_HOST unless the Host header names this machine or an allowed host."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        host = Request(scope).headers.get("host")
        if host_allowed(host, server_settings(scope).allowed_hosts):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http":
            shown = (host or "")[:100]
            response = problem_response(Request(scope), "BAD_HOST", f"The host {shown!r} is not allowed.")
            await response(scope, receive, send)


IpNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


@lru_cache(maxsize=16)
def _networks(entries: tuple[str, ...]) -> tuple[IpNetwork, ...]:
    return tuple(ipaddress.ip_network(entry, strict=False) for entry in entries)


def _ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip().strip("[]"))
    except ValueError:
        return None


def _trusted(address: str, networks: tuple[IpNetwork, ...]) -> bool:
    ip = _ip(address)
    return ip is not None and any(ip in network for network in networks)


def client_behind_proxies(peer: str, forwarded_for: str, networks: tuple[IpNetwork, ...]) -> str:
    """The client address: walk X-Forwarded-For from the right, skipping trusted proxies; the first address that is
    not one of ours is the client. Everything to its left was written by the client and is ignored. An entry that is
    not an address makes the whole header untrustworthy, and the proxy's own address stays."""
    chain = [part.strip() for part in forwarded_for.split(",") if part.strip()]
    if not chain or any(_ip(part) is None for part in chain):
        return peer
    for address in reversed(chain):
        if not _trusted(address, networks):
            return address.strip("[]")
    return chain[0].strip("[]")


class ProxyHeaders:
    """Take the client address and scheme from X-Forwarded-For and X-Forwarded-Proto, but only when the connection
    comes from an address in `trusted_proxies`. From anyone else the headers are ignored, so they cannot be used to
    dodge the sign-in rate limit or to turn the session cookie's `Secure` flag off or on. The client address ends up
    in `scope["client"]`, the scheme in `scope["scheme"]`; nothing else reads the headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            entries = tuple(server_settings(scope).trusted_proxies)
            client = scope.get("client")
            if entries and client and _trusted(client[0], _networks(entries)):
                networks = _networks(entries)
                headers = Request(scope).headers
                forwarded_for = ", ".join(headers.getlist("x-forwarded-for"))
                if forwarded_for:
                    scope["client"] = (client_behind_proxies(client[0], forwarded_for, networks), 0)
                proto = [p.strip().lower() for p in ", ".join(headers.getlist("x-forwarded-proto")).split(",")]
                if proto and proto[-1] in ("http", "https"):
                    scope["scheme"] = (
                        proto[-1] if scope["type"] == "http" else {"http": "ws", "https": "wss"}[proto[-1]]
                    )
        await self.app(scope, receive, send)


def client_ip(request: Request) -> str:
    """The address of the client after proxy handling (the rate limits and the audit log use this)."""
    return request.client.host if request.client else "unknown"


def is_secure(request: Request) -> bool:
    """True when the browser reached us over HTTPS, directly or through a trusted proxy."""
    return request.scope.get("scheme") in ("https", "wss")


def authority(value: str, scheme: str) -> str:
    """'Example.com:443' under https -> 'example.com': browsers leave a default port out of Origin and Host."""
    name, port = split_host(value)
    return name if port in (None, DEFAULT_PORTS.get(scheme)) else f"{name}:{port}"


def origin_matches(origin: str, host: str | None, scheme: str) -> bool:
    """Is `origin` this app's own origin: the same scheme and the same host and port as the request's Host?"""
    if host is None:
        return False
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    if parts.scheme != scheme or not parts.netloc or parts.path not in ("", "/") or parts.username or parts.query:
        return False
    return authority(parts.netloc, scheme) == authority(host, scheme)


class OriginGuard:
    """Answer 403 BAD_ORIGIN when a POST, PUT, PATCH or DELETE carries an Origin that is not the app's own.

    Browsers always send Origin on these methods, so a hostile page cannot leave it out. A request without one comes
    from a non-browser client such as curl, which the sign-in still protects. `Origin: null` is refused.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in STATE_CHANGING:
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        origin = request.headers.get("origin")
        if origin is None or origin_matches(origin, request.headers.get("host"), scope.get("scheme", "http")):
            await self.app(scope, receive, send)
            return
        response = problem_response(request, "BAD_ORIGIN", "This request came from another origin.")
        await response(scope, receive, send)


def install(app: FastAPI) -> None:
    """Innermost first: the Origin check needs the scheme the proxy handling sets, so that runs outermost."""
    app.add_middleware(OriginGuard)
    app.add_middleware(HostGuard)
    app.add_middleware(ProxyHeaders)
