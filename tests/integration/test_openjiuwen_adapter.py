from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from avatar.adapters.openjiuwen.rail import AvatarConfirmRail, PresenceRecorder
from avatar.adapters.openjiuwen.translator import (
    PresenceIntent,
    intent_approval_resolved,
    intent_approval_waiting,
    intent_done,
    intent_failed,
    intent_input_resolved,
    intent_input_waiting,
    intent_speaking,
    intent_thinking,
    intent_tool_exception,
    intent_tool_finished,
    intent_tool_started,
)

HAS_OPENJIUWEN = importlib.util.find_spec("openjiuwen") is not None
pytestmark = [
    pytest.mark.openjiuwen,
    pytest.mark.skipif(not HAS_OPENJIUWEN, reason="openjiuwen extra is not installed"),
]

from tests.integration.test_server import running_server  # noqa: E402


def silent(_: str) -> None:
    return None


def test_translator_mapping_is_neutral_on_consequential_states() -> None:
    waiting = intent_approval_waiting("publish_release_note", "call_1")
    assert waiting.state == "waiting_for_approval"
    assert "reaction" not in waiting.fields and "mood" not in waiting.fields
    assert (
        waiting.fields["chips"][0]["kind"] == "approval" and waiting.fields["chips"][0]["status"] == "waiting"
    )
    assert "agent console" in waiting.fields["detail"]

    rejected = intent_approval_resolved("publish_release_note", "call_1", approved=False)
    assert rejected.state == "working"
    assert "reaction" not in rejected.fields and "mood" not in rejected.fields
    assert rejected.fields["chips"][0]["status"] == "skipped"

    approved = intent_approval_resolved("publish_release_note", "call_1", approved=True)
    assert approved.fields["chips"][0]["status"] == "running"
    assert "reaction" not in approved.fields

    failed = intent_failed("Something failed.")
    assert failed.state == "failed" and "reaction" not in failed.fields and "mood" not in failed.fields
    assert "mood" not in intent_speaking("Hello.").fields
    assert intent_done().fields["reaction"] == {"name": "wave"}

    assert intent_thinking().state == "thinking"
    started = intent_tool_started("lookup_release_status", "call_1")
    assert started.fields["chips"][0]["status"] == "running"
    ok = intent_tool_finished("lookup_release_status", "call_1", ok=True)
    assert ok.fields["reaction"] == {"name": "nod"} and ok.fields["chips"][0]["status"] == "done"
    bad = intent_tool_finished("lookup_release_status", "call_1", ok=False)
    assert "reaction" not in bad.fields and bad.fields["chips"][0]["status"] == "failed"
    exc = intent_tool_exception("lookup_release_status", "call_1")
    assert "reaction" not in exc.fields and exc.fields["chips"][0]["status"] == "failed"
    inp = intent_input_waiting("ask_user", "call_q")
    assert inp.state == "waiting_for_input" and "reaction" not in inp.fields
    answered = intent_input_resolved("ask_user", "call_q")
    assert answered.fields["chips"][0]["status"] == "done" and "reaction" not in answered.fields


@pytest.mark.asyncio
async def test_recorder_orders_and_isolates_sink_failures() -> None:
    seen: list[str] = []

    async def sink(intent: PresenceIntent) -> None:
        if intent.state == "working":
            raise RuntimeError("transport down")
        seen.append(intent.state)

    recorder = PresenceRecorder(sink, maxsize=3)
    recorder.start()
    recorder.enqueue(intent_thinking())
    recorder.enqueue(intent_tool_started("x", "c1"))
    recorder.enqueue(intent_speaking("hi"))
    recorder.enqueue(intent_done())  # queue full before the drain runs -> dropped
    await recorder.flush()
    await recorder.stop()
    assert seen == ["thinking", "speaking"]
    assert recorder.failed == 1
    assert recorder.dropped == 1


