"""Local-only browser access guard for KODE's unauthenticated web API.

This gate is defense-in-depth for loopback installations, not authentication.
KODE must not be exposed on a public or shared network without a separate
security architecture.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "testserver"})
_ALLOWED_ORIGINS = frozenset(
    {
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    }
)


def _allowed_host(raw: str | None) -> bool:
    if not raw or any(char in raw for char in ("/", "@", "?", "#", "\\")):
        return False
    try:
        parsed = urlsplit("http://" + raw)
        return parsed.hostname in _ALLOWED_HOSTS and (
            parsed.port is None or parsed.port > 0
        )
    except ValueError:
        return False


def _allowed_origin(raw: str) -> bool:
    try:
        parsed = urlsplit(raw)
        if (
            parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            return False
        return raw.lower() in _ALLOWED_ORIGINS
    except ValueError:
        return False


class LocalBrowserGuard:
    """Reject DNS-rebinding hosts and cross-origin browser requests.

    Non-browser clients without Origin remain supported; this does not
    replace authorization if the service is ever exposed beyond loopback.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if not _allowed_host(headers.get("host")):
            response = PlainTextResponse("Untrusted HTTP host.", status_code=403)
            await response(scope, receive, send)
            return
        origin = headers.get("origin")
        fetch_site = headers.get("sec-fetch-site", "").lower()
        if (
            origin is not None and not _allowed_origin(origin)
        ) or fetch_site == "cross-site":
            response = PlainTextResponse(
                "Cross-origin requests are disabled.", status_code=403
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
