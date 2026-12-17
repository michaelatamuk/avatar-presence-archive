"""Avatar Presence Protocol v1 codec and JSON Schema."""

from __future__ import annotations

from avatar.protocol.codec import (
    SCHEMA_PATH,
    canonical_json,
    get_schema,
    make_message,
    new_message_id,
    now_ts,
    parse_json_strict,
    validate_message,
    validate_publisher_message,
)

__all__ = [
    "SCHEMA_PATH",
    "canonical_json",
    "get_schema",
    "make_message",
    "new_message_id",
    "now_ts",
    "parse_json_strict",
    "validate_message",
    "validate_publisher_message",
]
