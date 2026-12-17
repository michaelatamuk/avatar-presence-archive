from __future__ import annotations

import asyncio
import json
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from avatar.adapters.jiuwenswarm.bridge import (
    BridgeError,
    SessionObserver,
    locate_history_file,
    run_swarm_bridge,
    swarm_data_root,
)
from avatar.adapters.jiuwenswarm.translator import PresenceIntent, translate_record
from tests.integration.test_server import running_server

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "jiuwenswarm" / "sample_session.jsonl"


def record(event_type: str, **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": f"r-{time.time_ns()}",
        "role": "assistant",
        "request_id": "req-x",
        "timestamp": 1780000000.0,
        "event_type": event_type,
        "content": "",
    }
    base.update(fields)
    return base


def test_translator_maps_persisted_events_only() -> None:
    call = translate_record(
        record("chat.tool_call", tool_call={"id": "c1", "name": "fetch_webpage", "arguments": "{}"})
    )
    assert call.intents[0].state == "working"
    assert (
        call.intents[0].fields["chips"][0]["kind"] == "tool"
        and call.intents[0].fields["chips"][0]["status"] == "running"
    )
    assert "arguments" not in json.dumps(call.intents[0].fields)

    ok = translate_record(
        record(
            "chat.tool_result",
            tool_name="fetch_webpage",
            tool_call_id="c1",
            result="URL: x",
            rendered_result="URL: x",
        )
    )
    assert ok.intents[0].fields["reaction"] == {"name": "nod"}
    assert ok.intents[0].fields["chips"][0]["id"] == call.intents[0].fields["chips"][0]["id"]

    bad = translate_record(
        record(
            "chat.tool_result",
            tool_name="fetch_webpage",
            tool_call_id="c1",
            rendered_result="[ERROR]: blocked",
        )
    )
    assert bad.intents[0].fields["chips"][0]["status"] == "failed"
    assert "reaction" not in bad.intents[0].fields and "mood" not in bad.intents[0].fields

    plan = translate_record(
        record(
            "chat.ask_user_question", kind="confirm", plan_approval_kind="plan_approval", interrupt_id="i1"
        )
    )
    assert plan.question is True and plan.intents[0].state == "waiting_for_approval"
    assert "reaction" not in plan.intents[0].fields and "mood" not in plan.intents[0].fields
    assert "JiuwenSwarm" in plan.intents[0].fields["detail"]

    question = translate_record(
        record("chat.ask_user_question", kind="question", interrupt_id="i2", questions=[])
    )
    assert question.intents[0].state == "waiting_for_input" and question.question is True

    final = translate_record(record("chat.final", content="Here is the plan."))
    assert final.intents[0].state == "speaking" and final.intents[0].fields["speech"]["mode"] == "final"

    done = translate_record(record("chat.request_completed", status="success"))
    assert done.intents[0].state == "done" and done.terminal == "completed"
    assert done.intents[0].fields["reaction"] == {"name": "wave"}

    failed = translate_record(record("chat.error", content="secret stack trace that must not be shown"))
    assert failed.intents[0].state == "failed" and failed.terminal == "error"
    assert "secret" not in failed.intents[0].fields["detail"]
    assert "reaction" not in failed.intents[0].fields and "mood" not in failed.intents[0].fields

    cancelled = translate_record(record("chat.request_completed", status="cancelled"))
    assert cancelled.intents[0].state == "cancelled" and cancelled.terminal == "cancelled"

    # Streaming deltas and reasoning/usage records are not persisted as presence-worthy events here.
    for ignored_event in (
        "chat.delta",
        "chat.reasoning",
        "context.usage",
        "chat.usage_metadata",
        "totally.unknown",
    ):
        step = translate_record(record(ignored_event, content="anything"))
        assert step.intents == [] and step.terminal is None
    assert translate_record("not a dict").intents == []


def test_translator_team_and_subtask_records() -> None:
    task = translate_record(record("team.task", task_id="task-1", title="Collect notes", status="running"))
    assert task.intents[0].state == "working"
    assert (
        task.intents[0].fields["chips"][0]["kind"] == "team"
        and task.intents[0].fields["chips"][0]["status"] == "running"
    )
    sub = translate_record(
        record("chat.subtask_update", subagent_id="sub-1", display_name="Researcher", status="completed")
    )
    chip = sub.intents[0].fields["chips"][0]
    assert chip["kind"] == "team" and chip["label"] == "Researcher" and chip["status"] == "done"
    act = translate_record(record("chat.subagent_activity", subagent_id="sub-1", display_name="Researcher"))
    assert act.intents[0].state == "working" and act.intents[0].fields["chips"][0]["label"] == "Researcher"


