"""Local-first settings. No secrets are stored or exposed here."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from avatar.domain.errors import ValidationError
from avatar.domain.limits import CANONICAL_HOST, DEFAULT_PORT


def _default_home() -> Path:
    raw = os.environ.get("AVATAR_HOME")
    return Path(raw).expanduser() if raw else Path.home() / ".avatar"


def parse_embed_origins(raw: str | os.PathLike[str] | None) -> tuple[str, ...]:
    """Parse an exact comma-separated origin allowlist; paths and wildcards are rejected."""

    if not raw:
        return ()
    origins: list[str] = []
    for item in str(raw).split(","):
        value = item.strip().lower()
        if not value:
            continue
        if value == "null" or "*" in value:
            raise ValidationError("AVATAR_EMBED_ORIGINS entries must be exact origins.")
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValidationError("AVATAR_EMBED_ORIGINS entries must be http(s) origins.")
        if parts.path not in {"", "/"} or parts.query or parts.fragment or parts.username or parts.password:
            raise ValidationError(
                "AVATAR_EMBED_ORIGINS entries must not include paths, queries, or credentials."
            )
        origin = f"{parts.scheme}://{parts.hostname}"
        if parts.port is not None:
            origin = f"{origin}:{parts.port}"
        if origin not in origins:
            origins.append(origin)
    return tuple(origins)


def _parse_port(raw: str | int | None) -> int:
    if raw is None or raw == "":
        return DEFAULT_PORT
    try:
        port = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Port must be an integer between 1 and 65535.") from exc
    if not 1 <= port <= 65535:
        raise ValidationError("Port must be an integer between 1 and 65535.")
    return port


@dataclass(frozen=True)
class Settings:
    """Per-process Avatar configuration."""

    home: Path = field(default_factory=_default_home)
    port: int = field(default_factory=lambda: _parse_port(os.environ.get("AVATAR_PORT")))
    embed_origins: tuple[str, ...] = field(
        default_factory=lambda: parse_embed_origins(os.environ.get("AVATAR_EMBED_ORIGINS"))
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "home", Path(self.home).expanduser())
        _parse_port(self.port)

    @property
    def canonical_origin(self) -> str:
        return f"http://{CANONICAL_HOST}:{self.port}"

    @property
    def runs_dir(self) -> Path:
        return self.home / "runs"

    @property
    def outbox_dir(self) -> Path:
        return self.home / "outbox"

    @property
    def lock_path(self) -> Path:
        return self.home / ".lock"

    @property
    def allowed_origins(self) -> frozenset[str]:
        return frozenset({self.canonical_origin, *self.embed_origins})
