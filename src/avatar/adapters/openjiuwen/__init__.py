"""openJiuwen adapter. Importing this package does not import openjiuwen until a rail is used."""

from __future__ import annotations

from typing import Any

from avatar.domain.limits import CHIP_ID_PATTERN

__all__ = ["chip_id_for", "tool_name_from_arguments"]


def chip_id_for(prefix: str, call_id: str) -> str:
    """Build a protocol-valid chip id from a tool call id."""

    raw = f"{prefix}_{call_id}"
    cleaned = "".join(ch if (ch.isalnum() or ch in "._:-") else "-" for ch in raw)
    cleaned = cleaned[:64]
    if not cleaned or not CHIP_ID_PATTERN.match(cleaned):
        cleaned = f"{prefix}_call"
    return cleaned


def tool_name_from_arguments(arguments: Any) -> str:
    """Read a tool name from a tool call object/dict without echoing arguments."""

    name = arguments.get("name") if isinstance(arguments, dict) else getattr(arguments, "name", None)
    return str(name)[:80] if name else "tool"
