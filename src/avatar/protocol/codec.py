"""Strict JSON parsing and Avatar Presence Protocol v1 validation."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from avatar.domain.errors import ValidationError
from avatar.domain.limits import (
    MAX_BODY_BYTES,
    MAX_JSON_DEPTH,
    TS_PATTERN,
    contains_banned_char,
    contains_surrogate,
)
from avatar.domain.states import MessageType

SCHEMA_PATH = "avatar-presence-v1.schema.json"
_TIMESTAMP_RE = re.compile(TS_PATTERN)


class _DuplicateKeyError(ValueError):
    pass


class _NonFiniteError(ValueError):
    pass


def get_schema() -> dict[str, Any]:
    """Load the packaged JSON Schema as a Python object."""

    text = resources.files("avatar.protocol").joinpath(SCHEMA_PATH).read_text(encoding="utf-8")
    schema: dict[str, Any] = json.loads(text)
    return schema


_VALIDATOR = Draft202012Validator(get_schema())


def new_message_id(prefix: str = "msg") -> str:
    """Generate an opaque id that satisfies the protocol pattern."""

    return f"{prefix}_{uuid.uuid4().hex}"


def now_ts() -> str:
    """Return the current UTC timestamp in the protocol's RFC 3339 form."""

    now = datetime.now(UTC)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def canonical_json(value: Any) -> str:
    """Stable compact JSON used for archive lines and idempotency comparison."""

    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def make_message(
    msg_type: str,
    run_id: str,
    *,
    seq: int | None = None,
    msg_id: str | None = None,
    ts: str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Build an envelope; callers add type-specific fields and validation happens at the boundary."""

    message: dict[str, Any] = {
        "protocol": "avatar.presence",
        "version": 1,
        "type": msg_type,
        "id": msg_id or new_message_id("srv" if msg_type in {"hello", "pong", "error"} else "msg"),
        "run_id": run_id,
    }
    if seq is not None:
        message["seq"] = seq
    message["ts"] = ts or now_ts()
    message.update(fields)
    return message


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(key)
        result[key] = value
    return result


def _reject_constant(token: str) -> Any:
    raise _NonFiniteError(token)


def _check_depth(value: Any, depth: int = 0, path: str = "/") -> None:
    if isinstance(value, str):
        _check_string(value, path)
        return
    if isinstance(value, dict):
        next_depth = depth + 1
        if next_depth > MAX_JSON_DEPTH:
            raise ValidationError(
                "JSON nesting is too deep.",
                details=[{"path": path, "code": "max_depth"}],
            )
        for key, item in value.items():
            _check_string(str(key), path)
            _check_depth(item, next_depth, path.rstrip("/") + "/" + str(key))
    elif isinstance(value, list):
        next_depth = depth + 1
        if next_depth > MAX_JSON_DEPTH:
            raise ValidationError(
                "JSON nesting is too deep.",
                details=[{"path": path, "code": "max_depth"}],
            )
        for index, item in enumerate(value):
            _check_depth(item, next_depth, f"{path.rstrip('/')}/{index}")


def _check_string(value: str, path: str) -> None:
    if contains_surrogate(value):
        raise ValidationError(
            "String contains a lone surrogate.",
            details=[{"path": path, "code": "lone_surrogate"}],
        )
    if contains_banned_char(value):
        raise ValidationError(
            "String contains a disallowed control or bidi character.",
            details=[{"path": path, "code": "banned_character"}],
        )


def parse_json_strict(raw: bytes) -> Any:
    """Parse untrusted JSON bytes with duplicate-key, non-finite, depth and character checks."""

    if len(raw) > MAX_BODY_BYTES:
        raise ValidationError(
            "Message is too large.",
            code="body_too_large",
            status_code=413,
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError(
            "Body must be valid UTF-8.",
            details=[{"path": "/", "code": "utf8"}],
        ) from exc
    try:
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except _DuplicateKeyError as exc:
        raise ValidationError(
            "JSON object contains a duplicate key.",
            details=[{"path": "/", "code": "duplicate_key"}],
        ) from exc
    except _NonFiniteError as exc:
        raise ValidationError(
            "JSON numbers must be finite.",
            details=[{"path": "/", "code": "non_finite_number"}],
        ) from exc
    except RecursionError as exc:
        raise ValidationError(
            "JSON nesting is too deep.",
            details=[{"path": "/", "code": "max_depth"}],
        ) from exc
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValidationError(
            "Body is not valid JSON.",
            details=[{"path": "/", "code": "invalid_json"}],
        ) from exc
    _check_depth(value)
    return value


def _error_path(parts: Any) -> str:
    segments = [str(part) for part in parts]
    return "/" + "/".join(segments) if segments else "/"


def _validate_timestamp(value: str, path: str = "/ts") -> None:
    if not _TIMESTAMP_RE.match(value):
        raise ValidationError(
            "Message failed validation.",
            details=[{"path": path, "code": "format"}],
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(
            "Message failed validation.",
            details=[{"path": path, "code": "format"}],
        ) from exc
    if parsed.tzinfo is None:
        raise ValidationError(
            "Message failed validation.",
            details=[{"path": path, "code": "format"}],
        )


def validate_message(message: Any) -> dict[str, Any]:
    """Validate a full protocol message and return it; details never echo submitted values."""

    if not isinstance(message, dict):
        raise ValidationError(
            "Message must be a JSON object.",
            details=[{"path": "/", "code": "type"}],
        )
    _check_depth(message)
    error = best_match(_VALIDATOR.iter_errors(message))
    if error is not None:
        # oneOf wraps branch errors; prefer the first leaf error when it is more specific.
        leaf = error
        if error.validator == "oneOf" and error.context:
            leaf = best_match(error.context)
        raise ValidationError(
            "Message failed validation.",
            details=[{"path": _error_path(leaf.absolute_path), "code": leaf.validator}],
        )
    if isinstance(message.get("ts"), str):
        _validate_timestamp(message["ts"])
    return message


def validate_publisher_message(message: Any) -> dict[str, Any]:
    """Validate a message sent to the ingest endpoint (presence or bye only)."""

    validated = validate_message(message)
    if validated.get("type") not in {MessageType.PRESENCE.value, MessageType.BYE.value}:
        raise ValidationError(
            "Ingest accepts only presence or bye messages.",
            details=[{"path": "/type", "code": "enum"}],
        )
    return validated