@pytest.mark.asyncio
async def test_confirm_wrapper_auto_confirm_emits_no_waiting_state(settings) -> None:  # type: ignore[no-untyped-def]
    intents: list[PresenceIntent] = []

    async def sink(intent: PresenceIntent) -> None:
        intents.append(intent)

    recorder = PresenceRecorder(sink)
    recorder.start()
    rail = AvatarConfirmRail(tool_names=["publish"], recorder=recorder)
    call = SimpleNamespace(name="publish", id="call_auto")
    decision = await rail.resolve_interrupt(None, call, None, {"publish": True})  # type: ignore[arg-type]
    await recorder.flush()
    await recorder.stop()
    assert type(decision).__name__ == "ApproveResult"
    assert intents == []

    # A real rejection resume is neutral and marks the call skipped.
    recorder2 = PresenceRecorder(sink)
    recorder2.start()
    rail2 = AvatarConfirmRail(tool_names=["publish"], recorder=recorder2)
    decision2 = await rail2.resolve_interrupt(None, call, {"approved": False, "feedback": "no"}, None)  # type: ignore[arg-type]
    await recorder2.flush()
    await recorder2.stop()
    assert type(decision2).__name__ == "RejectResult"
    assert recorder2.status("call_auto") == "skipped"
    assert intents[-1].state == "working" and intents[-1].fields["chips"][0]["status"] == "skipped"
    assert "reaction" not in intents[-1].fields


@pytest.mark.asyncio
async def test_real_runtime_scripted_approve_flow(tmp_path: Path) -> None:
    from avatar.adapters.openjiuwen.demo_agent import run_demo_mission
    from avatar.domain.reducer import reduce_messages
    from avatar.domain.states import STATES

    with running_server(tmp_path) as (runtime, url, settings):
        result = await run_demo_mission(
            settings,
            mode="scripted",
            base_url=url,
            scenario="approve",
            simulated_answer="approve",
            run_suffix="approve",
            dwell_seconds=0.0,
            output_func=silent,
        )
        assert result.status == "done", result
        assert result.run_id.startswith("openjiuwen-scripted-auto-")
        assert "published" in result.answer.lower() or "status note is ready" in result.answer.lower()
        assert result.outbox is not None and Path(result.outbox).is_file()

        run = await runtime.hub.get_run(result.run_id)
        assert run["provenance"] == "openjiuwen-scripted-auto"
        assert run["closed"] is True and run["snapshot"]["bye_reason"] == "completed"
        states = [m["state"] for m in run["messages"] if m["type"] == "presence"]
        for required in ("idle", "thinking", "working", "waiting_for_approval", "speaking", "done"):
            assert required in states, f"{required} missing from {states}"
        assert set(states) <= set(STATES)
        wait_messages = [m for m in run["messages"] if m.get("state") == "waiting_for_approval"]
        assert len(wait_messages) == 1
        assert "reaction" not in wait_messages[0] and "mood" not in wait_messages[0]
        assert "agent console" in wait_messages[0]["detail"]
        wait_seq = wait_messages[0]["seq"]
        approval_running = [
            m
            for m in run["messages"]
            if m["seq"] > wait_seq
            and any(c["kind"] == "approval" and c["status"] == "running" for c in m.get("chips", []))
        ]
        assert approval_running, "approval must switch to running after the wait"
        # The publish tool's done chip comes after the approval wait, never before.
        publish_done = [
            m
            for m in run["messages"]
            if any(
                c["kind"] == "tool" and c["label"] == "publish_release_note" and c["status"] == "done"
                for c in m.get("chips", [])
            )
        ]
        assert publish_done and publish_done[0]["seq"] > wait_seq
        # Every stored message is valid in the real reducer.
        snapshot = reduce_messages(run["messages"])
        assert snapshot.state == "done"
        # The final answer was spoken as final before done.
        speaking = [m for m in run["messages"] if m.get("state") == "speaking"]
        assert speaking and speaking[-1]["speech"]["mode"] == "final"
        assert snapshot.speech is not None and snapshot.speech.final is True
        assert run["messages"][-1]["type"] == "bye"


