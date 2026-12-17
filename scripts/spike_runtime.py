"""Throwaway runtime spike: prove the real openJiuwen ReActAgent, rails and interrupt/resume.

Run in the project venv with PYTHONPATH cleared:
    .venv/Scripts/python.exe scripts/spike_runtime.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any
from unittest.mock import patch

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def _text(content: str) -> Any:
    from openjiuwen.core.foundation.llm import AssistantMessage, UsageMetadata

    return AssistantMessage(content=content, usage_metadata=UsageMetadata(model_name="scripted"))


def _tool_call(name: str, call_id: str, args: dict[str, Any]) -> Any:
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall, UsageMetadata

    return AssistantMessage(
        content="",
        tool_calls=[ToolCall(id=call_id, type="function", name=name, arguments=json.dumps(args))],
        usage_metadata=UsageMetadata(model_name="scripted", finish_reason="tool_calls"),
    )


async def main() -> int:
    import openjiuwen
    from openjiuwen.core.foundation.tool import Tool, ToolCard
    from openjiuwen.core.runner import Runner
    from openjiuwen.core.session import InteractiveInput
    from openjiuwen.core.single_agent.agents.react_agent import ReActAgent, ReActAgentConfig
    from openjiuwen.core.single_agent.rail.base import AgentCallbackContext, AgentRail
    from openjiuwen.core.single_agent.schema.agent_card import AgentCard
    from openjiuwen.harness.rails.interrupt.confirm_rail import ConfirmInterruptRail

    print("version:", openjiuwen.__version__)
    print("module:", openjiuwen.__file__)

    events: list[str] = []
    executed: list[str] = []

    class LookupTool(Tool):
        def __init__(self) -> None:
            super().__init__(
                ToolCard(
                    id="lookup_release_status",
                    name="lookup_release_status",
                    description="Look up the release checklist.",
                    input_params={"type": "object", "properties": {}, "required": []},
                )
            )

        async def invoke(self, inputs: Any, session: Any = None, **kwargs: Any) -> dict[str, Any]:
            executed.append("lookup")
            return {"success": True, "checklist": ["tests green", "notes ready"]}

        async def stream(self, inputs: Any, **kwargs: Any) -> Any:
            yield await self.invoke(inputs, **kwargs)

    class PublishTool(Tool):
        def __init__(self) -> None:
            super().__init__(
                ToolCard(
                    id="publish_release_note",
                    name="publish_release_note",
                    description="Publish a short status note after approval.",
                    input_params={
                        "type": "object",
                        "properties": {"note": {"type": "string"}},
                        "required": ["note"],
                    },
                )
            )

        async def invoke(self, inputs: Any, session: Any = None, **kwargs: Any) -> dict[str, Any]:
            executed.append("publish")
            return {"success": True, "published": inputs.get("note", "")}

        async def stream(self, inputs: Any, **kwargs: Any) -> Any:
            yield await self.invoke(inputs, **kwargs)

    class TraceRail(AgentRail):
        def __init__(self, priority: int) -> None:
            super().__init__()
            self.priority = priority

        async def before_invoke(self, ctx: AgentCallbackContext) -> None:
            events.append(f"before_invoke(p={self.priority})")

        async def after_invoke(self, ctx: AgentCallbackContext) -> None:
            result = getattr(ctx.inputs, "result", None)
            events.append(f"after_invoke(p={self.priority},type={type(result).__name__})")

        async def before_model_call(self, ctx: AgentCallbackContext) -> None:
            events.append(f"before_model_call(p={self.priority})")

        async def after_model_call(self, ctx: AgentCallbackContext) -> None:
            events.append(f"after_model_call(p={self.priority})")

        async def before_tool_call(self, ctx: AgentCallbackContext) -> None:
            events.append(f"before_tool_call(p={self.priority},tool={ctx.inputs.tool_name})")

        async def after_tool_call(self, ctx: AgentCallbackContext) -> None:
            events.append(f"after_tool_call(p={self.priority},tool={ctx.inputs.tool_name})")

        async def on_tool_exception(self, ctx: AgentCallbackContext) -> None:
            events.append(f"on_tool_exception(p={self.priority},tool={ctx.inputs.tool_name})")

    agent = ReActAgent(card=AgentCard(id="avatar_spike_agent", name="Avatar spike"))
    config = ReActAgentConfig()
    config.configure_model_client(
        provider="OpenAI",
        api_key="spike-not-a-key",
        api_base="http://127.0.0.1:9/v1",
        model_name="scripted",
        verify_ssl=False,
    )
    config.configure_prompt_template([{"role": "system", "content": "Use the tools."}])
    config.configure_max_iterations(6)
    agent.configure(config)

    for tool in (LookupTool(), PublishTool()):
        Runner.resource_mgr.add_tool(tool)
        agent.ability_manager.add(tool.card)

    await agent.register_rail(TraceRail(priority=95))
    await agent.register_rail(TraceRail(priority=50))
    await agent.register_rail(ConfirmInterruptRail(tool_names=["publish_release_note"]))

    responses = [
        _tool_call("lookup_release_status", "call_lookup", {}),
        _tool_call("publish_release_note", "call_publish", {"note": "Release check passed."}),
        _text("The release note was published."),
    ]
    idx = {"n": 0}

    async def fake_invoke(*args: Any, **kwargs: Any) -> Any:
        i = idx["n"]
        idx["n"] += 1
        events.append(f"model_call#{i}")
        return responses[min(i, len(responses) - 1)]

    await Runner.start()
    try:
        with (
            patch("openjiuwen.core.foundation.llm.model.Model.invoke", side_effect=fake_invoke),
            patch("openjiuwen.core.foundation.llm.model.Model.stream", side_effect=fake_invoke),
        ):
            first = await Runner.run_agent(
                agent=agent,
                inputs={"query": "Check the release and publish a note.", "conversation_id": "spike-1"},
            )
            print("first keys:", sorted(first.keys()))
            print("first result_type:", first.get("result_type"))
            print("first interrupt_ids:", first.get("interrupt_ids"))
            print("state item type:", type(first["state"][0]).__name__ if first.get("state") else None)
            if first.get("state"):
                payload = first["state"][0].payload
                print("payload dict keys:", sorted(payload.model_dump().keys()))
                print("payload tool_name:", getattr(payload.value, "tool_name", None))
                print("payload interrupt_kind:", getattr(payload.value, "interrupt_kind", None))
            print("executed after first:", executed)
            print("events after first:")
            for event in events:
                print("  ", event)

            interrupt_id = first["interrupt_ids"][0]
            interactive = InteractiveInput()
            interactive.update(interrupt_id, {"approved": True, "feedback": ""})
            events.clear()
            second = await Runner.run_agent(
                agent=agent,
                inputs={"query": interactive, "conversation_id": "spike-1"},
            )
            print("second result_type:", second.get("result_type"))
            print("executed after second:", executed)
            print("events after second:")
            for event in events:
                print("  ", event)
            print("answer:", _extract_answer(second))
    finally:
        await Runner.stop()
    return 0


def _extract_answer(result: dict[str, Any]) -> str:
    output = result.get("output")
    if output is None:
        return ""
    return str(output)[:400]


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
