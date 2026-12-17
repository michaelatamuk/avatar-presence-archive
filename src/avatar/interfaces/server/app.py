"""FastAPI application: static UI, JSON API, SSE, WebSocket, and local ingest."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

from avatar import PROTOCOL, PROTOCOL_VERSION, __version__
from avatar.application.hub import Subscriber
from avatar.application.runtime import Runtime
from avatar.domain.errors import (
    AvatarError,
    BadRequestError,
    BodyTooLargeError,
    NotFoundError,
    UnsupportedEncodingError,
)
from avatar.domain.limits import (
    AFRESH_SECONDS,
    MAX_BODY_BYTES,
    MAX_WS_CLIENT_FRAME_BYTES,
    SSE_ID_PATTERN,
)
from avatar.domain.states import STATES
from avatar.interfaces.server.security import SecurityMiddleware
from avatar.protocol.codec import (
    canonical_json,
    get_schema,
    make_message,
    parse_json_strict,
    validate_message,
    validate_publisher_message,
)
from avatar.store.archive import validate_run_id

logger = logging.getLogger(__name__)

_DEFAULT_STATIC = Path(__file__).resolve().parents[2] / "static" / "dist"
_AFTER_SEQ_RE = re.compile(r"^-?\d{1,9}$")


def _error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def _sse_frame(event: str, data: dict[str, Any], event_id: str | None = None) -> bytes:
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append("data: " + canonical_json(data))
    return ("\n".join(lines) + "\n\n").encode("utf-8")


def _parse_after_seq(raw: str | None, last_event_id: str | None, run_id: str) -> int:
    if raw is not None:
        if not _AFTER_SEQ_RE.match(raw):
            raise BadRequestError("after_seq must be an integer.", code="invalid_after_seq")
        return int(raw)
    if last_event_id:
        match = SSE_ID_PATTERN.match(last_event_id)
        if match and match.group(1) == run_id:
            return int(match.group(2))
    return -1


async def _read_limited_body(request: Request) -> bytes:
    encoding = request.headers.get("content-encoding", "").strip().lower()
    if encoding and encoding != "identity":
        raise UnsupportedEncodingError("Content-Encoding is not supported.")
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            raise BodyTooLargeError("Message is too large.")
        chunks.append(chunk)
    return b"".join(chunks)


def _safe_static_file(base: Path, rel: str) -> Path | None:
    if not rel:
        return None
    try:
        root = base.resolve()
        candidate = (base / rel).resolve()
    except OSError:
        return None
    if candidate == root or root not in candidate.parents:
        return None
    if candidate.is_symlink() or not candidate.is_file():
        return None
    return candidate


def _ws_error_message(run_id: str, code: str, message: str) -> dict[str, Any]:
    return make_message("error", run_id, error={"code": code, "message": message})


async def _ws_handle_text(
    websocket: WebSocket,
    run_id: str,
    text: str,
    ping_times: deque[float],
) -> bool:
    """Validate one client frame. Returns False after sending an error and closing."""

    raw = text.encode("utf-8")
    if len(raw) > MAX_WS_CLIENT_FRAME_BYTES:
        await websocket.send_json(_ws_error_message(run_id, "frame_too_large", "Client frame is too large."))
        await websocket.close(code=1008)
        return False
    try:
        parsed = parse_json_strict(raw)
        message = validate_message(parsed)
    except AvatarError:
        await websocket.send_json(_ws_error_message(run_id, "invalid_frame", "Client frame is not valid."))
        await websocket.close(code=1008)
        return False
    if message.get("type") != "ping" or message.get("run_id") != run_id:
        await websocket.send_json(
            _ws_error_message(run_id, "unsupported_frame", "Only ping frames are accepted.")
        )
        await websocket.close(code=1008)
        return False
    now = time.monotonic()
    while ping_times and now - ping_times[0] > 1.0:
        ping_times.popleft()
    if len(ping_times) >= 5:
        await websocket.send_json(_ws_error_message(run_id, "ping_rate_limited", "Too many ping frames."))
        await websocket.close(code=1008)
        return False
    ping_times.append(now)
    nonce = message.get("nonce")
    pong = (
        make_message("pong", run_id, nonce=nonce) if isinstance(nonce, str) else make_message("pong", run_id)
    )
    await websocket.send_json(pong)
    return True


async def _ws_live(websocket: WebSocket, run_id: str, subscriber: Subscriber) -> None:
    """Pump live messages to the socket while accepting only bounded ping frames."""

    ping_times: deque[float] = deque()
    recv_task: asyncio.Task[Any] = asyncio.create_task(websocket.receive())
    queue_task: asyncio.Task[dict[str, Any] | None] = asyncio.create_task(subscriber.queue.get())
    try:
        while True:
            done, _ = await asyncio.wait({recv_task, queue_task}, return_when=asyncio.FIRST_COMPLETED)
            if queue_task in done:
                item = queue_task.result()
                if item is None:
                    if subscriber.overflow:
                        await websocket.send_json(
                            _ws_error_message(run_id, "subscriber_overflow", "Subscriber fell behind.")
                        )
                        await websocket.close(code=1011)
                    else:
                        await websocket.close(code=1001)
                    return
                await websocket.send_json(item)
                if item.get("type") == "bye":
                    await websocket.close(code=1000)
                    return
                queue_task = asyncio.create_task(subscriber.queue.get())
            if recv_task in done:
                event = recv_task.result()
                if event.get("type") == "websocket.disconnect":
                    return
                text = event.get("text")
                data = event.get("bytes")
                if data is not None or not isinstance(text, str):
                    await websocket.send_json(
                        _ws_error_message(run_id, "unsupported_frame", "Send text frames only.")
                    )
                    await websocket.close(code=1008)
                    return
                if not await _ws_handle_text(websocket, run_id, text, ping_times):
                    return
                recv_task = asyncio.create_task(websocket.receive())
    finally:
        for task in (recv_task, queue_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(recv_task, queue_task, return_exceptions=True)


def create_app(runtime: Runtime, static_dir: Path | None = None) -> FastAPI:
    """Build the local Avatar app around one Runtime."""

    dist = (static_dir or _DEFAULT_STATIC).resolve()
    settings = runtime.settings

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        runtime.start()
        try:
            yield
        finally:
            await runtime.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.runtime = runtime
    app.state.static_dir = dist

    @app.exception_handler(AvatarError)
    async def avatar_error_handler(_: Request, exc: AvatarError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled request error on %s: %s", request.url.path, type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_error_payload("internal_error", "Avatar could not complete the request."),
        )

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "protocol": PROTOCOL,
            "protocol_version": PROTOCOL_VERSION,
        }

    @app.get("/api/ready")
    async def ready() -> JSONResponse:
        schema_ok = True
        try:
            get_schema()
        except Exception:  # pragma: no cover - packaged resource missing
            schema_ok = False
        static_build = (dist / "index.html").is_file()
        widget = (dist / "embed" / "avatar-widget.js").is_file()
        is_ready = schema_ok and static_build and widget
        return JSONResponse(
            status_code=200 if is_ready else 503,
            content={
                "ready": is_ready,
                "schema": schema_ok,
                "static_build": static_build,
                "embed_widget": widget,
                "version": __version__,
                "protocol": PROTOCOL,
                "protocol_version": PROTOCOL_VERSION,
            },
        )

    @app.get("/api/config")
    async def config() -> dict[str, Any]:
        return {
            "version": __version__,
            "protocol": PROTOCOL,
            "protocol_version": PROTOCOL_VERSION,
            "canonical_origin": settings.canonical_origin,
            "skins": ["orbit", "mira"],
            "default_skin": "orbit",
            "states": list(STATES),
            "freshness_seconds": AFRESH_SECONDS,
            "voice_default": False,
            "embed_enabled": bool(settings.embed_origins),
            "home": "local",
        }

    @app.get("/api/runs")
    async def list_runs() -> dict[str, Any]:
        return {"runs": await runtime.hub.list_runs()}

    @app.delete("/api/runs")
    async def clear_runs() -> dict[str, Any]:
        removed = await runtime.hub.clear()
        return {"ok": True, "removed": removed}

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, Any]:
        return await runtime.hub.get_run(run_id)

    @app.delete("/api/runs/{run_id}")
    async def delete_run(run_id: str) -> dict[str, Any]:
        await runtime.hub.delete(run_id)
        return {"ok": True, "deleted": run_id}

    @app.get("/api/runs/{run_id}/export")
    async def export_run(run_id: str) -> Response:
        run = await runtime.hub.get_run(run_id)
        payload = {
            "protocol": PROTOCOL,
            "protocol_version": PROTOCOL_VERSION,
            "exported_by": f"avatar {__version__}",
            **run,
        }
        body = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        return Response(
            content=body,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="avatar-run-{run_id}.json"',
                "Cache-Control": "no-store",
            },
        )

    @app.post("/api/runs/{run_id}/messages")
    async def ingest_message(run_id: str, request: Request) -> JSONResponse:
        validate_run_id(run_id)
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise AvatarError(
                "Content-Type must be application/json.",
                code="unsupported_media_type",
                status_code=415,
            )
        raw = await _read_limited_body(request)
        parsed = parse_json_strict(raw)
        message = validate_publisher_message(parsed)
        result = await runtime.hub.ingest(run_id, message)
        return JSONResponse(result)

    @app.get("/api/runs/{run_id}/events/stream")
    async def stream_run(run_id: str, request: Request) -> StreamingResponse:
        validate_run_id(run_id)
        after = _parse_after_seq(
            request.query_params.get("after_seq"),
            request.headers.get("last-event-id"),
            run_id,
        )
        hello, replay, subscriber = await runtime.hub.register(run_id, after)

        async def event_stream() -> AsyncIterator[bytes]:
            try:
                yield _sse_frame("hello", hello)
                for stored in replay:
                    yield _sse_frame(str(stored["type"]), stored, event_id=f"{run_id}:{stored['seq']}")
                if subscriber is None:
                    return
                while True:
                    try:
                        item = await asyncio.wait_for(subscriber.queue.get(), timeout=15.0)
                    except TimeoutError:
                        yield b": keep-alive\n\n"
                        continue
                    if item is None:
                        if subscriber.overflow:
                            error = _ws_error_message(
                                run_id, "subscriber_overflow", "Subscriber fell behind and was disconnected."
                            )
                            yield _sse_frame("error", error)
                        return
                    yield _sse_frame(str(item["type"]), item, event_id=f"{run_id}:{item['seq']}")
                    if item.get("type") == "bye":
                        return
            finally:
                if subscriber is not None:
                    runtime.hub.unsubscribe_nowait(run_id, subscriber)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.websocket("/ws/presence/{run_id}")
    async def presence_socket(websocket: WebSocket, run_id: str, after_seq: str | None = None) -> None:
        try:
            validate_run_id(run_id)
            after = _parse_after_seq(after_seq, None, run_id)
        except AvatarError as exc:
            await websocket.accept()
            await websocket.send_json(_ws_error_message(run_id, exc.code, exc.message))
            await websocket.close(code=1008)
            return
        subscriber: Subscriber | None = None
        try:
            hello, replay, subscriber = await runtime.hub.register(run_id, after)
        except AvatarError as exc:
            await websocket.accept()
            await websocket.send_json(_ws_error_message(run_id, exc.code, exc.message))
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            await websocket.send_json(hello)
            for stored in replay:
                await websocket.send_json(stored)
            if subscriber is None:
                await websocket.close(code=1000)
                return
            await _ws_live(websocket, run_id, subscriber)
        except WebSocketDisconnect:
            pass
        finally:
            if subscriber is not None:
                runtime.hub.unsubscribe_nowait(run_id, subscriber)

    @app.get("/avatar-widget.js")
    async def widget_script() -> Response:
        widget = _safe_static_file(dist, "embed/avatar-widget.js")
        if widget is None:
            raise NotFoundError("Embed widget is not built.")
        return FileResponse(widget, media_type="text/javascript; charset=utf-8")

    @app.get("/assets/{asset_path:path}")
    async def static_asset(asset_path: str) -> Response:
        asset = _safe_static_file(dist / "assets", asset_path)
        if asset is None:
            raise NotFoundError("Asset not found.")
        return FileResponse(asset)

    @app.get("/{full_path:path}")
    async def spa(full_path: str) -> Response:
        if full_path.startswith("api/") or full_path == "api" or full_path.startswith("ws/"):
            raise NotFoundError("Not found.")
        if full_path:
            candidate = _safe_static_file(dist, full_path)
            if candidate is not None:
                return FileResponse(candidate)
        index = dist / "index.html"
        if not index.is_file():
            return HTMLResponse(
                '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Avatar</title></head>'
                "<body><main><h1>Avatar UI is not built</h1>"
                "<p>Run <code>cd web &amp;&amp; npm install &amp;&amp; npm run build</code>, "
                "or install the packaged wheel which includes the committed build.</p></main></body></html>",
                status_code=503,
            )
        return FileResponse(index, media_type="text/html; charset=utf-8")

    app.add_middleware(SecurityMiddleware, settings=settings)
    return app
