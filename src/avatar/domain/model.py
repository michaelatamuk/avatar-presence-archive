"""Value objects for the reduced presence snapshot."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Speech:
    text: str
    lang: str | None = None
    final: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "lang": self.lang, "final": self.final}


@dataclass(slots=True)
class Chip:
    id: str
    kind: str
    label: str
    status: str
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "status": self.status,
            "detail": self.detail,
        }


@dataclass(slots=True)
class LatestReaction:
    name: str
    seq: int

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "seq": self.seq}


@dataclass(slots=True)
class AvatarSnapshot:
    """Deterministic projection of an ordered run of protocol messages."""

    state: str = "idle"
    seq: int = -1
    last_message_id: str | None = None
    mood: list[str] = field(default_factory=list)
    speech: Speech | None = None
    chips: list[Chip] = field(default_factory=list)
    detail: str | None = None
    run_title: str | None = None
    reaction: LatestReaction | None = None
    reactions: list[dict[str, Any]] = field(default_factory=list)
    source: dict[str, Any] | None = None
    closed: bool = False
    bye_reason: str | None = None
    messages: int = 0
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "seq": self.seq,
            "last_message_id": self.last_message_id,
            "mood": list(self.mood),
            "speech": self.speech.to_dict() if self.speech else None,
            "chips": [chip.to_dict() for chip in self.chips],
            "detail": self.detail,
            "run_title": self.run_title,
            "reaction": self.reaction.to_dict() if self.reaction else None,
            "reactions": [dict(item) for item in self.reactions],
            "source": dict(self.source) if self.source else None,
            "closed": self.closed,
            "bye_reason": self.bye_reason,
            "messages": self.messages,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AvatarSnapshot:
        speech_data = data.get("speech")
        speech = (
            Speech(
                text=str(speech_data.get("text", "")),
                lang=speech_data.get("lang"),
                final=bool(speech_data.get("final", False)),
            )
            if isinstance(speech_data, dict)
            else None
        )
        reaction_data = data.get("reaction")
        reaction = (
            LatestReaction(name=str(reaction_data.get("name", "")), seq=int(reaction_data.get("seq", -1)))
            if isinstance(reaction_data, dict)
            else None
        )
        chips = [
            Chip(
                id=str(item.get("id", "")),
                kind=str(item.get("kind", "")),
                label=str(item.get("label", "")),
                status=str(item.get("status", "")),
                detail=item.get("detail") if isinstance(item.get("detail"), str) else None,
            )
            for item in data.get("chips", [])
            if isinstance(item, dict)
        ]
        return cls(
            state=str(data.get("state", "idle")),
            seq=int(data.get("seq", -1)),
            last_message_id=data.get("last_message_id"),
            mood=[str(item) for item in data.get("mood", [])],
            speech=speech,
            chips=chips,
            detail=data.get("detail"),
            run_title=data.get("run_title"),
            reaction=reaction,
            reactions=[dict(item) for item in data.get("reactions", []) if isinstance(item, dict)],
            source=dict(data["source"]) if isinstance(data.get("source"), dict) else None,
            closed=bool(data.get("closed", False)),
            bye_reason=data.get("bye_reason"),
            messages=int(data.get("messages", 0)),
            updated_at=data.get("updated_at"),
        )
