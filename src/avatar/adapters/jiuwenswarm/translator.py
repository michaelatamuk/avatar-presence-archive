"""Translate persisted JiuwenSwarm history.jsonl records into Avatar presence intents.

Only persisted event types are mapped. `chat.delta` is streamed by Swarm and is not persisted, so
this bridge never claims token streaming; it observes the session log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from avatar.domain.limits import MAX_CHIP_DETAIL_CHARS, MAX_DETAIL_CHARS, MAX_SPEECH_CHARS

ADAPTER = "jiuwenswarm"


@dataclass(frozen=True)
class PresenceIntent:
    state: str
    fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SwarmStep:
    intents: list[PresenceIntent] = field(default_factory=list)
    terminal: str | None = None  # completed | error | cancelled | None
    question: bool = False  # the session is waiting on a human in Swarm


def _chip_id(prefix: str, raw: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in "._:-") else "-" for ch in f"{prefix}_{raw}")[:64]
    return cleaned if cleaned and cleaned[0].isalnum() else f"{prefix}_item"


def _chip(cid: str, kind: str, label: str, status: str, detail: str | None = None) -> dict[str, Any]:
    chip: dict[str, Any] = {"id": cid, "kind": kind, "label": (label or kind)[:80], "status": status}
    if detail:
        chip["detail"] = detail[:MAX_CHIP_DETAIL_CHARS]
    return chip


def _source(event: str) -> dict[str, str]:
    return {"adapter": ADAPTER, "event": event[:40]}


def _detail(text: str) -> str:
    return text[:MAX_DETAIL_CHARS]


def _status_from_swarm(value: Any, default: str = "running") -> str:
    text = str(value or "").lower()
    if any(word in text for word in ("fail", "error", "cancel", "abort")):
        return "failed"
    if any(word in text for word in ("done", "complete", "success", "finish", "closed")):
        return "done"
    if any(word in text for word in ("wait", "pending", "paused", "approval", "input")):
        return "waiting"
    if any(word in text for word in ("skip", "declin", "reject")):
        return "skipped"
    return default


def _tool_call_info(record: dict[str, Any]) -> tuple[str, str]:
    tool_call = record.get("tool_call")
    if not isinstance(tool_call, dict):
        extra = record.get("extra")
        if isinstance(extra, dict):
            calls = extra.get("tool_calls")
            if isinstance(calls, list) and calls and isinstance(calls[0], dict):
                tool_call = calls[0]
    name = ""
    call_id = ""
    if isinstance(tool_call, dict):
        name = str(tool_call.get("name") or tool_call.get("tool_name") or "")
        call_id = str(tool_call.get("id") or tool_call.get("tool_call_id") or "")
    if not name:
        name = str(record.get("tool_name") or record.get("name") or "tool")
    if not call_id:
        call_id = str(record.get("tool_call_id") or record.get("request_id") or name)
    return name[:80] or "tool", call_id


def _tool_failed(record: dict[str, Any]) -> bool:
    result = record.get("result")
    if isinstance(result, dict):
        if result.get("success") is False or result.get("is_error") is True:
            return True
        if result.get("error") not in (None, "", False):
            return True
        status = str(result.get("status") or "").lower()
        if status in {"error", "failed", "failure"}:
            return True
    for key in ("rendered_result", "content"):
        value = record.get(key)
        if isinstance(value, str):
            stripped = value.lstrip().lower()
            if (
                stripped.startswith("error:")
                or stripped.startswith("[error]")
                or stripped.startswith("error [")
            ):
                return True
    return False


def _record_text(record: dict[str, Any]) -> str:
    for key in ("content", "text"):
        value = record.get(key)
        if isinstance(value, str):
            return value
    return ""


def translate_record(record: Any) -> SwarmStep:
    """Map one persisted record. Unknown/malformed records yield an empty step (ignored)."""

    if not isinstance(record, dict):
        return SwarmStep()
    event = str(record.get("event_type") or record.get("type") or "")
    if not event:
        return SwarmStep()

    if event in {"chat.llm_call_start", "chat.llm_call_end"}:
        detail = "Model call in progress." if event.endswith("start") else "Model call finished."
        return SwarmStep([PresenceIntent("thinking", {"detail": _detail(detail), "source": _source(event)})])

    if event == "chat.tool_call":
        name, call_id = _tool_call_info(record)
        cid = _chip_id("tool", call_id)
        return SwarmStep(
            [
                PresenceIntent(
                    "working",
                    {
                        "detail": _detail(f"Running {name}."),
                        "chips": [_chip(cid, "tool", name, "running")],
                        "source": _source(event),
                    },
                )
            ]
        )

    if event == "chat.tool_result":
        name, call_id = _tool_call_info(record)
        cid = _chip_id("tool", call_id)
        ok = not _tool_failed(record)
        fields: dict[str, Any] = {
            "detail": _detail(f"{name} finished." if ok else f"{name} returned an error."),
            "chips": [_chip(cid, "tool", name, "done" if ok else "failed")],
            "source": _source(event),
        }
        if ok:
            fields["reaction"] = {"name": "nod"}
        return SwarmStep([PresenceIntent("working", fields)])

    if event == "chat.ask_user_question":
        kind = str(record.get("kind") or "").lower()
        plan_kind = str(record.get("plan_approval_kind") or "").strip()
        approval = kind == "confirm" or bool(plan_kind)
        tool_label = str(record.get("tool_name") or ("plan approval" if plan_kind else "question"))[:80]
        raw_id = str(record.get("interrupt_id") or record.get("request_id") or tool_label)
        if approval:
            cid = _chip_id("approval", raw_id)
            chip = _chip(cid, "approval", tool_label, "waiting")
            state = "waiting_for_approval"
        else:
            cid = _chip_id("input", raw_id)
            chip = _chip(cid, "input", tool_label, "waiting")
            state = "waiting_for_input"
        return SwarmStep(
            [
                PresenceIntent(
                    state,
                    {
                        "detail": _detail(
                            "JiuwenSwarm is waiting for a decision in its own interface. Avatar never answers for you."
                        ),
                        "chips": [chip],
                        "source": _source(event),
                    },
                )
            ],
            question=True,
        )

    if event in {"chat.subtask_update", "chat.subagent_activity"}:
        subagent_id = str(record.get("subagent_id") or record.get("task_id") or "subagent")
        label = str(
            record.get("display_name")
            or record.get("subagent_type")
            or record.get("subagent_id")
            or "subagent"
        )[:80]
        raw_status = record.get("status") or record.get("lifecycle") or record.get("task_status")
        if event == "chat.subagent_activity":
            # Activity records can be very frequent; collapse them onto one stable chip.
            status = "running"
            label = label if label != "subagent" else "subagent activity"
        else:
            status = _status_from_swarm(raw_status)
            if str(raw_status or "").lower() in {"cancelled", "canceled", "aborted"}:
                status = "skipped"
        cid = _chip_id("team", subagent_id)
        detail = f"Subagent: {label} ({status})." if event == "chat.subtask_update" else "Subagent activity."
        return SwarmStep(
            [
                PresenceIntent(
                    "working",
                    {
                        "detail": _detail(detail),
                        "chips": [_chip(cid, "team", label, status)],
                        "source": _source(event),
                    },
                )
            ]
        )

    if event in {"team.task", "team.message"}:
        raw_id = str(record.get("task_id") or record.get("id") or "team")
        label = str(record.get("title") or record.get("task_title") or event.split(".")[-1])[:80]
        status = _status_from_swarm(record.get("status"), default="running")
        cid = _chip_id("team", raw_id)
        return SwarmStep(
            [
                PresenceIntent(
                    "working",
                    {
                        "detail": _detail(f"JiuwenSwarm team update ({status})."),
                        "chips": [_chip(cid, "team", label, status)],
                        "source": _source(event),
                    },
                )
            ]
        )

    if event == "chat.final":
        text = _record_text(record).strip()
        if not text:
            return SwarmStep()
        speech: dict[str, Any] = {"text": text[:MAX_SPEECH_CHARS], "mode": "final"}
        return SwarmStep(
            [
                PresenceIntent(
                    "speaking",
                    {"speech": speech, "source": _source(event)},
                )
            ]
        )

    if event == "chat.request_completed":
        status = str(record.get("status") or "").lower()
        if status in {"success", "succeeded", "completed", "ok"}:
            return SwarmStep(
                [
                    PresenceIntent(
                        "done",
                        {
                            "detail": "JiuwenSwarm completed the turn.",
                            "reaction": {"name": "wave"},
                            "source": _source(event),
                        },
                    )
                ],
                terminal="completed",
            )
        if status in {"cancelled", "canceled", "aborted", "interrupted"}:
            return SwarmStep(
                [
                    PresenceIntent(
                        "cancelled",
                        {
                            "detail": "The JiuwenSwarm turn was stopped before completion.",
                            "source": _source(event),
                        },
                    )
                ],
                terminal="cancelled",
            )
        if status in {"error", "failed", "failure", "timeout"}:
            return SwarmStep(
                [
                    PresenceIntent(
                        "failed",
                        {
                            "detail": "JiuwenSwarm reported an error. Check the session in Swarm for details.",
                            "source": _source(event),
                        },
                    )
                ],
                terminal="error",
            )
        return SwarmStep()

    if event in {"chat.error", "team.error", "execution.error"}:
        return SwarmStep(
            [
                PresenceIntent(
                    "failed",
                    {
                        "detail": _detail(
                            "JiuwenSwarm reported an error. Check the session in Swarm for details."
                        ),
                        "source": _source(event),
                    },
                )
            ],
            terminal="error",
        )

    return SwarmStep()
