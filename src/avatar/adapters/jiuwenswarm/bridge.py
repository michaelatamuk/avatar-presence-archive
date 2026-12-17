"""Read-only JiuwenSwarm session-log observer.

It polls a session's persisted `history.jsonl` (~250-500 ms), translates persisted record types to
presence intents, and handles log rewrite/truncation/archive identity changes. It never writes to
JiuwenSwarm and never answers an interrupt.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from avatar.adapters.jiuwenswarm.translator import PresenceIntent, translate_record
from avatar.config import Settings
from avatar.sdk.emitter import AsyncPresenceEmitter, PresenceClientError

SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
IntentSink = Callable[[PresenceIntent], Awaitable[None]]

_TERMINAL_REASON = {"completed": "completed", "error": "error", "cancelled": "cancelled"}


class BridgeError(RuntimeError):
    """The session log could not be located or observed."""


@dataclass(frozen=True)
class ObserveResult:
    records: int
    ignored: int
    rewinds: int
    terminal: str | None
    timed_out: bool = False


def swarm_data_root(data_dir: Path | None = None) -> Path:
    """Resolve a JiuwenSwarm data root from explicit path, env vars, or the default home layout."""

    if data_dir is not None:
        return data_dir.expanduser()
    env_data = os.environ.get("JIUWENSWARM_DATA_DIR")
    if env_data:
        return Path(env_data).expanduser()
    env_home = os.environ.get("JIUWENSWARM_HOME")
    base = Path(env_home).expanduser() if env_home else Path.home()
    if base.name == ".jiuwenswarm" or (base / "profile").is_dir():
        return base
    return base / ".jiuwenswarm"


def _validate_session_id(session_id: str) -> str:
    if not SESSION_ID_RE.match(session_id) or ".." in session_id:
        raise BridgeError("Session id contains unsupported characters.")
    return session_id


def locate_history_file(
    session_id: str | None,
    *,
    data_dir: Path | None = None,
    history_file: Path | None = None,
) -> Path:
    """Find a session's history.jsonl, or accept an explicit file for tests/unusual layouts."""

    if history_file is not None:
        path = history_file.expanduser()
        if not path.is_file():
            raise BridgeError(f"History file not found: {path}")
        return path
    if not session_id:
        raise BridgeError("Pass --session <session_id> or --history-file <path>.")
    sid = _validate_session_id(session_id)
    root = swarm_data_root(data_dir)
    candidates = [
        root / "profile" / "agent" / "sessions" / sid / "history.jsonl",
        root / "profile" / "agent" / "sessions_archived" / sid / "history.jsonl",
        root / "agent" / "sessions" / sid / "history.jsonl",
        root / "sessions" / sid / "history.jsonl",
        root / sid / "history.jsonl",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise BridgeError(
        f"No history.jsonl found for session '{sid}' under {root}. "
        "Use --data-dir/--history-file or start a session in JiuwenSwarm first."
    )


class SessionObserver:
    """Incrementally read a session log and emit translated intents in order."""

    def __init__(
        self,
        path: Path,
        emit: IntentSink,
        *,
        poll_interval: float = 0.35,
        idle_timeout: float = 30.0,
        output_func: Callable[[str], None] = print,
        translate: Callable[[Any], Any] = translate_record,
    ) -> None:
        self.path = path
        self.emit = emit
        self.poll_interval = max(0.02, poll_interval)
        self.idle_timeout = max(0.05, idle_timeout)
        self.output_func = output_func
        self.translate = translate
        self._identity: tuple[int, int] | None = None
        self._head: bytes | None = None
        self._offset = 0
        self._buffer = b""
        self.records = 0
        self.ignored = 0
        self.rewinds = 0
        self.terminal: str | None = None
        self.awaiting_input = False

    def _read_new(self) -> list[dict[str, Any]]:
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return []
        identity = (int(stat.st_dev), int(stat.st_ino))
        try:
            with self.path.open("rb") as handle:
                head = handle.read(64)
        except OSError:
            return []
        reset = False
        if self._identity is not None and (
            identity != self._identity
            or stat.st_size < self._offset
            or (self._head is not None and head != self._head[: len(self._head)])
        ):
            reset = True
        if self._identity is None or reset:
            if self._identity is not None and reset:
                self.rewinds += 1
                self.output_func("Session log changed (rewrite/truncate/archive); re-reading from the start.")
            self._identity = identity
            self._offset = 0
            self._buffer = b""
        self._head = head
        if stat.st_size <= self._offset:
            return []
        try:
            with self.path.open("rb") as handle:
                handle.seek(self._offset)
                chunk = handle.read(stat.st_size - self._offset)
        except OSError:
            return []
        self._offset += len(chunk)
        data = self._buffer + chunk
        parts = data.split(b"\n")
        self._buffer = parts.pop() if parts else b""
        records: list[dict[str, Any]] = []
        for raw in parts:
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped.decode("utf-8", "replace"))
            except (ValueError, RecursionError):
                self.ignored += 1
                continue
            if isinstance(parsed, dict):
                records.append(parsed)
            else:
                self.ignored += 1
        return records

    async def _process(self, records: list[dict[str, Any]]) -> int:
        emitted = 0
        for record in records:
            self.records += 1
            step = self.translate(record)
            if not step.intents and step.terminal is None:
                self.ignored += 1
                continue
            was_waiting = self.awaiting_input
            if step.question:
                self.awaiting_input = True
            elif step.intents:
                self.awaiting_input = False
            if step.terminal is not None:
                if was_waiting and step.terminal == "completed" and not step.question:
                    # The session is still waiting on a human in Swarm; keep the waiting state.
                    continue
                for intent in step.intents:
                    await self.emit(intent)
                    emitted += 1
                self.terminal = step.terminal
                continue
            for intent in step.intents:
                await self.emit(intent)
                emitted += 1
        return emitted

    async def run(self, *, once: bool) -> ObserveResult:
        if once:
            records = self._read_new()
            await self._process(records)
            return ObserveResult(self.records, self.ignored, self.rewinds, self.terminal)
        last_activity = time.monotonic()
        last_seen_terminal: str | None = None
        while True:
            records = self._read_new()
            emitted = await self._process(records)
            now = time.monotonic()
            if records or emitted:
                last_activity = now
            if self.terminal is not None:
                if last_seen_terminal != self.terminal:
                    self.output_func(f"Session terminal event observed: {self.terminal}.")
                last_seen_terminal = self.terminal
                if now - last_activity >= self.idle_timeout:
                    return ObserveResult(self.records, self.ignored, self.rewinds, self.terminal)
            elif now - last_activity >= self.idle_timeout:
                return ObserveResult(self.records, self.ignored, self.rewinds, self.terminal, timed_out=True)
            await asyncio.sleep(self.poll_interval)


