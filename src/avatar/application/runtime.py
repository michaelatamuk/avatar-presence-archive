"""Composition root: settings + archive + hub + single-owner home lock."""

from __future__ import annotations

import logging
import threading
from types import TracebackType
from typing import Self

from filelock import FileLock

from avatar.application.hub import RunHub
from avatar.config import Settings
from avatar.store.archive import Archive

logger = logging.getLogger(__name__)


class Runtime:
    """One local Avatar service instance. Holds the home lock for its lifetime."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.archive = Archive(settings)
        self.hub = RunHub(self.archive, settings)
        self._lock: FileLock | None = None
        self._guard = threading.Lock()
        self._started = False

    def start(self) -> None:
        with self._guard:
            if self._started:
                return
            self._lock = self.archive.acquire_home_lock()
            try:
                self.hub.load()
            except Exception:
                self._lock.release()
                self._lock = None
                raise
            self._started = True

    async def close(self) -> None:
        with self._guard:
            if not self._started:
                return
            self._started = False
        await self.hub.close()
        with self._guard:
            if self._lock is not None:
                self._lock.release()
                self._lock = None

    @property
    def started(self) -> bool:
        return self._started

    async def __aenter__(self) -> Self:
        self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()
