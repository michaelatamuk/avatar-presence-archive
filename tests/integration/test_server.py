from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from avatar.application.runtime import Runtime
from avatar.config import Settings
from avatar.domain.limits import MAX_BODY_BYTES
from avatar.interfaces.server.app import create_app
from avatar.protocol.codec import make_message

CLIENT_HEADERS = {"X-Avatar-Client": "test"}
WS_HEADERS = {"Host": "127.0.0.1:8790"}


def presence(seq: int, run_id: str = "fixture-server", **fields: Any) -> dict[str, Any]:
    return make_message("presence", run_id, seq=seq, state=fields.pop("state", "working"), **fields)


def bye(seq: int, run_id: str = "fixture-server", **fields: Any) -> dict[str, Any]:
    return make_message("bye", run_id, seq=seq, **fields)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _write_dist(dist: Path) -> None:
    (dist / "assets").mkdir(parents=True)
    (dist / "embed").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><title>Avatar</title><div id="app"></div>', encoding="utf-8"
    )
    (dist / "assets" / "app-abc.js").write_text("console.log('ok');", encoding="utf-8")
    (dist / "embed" / "avatar-widget.js").write_text("/* widget */", encoding="utf-8")


def build_app(
    tmp_path: Path, *, port: int = 8790, embed_origins: tuple[str, ...] = (), start_runtime: bool = True
):
    settings = Settings(home=tmp_path / "home", port=port, embed_origins=embed_origins)
    dist = tmp_path / "dist"
    _write_dist(dist)
    runtime = Runtime(settings)
    if start_runtime:
        runtime.start()
    app = create_app(runtime, static_dir=dist)
    return app, runtime, settings


@contextmanager
def running_server(
    tmp_path: Path, *, embed_origins: tuple[str, ...] = ()
) -> Iterator[tuple[Runtime, str, Settings]]:
    port = _free_port()
    app, runtime, settings = build_app(tmp_path, port=port, embed_origins=embed_origins, start_runtime=True)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
        proxy_headers=False,
        lifespan="on",
        ws="websockets",
        ws_max_size=16 * 1024,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.05)
    else:  # pragma: no cover
        raise RuntimeError("uvicorn did not start")
    url = f"http://127.0.0.1:{port}"
    try:
        yield runtime, url, settings
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if runtime.started:
            asyncio.run(runtime.close())


def post_message(client: httpx.Client, url: str, message: dict[str, Any]) -> httpx.Response:
    return client.post(
        f"{url}/api/runs/{message['run_id']}/messages",
        json=message,
        headers=CLIENT_HEADERS,
    )


