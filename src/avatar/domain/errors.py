"""Typed errors for the domain, archive, hub, and interfaces."""

from __future__ import annotations

from typing import Any


class AvatarError(Exception):
    """Base error with a stable machine code and HTTP status."""

    status_code = 400
    default_code = "avatar_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        if status_code is not None:
            self.status_code = status_code
        self.details: Any = details if details is not None else {}


class ValidationError(AvatarError):
    status_code = 422
    default_code = "validation_error"


class BadRequestError(AvatarError):
    status_code = 400
    default_code = "bad_request"


class BodyTooLargeError(AvatarError):
    status_code = 413
    default_code = "body_too_large"


class UnsupportedEncodingError(AvatarError):
    status_code = 415
    default_code = "unsupported_content_encoding"


class ForbiddenError(AvatarError):
    status_code = 403
    default_code = "forbidden"


class RunNotFoundError(AvatarError):
    status_code = 404
    default_code = "run_not_found"


class NotFoundError(AvatarError):
    status_code = 404
    default_code = "not_found"


class SeqConflictError(AvatarError):
    status_code = 409
    default_code = "seq_conflict"


class IdConflictError(AvatarError):
    status_code = 409
    default_code = "id_conflict"


class RunClosedError(AvatarError):
    status_code = 423
    default_code = "run_closed"


class RunFullError(AvatarError):
    status_code = 429
    default_code = "run_full"


class TooManySubscribersError(AvatarError):
    status_code = 429
    default_code = "too_many_subscribers"


class ArchiveFullError(AvatarError):
    status_code = 507
    default_code = "archive_full"


class ReducerError(AvatarError):
    status_code = 409
    default_code = "reducer_error"


class ArchiveError(AvatarError):
    status_code = 500
    default_code = "archive_error"


class HomeLockedError(AvatarError):
    status_code = 409
    default_code = "home_locked"


class ProtocolError(AvatarError):
    status_code = 422
    default_code = "protocol_error"
