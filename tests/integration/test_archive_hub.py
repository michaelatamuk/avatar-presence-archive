from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import pytest

from avatar.application.runtime import Runtime
from avatar.config import Settings
from avatar.domain.errors import (
    ArchiveError,
    ArchiveFullError,
    BadRequestError,
    HomeLockedError,
    IdConflictError,
    RunClosedError,
    RunFullError,
    RunNotFoundError,
    SeqConflictError,
    TooManySubscribersError,
    ValidationError,
)
from avatar.domain.limits import MAX_MESSAGES_PER_RUN, MAX_RUNS, MAX_SUBSCRIBERS_PER_RUN
from avatar.protocol.codec import canonical_json, make_message
from avatar.store.archive import Archive, validate_run_id


def presence(seq: int, run_id: str = "fixture-hub", **fields: Any) -> dict[str, Any]:
    return make_message("presence", run_id, seq=seq, state=fields.pop("state", "working"), **fields)


def bye(seq: int, run_id: str = "fixture-hub", **fields: Any) -> dict[str, Any]:
    return make_message("bye", run_id, seq=seq, **fields)


@pytest.mark.asyncio
async def test_ingest_idempotency_and_conflicts(runtime: Runtime) -> None:
    hub = runtime.hub
    first = presence(0, run_title="Hub test")
    result = await hub.ingest("fixture-hub", first)
    assert result["ok"] is True and result["duplicate"] is False and result["seq"] == 0

    duplicate = await hub.ingest("fixture-hub", first)
    assert duplicate["duplicate"] is True and duplicate["seq"] == 0

    conflicting_seq = presence(0, detail="different")
    with pytest.raises(SeqConflictError):
        await hub.ingest("fixture-hub", conflicting_seq)

    second = presence(1, state="thinking")
    await hub.ingest("fixture-hub", second)
    with pytest.raises(SeqConflictError):
        await hub.ingest("fixture-hub", presence(3, run_id="fixture-hub", state="done"))

    reused_id = presence(2)
    reused_id["id"] = first["id"]
    with pytest.raises(IdConflictError):
        await hub.ingest("fixture-hub", reused_id)

    closing = bye(2, reason="completed")
    await hub.ingest("fixture-hub", closing)
    with pytest.raises(RunClosedError):
        await hub.ingest("fixture-hub", presence(3, run_id="fixture-hub"))

    # Identical duplicate delivery still returns duplicate after close.
    duplicate_bye = await hub.ingest("fixture-hub", closing)
    assert duplicate_bye["duplicate"] is True and duplicate_bye["closed"] is True

    run = await hub.get_run("fixture-hub")
    assert run["closed"] is True and len(run["messages"]) == 3
    assert run["snapshot"]["bye_reason"] == "completed"


@pytest.mark.asyncio
async def test_new_run_must_start_at_zero_and_match_run_id(runtime: Runtime) -> None:
    with pytest.raises(SeqConflictError):
        await runtime.hub.ingest("fixture-gap", presence(1, run_id="fixture-gap"))
    with pytest.raises(ValidationError):
        await runtime.hub.ingest("fixture-a", presence(0, run_id="fixture-b"))
    with pytest.raises(ValidationError):
        await runtime.hub.ingest("../escape", presence(0, run_id="../escape"))


@pytest.mark.asyncio
async def test_register_replay_and_live_fanout(runtime: Runtime) -> None:
    hub = runtime.hub
    await hub.ingest("fixture-live", presence(0, run_id="fixture-live", state="idle"))
    hello, replay, subscriber = await hub.register("fixture-live", -1)
    assert hello["type"] == "hello" and hello["last_seq"] == 0 and hello["closed"] is False
    assert [m["seq"] for m in replay] == [0]
    assert subscriber is not None

    _hello2, replay2, subscriber2 = await hub.register("fixture-live", 0)
    assert replay2 == [] and subscriber2 is not None

    await hub.ingest("fixture-live", presence(1, run_id="fixture-live", state="thinking"))
    item = await asyncio.wait_for(subscriber.queue.get(), timeout=1)
    assert item is not None and item["seq"] == 1
    closing = bye(2, run_id="fixture-live")
    await hub.ingest("fixture-live", closing)
    item = await asyncio.wait_for(subscriber.queue.get(), timeout=1)
    assert item is not None and item["type"] == "bye"
    sentinel = await asyncio.wait_for(subscriber.queue.get(), timeout=1)
    assert sentinel is None
    await hub.unsubscribe("fixture-live", subscriber)

    hello3, replay3, sub3 = await hub.register("fixture-live", 0)
    assert hello3["closed"] is True and sub3 is None
    assert [m["seq"] for m in replay3] == [1, 2]


