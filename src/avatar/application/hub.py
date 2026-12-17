"""RunHub: validated ingest, replay, subscriber fan-out, and run lifecycle."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field
from typing import Any

from avatar import __version__
from avatar.config import Settings
from avatar.domain.errors import (
    ArchiveError,
    ArchiveFullError,
    BadRequestError,
    IdConflictError,
    ReducerError,
    RunClosedError,
    RunFullError,
    RunNotFoundError,
    SeqConflictError,
    TooManySubscribersError,
    ValidationError,
)
from avatar.domain.limits import (
    MAX_MESSAGES_PER_RUN,
    MAX_RUNS,
    MAX_SUBSCRIBERS_PER_RUN,
    SUBSCRIBER_QUEUE_SIZE,
)
from avatar.domain.model import AvatarSnapshot
from avatar.domain.reducer import apply_message, reduce_messages
from avatar.domain.states import MessageType, provenance_for
from avatar.protocol.codec import canonical_json, make_message
from avatar.store.archive import Archive, validate_run_id

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class Subscriber:
    queue: asyncio.Queue[dict[str, Any] | None]
    overflow: bool = False


@dataclass(slots=True)
class RunState:
    run_id: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    snapshot: AvatarSnapshot = field(default_factory=AvatarSnapshot)
    closed: bool = False
    subscribers: list[Subscriber] = field(default_factory=list)


def _push(subscriber: Subscriber, item: dict[str, Any] | None) -> None:
    try:
        subscriber.queue.put_nowait(item)
    except asyncio.QueueFull:
        subscriber.overflow = True
        while True:
            try:
                subscriber.queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        with contextlib.suppress(asyncio.QueueFull):  # pragma: no cover - queue was just drained
            subscriber.queue.put_nowait(None)


class RunHub:
    """Single in-process owner of run state for one Avatar server."""

    def __init__(self, archive: Archive, settings: Settings) -> None:
        self.archive = archive
        self.settings = settings
        self._runs: dict[str, RunState] = {}
        self._lock = asyncio.Lock()
        self._loaded = False

    @property
    def lock(self) -> asyncio.Lock:
        return self._lock

    def load(self) -> None:
        """Rebuild in-memory state from the archive (truncating corrupt tails)."""

        if self._loaded:
            return
        loaded = self.archive.load_all(repair=True)
        for run_id, messages in loaded.items():
            try:
                snapshot = reduce_messages(messages)
            except ReducerError:
                logger.error("Archive for run %s is not a valid sequence; skipping it.", run_id)
                continue
            closed = any(message.get("type") == MessageType.BYE.value for message in messages)
            self._runs[run_id] = RunState(
                run_id=run_id,
                messages=messages,
                snapshot=snapshot,
                closed=closed,
            )
        self._loaded = True

    def _broadcast(self, state: RunState, item: dict[str, Any] | None) -> None:
        for subscriber in list(state.subscribers):
            _push(subscriber, item)

    def _make_hello(self, state: RunState) -> dict[str, Any]:
        return make_message(
            "hello",
            state.run_id,
            server=__version__,
            last_seq=len(state.messages) - 1,
            closed=state.closed,
        )

    def _summary(self, state: RunState) -> dict[str, Any]:
        snapshot = state.snapshot
        return {
            "run_id": state.run_id,
            "title": snapshot.run_title or state.run_id,
            "state": snapshot.state,
            "seq": snapshot.seq,
            "closed": state.closed,
            "messages": len(state.messages),
            "updated_at": snapshot.updated_at,
            "provenance": provenance_for(state.run_id),
            "has_speech": snapshot.speech is not None,
        }

    async def ingest(self, run_id: str, message: dict[str, Any]) -> dict[str, Any]:
        """Apply the ingest precedence and store/fan out one validated publisher message."""

        validate_run_id(run_id)
        if message.get("run_id") != run_id:
            raise ValidationError(
                "run_id in the body does not match the URL.",
                details=[{"path": "/run_id", "code": "mismatch"}],
            )

        async with self._lock:
            state = self._runs.get(run_id)
            seq = int(message["seq"])
            msg_id = str(message["id"])

            if state is not None:
                if seq < len(state.messages):
                    existing = state.messages[seq]
                    if existing.get("id") == msg_id and canonical_json(existing) == canonical_json(message):
                        return {
                            "ok": True,
                            "duplicate": True,
                            "seq": seq,
                            "closed": state.closed,
                            "snapshot": state.snapshot.to_dict(),
                        }
                    raise SeqConflictError(
                        "A different message already occupies this sequence number.",
                        details={"seq": seq},
                    )
                if any(item.get("id") == msg_id for item in state.messages):
                    raise IdConflictError(
                        "This message id was already used with another sequence number.",
                        details={"seq": seq},
                    )
                if state.closed:
                    raise RunClosedError("Run is closed.", details={"run_id": run_id})
                if seq != len(state.messages):
                    raise SeqConflictError(
                        "Message is not the next sequence number.",
                        details={"expected": len(state.messages), "received": seq},
                    )
                if len(state.messages) >= MAX_MESSAGES_PER_RUN:
                    raise RunFullError(
                        "Run has reached its message limit.", details={"limit": MAX_MESSAGES_PER_RUN}
                    )
            else:
                if any(other.snapshot.last_message_id == msg_id for other in self._runs.values()):
                    raise IdConflictError("This message id was already used.", details={"seq": seq})
                if seq != 0:
                    raise SeqConflictError(
                        "The first message of a run must use seq 0.",
                        details={"expected": 0, "received": seq},
                    )
                if len(self._runs) >= MAX_RUNS:
                    raise ArchiveFullError(
                        "Avatar holds the maximum number of runs.",
                        details={"limit": MAX_RUNS, "hint": "Delete a run and retry."},
                    )
                state = RunState(run_id=run_id)

            try:
                new_snapshot = apply_message(state.snapshot, message)
            except ReducerError as exc:  # pragma: no cover - validated before ingest
                raise ValidationError(exc.message, code=exc.code) from exc
            try:
                self.archive.append(message)
            except OSError as exc:
                raise ArchiveError("Could not write the run archive.") from exc

            state.messages.append(message)
            state.snapshot = new_snapshot
            self._runs[run_id] = state

            self._broadcast(state, message)
            if message.get("type") == MessageType.BYE.value:
                state.closed = True
                self._broadcast(state, None)
                state.subscribers.clear()

            return {
                "ok": True,
                "duplicate": False,
                "seq": seq,
                "closed": state.closed,
                "snapshot": new_snapshot.to_dict(),
            }

    async def register(
        self, run_id: str, after_seq: int
    ) -> tuple[dict[str, Any], list[dict[str, Any]], Subscriber | None]:
        """Atomically snapshot replay and subscribe for live messages (no gap, no duplicate)."""

        validate_run_id(run_id)
        async with self._lock:
            state = self._runs.get(run_id)
            if state is None:
                raise RunNotFoundError("Run not found.", details={"run_id": run_id})
            last_seq = len(state.messages) - 1
            if after_seq < -1 or after_seq > last_seq:
                raise BadRequestError(
                    "after_seq is outside the run's range.",
                    code="invalid_after_seq",
                    details={"min": -1, "max": last_seq},
                )
            hello = self._make_hello(state)
            replay = [message for message in state.messages if int(message["seq"]) > after_seq]
            if state.closed:
                return hello, replay, None
            if len(state.subscribers) >= MAX_SUBSCRIBERS_PER_RUN:
                raise TooManySubscribersError(
                    "Too many subscribers for this run.",
                    details={"limit": MAX_SUBSCRIBERS_PER_RUN},
                )
            subscriber = Subscriber(queue=asyncio.Queue(maxsize=SUBSCRIBER_QUEUE_SIZE))
            state.subscribers.append(subscriber)
            return hello, replay, subscriber

    async def unsubscribe(self, run_id: str, subscriber: Subscriber) -> None:
        async with self._lock:
            self.unsubscribe_nowait(run_id, subscriber)

    def unsubscribe_nowait(self, run_id: str, subscriber: Subscriber) -> None:
        """Remove a subscriber without awaiting; safe in a cancelled stream's finally block."""

        state = self._runs.get(run_id)
        if state is not None and subscriber in state.subscribers:
            state.subscribers.remove(subscriber)

    async def has_run(self, run_id: str) -> bool:
        async with self._lock:
            return run_id in self._runs

    async def list_runs(self) -> list[dict[str, Any]]:
        async with self._lock:
            summaries = [self._summary(state) for state in self._runs.values()]
        summaries.sort(key=lambda item: (item.get("updated_at") or "", item["run_id"]), reverse=True)
        return summaries

    async def get_run(self, run_id: str) -> dict[str, Any]:
        validate_run_id(run_id)
        async with self._lock:
            state = self._runs.get(run_id)
            if state is None:
                raise RunNotFoundError("Run not found.", details={"run_id": run_id})
            return {
                "run_id": run_id,
                "provenance": provenance_for(run_id),
                "closed": state.closed,
                "snapshot": state.snapshot.to_dict(),
                "messages": list(state.messages),
                "summary": self._summary(state),
            }

    async def delete(self, run_id: str) -> None:
        validate_run_id(run_id)
        async with self._lock:
            state = self._runs.pop(run_id, None)
            if state is None:
                raise RunNotFoundError("Run not found.", details={"run_id": run_id})
            self.archive.delete(run_id)
            for subscriber in state.subscribers:
                _push(subscriber, None)
            state.subscribers.clear()

    async def clear(self) -> int:
        async with self._lock:
            count = len(self._runs)
            for state in self._runs.values():
                for subscriber in state.subscribers:
                    _push(subscriber, None)
                state.subscribers.clear()
            self._runs.clear()
            self.archive.clear()
            return count

    async def close(self) -> None:
        async with self._lock:
            for state in self._runs.values():
                for subscriber in state.subscribers:
                    _push(subscriber, None)
                state.subscribers.clear()