def test_health_config_ready_and_static(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            health = client.get("/api/health")
            assert health.status_code == 200 and health.json()["protocol"] == "avatar.presence"
            ready = client.get("/api/ready")
            assert ready.status_code == 200 and ready.json()["ready"] is True
            cfg = client.get("/api/config").json()
            assert cfg["skins"] == ["orbit", "mira"] and cfg["voice_default"] is False
            assert cfg["canonical_origin"] == "http://127.0.0.1:8790"
            assert client.get("/").status_code == 200
            assert client.get("/history").status_code == 200
            assert client.get("/embed?run=x").status_code == 200
            assert client.get("/assets/app-abc.js").status_code == 200
            widget = client.get("/avatar-widget.js")
            assert widget.status_code == 200 and "javascript" in widget.headers["content-type"]
            missing_api = client.get("/api/nope")
            assert missing_api.status_code == 404 and missing_api.json()["error"]["code"] == "not_found"
    finally:
        asyncio.run(runtime.close())


def test_ready_is_503_when_ui_missing(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path / "home", port=8790)
    runtime = Runtime(settings)
    runtime.start()
    try:
        app = create_app(runtime, static_dir=tmp_path / "missing-dist")
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            ready = client.get("/api/ready")
            assert ready.status_code == 503 and ready.json()["static_build"] is False
            page = client.get("/")
            assert page.status_code == 503 and "Avatar UI is not built" in page.text
    finally:
        asyncio.run(runtime.close())


def test_security_headers_csp_and_cache(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            page = client.get("/")
            csp = page.headers["content-security-policy"]
            assert "default-src 'self'" in csp and "script-src 'self'" in csp
            assert "style-src 'self'" in csp and "object-src 'none'" in csp
            assert "frame-ancestors 'none'" in csp
            assert "unsafe-inline" not in csp and "unsafe-eval" not in csp
            assert f"ws://127.0.0.1:{runtime.settings.port}" in csp
            assert "data:" not in csp
            assert page.headers["x-content-type-options"] == "nosniff"
            assert page.headers["x-frame-options"] == "DENY"
            assert page.headers["referrer-policy"] == "no-referrer"
            assert page.headers["cache-control"] == "no-cache"
            asset = client.get("/assets/app-abc.js")
            assert asset.headers["cache-control"].startswith("public, max-age=31536000")
            api = client.get("/api/runs")
            assert api.headers["cache-control"] == "no-store"
            assert "content-security-policy" in api.headers
    finally:
        asyncio.run(runtime.close())


def test_host_origin_redirect_and_mutation_rules(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    message = presence(0)
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            # Host allowlist applies to static and API alike.
            for path in ["/", "/api/health", "/api/runs"]:
                bad_host = client.get(path, headers={"Host": "evil.test:8790"})
                assert bad_host.status_code == 403 and bad_host.json()["error"]["code"] == "host_rejected"
                bad_port = client.get(path, headers={"Host": "127.0.0.1:9999"})
                assert bad_port.status_code == 403
            # localhost pages redirect to the canonical origin.
            redirect = client.get("/history?x=1", headers={"Host": "localhost:8790"}, follow_redirects=False)
            assert redirect.status_code == 307
            assert redirect.headers["location"] == "http://127.0.0.1:8790/history?x=1"

            # Mutations require X-Avatar-Client and reject foreign/null origins.
            url = "/api/runs/fixture-server/messages"
            no_header = client.post(url, json=message)
            assert (
                no_header.status_code == 403 and no_header.json()["error"]["code"] == "client_header_required"
            )
            null_origin = client.post(url, json=message, headers={**CLIENT_HEADERS, "Origin": "null"})
            assert null_origin.status_code == 403 and null_origin.json()["error"]["code"] == "origin_rejected"
            evil_origin = client.post(
                url, json=message, headers={**CLIENT_HEADERS, "Origin": "http://evil.test"}
            )
            assert evil_origin.status_code == 403
            # GET with Origin: null is rejected too.
            assert client.get("/api/runs", headers={"Origin": "null"}).status_code == 403
            # Canonical origin + header is accepted.
            ok = client.post(url, json=message, headers={**CLIENT_HEADERS, "Origin": "http://127.0.0.1:8790"})
            assert ok.status_code == 200
            wrong_type = client.post(
                url, content=b"{}", headers={**CLIENT_HEADERS, "Content-Type": "text/plain"}
            )
            assert (
                wrong_type.status_code == 415
                and wrong_type.json()["error"]["code"] == "unsupported_media_type"
            )
    finally:
        asyncio.run(runtime.close())


def test_non_loopback_client_rejected(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("10.1.2.3", 50000)) as client:
            response = client.get("/api/health")
            assert response.status_code == 403 and response.json()["error"]["code"] == "loopback_only"
    finally:
        asyncio.run(runtime.close())


def test_embed_origins_are_exact_and_read_only(tmp_path: Path) -> None:
    embed = "http://localhost:5173"
    app, runtime, _ = build_app(tmp_path, embed_origins=(embed,))
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            post_message(client, "http://127.0.0.1:8790", presence(0))
            ok = client.get("/api/runs", headers={"Origin": embed})
            assert ok.status_code == 200
            assert ok.headers["access-control-allow-origin"] == embed
            assert ok.headers["vary"] == "Origin"
            # Non-listed origins still fail.
            assert client.get("/api/runs", headers={"Origin": "http://localhost:5174"}).status_code == 403
            # Listed embed origins cannot read root HTML, export, or mutate.
            assert client.get("/", headers={"Origin": embed}).status_code == 403
            assert client.get("/api/runs/fixture-server/export", headers={"Origin": embed}).status_code == 403
            assert (
                client.post(
                    "/api/runs/fixture-server/messages",
                    json=presence(1),
                    headers={**CLIENT_HEADERS, "Origin": embed},
                ).status_code
                == 403
            )
            # The widget script is readable cross-origin, with cross-origin resource policy.
            widget = client.get("/avatar-widget.js", headers={"Origin": embed})
            assert widget.status_code == 200
            assert widget.headers["access-control-allow-origin"] == embed
            assert widget.headers["cross-origin-resource-policy"] == "cross-origin"
            preflight = client.options(
                "/api/runs/fixture-server/events/stream",
                headers={"Origin": embed, "Access-Control-Request-Method": "GET"},
            )
            assert preflight.status_code == 204
            assert preflight.headers["access-control-allow-origin"] == embed
    finally:
        asyncio.run(runtime.close())


def test_ingest_validation_and_limits(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    base_url = "http://127.0.0.1:8790"
    try:
        with TestClient(app, base_url=base_url, client=("127.0.0.1", 50000)) as client:
            first_msg = presence(0, detail="hello")
            ok = post_message(client, base_url, first_msg)
            assert ok.status_code == 200 and ok.json()["seq"] == 0
            dup = post_message(client, base_url, first_msg)
            assert dup.status_code == 200 and dup.json()["duplicate"] is True
            conflict = post_message(client, base_url, presence(0, detail="other"))
            assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "seq_conflict"
            dup_id = presence(1)
            # reuse the stored message id explicitly
            stored_id = ok.json()["snapshot"]["last_message_id"]
            dup_id["id"] = stored_id
            id_conflict = post_message(client, base_url, dup_id)
            assert id_conflict.status_code == 409 and id_conflict.json()["error"]["code"] == "id_conflict"
            gap = post_message(client, base_url, presence(5))
            assert gap.status_code == 409 and gap.json()["error"]["code"] == "seq_conflict"

            # Unknown field error details never echo the submitted payload.
            secret = "S3CR3T-ECHO-ME"
            bad = presence(1)
            bad["extra"] = secret
            resp = post_message(client, base_url, bad)
            assert resp.status_code == 422 and resp.json()["error"]["code"] == "validation_error"
            assert secret not in resp.text
            # Schema message mismatch does not echo text either.
            bad2 = presence(1, detail="x" * 281)
            resp2 = post_message(client, base_url, bad2)
            assert resp2.status_code == 422 and "x" * 50 not in resp2.text

            url = f"{base_url}/api/runs/fixture-server/messages"
            # Exactly 16 KiB is parsed and then rejected by schema (422), not by size.
            body_16k = b'{"pad":"' + b"a" * (MAX_BODY_BYTES - 10) + b'"}'
            assert len(body_16k) == MAX_BODY_BYTES
            exact = client.post(
                url, content=body_16k, headers={**CLIENT_HEADERS, "Content-Type": "application/json"}
            )
            assert exact.status_code == 422
            over = client.post(
                url, content=body_16k + b" ", headers={**CLIENT_HEADERS, "Content-Type": "application/json"}
            )
            assert over.status_code == 413 and over.json()["error"]["code"] == "body_too_large"

            # Chunked body over the limit is rejected while streaming.
            def chunks() -> Iterator[bytes]:
                yield b"{" + b" " * (MAX_BODY_BYTES - 10)
                yield b" " * 20 + b"}"

            chunked = client.post(
                url, content=chunks(), headers={**CLIENT_HEADERS, "Content-Type": "application/json"}
            )
            assert chunked.status_code == 413

            gzip = client.post(
                url,
                content=b"{}",
                headers={**CLIENT_HEADERS, "Content-Type": "application/json", "Content-Encoding": "gzip"},
            )
            assert gzip.status_code == 415 and gzip.json()["error"]["code"] == "unsupported_content_encoding"

            for raw in [
                b'{"a":1,"a":2}',
                b'{"a":NaN}',
                b'{"a":"\\ud800"}',
                b'{"a":"\\u202e"}',
            ]:
                resp = client.post(
                    url, content=raw, headers={**CLIENT_HEADERS, "Content-Type": "application/json"}
                )
                assert resp.status_code == 422

            # Close the run: new messages are rejected, identical bye stays duplicate.
            closing_msg = bye(1, reason="done")
            assert post_message(client, base_url, closing_msg).status_code == 200
            closed = post_message(client, base_url, presence(2, state="done"))
            assert closed.status_code == 423 and closed.json()["error"]["code"] == "run_closed"
            dup_bye = post_message(client, base_url, closing_msg)
            assert dup_bye.status_code == 200 and dup_bye.json()["duplicate"] is True
    finally:
        asyncio.run(runtime.close())


def test_runs_api_delete_export_and_errors(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    base_url = "http://127.0.0.1:8790"
    try:
        with TestClient(app, base_url=base_url, client=("127.0.0.1", 50000)) as client:
            post_message(client, base_url, presence(0, state="idle", run_title="Export me"))
            post_message(client, base_url, presence(1, state="done"))
            runs = client.get("/api/runs").json()["runs"]
            assert len(runs) == 1 and runs[0]["title"] == "Export me" and runs[0]["provenance"] == "fixture"
            one = client.get("/api/runs/fixture-server").json()
            assert one["snapshot"]["state"] == "done" and len(one["messages"]) == 2
            export = client.get("/api/runs/fixture-server/export")
            assert export.status_code == 200
            assert export.headers["cache-control"] == "no-store"
            assert "attachment" in export.headers["content-disposition"]
            assert export.json()["messages"][0]["seq"] == 0
            # DELETE without client header is rejected.
            assert client.delete("/api/runs/fixture-server").status_code == 403
            deleted = client.delete("/api/runs/fixture-server", headers=CLIENT_HEADERS)
            assert deleted.status_code == 200 and deleted.json()["deleted"] == "fixture-server"
            missing = client.get("/api/runs/fixture-server")
            assert missing.status_code == 404 and missing.json()["error"]["code"] == "run_not_found"
            # Invalid run id in URL.
            bad = client.get("/api/runs/bad%20id")
            assert bad.status_code == 422
            # Clear endpoint.
            post_message(client, base_url, presence(0, run_id="fixture-other"))
            cleared = client.delete("/api/runs", headers=CLIENT_HEADERS)
            assert cleared.status_code == 200 and cleared.json()["removed"] == 1
    finally:
        asyncio.run(runtime.close())


def _parse_sse_block(block: str) -> dict[str, Any]:
    event = "message"
    data_lines: list[str] = []
    event_id: str | None = None
    for line in block.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].strip())
        elif line.startswith("id:"):
            event_id = line[3:].strip()
    payload = json.loads("\n".join(data_lines)) if data_lines else None
    return {"event": event, "data": payload, "id": event_id}


def _read_sse_events(response: httpx.Response) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    block: list[str] = []
    for line in response.iter_lines():
        if line == "":
            if block:
                events.append(_parse_sse_block("\n".join(block)))
                block = []
        elif not line.startswith(":"):
            block.append(line)
    if block:
        events.append(_parse_sse_block("\n".join(block)))
    return events


def test_sse_replay_headers_and_after_seq(tmp_path: Path) -> None:
    with running_server(tmp_path) as (_runtime, url, _), httpx.Client(base_url=url) as client:
        for message in [presence(0, state="idle"), presence(1, state="done"), bye(2)]:
            assert post_message(client, url, message).status_code == 200
        with client.stream("GET", "/api/runs/fixture-server/events/stream") as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["cache-control"] == "no-store"
            events = _read_sse_events(response)
        assert [e["event"] for e in events] == ["hello", "presence", "presence", "bye"]
        assert events[0]["data"]["last_seq"] == 2 and events[0]["data"]["closed"] is True
        assert events[1]["id"] == "fixture-server:0" and events[3]["id"] == "fixture-server:2"
        assert events[3]["data"]["type"] == "bye"

        with client.stream("GET", "/api/runs/fixture-server/events/stream?after_seq=0") as response:
            events = _read_sse_events(response)
        assert [e["event"] for e in events] == ["hello", "presence", "bye"]
        assert events[1]["data"]["seq"] == 1

        with client.stream(
            "GET",
            "/api/runs/fixture-server/events/stream",
            headers={"Last-Event-ID": "fixture-server:1"},
        ) as response:
            events = _read_sse_events(response)
        assert [e["data"]["seq"] for e in events if e["event"] != "hello"] == [2]

        assert client.get("/api/runs/fixture-server/events/stream?after_seq=99").status_code == 400
        assert client.get("/api/runs/fixture-server/events/stream?after_seq=abc").status_code == 400
        assert client.get("/api/runs/missing/events/stream").status_code == 404


@pytest.mark.asyncio
async def test_sse_live_stream_and_disconnect(tmp_path: Path) -> None:
    with running_server(tmp_path) as (runtime, url, _):
        async with httpx.AsyncClient(base_url=url, timeout=10.0) as client:
            first = await client.post(
                "/api/runs/fixture-live/messages",
                json=presence(0, run_id="fixture-live", state="idle"),
                headers=CLIENT_HEADERS,
            )
            assert first.status_code == 200
            events: list[dict[str, Any]] = []
            async with client.stream("GET", "/api/runs/fixture-live/events/stream") as response:
                assert response.status_code == 200
                lines = response.aiter_lines()
                current: list[str] = []
                # Read hello and the first stored message.
                while len(events) < 2:
                    line = await lines.__anext__()
                    if line == "":
                        if current:
                            events.append(_parse_sse_block("\n".join(current)))
                            current = []
                    elif not line.startswith(":"):
                        current.append(line)
                # Publish live while the stream is open.
                second = await client.post(
                    "/api/runs/fixture-live/messages",
                    json=presence(1, run_id="fixture-live", state="thinking"),
                    headers=CLIENT_HEADERS,
                )
                assert second.status_code == 200
                closing = await client.post(
                    "/api/runs/fixture-live/messages",
                    json=bye(2, run_id="fixture-live", reason="completed"),
                    headers=CLIENT_HEADERS,
                )
                assert closing.status_code == 200
                while len(events) < 4:
                    line = await lines.__anext__()
                    if line == "":
                        if current:
                            events.append(_parse_sse_block("\n".join(current)))
                            current = []
                    elif not line.startswith(":"):
                        current.append(line)
            assert [e["event"] for e in events] == ["hello", "presence", "presence", "bye"]
            assert [e["data"].get("seq") for e in events[1:]] == [0, 1, 2]
            assert runtime.hub._runs["fixture-live"].subscribers == []


def test_ws_replay_ping_close_and_policy(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    base_url = "http://127.0.0.1:8790"
    try:
        with TestClient(app, base_url=base_url, client=("127.0.0.1", 50000)) as client:
            post_message(client, base_url, presence(0, state="idle"))
            post_message(client, base_url, bye(1))
            with client.websocket_connect(
                "/ws/presence/fixture-server?after_seq=-1", headers=WS_HEADERS
            ) as ws:
                hello = ws.receive_json()
                assert hello["type"] == "hello" and hello["last_seq"] == 1 and hello["closed"] is True
                assert ws.receive_json()["seq"] == 0
                assert ws.receive_json()["type"] == "bye"
                with pytest.raises(WebSocketDisconnect) as excinfo:
                    ws.receive_json()
                assert excinfo.value.code == 1000

            # Unknown run: accepted then error + 1008.
            with client.websocket_connect("/ws/presence/fixture-missing", headers=WS_HEADERS) as ws:
                error = ws.receive_json()
                assert error["type"] == "error" and error["error"]["code"] == "run_not_found"
                with pytest.raises(WebSocketDisconnect) as excinfo:
                    ws.receive_json()
                assert excinfo.value.code == 1008

            # Origin is enforced before accept.
            with (
                pytest.raises(WebSocketDisconnect) as excinfo,
                client.websocket_connect(
                    "/ws/presence/fixture-server", headers={**WS_HEADERS, "Origin": "http://evil.test"}
                ),
            ):
                pass
            assert excinfo.value.code == 1008
            with (
                pytest.raises(WebSocketDisconnect) as excinfo2,
                client.websocket_connect(
                    "/ws/presence/fixture-server", headers={**WS_HEADERS, "Origin": "null"}
                ),
            ):
                pass
            assert excinfo2.value.code == 1008
    finally:
        asyncio.run(runtime.close())


def test_ws_live_ping_and_invalid_frames(tmp_path: Path) -> None:
    app, runtime, _ = build_app(tmp_path)
    base_url = "http://127.0.0.1:8790"
    try:
        with TestClient(app, base_url=base_url, client=("127.0.0.1", 50000)) as client:
            post_message(client, base_url, presence(0, state="idle"))
            with client.websocket_connect("/ws/presence/fixture-server", headers=WS_HEADERS) as ws:
                assert ws.receive_json()["type"] == "hello"
                assert ws.receive_json()["seq"] == 0
                ws.send_json(make_message("ping", "fixture-server", nonce="n1"))
                pong = ws.receive_json()
                assert pong["type"] == "pong" and pong["nonce"] == "n1"
                # An invalid frame closes with 1008 and does not disturb the run.
                ws.send_json({"not": "a ping"})
                error = ws.receive_json()
                assert error["type"] == "error"
                with pytest.raises(WebSocketDisconnect) as excinfo:
                    ws.receive_json()
                assert excinfo.value.code == 1008

            with client.websocket_connect("/ws/presence/fixture-server", headers=WS_HEADERS) as ws:
                assert ws.receive_json()["type"] == "hello"
                assert ws.receive_json()["seq"] == 0
                post_message(client, base_url, presence(1, state="thinking"))
                live = ws.receive_json()
                assert live["seq"] == 1 and live["state"] == "thinking"
                post_message(client, base_url, bye(2))
                assert ws.receive_json()["type"] == "bye"
                with pytest.raises(WebSocketDisconnect) as excinfo2:
                    ws.receive_json()
                assert excinfo2.value.code == 1000
            # after_seq out of range produces an error frame and 1008.
            with client.websocket_connect(
                "/ws/presence/fixture-server?after_seq=99", headers=WS_HEADERS
            ) as ws:
                err = ws.receive_json()
                assert err["error"]["code"] == "invalid_after_seq"
                with pytest.raises(WebSocketDisconnect) as excinfo3:
                    ws.receive_json()
                assert excinfo3.value.code == 1008
    finally:
        asyncio.run(runtime.close())
