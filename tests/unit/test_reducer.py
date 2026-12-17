from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from avatar.domain.errors import ReducerError
from avatar.domain.model import AvatarSnapshot, Speech
from avatar.domain.reducer import apply_if_current, apply_message, reduce_messages

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "golden"


def load_golden(name: str) -> dict[str, Any]:
    return json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))


def msg(seq: int, msg_type: str = "presence", **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "protocol": "avatar.presence",
        "version": 1,
        "type": msg_type,
        "id": f"msg_{seq:03d}",
        "run_id": "fixture-test",
        "seq": seq,
        "ts": f"2026-12-17T10:00:{seq:02d}.000Z",
    }
    if msg_type == "presence":
        base.setdefault("state", "working")
    base.update(fields)
    return base


@pytest.mark.parametrize(
    "name",
    ["approval_flow", "ask_cancel", "failure_bye", "speech_moods_reactions", "chips", "untrusted_text"],
)
def test_golden_fixtures(name: str) -> None:
    fixture = load_golden(name)
    snapshot = reduce_messages(fixture["messages"])
    assert snapshot.to_dict() == fixture["expected"]


def test_snapshot_round_trip() -> None:
    fixture = load_golden("approval_flow")
    snapshot = reduce_messages(fixture["messages"])
    assert AvatarSnapshot.from_dict(snapshot.to_dict()).to_dict() == snapshot.to_dict()


def test_approval_flow_never_editorializes_waiting_or_rejection() -> None:
    snapshot = reduce_messages(load_golden("approval_flow")["messages"])
    assert snapshot.state == "done"
    assert snapshot.closed is True
    assert snapshot.bye_reason == "completed"
    assert [r["name"] for r in snapshot.reactions] == ["nod", "nod", "wave"]
    assert snapshot.speech is not None and snapshot.speech.final is True
    assert snapshot.chips[0].id == "tool_lookup"


def test_reduce_is_pure() -> None:
    messages = load_golden("approval_flow")["messages"]
    original = AvatarSnapshot()
    result = apply_message(original, messages[0])
    assert original.seq == -1 and original.state == "idle"
    assert result.seq == 0 and result.state == "idle"


def test_apply_if_current_ignores_duplicate_and_stale() -> None:
    messages = load_golden("approval_flow")["messages"]
    snapshot = AvatarSnapshot()
    first, applied = apply_if_current(snapshot, messages[0])
    assert applied is True
    again, applied = apply_if_current(first, messages[0])
    assert applied is False and again is first
    second, applied = apply_if_current(first, messages[1])
    assert applied is True
    stale, applied = apply_if_current(second, messages[0])
    assert applied is False and stale is second
    conflict = dict(messages[1])
    conflict["id"] = "msg_other"
    with pytest.raises(ReducerError) as excinfo:
        apply_if_current(second, conflict)
    assert excinfo.value.code == "seq_conflict"
    gap = dict(messages[4])
    with pytest.raises(ReducerError) as excinfo2:
        apply_if_current(second, gap)
    assert excinfo2.value.code == "sequence_gap"


def test_reducer_rejects_wrong_next_sequence_and_unknown_type() -> None:
    with pytest.raises(ReducerError):
        apply_message(AvatarSnapshot(), msg(1))
    bad = msg(0)
    bad["type"] = "hello"
    with pytest.raises(ReducerError):
        apply_message(AvatarSnapshot(), bad)


def test_speech_modes() -> None:
    snapshot = AvatarSnapshot()
    snapshot = apply_message(snapshot, msg(0, speech={"text": "Hello", "mode": "replace", "lang": "en"}))
    assert snapshot.speech == Speech(text="Hello", lang="en", final=False)
    snapshot = apply_message(snapshot, msg(1, speech={"text": ", world", "mode": "append", "lang": "fr"}))
    assert snapshot.speech == Speech(text="Hello, world", lang="en", final=False)
    snapshot = apply_message(snapshot, msg(2, speech={"text": "", "mode": "final"}))
    assert snapshot.speech == Speech(text="Hello, world", lang="en", final=True)
    snapshot = apply_message(snapshot, msg(3, speech={"text": "Again", "mode": "replace"}))
    assert snapshot.speech == Speech(text="Again", lang=None, final=False)
    snapshot = apply_message(snapshot, msg(4, speech=None))
    assert snapshot.speech is None
    snapshot = apply_message(snapshot, msg(5, speech={"text": "", "mode": "final"}))
    assert snapshot.speech is None
    snapshot = apply_message(snapshot, msg(6, speech={"text": "", "mode": "final"}))
    assert snapshot.speech is None
    snapshot = apply_message(snapshot, msg(7, speech={"text": "Fresh", "mode": "final"}))
    assert snapshot.speech == Speech(text="Fresh", lang=None, final=True)


