"""Pure-ASGI security middleware covering HTTP, SSE, WebSocket and static requests."""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from avatar.config import Settings
from avatar.domain.limits import CLIENT_PATTERN

_EMBED_READ_PATHS = re.compile(
    r"^/(?:api/runs|api/runs/[A-Za-z0-9][A-Za-z0-9._-]{0,63}(?:/events/stream)?|avatar-widget\.js)$"
)
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _csp(settings: Settings) -> str:
    return (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self'; "
        "font-src 'self'; "
        "connect-src 'self' ws://127.0.0.1:"
        f"{settings.port}; "
        "media-src 'self'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )


def _cache_control(path: str) -> str:
    if path.startswith("/api/") or path.startswith("/ws/") or path == "/api":
        return "no-store"
    if path == "/avatar-widget.js":
        return "no-cache"
    if path.startswith("/assets/"):
        return "public, max-age=31536000, immutable"
    return "no-cache"


def _security_headers(settings: Settings, path: str) -> dict[str, str]:
    return {
        "content-security-policy": _csp(settings),
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "permissions-policy": "camera=(), microphone=(), geolocation=()",
        "cross-origin-opener-policy": "same-origin",
        "cross-origin-resource-policy": "same-origin",
        "cache-control": _cache_control(path),
    }


def _is_loopback(scope: Scope) -> bool:
    client = scope.get("client")
    if not client or len(client) < 1:
        return False
    host = str(client[0])
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class SecurityMiddleware:
    """Host/Origin/loopback checks and response security headers for every transport."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings
        self._canonical = settings.canonical_origin
        self._allowed_origins = settings.allowed_origins
        self._allowed_hosts = {
            f"127.0.0.1:{settings.port}",
            f"localhost:{settings.port}",
        }

    def _embed_origin(self, origin: str | None) -> str | None:
        if origin and origin != self._canonical and origin in self._allowed_origins:
            return origin
        return None

    def _headers_for(
        self,
        path: str,
        embed_origin: str | None,
        extra: dict[str, str] | None = None,
    ) -> list[tuple[bytes, bytes]]:
        headers = _security_headers(self.settings, path)
        if embed_origin:
            headers["access-control-allow-origin"] = embed_origin
            headers["vary"] = "Origin"
            if path == "/avatar-widget.js":
                headers["cross-origin-resource-policy"] = "cross-origin"
        if extra:
            headers.update({key.lower(): value for key, value in extra.items()})
        return [(key.encode("latin-1"), value.encode("latin-1")) for key, value in headers.items()]

    async def _http_reject(
        self,
        send: Send,
        status: int,
        code: str,
        message: str,
        *,
        path: str = "/",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = _json_bytes({"error": {"code": code, "message": message, "details": {}}})
        headers = self._headers_for(path, None, extra_headers)
        headers.extend([(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())])
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    async def _ws_reject(self, send: Send, reason: str) -> None:
        await send({"type": "websocket.close", "code": 1008, "reason": reason})

    async def _check_http(self, scope: Scope, receive: Receive, send: Send, headers: dict[str, str]) -> bool:
        path = str(scope.get("path", "/"))
        method = str(scope.get("method", "GET")).upper()

        if not _is_loopback(scope):
            await self._http_reject(
                send, 403, "loopback_only", "Avatar accepts loopback clients only.", path=path
            )
            return False
        host = headers.get("host", "").strip().lower()
        if host not in self._allowed_hosts:
            await self._http_reject(send, 403, "host_rejected", "Host is not allowed.", path=path)
            return False

        if host.startswith("localhost:") and method in {"GET", "HEAD"}:
            raw_path = scope.get("raw_path")
            location = self._canonical + (raw_path.decode("ascii", "replace") if raw_path else path)
            query = scope.get("query_string", b"").decode("ascii", "replace")
            if query:
                location += "?" + query
            await self._http_reject(
                send,
                307,
                "canonical_origin",
                "Use the canonical origin.",
                path=path,
                extra_headers={"location": location},
            )
            return False

        origin = headers.get("origin")
        embed_origin = self._embed_origin(origin)
        if origin is not None and (origin.lower() == "null" or origin not in self._allowed_origins):
            await self._http_reject(send, 403, "origin_rejected", "Origin is not allowed.", path=path)
            return False
        if embed_origin is not None:
            if method == "OPTIONS":
                if not _EMBED_READ_PATHS.match(path):
                    await self._http_reject(
                        send, 403, "origin_read_only", "Embed origins are read-only.", path=path
                    )
                    return False
                body = b""
                out = self._headers_for(
                    path,
                    embed_origin,
                    {"access-control-allow-methods": "GET, HEAD, OPTIONS", "content-length": "0"},
                )
                await send({"type": "http.response.start", "status": 204, "headers": out})
                await send({"type": "http.response.body", "body": body, "more_body": False})
                return False
            if method not in {"GET", "HEAD"} or not _EMBED_READ_PATHS.match(path):
                await self._http_reject(
                    send, 403, "origin_read_only", "Embed origins are read-only.", path=path
                )
                return False

        if method in _MUTATING_METHODS:
            client_header = headers.get("x-avatar-client", "")
            if not CLIENT_PATTERN.match(client_header):
                await self._http_reject(
                    send, 403, "client_header_required", "X-Avatar-Client is required.", path=path
                )
                return False
            if embed_origin is not None:
                await self._http_reject(
                    send, 403, "origin_read_only", "Embed origins cannot mutate.", path=path
                )
                return False

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                merged: dict[str, str] = {}
                for key_b, value_b in raw_headers:
                    merged[key_b.decode("latin-1").lower()] = value_b.decode("latin-1")
                for key, value in _security_headers(self.settings, path).items():
                    merged[key] = value
                if embed_origin:
                    merged["access-control-allow-origin"] = embed_origin
                    merged["vary"] = "Origin"
                    if path == "/avatar-widget.js":
                        merged["cross-origin-resource-policy"] = "cross-origin"
                message = {
                    **message,
                    "headers": [
                        (key.encode("latin-1"), value.encode("latin-1")) for key, value in merged.items()
                    ],
                }
            await send(message)

        await self.app(scope, receive, send_wrapper)
        return False

    async def _check_ws(self, scope: Scope, send: Send, headers: dict[str, str]) -> bool:
        if not _is_loopback(scope):
            await self._ws_reject(send, "loopback_only")
            return False
        host = headers.get("host", "").strip().lower()
        if host not in self._allowed_hosts or host.startswith("localhost:"):
            await self._ws_reject(send, "host_rejected")
            return False
        origin = headers.get("origin")
        if origin is not None and (origin.lower() == "null" or origin != self._canonical):
            await self._ws_reject(send, "origin_rejected")
            return False
        return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope.get("type")
        if scope_type not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        raw_headers = scope.get("headers", [])
        headers: dict[str, str] = {}
        for key_b, value_b in raw_headers:
            key = key_b.decode("latin-1").lower()
            if key not in headers:
                headers[key] = value_b.decode("latin-1")
        if scope_type == "http":
            await self._check_http(scope, receive, send, headers)
            return
        if not await self._check_ws(scope, send, headers):
            return
        await self.app(scope, receive, send)
