"""Pure, deterministic presence reducer (mirrored in TypeScript)."""

from __future__ import annotations

from typing import Any

from avatar.domain.errors import ReducerError
from avatar.domain.limits import MAX_CHIPS_RETAINED, MAX_SPEECH_CHARS
from avatar.domain.model import AvatarSnapshot, Chip, LatestReaction, Speech


def _as_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ReducerError(f"{name} must be an integer.")
    return value


def _apply_speech(current: Speech | None, update: Any) -> Speech | None:
    if update is None:
        return None
    if not isinstance(update, dict):
        raise ReducerError("speech must be an object or null.")
    mode = update.get("mode")
    text = update.get("text", "")
    if not isinstance(text, str):
        raise ReducerError("speech.text must be a string.")
    lang_value = update.get("lang")
    lang = lang_value if isinstance(lang_value, str) else None

    if mode == "replace":
        return Speech(text=text[:MAX_SPEECH_CHARS], lang=lang, final=False)

    if mode == "append":
        base = current if current is not None else Speech(text="", lang=None, final=False)
        combined = (base.text + text)[:MAX_SPEECH_CHARS]
        next_lang = base.lang if base.lang is not None else lang
        return Speech(text=combined, lang=next_lang, final=base.final)

    if mode == "final":
        if current is None:
            if not text:
                return None
            return Speech(text=text[:MAX_SPEECH_CHARS], lang=lang, final=True)
        next_text = text[:MAX_SPEECH_CHARS] if text else current.text
        return Speech(text=next_text, lang=lang if lang is not None else current.lang, final=True)

    raise ReducerError("Unknown speech mode.")


def _apply_chips(chips: list[Chip], remove_ids: list[Any], upserts: list[Any]) -> list[Chip]:
    remove_set = {str(item) for item in remove_ids}
    result = [chip for chip in chips if chip.id not in remove_set]
    for raw in upserts:
        if not isinstance(raw, dict):
            raise ReducerError("chip must be an object.")
        chip = Chip(
            id=str(raw["id"]),
            kind=str(raw["kind"]),
            label=str(raw["label"]),
            status=str(raw["status"]),
            detail=raw.get("detail") if isinstance(raw.get("detail"), str) else None,
        )
        result = [existing for existing in result if existing.id != chip.id]
        result.append(chip)
    if len(result) > MAX_CHIPS_RETAINED:
        result = result[-MAX_CHIPS_RETAINED:]
    return result


def apply_message(snapshot: AvatarSnapshot, message: dict[str, Any]) -> AvatarSnapshot:
    """Apply the next publisher message, returning a new snapshot (input is not mutated)."""

    msg_type = message.get("type")
    seq = _as_int(message.get("seq"), "seq")
    if seq != snapshot.seq + 1:
        raise ReducerError(
            "Message is not the next sequence number.",
            code="sequence_gap",
            details={"expected": snapshot.seq + 1, "received": seq},
        )
    ts = str(message.get("ts", ""))
    msg_id = str(message.get("id", ""))

    if msg_type == "bye":
        return AvatarSnapshot(
            state=snapshot.state,
            seq=seq,
            last_message_id=msg_id,
            mood=list(snapshot.mood),
            speech=snapshot.speech,
            chips=list(snapshot.chips),
            detail=snapshot.detail,
            run_title=snapshot.run_title,
            reaction=snapshot.reaction,
            reactions=[dict(item) for item in snapshot.reactions],
            source=dict(snapshot.source) if snapshot.source else None,
            closed=True,
            bye_reason=message.get("reason") if isinstance(message.get("reason"), str) else None,
            messages=snapshot.messages + 1,
            updated_at=ts,
        )

    if msg_type != "presence":
        raise ReducerError("Only presence and bye messages can be reduced.")

    state = str(message["state"])
    mood = list(snapshot.mood) if "mood" not in message else [str(item) for item in message["mood"]]
    speech = snapshot.speech if "speech" not in message else _apply_speech(snapshot.speech, message["speech"])
    chips = list(snapshot.chips)
    if "chips_remove" in message or "chips" in message:
        chips = _apply_chips(
            chips,
            list(message.get("chips_remove", [])),
            list(message.get("chips", [])),
        )
    detail = snapshot.detail
    if "detail" in message:
        detail = message["detail"] if isinstance(message["detail"], str) else None
    run_title = snapshot.run_title
    if isinstance(message.get("run_title"), str):
        run_title = message["run_title"]
    source = snapshot.source
    if isinstance(message.get("source"), dict):
        raw_source = message["source"]
        source = {
            "adapter": str(raw_source.get("adapter", "")),
            "event": raw_source.get("event") if isinstance(raw_source.get("event"), str) else None,
        }
    reaction = snapshot.reaction
    reactions = [dict(item) for item in snapshot.reactions]
    if isinstance(message.get("reaction"), dict):
        name = str(message["reaction"]["name"])
        reaction = LatestReaction(name=name, seq=seq)
        reactions.append({"seq": seq, "ts": ts, "name": name})

    return AvatarSnapshot(
        state=state,
        seq=seq,
        last_message_id=msg_id,
        mood=mood,
        speech=speech,
        chips=chips,
        detail=detail,
        run_title=run_title,
        reaction=reaction,
        reactions=reactions,
        source=source,
        closed=snapshot.closed,
        bye_reason=snapshot.bye_reason,
        messages=snapshot.messages + 1,
        updated_at=ts,
    )


def apply_if_current(snapshot: AvatarSnapshot, message: dict[str, Any]) -> tuple[AvatarSnapshot, bool]:
    """Subscriber-facing reducer: ignore stale/duplicate frames, reject conflicts and gaps."""

    msg_type = message.get("type")
    if msg_type not in {"presence", "bye"}:
        raise ReducerError("Only presence and bye messages can be reduced.")
    seq = _as_int(message.get("seq"), "seq")
    msg_id = str(message.get("id", ""))
    if seq <= snapshot.seq:
        if seq == snapshot.seq and msg_id == snapshot.last_message_id:
            return snapshot, False
        if seq < snapshot.seq:
            return snapshot, False
        raise ReducerError("A different message already occupies this sequence number.", code="seq_conflict")
    return apply_message(snapshot, message), True


def reduce_messages(messages: list[dict[str, Any]]) -> AvatarSnapshot:
    """Reduce a complete, ordered publisher message list from the initial snapshot."""

    snapshot = AvatarSnapshot()
    for message in messages:
        snapshot = apply_message(snapshot, message)
    return snapshot
