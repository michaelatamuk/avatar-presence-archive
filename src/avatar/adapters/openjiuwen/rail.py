"""openJiuwen rails + an ordered, failure-isolated presence recorder.

Importing this module requires the `openjiuwen` extra. The rails never modify agent decisions and
never let a presence/transport failure propagate into the agent loop.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from openjiuwen.core.single_agent.rail.base import AgentCallbackContext, AgentRail
from openjiuwen.harness.rails.interrupt import (
    ApproveResult,
    AskUserRail,
    ConfirmInterruptRail,
    InterruptResult,
    RejectResult,
)

from avatar.adapters.openjiuwen.translator import (
    PresenceIntent,
    intent_approval_resolved,
    intent_approval_waiting,
    intent_input_resolved,
    intent_input_waiting,
    intent_thinking,
    intent_tool_exception,
    intent_tool_finished,
    intent_tool_started,
)
from avatar.domain.limits import EMIT_QUEUE_SIZE

logger = logging.getLogger(__name__)

IntentSink = Callable[[PresenceIntent], Awaitable[None]]


class PresenceRecorder:
    """Bounded ordered queue between agent hooks and the presence emitter.

    Hooks only enqueue synchronously. A background task drains in order. A slow or broken sink
    never blocks the agent and never raises into it; overflow is counted (IDs/counts only).
    """

    def __init__(self, sink: IntentSink, *, maxsize: int = EMIT_QUEUE_SIZE) -> None:
        self._sink = sink
        self._queue: asyncio.Queue[PresenceIntent] = asyncio.Queue(maxsize=maxsize)
        self._task: asyncio.Task[None] | None = None
        self._tool_status: dict[str, str] = {}
        self.dropped = 0
        self.failed = 0
        self.errors = 0

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._drain(), name="avatar-presence-recorder")

    async def _drain(self) -> None:
        while True:
            intent = await self._queue.get()
            try:
                await self._sink(intent)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.failed += 1
                logger.warning("Presence emit failed (%s); continuing.", type(exc).__name__)
            finally:
                self._queue.task_done()

    def enqueue(self, intent: PresenceIntent) -> None:
        try:
            self._queue.put_nowait(intent)
        except asyncio.QueueFull:
            self.dropped += 1

    async def flush(self) -> None:
        """Wait until currently queued intents have been attempted."""

        if self._task is None:
            return
        await self._queue.join()

    async def stop(self) -> None:
        if self._task is None:
            return
        with contextlib.suppress(Exception):
            await self._queue.join()
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await self._task
        self._task = None

    def mark(self, call_id: str, status: str) -> None:
        self._tool_status[call_id] = status

    def status(self, call_id: str) -> str | None:
        return self._tool_status.get(call_id)

    def clear_status(self, call_id: str | None = None) -> None:
        if call_id is None:
            self._tool_status.clear()
        else:
            self._tool_status.pop(call_id, None)


def _tool_name(ctx: AgentCallbackContext) -> str:
    inputs = ctx.inputs
    name = getattr(inputs, "tool_name", "") or getattr(getattr(inputs, "tool_call", None), "name", "")
    return str(name) if name else "tool"


def _call_id(ctx: AgentCallbackContext, fallback: str | None = None) -> str:
    inputs = ctx.inputs
    tool_call = getattr(inputs, "tool_call", None)
    value = getattr(tool_call, "id", None) if tool_call is not None else None
    if not value:
        value = getattr(inputs, "tool_call_id", None)
    if not value:
        message = getattr(inputs, "tool_msg", None)
        value = getattr(message, "tool_call_id", None) if message is not None else None
    if not value:
        value = fallback or _tool_name(ctx)
    return str(value)


def _tool_failed(result: Any) -> bool:
    if isinstance(result, dict):
        if result.get("success") is False or result.get("is_error") is True:
            return True
        error = result.get("error")
        if error not in (None, "", False):
            return True
    return False


class AvatarPresenceRail(AgentRail):
    """Observe model/tool lifecycle only. Priority 95 runs before interrupt rails (priority 90)."""

    priority: int = 95

    def __init__(self, recorder: PresenceRecorder) -> None:
        super().__init__()
        self.priority = 95
        self._recorder = recorder

    def _safe(self, action: Callable[[], None]) -> None:
        try:
            action()
        except Exception as exc:  # pragma: no cover - defensive isolation
            self._recorder.errors += 1
            logger.warning("Presence hook skipped after %s.", type(exc).__name__)

    async def before_model_call(self, ctx: AgentCallbackContext) -> None:
        self._safe(lambda: self._recorder.enqueue(intent_thinking("Planning the next step.")))

    async def before_tool_call(self, ctx: AgentCallbackContext) -> None:
        tool_name = _tool_name(ctx)
        call_id = _call_id(ctx)

        def action() -> None:
            status = self._recorder.status(call_id)
            # The interrupt wrapper owns the resume decision for waiting calls.
            if status in {"waiting", "waiting_input", "answered", "skipped"}:
                return
            self._recorder.mark(call_id, "running")
            self._recorder.enqueue(intent_tool_started(tool_name, call_id))

        self._safe(action)

    async def after_tool_call(self, ctx: AgentCallbackContext) -> None:
        tool_name = _tool_name(ctx)
        call_id = _call_id(ctx)

        def action() -> None:
            status = self._recorder.status(call_id)
            # Skipped/declined/answered calls also reach after_tool_call; never overwrite their chip.
            if status in {"waiting", "waiting_input", "answered", "skipped", "done", "failed"}:
                return
            result = getattr(ctx.inputs, "tool_result", None)
            ok = not _tool_failed(result)
            self._recorder.mark(call_id, "done" if ok else "failed")
            self._recorder.enqueue(intent_tool_finished(tool_name, call_id, ok=ok))

        self._safe(action)

    async def on_tool_exception(self, ctx: AgentCallbackContext) -> None:
        tool_name = _tool_name(ctx)
        call_id = _call_id(ctx)

        def action() -> None:
            status = self._recorder.status(call_id)
            if status in {"waiting", "waiting_input", "answered", "skipped"}:
                return
            self._recorder.mark(call_id, "failed")
            self._recorder.enqueue(intent_tool_exception(tool_name, call_id))

        self._safe(action)

    async def on_model_exception(self, ctx: AgentCallbackContext) -> None:
        self._safe(
            lambda: self._recorder.enqueue(
                intent_thinking("The model call raised an error; the runtime is handling it.")
            )
        )


class AvatarConfirmRail(ConfirmInterruptRail):
    """Confirm rail wrapper that reports a real interrupt/resume after the base decision."""

    def __init__(self, tool_names: list[str] | None, recorder: PresenceRecorder) -> None:
        super().__init__(tool_names=tool_names)
        self._recorder = recorder

    async def resolve_interrupt(
        self,
        ctx: AgentCallbackContext,
        tool_call: Any,
        user_input: Any,
        auto_confirm_config: dict[str, Any] | None = None,
    ) -> Any:
        decision = await super().resolve_interrupt(ctx, tool_call, user_input, auto_confirm_config)
        try:
            tool_name = str(getattr(tool_call, "name", "") or "tool")
            call_id = str(getattr(tool_call, "id", "") or tool_name)
            if isinstance(decision, InterruptResult):
                self._recorder.mark(call_id, "waiting")
                self._recorder.enqueue(intent_approval_waiting(tool_name, call_id))
            elif isinstance(decision, ApproveResult):
                # Auto-confirm (user_input is None) never showed a waiting state, so only a real
                # human resume emits the resolved transition.
                if user_input is not None:
                    self._recorder.mark(call_id, "running")
                    self._recorder.enqueue(intent_approval_resolved(tool_name, call_id, approved=True))
            elif isinstance(decision, RejectResult) and user_input is not None:
                self._recorder.mark(call_id, "skipped")
                self._recorder.enqueue(intent_approval_resolved(tool_name, call_id, approved=False))
        except Exception as exc:  # pragma: no cover - defensive isolation
            self._recorder.errors += 1
            logger.warning("Confirm presence observation failed (%s).", type(exc).__name__)
        return decision


class AvatarAskUserRail(AskUserRail):
    """Ask-user rail wrapper: emits waiting_for_input on a real interrupt, not on resume/reject."""

    def __init__(self, recorder: PresenceRecorder, tool_names: list[str] | None = None) -> None:
        super().__init__(tool_names=tool_names)
        self._recorder = recorder

    async def resolve_interrupt(
        self,
        ctx: AgentCallbackContext,
        tool_call: Any,
        user_input: Any,
        auto_confirm_config: dict[str, Any] | None = None,
    ) -> Any:
        decision = await super().resolve_interrupt(ctx, tool_call, user_input, auto_confirm_config)
        try:
            tool_name = str(getattr(tool_call, "name", "") or "ask_user")
            call_id = str(getattr(tool_call, "id", "") or tool_name)
            if isinstance(decision, InterruptResult):
                self._recorder.mark(call_id, "waiting_input")
                self._recorder.enqueue(intent_input_waiting(tool_name, call_id))
            elif isinstance(decision, RejectResult) and user_input is not None:
                # AskUserRail returns RejectResult with the answers as a tool result; this is an
                # answered question, not a declined action.
                self._recorder.mark(call_id, "answered")
                self._recorder.enqueue(intent_input_resolved(tool_name, call_id))
        except Exception as exc:  # pragma: no cover - defensive isolation
            self._recorder.errors += 1
            logger.warning("Ask-user presence observation failed (%s).", type(exc).__name__)
        return decision
