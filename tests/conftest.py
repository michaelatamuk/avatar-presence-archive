from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio

from avatar.application.runtime import Runtime
from avatar.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(home=tmp_path / "home", port=8790)


@pytest.fixture
def runtime_sync(settings: Settings) -> Iterator[Runtime]:
    runtime = Runtime(settings)
    runtime.start()
    try:
        yield runtime
    finally:
        import asyncio

        asyncio.run(runtime.close())


@pytest_asyncio.fixture
async def runtime(settings: Settings) -> AsyncIterator[Runtime]:
    rt = Runtime(settings)
    rt.start()
    try:
        yield rt
    finally:
        await rt.close()
