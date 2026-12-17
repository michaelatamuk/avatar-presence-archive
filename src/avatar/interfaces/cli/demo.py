"""Fixture demo streaming and an in-process server helper for `avatar demo --serve`."""

from __future__ import annotations

import asyncio
import socket
import threading
import time
import uuid
from datetime import UTC, datetime
from typing import Any

import uvicorn

from avatar.application.runtime import Runtime
from avatar.demo_fixtures import FIXTURE_RUNS
from avatar.interfaces.server.app import create_app
from avatar.sdk.emitter import AsyncPresenceEmitter

_DWELL_SECONDS: dict[str, float] = {
    "idle": 0.25,
    "thinking": 0.6,
    "working": 0.6,
    "waiting_for_approval": 2.0,
    "waiting_for_input": 1.8,
    "speaking": 0.9,
    "done": 1.2,
    "failed": 1.2,
    "cancelled": 1.0,
}
_TERMINAL = {"done", "failed", "cancelled"}


def make_suffix() -> str:
    return datetime.now(UTC).strftime("%H%M%S") + uuid.uuid4().hex[:3]


async def stream_fixtures(
    base_url: str,
    *,
    suffix: str | None = None,
    speed: float = 1.0,
    client: str = "demo",
    quiet: bool = False,
) -> list[str]:
    """Stream every fixture run through the SDK in display order (release check last)."""

    effective_suffix = suffix or make_suffix()
    run_ids: list[str] = []
    for script in FIXTURE_RUNS:
        run_id = f"{script.base_id}-{effective_suffix}"
        emitter = AsyncPresenceEmitter(base_url, run_id, client=client)
        try:
            step_count = len(script.steps)
            for index, (state, fields) in enumerate(script.steps):
                payload: dict[str, Any] = dict(fields)
                if index == 0:
                    payload.setdefault("run_title", script.title)
                payload.setdefault("source", {"adapter": "fixture", "event": state})
                await emitter.send(state, **payload)
                if index < step_count - 1:
                    dwell = _DWELL_SECONDS.get(state, 0.6)
                    if speed > 0:
                        await asyncio.sleep(max(0.0, dwell * speed))
            await emitter.bye(script.reason)
        finally:
            await emitter.aclose()
        run_ids.append(run_id)
        if not quiet:
            print(f"  streamed {run_id}  ({script.title})")
    # Let the last terminal state and bye reach the hub before callers exit or take screenshots.
    if speed > 0:
        await asyncio.sleep(max(0.05, 0.25 * speed))
    return run_ids


def wait_for_port(port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.05)
    return False


class ServerThread:
    """Run the local uvicorn server in a daemon thread for the one-command demo."""

    def __init__(self, runtime: Runtime, *, log_level: str = "warning") -> None:
        self.runtime = runtime
        self.app = create_app(runtime)
        self.server = uvicorn.Server(
            uvicorn.Config(
                self.app,
                host="127.0.0.1",
                port=runtime.settings.port,
                log_level=log_level,
                access_log=False,
                proxy_headers=False,
                lifespan="on",
                ws="websockets-sansio",
                ws_max_size=16 * 1024,
            )
        )
        self.thread = threading.Thread(target=self.server.run, name="avatar-server", daemon=True)

    def start(self) -> bool:
        self.thread.start()
        return wait_for_port(self.runtime.settings.port)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)
