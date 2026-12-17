"""Append-only JSONL archives, one file per run, under the Avatar home."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import stat
from pathlib import Path
from typing import Any

from filelock import FileLock, Timeout

from avatar.config import Settings
from avatar.domain.errors import ArchiveError, HomeLockedError, ValidationError
from avatar.domain.limits import MAX_MESSAGES_PER_RUN, MAX_RUNS, RUN_ID_PATTERN
from avatar.protocol.codec import canonical_json, parse_json_strict, validate_publisher_message

logger = logging.getLogger(__name__)


def validate_run_id(run_id: str) -> str:
    """Validate a run id and forbid separators or dot-only traversal attempts."""

    if not isinstance(run_id, str) or not RUN_ID_PATTERN.match(run_id) or ".." in run_id:
        raise ValidationError(
            "Invalid run id.",
            details=[{"path": "/run_id", "code": "pattern"}],
        )
    return run_id


def _best_effort_mode(path: Path, mode: int) -> None:
    # Windows ACLs are not POSIX modes; permissions are best-effort there.
    with contextlib.suppress(OSError):
        os.chmod(path, mode)


class Archive:
    """File-backed run store. All mutations are serialized by the caller's lock."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.home = settings.home
        self.runs_dir = settings.runs_dir

    def ensure_home(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        _best_effort_mode(self.home, stat.S_IRWXU)
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        _best_effort_mode(self.runs_dir, stat.S_IRWXU)

    def home_lock(self) -> FileLock:
        """Return a non-blocking single-owner lock for the home."""

        self.ensure_home()
        return FileLock(str(self.settings.lock_path), timeout=0)

    def acquire_home_lock(self) -> FileLock:
        lock = self.home_lock()
        try:
            lock.acquire(timeout=0)
        except Timeout as exc:
            raise HomeLockedError(
                "Another Avatar process owns this home.",
                details={"hint": "Stop the running Avatar server or use its HTTP API."},
            ) from exc
        return lock

    def run_path(self, run_id: str) -> Path:
        run_id = validate_run_id(run_id)
        candidate = self.runs_dir / f"{run_id}.jsonl"
        if candidate.is_symlink():
            raise ArchiveError("Refusing to access a symlinked run archive.", code="symlink_rejected")
        resolved_dir = self.runs_dir.resolve()
        resolved = candidate.resolve()
        if resolved.parent != resolved_dir:
            raise ArchiveError("Run path escapes the archive directory.", code="path_escape")
        return candidate

    def run_ids(self) -> list[str]:
        if not self.runs_dir.exists():
            return []
        ids: list[str] = []
        for path in sorted(self.runs_dir.glob("*.jsonl")):
            if path.is_symlink() or not path.is_file():
                continue
            stem = path.stem
            try:
                validate_run_id(stem)
            except ValidationError:
                logger.warning("Ignoring archive file with invalid name: %s", path.name)
                continue
            ids.append(stem)
        return ids

    def _read_file(self, path: Path, *, repair: bool) -> list[dict[str, Any]]:
        if path.is_symlink():
            raise ArchiveError("Refusing to read a symlinked run archive.", code="symlink_rejected")
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return []
        messages: list[dict[str, Any]] = []
        offset = 0
        lines = raw.splitlines(keepends=True)
        for line in lines:
            line_end = offset + len(line)
            stripped = line.rstrip(b"\r\n")
            if not stripped:
                offset = line_end
                continue
            bad = False
            try:
                parsed = parse_json_strict(stripped)
                message = validate_publisher_message(parsed)
            except ValidationError:
                bad = True
                message = None
            if bad or message is None:
                logger.warning(
                    "Archive %s has a corrupt record at byte %d; truncating tail.", path.name, offset
                )
                if repair:
                    with path.open("r+b") as handle:
                        handle.truncate(offset)
                    break
                continue
            if len(messages) >= MAX_MESSAGES_PER_RUN:
                logger.warning(
                    "Archive %s exceeds %d messages; ignoring extra records.", path.name, MAX_MESSAGES_PER_RUN
                )
                break
            messages.append(message)
            offset = line_end
        if repair and raw and len(messages) == 0 and raw.strip():
            with path.open("r+b") as handle:
                handle.truncate(0)
        return messages

    def load_all(self, *, repair: bool) -> dict[str, list[dict[str, Any]]]:
        """Load all runs. With repair=True, corrupt tails are truncated to the last valid record."""

        self.ensure_home()
        runs: dict[str, list[dict[str, Any]]] = {}
        for run_id in self.run_ids():
            path = self.run_path(run_id)
            try:
                messages = self._read_file(path, repair=repair)
            except ArchiveError:
                logger.warning("Skipping unsafe archive path for run id %s", run_id)
                continue
            if messages:
                runs[run_id] = messages
        return runs

    def append(self, message: dict[str, Any]) -> None:
        self.ensure_home()
        path = self.run_path(str(message["run_id"]))
        existed = path.exists()
        data = canonical_json(message).encode("utf-8") + b"\n"
        with path.open("ab") as handle:
            handle.write(data)
            handle.flush()
        if not existed:
            _best_effort_mode(path, stat.S_IRUSR | stat.S_IWUSR)

    def delete(self, run_id: str) -> None:
        path = self.run_path(run_id)
        try:
            path.unlink()
        except FileNotFoundError:
            return

    def clear(self) -> int:
        removed = 0
        for run_id in self.run_ids():
            path = self.run_path(run_id)
            try:
                path.unlink()
                removed += 1
            except FileNotFoundError:  # pragma: no cover - race with external deletion
                pass
        return removed

    def max_runs(self) -> int:
        return MAX_RUNS


def read_archive_summary(settings: Settings) -> dict[str, Any]:
    """Read-only summary used by `avatar doctor` and the CLI without touching locks."""

    archive = Archive(settings)
    if not archive.runs_dir.exists():
        return {"runs": 0, "messages": 0, "home_exists": settings.home.exists()}
    runs = archive.load_all(repair=False)
    return {
        "runs": len(runs),
        "messages": sum(len(messages) for messages in runs.values()),
        "home_exists": True,
    }


def export_file_mode(path: Path) -> None:
    """Create/exported files are owner-only where the OS supports POSIX modes."""

    _best_effort_mode(path, stat.S_IRUSR | stat.S_IWUSR)


def dump_export(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