@pytest.mark.asyncio
async def test_register_rejects_unknown_run_and_bad_after_seq(runtime: Runtime) -> None:
    with pytest.raises(RunNotFoundError):
        await runtime.hub.register("fixture-missing", -1)
    await runtime.hub.ingest("fixture-range", presence(0, run_id="fixture-range"))
    with pytest.raises(BadRequestError):
        await runtime.hub.register("fixture-range", 1)
    with pytest.raises(BadRequestError):
        await runtime.hub.register("fixture-range", -2)


@pytest.mark.asyncio
async def test_subscriber_limit(runtime: Runtime) -> None:
    hub = runtime.hub
    await hub.ingest("fixture-subs", presence(0, run_id="fixture-subs"))
    subs = []
    for _ in range(MAX_SUBSCRIBERS_PER_RUN):
        _, _, sub = await hub.register("fixture-subs", 0)
        assert sub is not None
        subs.append(sub)
    with pytest.raises(TooManySubscribersError):
        await hub.register("fixture-subs", 0)
    await hub.unsubscribe("fixture-subs", subs[0])
    _, _, replacement = await hub.register("fixture-subs", 0)
    assert replacement is not None


@pytest.mark.asyncio
async def test_slow_subscriber_is_disconnected(runtime: Runtime) -> None:
    hub = runtime.hub
    await hub.ingest("fixture-slow", presence(0, run_id="fixture-slow"))
    _, _, subscriber = await hub.register("fixture-slow", 0)
    assert subscriber is not None
    for _ in range(150):
        # Bypass the normal cap only to simulate a flood against one slow reader.
        item = presence(1)
        from avatar.application.hub import _push

        _push(subscriber, item)
    assert subscriber.overflow is True
    sentinel = await asyncio.wait_for(subscriber.queue.get(), timeout=1)
    assert sentinel is None


