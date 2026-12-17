"""Presence vocabulary: states, moods, reactions, chip kinds/statuses, message types."""

from __future__ import annotations

from enum import StrEnum


class PresenceState(StrEnum):
    IDLE = "idle"
    THINKING = "thinking"
    WORKING = "working"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    WAITING_FOR_INPUT = "waiting_for_input"
    SPEAKING = "speaking"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


STATES: tuple[str, ...] = tuple(state.value for state in PresenceState)
TERMINAL_STATES: frozenset[str] = frozenset(
    {PresenceState.DONE.value, PresenceState.FAILED.value, PresenceState.CANCELLED.value}
)
WAITING_STATES: frozenset[str] = frozenset(
    {PresenceState.WAITING_FOR_APPROVAL.value, PresenceState.WAITING_FOR_INPUT.value}
)

STATE_LABELS: dict[str, str] = {
    "idle": "Idle",
    "thinking": "Thinking",
    "working": "Working",
    "waiting_for_approval": "Waiting for your approval",
    "waiting_for_input": "Needs your answer",
    "speaking": "Speaking",
    "done": "Done",
    "failed": "Failed",
    "cancelled": "Cancelled",
}


class Mood(StrEnum):
    CALM = "calm"
    FOCUSED = "focused"
    CURIOUS = "curious"
    CONCERNED = "concerned"
    PLEASED = "pleased"
    PLAYFUL = "playful"


MOODS: tuple[str, ...] = tuple(mood.value for mood in Mood)


class ReactionName(StrEnum):
    NOD = "nod"
    WAVE = "wave"
    SHRUG = "shrug"
    CHEER = "cheer"
    CONCERN = "concern"


REACTIONS: tuple[str, ...] = tuple(reaction.value for reaction in ReactionName)


class ChipKind(StrEnum):
    TOOL = "tool"
    STEP = "step"
    APPROVAL = "approval"
    INPUT = "input"
    TEAM = "team"
    MODEL = "model"


CHIP_KINDS: tuple[str, ...] = tuple(kind.value for kind in ChipKind)


class ChipStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    WAITING = "waiting"
    SKIPPED = "skipped"


CHIP_STATUSES: tuple[str, ...] = tuple(status.value for status in ChipStatus)


class MessageType(StrEnum):
    PRESENCE = "presence"
    BYE = "bye"
    HELLO = "hello"
    PING = "ping"
    PONG = "pong"
    ERROR = "error"


MESSAGE_TYPES: tuple[str, ...] = tuple(kind.value for kind in MessageType)

PROVENANCE_PREFIXES: tuple[tuple[str, str], ...] = (
    ("fixture-", "fixture"),
    ("openjiuwen-scripted-auto-", "openjiuwen-scripted-auto"),
    ("openjiuwen-scripted-", "openjiuwen-scripted"),
    ("openjiuwen-live-", "openjiuwen-live"),
    ("swarm-", "jiuwenswarm"),
)


def provenance_for(run_id: str) -> str:
    """Derive the server-side provenance label from the run-id prefix."""

    for prefix, label in PROVENANCE_PREFIXES:
        if run_id.startswith(prefix):
            return label
    return "local"