def test_locate_history_file_and_path_safety(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "swarmdata"
    history = root / "profile" / "agent" / "sessions" / "session-abc" / "history.jsonl"
    history.parent.mkdir(parents=True)
    history.write_text("{}\n", encoding="utf-8")
    assert locate_history_file("session-abc", data_dir=root) == history
    archived = root / "profile" / "agent" / "sessions_archived" / "old" / "history.jsonl"
    archived.parent.mkdir(parents=True)
    archived.write_text("{}\n", encoding="utf-8")
    assert locate_history_file("old", data_dir=root) == archived
    with pytest.raises(BridgeError):
        locate_history_file("missing", data_dir=root)
    with pytest.raises(BridgeError):
        locate_history_file("../escape", data_dir=root)
    with pytest.raises(BridgeError):
        locate_history_file(None, history_file=tmp_path / "nope.jsonl")
    explicit = tmp_path / "explicit.jsonl"
    explicit.write_text("{}\n", encoding="utf-8")
    assert locate_history_file(None, history_file=explicit) == explicit

    monkeypatch.setenv("JIUWENSWARM_DATA_DIR", str(root))
    assert swarm_data_root() == root
    monkeypatch.delenv("JIUWENSWARM_DATA_DIR")
    monkeypatch.setenv("JIUWENSWARM_HOME", str(tmp_path / "homebase"))
    assert swarm_data_root() == tmp_path / "homebase" / ".jiuwenswarm"
    monkeypatch.setenv("JIUWENSWARM_HOME", str(root))
    # A directory that already contains the profile layout is treated as the data root itself.
    assert swarm_data_root() == root


@pytest.mark.asyncio
async def test_observer_rewind_and_truncation(tmp_path: Path) -> None:
    history = tmp_path / "history.jsonl"
    history.write_text(
        "\n".join(
            [
                json.dumps(record("chat.tool_call", tool_call={"id": "c1", "name": "fetch_webpage"})),
                json.dumps(
                    record(
                        "chat.tool_result",
                        tool_name="fetch_webpage",
                        tool_call_id="c1",
                        rendered_result="URL: x",
                    )
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    emitted: list[PresenceIntent] = []

    async def sink(intent: PresenceIntent) -> None:
        emitted.append(intent)

    observer = SessionObserver(history, sink, output_func=lambda _: None)
    first = await observer.run(once=True)
    assert first.records == 2 and [i.state for i in emitted] == ["working", "working"]
    assert emitted[1].fields["chips"][0]["status"] == "done"
    await observer.run(once=True)
    assert len(emitted) == 2, "no new lines means no duplicate intents"

    # Truncate and write a different, shorter record set.
    history.write_text(json.dumps(record("chat.final", content="Rewritten answer.")) + "\n", encoding="utf-8")
    second = await observer.run(once=True)
    assert second.rewinds == 1
    assert emitted[-1].state == "speaking" and emitted[-1].fields["speech"]["text"] == "Rewritten answer."

    # Append new lines to the rewritten file.
    with history.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record("chat.request_completed", status="success")) + "\n")
    third = await observer.run(once=True)
    assert emitted[-1].state == "done" and third.terminal == "completed"


@pytest.mark.asyncio
async def test_swarm_once_streams_fixture_and_closes(tmp_path: Path) -> None:
    history = tmp_path / "sample.jsonl"
    shutil.copyfile(FIXTURE, history)
    with running_server(tmp_path) as (runtime, url, _):
        code = await run_swarm_bridge(
            runtime.settings,
            session_id="sample-session",
            history_file=history,
            base_url=url,
            once=True,
            output_func=lambda _: None,
        )
        assert code == 0
        runs = await runtime.hub.list_runs()
        assert len(runs) == 1
        run = await runtime.hub.get_run(runs[0]["run_id"])
        assert run["provenance"] == "jiuwenswarm"
        assert run["closed"] is True and run["snapshot"]["bye_reason"] == "completed"
        assert run["summary"]["title"].startswith("JiuwenSwarm · sample-session")
        messages = run["messages"]
        states = [m["state"] for m in messages if m["type"] == "presence"]
        for state in ("idle", "thinking", "working", "waiting_for_approval", "speaking", "done"):
            assert state in states, states
        # Tool done + nod, failed tool with no reaction, plan approval waiting, final speech, done wave.
        tool_results = [
            m
            for m in messages
            if any(c["kind"] == "tool" and c["status"] == "done" for c in m.get("chips", []))
            and m.get("reaction")
        ]
        assert any(m["reaction"]["name"] == "nod" for m in tool_results)
        failed_tool = [
            m
            for m in messages
            if any(c["kind"] == "tool" and c["status"] == "failed" for c in m.get("chips", []))
        ]
        assert failed_tool and "reaction" not in failed_tool[0] and "mood" not in failed_tool[0]
        waiting = [m for m in messages if m.get("state") == "waiting_for_approval"]
        assert waiting and "reaction" not in waiting[0] and "mood" not in waiting[0]
        # The team chip and subagent chip appear.
        chips = [c for m in messages for c in m.get("chips", [])]
        assert any(c["kind"] == "team" and c["label"] == "Collect notes" for c in chips)
        assert any(
            c["kind"] == "team" and c["label"] == "Researcher" and c["status"] == "done" for c in chips
        )
        # No private reasoning or tool arguments are emitted.
        blob = json.dumps(messages)
        assert "private reasoning" not in blob and "arguments" not in blob
        assert "final_mode" not in blob


@pytest.mark.asyncio
async def test_swarm_pending_question_is_not_closed_by_completion(tmp_path: Path) -> None:
    history = tmp_path / "pending.jsonl"
    lines = [
        record(
            "chat.ask_user_question",
            kind="confirm",
            plan_approval_kind="plan_approval",
            interrupt_id="intr_1",
        ),
        record("chat.request_completed", status="success"),
    ]
    history.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")
    with running_server(tmp_path) as (runtime, url, _):
        code = await run_swarm_bridge(
            runtime.settings,
            history_file=history,
            session_id="pending",
            base_url=url,
            once=True,
            output_func=lambda _: None,
        )
        assert code == 0
        runs = await runtime.hub.list_runs()
        run = await runtime.hub.get_run(runs[0]["run_id"])
        assert run["snapshot"]["state"] == "waiting_for_approval"
        assert run["closed"] is False, (
            "a pending question must stay waiting even if request_completed says success"
        )


@pytest.mark.asyncio
async def test_swarm_follow_mode_and_rewrite(tmp_path: Path) -> None:
    history = tmp_path / "live.jsonl"
    history.write_text(
        json.dumps(record("chat.llm_call_start"))
        + "\n"
        + json.dumps(record("chat.tool_call", tool_call={"id": "c1", "name": "read_file"}))
        + "\n",
        encoding="utf-8",
    )
    with running_server(tmp_path) as (runtime, url, _):
        task = asyncio.create_task(
            run_swarm_bridge(
                runtime.settings,
                history_file=history,
                session_id="live-session",
                base_url=url,
                once=False,
                follow=True,
                poll_interval=0.05,
                idle_timeout=0.35,
                output_func=lambda _: None,
            )
        )
        # Wait for the first records to be observed.
        deadline = time.time() + 5
        run_id = None
        while time.time() < deadline:
            runs = await runtime.hub.list_runs()
            if runs:
                run_id = runs[0]["run_id"]
                run = await runtime.hub.get_run(run_id)
                if any(m.get("state") == "working" for m in run["messages"]):
                    break
            await asyncio.sleep(0.05)
        assert run_id is not None
        # Rewrite the file (simulating fork/rewind) with a shorter log and append completion later.
        history.write_text(
            json.dumps(record("chat.final", content="Fresh final after rewrite.")) + "\n", encoding="utf-8"
        )
        await asyncio.sleep(0.25)
        with history.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record("chat.request_completed", status="success")) + "\n")
        code = await asyncio.wait_for(task, timeout=8)
        assert code == 0
        run = await runtime.hub.get_run(run_id)
        assert run["closed"] is True and run["snapshot"]["state"] == "done"
        states = [m["state"] for m in run["messages"] if m["type"] == "presence"]
        assert "speaking" in states
        speech = [m for m in run["messages"] if m.get("state") == "speaking"]
        assert speech[-1]["speech"]["text"] == "Fresh final after rewrite."


@pytest.mark.asyncio
async def test_swarm_bridge_reports_unreachable_avatar(tmp_path: Path) -> None:
    history = tmp_path / "one.jsonl"
    history.write_text(json.dumps(record("chat.final", content="Hello")) + "\n", encoding="utf-8")
    from avatar.config import Settings

    settings = Settings(home=tmp_path / "home", port=1)
    messages: list[str] = []
    code = await run_swarm_bridge(
        settings,
        history_file=history,
        session_id="x",
        base_url="http://127.0.0.1:1",
        once=True,
        output_func=messages.append,
    )
    assert code == 1
    assert any("not reachable" in line or "Avatar" in line for line in messages)