def _run_id_for(session_id: str | None, path: Path) -> str:
    raw = session_id or path.parent.name or path.stem
    cleaned = "".join(ch if (ch.isalnum() or ch in "._-") else "-" for ch in raw)
    cleaned = cleaned.lstrip(".-") or "session"
    suffix = datetime.now(UTC).strftime("%H%M%S") + uuid.uuid4().hex[:3]
    return f"swarm-{cleaned[:40]}-{suffix}"[:64]


async def run_swarm_bridge(
    settings: Settings,
    *,
    session_id: str | None = None,
    base_url: str = "http://127.0.0.1:8790",
    data_dir: Path | None = None,
    history_file: Path | None = None,
    once: bool = False,
    follow: bool = True,
    poll_interval: float = 0.35,
    idle_timeout: float = 30.0,
    output_func: Callable[[str], None] = print,
) -> int:
    """Observe one session log and stream it to Avatar. Read-only toward JiuwenSwarm."""

    try:
        path = locate_history_file(session_id, data_dir=data_dir, history_file=history_file)
    except BridgeError as exc:
        output_func(f"avatar-adapter: {exc}")
        return 2
    run_id = _run_id_for(session_id, path)
    emitter = AsyncPresenceEmitter(base_url, run_id, client="adapter")

    async def sink(intent: PresenceIntent) -> None:
        await emitter.send(intent.state, **intent.fields)

    observer = SessionObserver(
        path,
        sink,
        poll_interval=poll_interval,
        idle_timeout=idle_timeout,
        output_func=output_func,
    )
    try:
        title = f"JiuwenSwarm · {session_id or path.parent.name}"[:120]
        await emitter.send(
            "idle", run_title=title, source={"adapter": "jiuwenswarm", "event": "observe_start"}, mood=[]
        )
        output_func(f"Observing {session_id or path.parent.name} (read-only) · run {run_id}")
        result = await observer.run(once=once or not follow)
        if result.terminal is not None:
            await emitter.bye(_TERMINAL_REASON.get(result.terminal, "completed"))
            output_func(
                f"Streamed {result.records} session record(s), ignored {result.ignored}, rewinds {result.rewinds}; "
                f"terminal={result.terminal}."
            )
        else:
            state_note = "waiting on a human in Swarm" if observer.awaiting_input else "no terminal event yet"
            if result.timed_out:
                output_func(f"Stopped after idle timeout ({state_note}). The Avatar run stays open.")
            else:
                output_func(f"Replayed {result.records} record(s) ({state_note}). The Avatar run stays open.")
        output_func(f"run_id: {run_id}")
        output_func(f"Open {base_url.rstrip('/')}/history?run={run_id}")
        return 0
    except PresenceClientError as exc:
        output_func(f"avatar-adapter: {exc.message} ({exc.code}). Is Avatar running at {base_url}?")
        return 1
    finally:
        await emitter.aclose()