@pytest.mark.asyncio
async def test_caps(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    import avatar.application.hub as hub_module

    monkeypatch.setattr(hub_module, "MAX_MESSAGES_PER_RUN", 3)
    monkeypatch.setattr(hub_module, "MAX_RUNS", 2)
    rt = Runtime(settings)
    rt.start()
    try:
        for seq in range(3):
            await rt.hub.ingest("fixture-cap", presence(seq, run_id="fixture-cap"))
        with pytest.raises(RunFullError):
            await rt.hub.ingest("fixture-cap", presence(3, run_id="fixture-cap"))
        await rt.hub.ingest("fixture-cap2", presence(0, run_id="fixture-cap2"))
        with pytest.raises(ArchiveFullError):
            await rt.hub.ingest("fixture-cap3", presence(0, run_id="fixture-cap3"))
    finally:
        await rt.close()


@pytest.mark.asyncio
async def test_delete_and_clear_close_subscribers(runtime: Runtime) -> None:
    hub = runtime.hub
    await hub.ingest("fixture-del", presence(0, run_id="fixture-del"))
    await hub.ingest("fixture-keep", presence(0, run_id="fixture-keep"))
    _, _, sub = await hub.register("fixture-del", 0)
    assert sub is not None
    await hub.delete("fixture-del")
    assert await asyncio.wait_for(sub.queue.get(), timeout=1) is None
    assert [r["run_id"] for r in await hub.list_runs()] == ["fixture-keep"]
    with pytest.raises(RunNotFoundError):
        await hub.get_run("fixture-del")
    await hub.clear()
    assert await hub.list_runs() == []
    assert runtime.archive.run_ids() == []


@pytest.mark.asyncio
async def test_restart_rebuilds_state_and_repairs_corrupt_tail(settings: Settings) -> None:
    rt = Runtime(settings)
    rt.start()
    await rt.hub.ingest(
        "fixture-restart", presence(0, run_id="fixture-restart", state="idle", run_title="Restart")
    )
    await rt.hub.ingest("fixture-restart", presence(1, run_id="fixture-restart", state="thinking"))
    before = await rt.hub.get_run("fixture-restart")
    await rt.close()

    path = settings.runs_dir / "fixture-restart.jsonl"
    with path.open("ab") as handle:
        handle.write(b'{"protocol":"avatar.presence","type":"presence","seq":2')
    assert not path.read_bytes().endswith(b"\n")

    rt2 = Runtime(settings)
    rt2.start()
    try:
        after = await rt2.hub.get_run("fixture-restart")
        assert after["snapshot"] == before["snapshot"]
        assert len(after["messages"]) == 2
        # The corrupt tail was truncated; the next append is a clean line.
        await rt2.hub.ingest("fixture-restart", presence(2, run_id="fixture-restart", state="done"))
        run = await rt2.hub.get_run("fixture-restart")
        assert len(run["messages"]) == 3 and run["snapshot"]["state"] == "done"
    finally:
        await rt2.close()


@pytest.mark.asyncio
async def test_single_owner_home_lock(settings: Settings) -> None:
    rt = Runtime(settings)
    rt.start()
    try:
        second = Runtime(settings)
        with pytest.raises(HomeLockedError):
            second.start()
    finally:
        await rt.close()
    third = Runtime(settings)
    third.start()
    await third.close()


@pytest.mark.asyncio
async def test_list_runs_sorted_and_provenance(runtime: Runtime) -> None:
    hub = runtime.hub
    await hub.ingest("fixture-old", presence(0, run_id="fixture-old", state="done"))
    await hub.ingest("openjiuwen-scripted-x", presence(0, run_id="openjiuwen-scripted-x", state="idle"))
    await hub.ingest("openjiuwen-live-y", presence(0, run_id="openjiuwen-live-y", state="idle"))
    await hub.ingest("swarm-z", presence(0, run_id="swarm-z", state="idle"))
    await hub.ingest("odd-run", presence(0, run_id="odd-run", state="idle"))
    runs = await hub.list_runs()
    by_id = {run["run_id"]: run for run in runs}
    assert by_id["fixture-old"]["provenance"] == "fixture"
    assert by_id["openjiuwen-scripted-x"]["provenance"] == "openjiuwen-scripted"
    assert by_id["openjiuwen-live-y"]["provenance"] == "openjiuwen-live"
    assert by_id["swarm-z"]["provenance"] == "jiuwenswarm"
    assert by_id["odd-run"]["provenance"] == "local"


def test_archive_path_safety(tmp_path: Path, settings: Settings) -> None:
    archive = Archive(settings)
    for bad in ["../x", "a/b", "a\\b", ".hidden", "a..b", "", "x" * 65, "run id"]:
        with pytest.raises(ValidationError):
            validate_run_id(bad)
    assert validate_run_id("ok-run_1.2") == "ok-run_1.2"
    with pytest.raises(ValidationError):
        archive.run_path("../x")

    archive.ensure_home()
    real = tmp_path / "outside.jsonl"
    real.write_text("x", encoding="utf-8")
    link = settings.runs_dir / "linked.jsonl"
    try:
        os.symlink(real, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available on this host")
    with pytest.raises(ArchiveError):
        archive.run_path("linked")
    assert "linked" not in archive.run_ids()


def test_corrupt_middle_record_is_tail_truncated(settings: Settings) -> None:
    archive = Archive(settings)
    archive.ensure_home()
    good = presence(0)
    path = settings.runs_dir / "fixture-mid.jsonl"
    path.write_text(
        canonical_json(good) + "\n{broken\n" + canonical_json(presence(1)) + "\n", encoding="utf-8"
    )
    runs = archive.load_all(repair=True)
    assert [m["seq"] for m in runs["fixture-mid"]] == [0]


def test_constants_are_sane() -> None:
    assert MAX_MESSAGES_PER_RUN == 1000 and MAX_RUNS == 200