@pytest.mark.asyncio
async def test_real_runtime_scripted_reject_does_not_execute_tool(tmp_path: Path) -> None:
    from avatar.adapters.openjiuwen.demo_agent import run_demo_mission

    with running_server(tmp_path) as (runtime, url, settings):
        result = await run_demo_mission(
            settings,
            mode="scripted",
            base_url=url,
            simulated_answer="reject",
            run_suffix="reject",
            dwell_seconds=0.0,
            output_func=silent,
        )
        assert result.status == "done", result
        assert result.outbox is None
        assert not (settings.outbox_dir / f"{result.run_id}.md").exists()
        assert "not published" in result.answer.lower() or "declined" in result.answer.lower()

        run = await runtime.hub.get_run(result.run_id)
        wait_seq = next(m["seq"] for m in run["messages"] if m.get("state") == "waiting_for_approval")
        after_wait = [m for m in run["messages"] if m["seq"] > wait_seq]
        skipped = [
            m
            for m in after_wait
            if any(c["kind"] == "approval" and c["status"] == "skipped" for c in m.get("chips", []))
        ]
        assert skipped, "rejection must mark the approval skipped"
        assert "reaction" not in skipped[0] and "mood" not in skipped[0]
        tool_done = [
            m
            for m in after_wait
            if any(
                c["kind"] == "tool" and c["label"] == "publish_release_note" and c["status"] == "done"
                for c in m.get("chips", [])
            )
        ]
        assert tool_done == [], "the gated tool must not run after a rejection"
        # The run still finishes cleanly as done, not failed.
        assert run["snapshot"]["state"] == "done"


@pytest.mark.asyncio
async def test_real_runtime_scripted_failure_path(tmp_path: Path) -> None:
    from avatar.adapters.openjiuwen.demo_agent import run_demo_mission

    with running_server(tmp_path) as (runtime, url, settings):
        result = await run_demo_mission(
            settings,
            mode="scripted",
            base_url=url,
            scenario="fail",
            simulated_answer="approve",
            run_suffix="fail",
            dwell_seconds=0.0,
            output_func=silent,
        )
        assert result.status == "failed"
        assert result.error and "RuntimeError" in result.error
        run = await runtime.hub.get_run(result.run_id)
        assert run["closed"] is True and run["snapshot"]["bye_reason"] == "error"
        failed = [m for m in run["messages"] if m.get("state") == "failed"]
        assert len(failed) == 1
        assert "reaction" not in failed[0] and "mood" not in failed[0]
        assert failed[0]["detail"].startswith("The agent run ended with an error")
        # A lookup tool ran and completed before the simulated model error.
        assert any(
            c["label"] == "lookup_release_status" and c["status"] == "done"
            for m in run["messages"]
            for c in m.get("chips", [])
        )
        # No publish approval happened in this scenario.
        assert not any(m.get("state") == "waiting_for_approval" for m in run["messages"])

        # The runtime/recorder survived and a second real run still works in the same process.
        second = await run_demo_mission(
            settings,
            mode="scripted",
            base_url=url,
            simulated_answer="approve",
            run_suffix="after-fail",
            dwell_seconds=0.0,
            output_func=silent,
        )
        assert second.status == "done"


@pytest.mark.asyncio
async def test_scripted_interactive_human_can_decline_at_terminal(tmp_path: Path) -> None:
    from avatar.adapters.openjiuwen.demo_agent import run_demo_mission

    prompts: list[str] = []
    lines = ["n"]

    def fake_input(prompt: str) -> str:
        prompts.append(prompt)
        return lines.pop(0) if lines else ""

    with running_server(tmp_path) as (runtime, url, settings):
        result = await run_demo_mission(
            settings,
            mode="scripted",
            base_url=url,
            simulated_answer=None,
            run_suffix="human-no",
            dwell_seconds=0.0,
            input_func=fake_input,
            output_func=silent,
        )
        assert result.status == "done"
        assert result.run_id.startswith("openjiuwen-scripted-")
        assert prompts and "Approve publish_release_note?" in prompts[0]
        assert result.outbox is None
        run = await runtime.hub.get_run(result.run_id)
        assert run["provenance"] == "openjiuwen-scripted"
        assert any(c["status"] == "skipped" for m in run["messages"] for c in m.get("chips", []))


@pytest.mark.asyncio
async def test_live_mode_refuses_simulated_answer() -> None:
    from avatar.adapters.openjiuwen.demo_agent import DemoConfigError, run_demo_mission
    from avatar.config import Settings

    settings = Settings(home=Path(__file__).parent / ".unused-home", port=8790)
    with pytest.raises(DemoConfigError):
        await run_demo_mission(settings, mode="live", simulated_answer="approve")


