"""Pure mapping from normalized openJiuwen runtime facts to Avatar presence intents.

No openjiuwen imports here: these functions are unit-testable without the runtime and define the
mapping table documented in docs/integrations/openjiuwen.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from avatar.adapters.openjiuwen import chip_id_for
from avatar.domain.limits import MAX_CHIP_DETAIL_CHARS, MAX_DETAIL_CHARS, MAX_SPEECH_CHARS

ADAPTER = "openjiuwen"


@dataclass(frozen=True)
class PresenceIntent:
    """One presence update produced by an adapter (state + optional protocol fields)."""

    state: str
    fields: dict[str, Any] = field(default_factory=dict)


def _chip(chip_id: str, kind: str, label: str, status: str, detail: str | None = None) -> dict[str, Any]:
    chip: dict[str, Any] = {"id": chip_id, "kind": kind, "label": label[:80] or kind, "status": status}
    if detail:
        chip["detail"] = detail[:MAX_CHIP_DETAIL_CHARS]
    return chip


def _source(event: str) -> dict[str, str]:
    return {"adapter": ADAPTER, "event": event}


def _detail(text: str) -> str:
    return text[:MAX_DETAIL_CHARS]


def intent_run_started(title: str) -> PresenceIntent:
    return PresenceIntent("idle", {"run_title": title[:120], "source": _source("run_start"), "mood": []})


def intent_thinking(detail: str = "Planning the next step.") -> PresenceIntent:
    return PresenceIntent("thinking", {"detail": _detail(detail), "source": _source("model_call")})


def intent_tool_started(tool_name: str, call_id: str) -> PresenceIntent:
    cid = chip_id_for("tool", call_id)
    return PresenceIntent(
        "working",
        {
            "detail": _detail(f"Running {tool_name}."),
            "chips": [_chip(cid, "tool", tool_name, "running")],
            "source": _source("tool_call"),
        },
    )


def intent_tool_finished(
    tool_name: str, call_id: str, *, ok: bool = True, detail: str | None = None
) -> PresenceIntent:
    cid = chip_id_for("tool", call_id)
    status = "done" if ok else "failed"
    text = detail or (f"{tool_name} finished." if ok else f"{tool_name} returned an error.")
    fields: dict[str, Any] = {
        "detail": _detail(text),
        "chips": [_chip(cid, "tool", tool_name, status)],
        "source": _source("tool_result" if ok else "tool_error"),
    }
    # A successful tool result gets a single nod. Errors get no editorial reaction or mood.
    if ok:
        fields["reaction"] = {"name": "nod"}
    return PresenceIntent("working", fields)


def intent_tool_exception(tool_name: str, call_id: str) -> PresenceIntent:
    cid = chip_id_for("tool", call_id)
    return PresenceIntent(
        "working",
        {
            "detail": _detail(f"{tool_name} raised an error; the runtime is deciding what to do next."),
            "chips": [_chip(cid, "tool", tool_name, "failed", "Tool raised an exception.")],
            "source": _source("tool_exception"),
        },
    )


def intent_approval_waiting(tool_name: str, call_id: str) -> PresenceIntent:
    cid = chip_id_for("approval", call_id)
    return PresenceIntent(
        "waiting_for_approval",
        {
            "detail": _detail(f"Your decision is made in the agent console: approve or decline {tool_name}."),
            "chips": [_chip(cid, "approval", tool_name, "waiting")],
            "source": _source("confirm_interrupt"),
        },
    )


def intent_approval_resolved(tool_name: str, call_id: str, *, approved: bool) -> PresenceIntent:
    cid = chip_id_for("approval", call_id)
    if approved:
        return PresenceIntent(
            "working",
            {
                "detail": _detail(f"Approved in the agent console; running {tool_name}."),
                "chips": [_chip(cid, "approval", tool_name, "running")],
                "source": _source("confirm_resumed"),
            },
        )
    return PresenceIntent(
        "working",
        {
            "detail": _detail(f"Declined in the agent console; {tool_name} was skipped."),
            "chips": [_chip(cid, "approval", tool_name, "skipped")],
            "source": _source("confirm_declined"),
        },
    )


def intent_input_waiting(tool_name: str, call_id: str) -> PresenceIntent:
    cid = chip_id_for("input", call_id)
    return PresenceIntent(
        "waiting_for_input",
        {
            "detail": _detail("Needs your answer in the agent console. Avatar never answers for you."),
            "chips": [_chip(cid, "input", tool_name, "waiting")],
            "source": _source("ask_user_interrupt"),
        },
    )


def intent_input_resolved(tool_name: str, call_id: str) -> PresenceIntent:
    cid = chip_id_for("input", call_id)
    return PresenceIntent(
        "working",
        {
            "detail": "Answer received; continuing.",
            "chips": [_chip(cid, "input", tool_name, "done")],
            "source": _source("ask_user_resumed"),
        },
    )


def intent_speaking(text: str, lang: str | None = "en") -> PresenceIntent:
    clipped = text[:MAX_SPEECH_CHARS]
    speech: dict[str, Any] = {"text": clipped, "mode": "final"}
    if lang:
        speech["lang"] = lang
    return PresenceIntent(
        "speaking",
        {
            "speech": speech,
            "source": _source("answer_delivery"),
        },
    )


def intent_done(detail: str = "Run completed.") -> PresenceIntent:
    return PresenceIntent(
        "done",
        {
            "detail": _detail(detail),
            "reaction": {"name": "wave"},
            "source": _source("run_completed"),
        },
    )


def intent_failed(
    detail: str = "The agent run ended with an error. Check the agent console for details.",
) -> PresenceIntent:
    return PresenceIntent(
        "failed",
        {
            "detail": _detail(detail),
            "source": _source("run_failed"),
        },
    )


def intent_cancelled(detail: str = "The run was stopped before completion.") -> PresenceIntent:
    return PresenceIntent(
        "cancelled",
        {
            "detail": _detail(detail),
            "source": _source("run_cancelled"),
        },
    )