def test_speech_append_keeps_head_and_respects_post_clear_final() -> None:
    snapshot = apply_message(AvatarSnapshot(), msg(0, speech={"text": "a" * 1998, "mode": "replace"}))
    snapshot = apply_message(snapshot, msg(1, speech={"text": "bcdef", "mode": "append"}))
    assert snapshot.speech is not None
    assert snapshot.speech.text == "a" * 1998 + "bc"
    snapshot = apply_message(snapshot, msg(2, speech={"text": "!", "mode": "final"}))
    assert snapshot.speech is not None and snapshot.speech.final is True
    # `final` with non-empty text replaces the text; a later append preserves the final flag.
    snapshot = apply_message(snapshot, msg(3, speech={"text": " more", "mode": "append"}))
    assert snapshot.speech is not None and snapshot.speech.text == "! more"
    assert snapshot.speech.final is True


def test_moods_replace_or_clear() -> None:
    snapshot = apply_message(AvatarSnapshot(), msg(0, mood=["calm"]))
    assert snapshot.mood == ["calm"]
    snapshot = apply_message(snapshot, msg(1))
    assert snapshot.mood == ["calm"]
    snapshot = apply_message(snapshot, msg(2, mood=[]))
    assert snapshot.mood == []


def test_chips_upsert_remove_move_and_trim() -> None:
    snapshot = AvatarSnapshot()
    snapshot = apply_message(
        snapshot, msg(0, chips=[{"id": "a", "kind": "tool", "label": "A", "status": "running"}])
    )
    snapshot = apply_message(
        snapshot, msg(1, chips=[{"id": "b", "kind": "tool", "label": "B", "status": "done"}])
    )
    snapshot = apply_message(
        snapshot, msg(2, chips=[{"id": "a", "kind": "tool", "label": "A", "status": "done"}])
    )
    assert [c.id for c in snapshot.chips] == ["b", "a"]
    snapshot = apply_message(
        snapshot,
        msg(3, chips_remove=["a"], chips=[{"id": "b", "kind": "tool", "label": "B2", "status": "failed"}]),
    )
    assert [(c.id, c.label, c.status) for c in snapshot.chips] == [("b", "B2", "failed")]
    for i in range(25):
        snapshot = apply_message(
            snapshot,
            msg(4 + i, chips=[{"id": f"c{i}", "kind": "step", "label": f"C{i}", "status": "done"}]),
        )
    assert len(snapshot.chips) == 20
    assert [c.id for c in snapshot.chips] == [f"c{i}" for i in range(5, 25)]


def test_reaction_records_and_latest() -> None:
    snapshot = AvatarSnapshot()
    snapshot = apply_message(snapshot, msg(0, reaction={"name": "nod"}))
    snapshot = apply_message(snapshot, msg(1, reaction={"name": "wave"}))
    assert snapshot.reaction is not None and snapshot.reaction.name == "wave" and snapshot.reaction.seq == 1
    assert [r["name"] for r in snapshot.reactions] == ["nod", "wave"]
    assert snapshot.reactions[1] == {"seq": 1, "ts": "2026-12-17T10:00:01.000Z", "name": "wave"}


def test_bye_is_counted_and_keeps_state() -> None:
    snapshot = reduce_messages(
        [
            msg(0, state="done"),
            msg(1, "bye", reason="completed"),
        ]
    )
    assert snapshot.state == "done" and snapshot.closed is True and snapshot.messages == 2
    assert snapshot.seq == 1 and snapshot.last_message_id == "msg_001"


def test_untrusted_text_stays_literal() -> None:
    fixture = load_golden("untrusted_text")
    snapshot = reduce_messages(fixture["messages"])
    assert snapshot.run_title == "<img src=x onerror=alert(1)>"
    assert snapshot.chips[0].label == "<img src=x onerror=alert(2)>"
    assert snapshot.detail is None
    assert snapshot.speech is not None and "</script>" in snapshot.speech.text


@given(
    st.lists(
        st.sampled_from(["idle", "thinking", "working", "done", "failed", "cancelled"]),
        min_size=1,
        max_size=30,
    )
)
def test_property_sequence_always_reduces(states: list[str]) -> None:
    messages = [msg(i, state=state) for i, state in enumerate(states)]
    snapshot = reduce_messages(messages)
    assert snapshot.seq == len(states) - 1
    assert snapshot.messages == len(states)
    assert snapshot.state == states[-1]
