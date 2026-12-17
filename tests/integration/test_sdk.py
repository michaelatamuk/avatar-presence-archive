from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from avatar.application.runtime import Runtime
from avatar.config import Settings
from avatar.interfaces.server.app import create_app
from avatar.sdk.emitter import (
    AsyncPresenceEmitter,
    PresenceClientError,
    PresenceEmitter,
    make_chip,
    make_source,
    make_speech,
)


def test_sync_emitter_streams_a_run(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path / "home", port=8790)
    runtime = Runtime(settings)
    runtime.start()
    app = create_app(runtime, static_dir=tmp_path / "dist")
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            emitter = PresenceEmitter(
                "http://127.0.0.1:8790", "fixture-sdk", client="sdk", http_client=client
            )  # type: ignore[arg-type]
            emitter.send(
                "idle",
                run_title="SDK run",
                source=make_source("fixture", "sdk_test"),
                mood=["calm"],
                speech=None,
            )
            emitter.send("working", chips=[make_chip("tool_1", "tool", "lookup", "running")])
            emitter.chip("tool_1", "tool", "lookup", "done", "ok")
            emitter.react("nod")
            emitter.speak("Ready for review.", mode="final", lang="en")
            result = emitter.send("done", detail="Complete.")
            assert result["snapshot"]["state"] == "done"
            assert result["snapshot"]["speech"]["final"] is True
            assert emitter.seq == 6
            closed = emitter.bye("completed")
            assert closed["closed"] is True and emitter.closed is True
            with pytest.raises(ValueError):
                emitter.send("idle")
            run = client.get("/api/runs/fixture-sdk").json()
            assert len(run["messages"]) == 7 and run["closed"] is True
            assert run["snapshot"]["reactions"][0]["name"] == "nod"
    finally:
        asyncio.run(runtime.close())


def test_sync_emitter_errors_and_retry(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path / "home", port=8790)
    runtime = Runtime(settings)
    runtime.start()
    app = create_app(runtime, static_dir=tmp_path / "dist")
    try:
        with TestClient(app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000)) as client:
            emitter = PresenceEmitter(
                "http://127.0.0.1:8790", "fixture-sdk-errors", client="sdk", http_client=client
            )  # type: ignore[arg-type]
            with pytest.raises(ValueError):
                emitter.send("dancing")
            with pytest.raises(ValueError):
                emitter.send("idle", mood=["angry"])
            with pytest.raises(ValueError):
                emitter.send("idle", reaction={"name": "dance"})
            with pytest.raises(ValueError):
                emitter.chip("x", "bogus", "label", "done")
            with pytest.raises(ValueError):
                PresenceEmitter("http://127.0.0.1:8790", "../bad")
            # Same emitter sequence restarted with a conflicting archive state surfaces a typed error.
            other = PresenceEmitter(
                "http://127.0.0.1:8790", "fixture-sdk-errors", client="sdk", http_client=client
            )  # type: ignore[arg-type]
            other.send("idle")
            clash = PresenceEmitter(
                "http://127.0.0.1:8790", "fixture-sdk-errors", client="sdk", http_client=client
            )  # type: ignore[arg-type]
            with pytest.raises(PresenceClientError) as excinfo:
                clash.send("thinking")
            assert excinfo.value.status_code == 409 and excinfo.value.code == "seq_conflict"
            unreachable = PresenceEmitter("http://127.0.0.1:1", "fixture-nope", client="sdk")
            try:
                with pytest.raises(PresenceClientError) as excinfo2:
                    unreachable.send("idle")
                assert excinfo2.value.code == "unreachable"
            finally:
                unreachable.close()
    finally:
        asyncio.run(runtime.close())


@pytest.mark.asyncio
async def test_async_emitter(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path / "home", port=8790)
    runtime = Runtime(settings)
    runtime.start()
    app = create_app(runtime, static_dir=tmp_path / "dist")
    try:
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50001))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8790") as client:
            emitter = AsyncPresenceEmitter(
                "http://127.0.0.1:8790", "fixture-async", client="adapter", http_client=client
            )
            await emitter.send("idle", run_title="Async run")
            await emitter.chip("tool_a", "tool", "lookup", "running")
            await emitter.react("wave")
            await emitter.speak("Done.", mode="final")
            result = await emitter.send("done")
            assert result["snapshot"]["state"] == "done"
            await emitter.bye()
            assert emitter.closed is True
            run = await runtime.hub.get_run("fixture-async")
            assert run["closed"] is True and run["summary"]["provenance"] == "fixture"
    finally:
        await runtime.close()


def test_builder_helpers() -> None:
    assert make_chip("c", "tool", "x", "done") == {"id": "c", "kind": "tool", "label": "x", "status": "done"}
    assert make_chip("c", "tool", "x", "done", "d")["detail"] == "d"
    assert make_speech("hi", mode="final", lang="en") == {"text": "hi", "mode": "final", "lang": "en"}
    assert make_source("openjiuwen") == {"adapter": "openjiuwen"}
    assert make_source("openjiuwen", "tool_call")["event"] == "tool_call"
