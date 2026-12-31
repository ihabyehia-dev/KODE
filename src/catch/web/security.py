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
_DEV_ORIGINS = frozenset(
    {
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


def _allowed_origin(raw: str, host: str) -> bool:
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

        if parsed.scheme.lower() != "http":
            return False

        origin = raw.lower()
        return origin == f"http://{host.lower()}" or origin in _DEV_ORIGINS
    except ValueError:
        return False


def _safe_document_navigation(scope: Scope, headers: Headers) -> bool:
    """Allow external links to open the UI, never cross-site API requests."""
    return (
        scope["method"] in ("GET", "HEAD")
        and not scope.get("path", "/").startswith("/api/")
        and headers.get("sec-fetch-mode", "").lower() == "navigate"
        and headers.get("sec-fetch-dest", "").lower() == "document"
    )


class LocalBrowserGuard:
    """Reject DNS-rebinding hosts and unauthorized browser requests.

    Same-origin requests use the actual local port. Cross-site document
    navigation is permitted, but cross-site API requests remain blocked.
    This does not replace authentication.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        host = headers.get("host")

        if not _allowed_host(host):
            response = PlainTextResponse("Untrusted HTTP host.", status_code=403)
            await response(scope, receive, send)
            return

        origin = headers.get("origin")
        fetch_site = headers.get("sec-fetch-site", "").lower()

        if origin is not None and not _allowed_origin(origin, host or ""):
            response = PlainTextResponse(
                "Cross-origin requests are disabled.", status_code=403
            )
            await response(scope, receive, send)
            return

        if fetch_site == "cross-site" and not _safe_document_navigation(scope, headers):
            response = PlainTextResponse(
                "Cross-origin requests are disabled.", status_code=403
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