@pytest.mark.asyncio
async def test_real_runtime_ask_user_interrupt_and_resume() -> None:
    from openjiuwen.core.foundation.llm import AssistantMessage, UsageMetadata
    from openjiuwen.core.runner import Runner
    from openjiuwen.core.session import InteractiveInput
    from openjiuwen.core.single_agent.agents.react_agent import ReActAgent, ReActAgentConfig
    from openjiuwen.core.single_agent.schema.agent_card import AgentCard

    from avatar.adapters.openjiuwen.demo_agent import extract_interrupts
    from avatar.adapters.openjiuwen.rail import AvatarAskUserRail, AvatarPresenceRail

    intents: list[PresenceIntent] = []

    async def sink(intent: PresenceIntent) -> None:
        intents.append(intent)

    recorder = PresenceRecorder(sink)
    recorder.start()
    ask = _tool_call(
        "ask_user",
        "call_ask",
        {
            "questions": [
                {
                    "header": "Audience",
                    "question": "Who is this note for?",
                    "options": [{"label": "Team", "description": "Internal team"}],
                }
            ]
        },
    )
    final = AssistantMessage(
        content="The note is for the team.", usage_metadata=UsageMetadata(model_name="scripted")
    )
    calls = {"n": 0}

    async def fake_invoke(*args: Any, **kwargs: Any) -> Any:
        response = ask if calls["n"] == 0 else final
        calls["n"] += 1
        return response

    agent = ReActAgent(card=AgentCard(id="avatar_ask_test", name="Ask test"))
    config = ReActAgentConfig()
    config.configure_model_client(
        provider="OpenAI",
        api_key="fake",
        api_base="http://127.0.0.1:9/v1",
        model_name="scripted",
        verify_ssl=False,
    )
    config.configure_prompt_template(
        [{"role": "system", "content": "Ask the user who the note is for, then answer."}]
    )
    config.configure_max_iterations(4)
    agent.configure(config)
    await agent.register_rail(AvatarPresenceRail(recorder))
    await agent.register_rail(AvatarAskUserRail(recorder))

    from unittest.mock import patch

    await Runner.start()
    try:
        with patch("openjiuwen.core.foundation.llm.model.Model.invoke", new=fake_invoke):
            first = await Runner.run_agent(
                agent=agent, inputs={"query": "Write a note.", "conversation_id": "ask-1"}
            )
            assert first.get("result_type") == "interrupt"
            interrupts = extract_interrupts(first)
            assert len(interrupts) == 1
            key, request = interrupts[0]
            assert getattr(request, "interrupt_kind", "") == "ask_user"
            await recorder.flush()
            assert intents[-1].state == "waiting_for_input"
            assert "agent console" in intents[-1].fields["detail"]
            assert "reaction" not in intents[-1].fields

            interactive = InteractiveInput()
            interactive.update(key, {"answers": {"Who is this note for?": "The team"}})
            second = await Runner.run_agent(
                agent=agent, inputs={"query": interactive, "conversation_id": "ask-1"}
            )
            assert second.get("result_type") == "answer"
            await recorder.flush()
            states = [intent.state for intent in intents]
            assert "waiting_for_input" in states
            after_wait = intents[states.index("waiting_for_input") + 1 :]
            assert any(
                i.state == "working" and i.fields.get("source", {}).get("event") == "ask_user_resumed"
                for i in after_wait
            )
            assert not any(
                "reaction" in i.fields
                for i in after_wait
                if i.fields.get("source", {}).get("event") == "ask_user_resumed"
            )
            # The answered call was never mistaken for a declined tool: no skipped chip on the input.
            assert all(c.get("status") != "skipped" for i in intents for c in i.fields.get("chips", []))
    finally:
        await recorder.stop()
        await Runner.stop()


def _tool_call(name: str, call_id: str, args: dict[str, Any]) -> Any:
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall, UsageMetadata

    return AssistantMessage(
        content="",
        tool_calls=[ToolCall(id=call_id, type="function", name=name, arguments=json.dumps(args))],
        usage_metadata=UsageMetadata(model_name="scripted", finish_reason="tool_calls"),
    )
