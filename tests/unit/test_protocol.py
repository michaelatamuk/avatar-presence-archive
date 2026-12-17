from __future__ import annotations

import copy
from typing import Any

import pytest

from avatar.domain.errors import ValidationError
from avatar.domain.limits import MAX_BODY_BYTES
from avatar.domain.states import MOODS, REACTIONS, STATES
from avatar.protocol.codec import (
    canonical_json,
    get_schema,
    make_message,
    parse_json_strict,
    validate_message,
    validate_publisher_message,
)


def presence(seq: int = 0, **fields: Any) -> dict[str, Any]:
    return make_message("presence", "run_test", seq=seq, state="thinking", **fields)


def test_schema_has_expected_version_and_vocabulary() -> None:
    schema = get_schema()
    assert schema["$schema"].endswith("2020-12/schema")
    state_enum = schema["$defs"]["state"]["enum"]
    assert state_enum == list(STATES)
    assert set(MOODS) <= set(schema["$defs"]["mood"]["items"]["enum"])
    assert set(REACTIONS) == set(schema["$defs"]["reaction"]["properties"]["name"]["enum"])
    assert "tired" not in schema["$defs"]["mood"]["items"]["enum"]


@pytest.mark.parametrize("msg_type", ["presence", "bye"])
def test_valid_publisher_messages(msg_type: str) -> None:
    if msg_type == "presence":
        message = presence(
            0,
            mood=["calm"],
            reaction={"name": "nod"},
            speech={"text": "hello", "mode": "replace", "lang": "en"},
            chips=[{"id": "c1", "kind": "tool", "label": "lookup", "status": "running"}],
            chips_remove=["old"],
            detail="working",
            run_title="A run",
            source={"adapter": "fixture", "event": "start"},
        )
    else:
        message = make_message("bye", "run_test", seq=0, reason="completed")
    assert validate_publisher_message(message) == message


def test_control_messages_validate() -> None:
    hello = make_message("hello", "run_test", server="0.1.0", last_seq=-1, closed=False)
    ping = make_message("ping", "run_test", nonce="abc")
    pong = make_message("pong", "run_test")
    error = make_message("error", "run_test", error={"code": "bad", "message": "Bad."})
    for message in (hello, ping, pong, error):
        assert validate_message(message) == message


def test_ingest_rejects_control_messages() -> None:
    hello = make_message("hello", "run_test", server="0.1.0", last_seq=-1, closed=False)
    with pytest.raises(ValidationError) as excinfo:
        validate_publisher_message(hello)
    assert excinfo.value.code == "validation_error"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(extra="no"),
        lambda m: m.update(state="tired"),
        lambda m: m.update(state="dancing"),
        lambda m: m.update(mood=["calm"] * 2),
        lambda m: m.update(mood=["calm", "calm"]),
        lambda m: m.update(mood=["angry"]),
        lambda m: m.update(reaction={"name": "dance"}),
        lambda m: m.update(reaction={"name": "nod", "extra": 1}),
        lambda m: m.update(speech={"text": "x" * 2001, "mode": "replace"}),
        lambda m: m.update(speech={"text": "x", "mode": "shout"}),
        lambda m: m.update(speech={"text": "x", "mode": "replace", "lang": "not a lang"}),
        lambda m: m.update(chips=[{"id": "c", "kind": "tool", "label": "", "status": "done"}]),
        lambda m: m.update(chips=[{"id": "c", "kind": "bogus", "label": "x", "status": "done"}]),
        lambda m: m.update(chips=[{"id": "bad id", "kind": "tool", "label": "x", "status": "done"}]),
        lambda m: m.update(chips=[{"id": "c", "kind": "tool", "label": "x", "status": "done", "extra": 1}]),
        lambda m: m.update(chips=[{"id": "c", "kind": "tool", "label": "x" * 81, "status": "done"}]),
        lambda m: m.update(chips_remove=[f"c{i}" for i in range(21)]),
        lambda m: m.update(detail="x" * 281),
        lambda m: m.update(run_title=""),
        lambda m: m.update(run_title="x" * 121),
        lambda m: m.update(source={"adapter": "Upper"}),
        lambda m: m.update(seq=-1),
        lambda m: m.update(seq="0"),
        lambda m: m.update(seq=True),
        lambda m: m.update(id="bad id with spaces"),
        lambda m: m.update(id="x" * 81),
        lambda m: m.update(id=""),
        lambda m: m.update(ts="2026-12-17 10:00:00"),
        lambda m: m.update(ts="2026-12-17T10:00:00"),
        lambda m: m.update(ts="2026-12-17T10:00:00+0200"),
        lambda m: m.update(run_id="../escape"),
        lambda m: m.update(run_id="a/b"),
        lambda m: m.update(protocol="other.protocol"),
        lambda m: m.update(version=2),
    ],
)
def test_presence_validation_rejects_bad_shapes(mutate: Any) -> None:
    message = presence(0)
    mutate(message)
    with pytest.raises(ValidationError) as excinfo:
        validate_publisher_message(message)
    assert excinfo.value.status_code == 422
    # Details name a path/code and never echo submitted values.
    assert "x" * 20 not in str(excinfo.value.details)


def test_speech_null_and_detail_null_are_valid() -> None:
    message = presence(0, speech=None, detail=None, mood=[])
    assert validate_publisher_message(message)["speech"] is None


def test_parse_json_strict_rejects_bad_input() -> None:
    with pytest.raises(ValidationError) as excinfo:
        parse_json_strict(b'{"a": 1, "a": 2}')
    assert excinfo.value.details[0]["code"] == "duplicate_key"

    bad_cases = [
        b'{"a": NaN}',
        b'{"a": Infinity}',
        b'{"a": -Infinity}',
        b"not json",
        b'{"a": "\\ud800"}',
        b'{"a": "\\u0000"}',
        b'{"a": "\\u202e"}',
        b'{"a": "\\u007f"}',
    ]
    for raw in bad_cases:
        with pytest.raises(ValidationError):
            parse_json_strict(raw)


def test_parse_json_depth_limit() -> None:
    ok = b'{"a":' * 7 + b"1" + b"}" * 7  # 7 object levels + scalar
    parse_json_strict(ok)
    too_deep = b'{"a":' * 9 + b"1" + b"}" * 9
    with pytest.raises(ValidationError) as excinfo:
        parse_json_strict(too_deep)
    assert "max_depth" in str(excinfo.value.details)


def test_parse_json_size_limit() -> None:
    raw = b'{"x":"' + b"a" * MAX_BODY_BYTES + b'"}'
    with pytest.raises(ValidationError) as excinfo:
        parse_json_strict(raw)
    assert excinfo.value.status_code == 413


def test_parse_json_allows_newlines_tabs_and_unicode() -> None:
    raw = '{"text":"line one\\nline two\\t— 安全 🚀"}'.encode()
    parsed = parse_json_strict(raw)
    assert parsed["text"].startswith("line one\nline two")


def test_canonical_json_is_stable() -> None:
    a = {"b": 1, "a": {"y": 2, "x": 3}}
    b = {"a": {"x": 3, "y": 2}, "b": 1}
    assert canonical_json(a) == canonical_json(b)
    assert canonical_json(a) == '{"a":{"x":3,"y":2},"b":1}'


def test_validate_does_not_mutate() -> None:
    message = presence(0)
    original = copy.deepcopy(message)
    validate_publisher_message(message)
    assert message == original
