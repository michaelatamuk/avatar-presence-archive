"""Protocol constants and limits shared by the reducer, codec, server, and tests."""

from __future__ import annotations

import re

RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MESSAGE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")
CHIP_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,39}$")
CLIENT_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,31}$")
NONCE_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{0,64}$")
LANG_PATTERN = re.compile(r"^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$")
TS_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$")
SSE_ID_PATTERN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]{0,63}):(-?\d+)$")

MAX_BODY_BYTES = 16 * 1024
MAX_JSON_DEPTH = 8
MAX_SPEECH_CHARS = 2000
MAX_DETAIL_CHARS = 280
MAX_CHIP_LABEL_CHARS = 80
MAX_CHIP_DETAIL_CHARS = 160
MAX_CHIP_ID_CHARS = 64
MAX_TITLE_CHARS = 120
MAX_REASON_CHARS = 80
MAX_MOODS = 4
MAX_CHIPS_PER_MESSAGE = 12
MAX_CHIPS_REMOVE = 20
MAX_CHIPS_RETAINED = 20
MAX_MESSAGES_PER_RUN = 1000
MAX_RUNS = 200
MAX_SUBSCRIBERS_PER_RUN = 16
SUBSCRIBER_QUEUE_SIZE = 100
MAX_WS_CLIENT_FRAME_BYTES = 16 * 1024
MAX_WS_SUBSCRIBERS_PER_RUN = MAX_SUBSCRIBERS_PER_RUN
EMIT_QUEUE_SIZE = 256
AFRESH_SECONDS = 20

DEFAULT_PORT = 8790
CANONICAL_HOST = "127.0.0.1"

# Characters rejected inside protocol strings: C0 controls except newline/tab, DEL, and bidi
# formatting controls that could visually reorder text around state labels.
_BANNED_CHAR_RANGES = (
    (0x0000, 0x0008),
    (0x000B, 0x000C),
    (0x000E, 0x001F),
    (0x007F, 0x007F),
    (0x061C, 0x061C),
    (0x200E, 0x200F),
    (0x202A, 0x202E),
    (0x2066, 0x2069),
)
_BANNED_CHARS = frozenset(chr(code) for start, end in _BANNED_CHAR_RANGES for code in range(start, end + 1))


def contains_banned_char(value: str) -> bool:
    """Return True when a string contains a banned control or bidi character."""

    return any(ch in _BANNED_CHARS for ch in value)


def contains_surrogate(value: str) -> bool:
    """Return True when a string contains a lone surrogate code point."""

    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in value)
