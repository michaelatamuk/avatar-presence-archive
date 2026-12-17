"""Real openJiuwen demo mission: ReActAgent + rails + tools + human approval, driving Avatar."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from avatar.adapters.openjiuwen.rail import (
    AvatarConfirmRail,
    AvatarPresenceRail,
    PresenceRecorder,
)
from avatar.adapters.openjiuwen.translator import (
    PresenceIntent,
    intent_done,
    intent_failed,
    intent_speaking,
    intent_thinking,
)
from avatar.config import Settings
from avatar.sdk.emitter import AsyncPresenceEmitter

logger = logging.getLogger(__name__)

LOOKUP_TOOL = "lookup_release_status"
PUBLISH_TOOL = "publish_release_note"
DEFAULT_PROMPT = (
    "Check the release checklist with lookup_release_status, then publish a one-sentence status "
    "note with publish_release_note. If the check fails, report that and stop."
)
DEFAULT_TITLE = "Release status note"
DEFAULT_ANSWER = "Release check passed. A short status note is ready."


class DemoConfigError(RuntimeError):
    """The live demo cannot start because configuration is missing or invalid."""


class DemoRunError(RuntimeError):
    """The runtime produced an interrupt kind this example does not know how to ask about."""


@dataclass(frozen=True)
class LiveModelConfig:
    provider: str
    model_name: str
    api_base: str
    api_key: str = field(repr=False)

    def redacted(self) -> dict[str, str]:
        return {
            "provider": self.provider,
            "model": self.model_name,
            "api_base": self.api_base,
            "api_key": "***",
        }


def live_model_config_from_env() -> LiveModelConfig | None:
    """Resolve a user-supplied openJiuwen provider config from environment variables only."""

    explicit_provider = (os.environ.get("AVATAR_PROVIDER") or "").strip()
    env = os.environ
    if explicit_provider:
        provider = explicit_provider
    elif (
        env.get("AVATAR_API_KEY")
        or env.get("OPENJIUWEN_API_KEY")
        or env.get("DEEPSEEK_API_KEY")
        or env.get("OPENAI_API_KEY")
    ):
        provider = "OpenAI"
    elif env.get("ANTHROPIC_API_KEY"):
        provider = "Anthropic"
    else:
        return None
    provider_key = provider.lower()
    model = (env.get("AVATAR_MODEL") or "").strip()
    base = (env.get("AVATAR_MODEL_BASE") or "").strip()
    if provider_key == "anthropic":
        api_key = env.get("AVATAR_API_KEY") or env.get("ANTHROPIC_API_KEY") or ""
        model = model or "claude-sonnet-4-5"
        base = base or "https://api.anthropic.com"
    elif provider_key in {"openai", "deepseek"}:
        api_key = (
            env.get("AVATAR_API_KEY")
            or env.get("OPENJIUWEN_API_KEY")
            or env.get("DEEPSEEK_API_KEY")
            or env.get("OPENAI_API_KEY")
            or ""
        )
        if env.get("OPENAI_API_KEY") and not (
            env.get("DEEPSEEK_API_KEY") or env.get("OPENJIUWEN_API_KEY") or env.get("AVATAR_API_KEY")
        ):
            model = model or "gpt-4o-mini"
            base = base or "https://api.openai.com/v1"
        else:
            model = model or "deepseek-chat"
            base = base or "https://api.deepseek.com/v1"
        provider = "OpenAI"
    else:
        api_key = env.get("AVATAR_API_KEY") or ""
        model = model or "default"
        base = base or ""
    if not api_key or not base or not model:
        return None
    return LiveModelConfig(provider=provider, model_name=model, api_base=base, api_key=api_key)


# --------------------------------------------------------------------------- scripted model


def _tool_call_message(name: str, call_id: str, arguments: dict[str, Any]) -> Any:
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall, UsageMetadata

    return AssistantMessage(
        content="",
        tool_calls=[ToolCall(id=call_id, type="function", name=name, arguments=json.dumps(arguments))],
        usage_metadata=UsageMetadata(model_name="scripted", finish_reason="tool_calls"),
    )


def _text_message(content: str) -> Any:
    from openjiuwen.core.foundation.llm import AssistantMessage, UsageMetadata

    return AssistantMessage(content=content, usage_metadata=UsageMetadata(model_name="scripted"))


class _ScriptedModel:
    """Deterministic stand-in for the model call used only by `--scripted` runs and tests."""

    def __init__(self, *, scenario: str) -> None:
        self.scenario = scenario
        self.calls = 0

    def _next(self, messages: Any) -> Any:

        call = self.calls
        self.calls += 1
        if call == 0:
            return _tool_call_message(LOOKUP_TOOL, "call_lookup", {})
        if self.scenario == "fail" and call == 1:
            raise RuntimeError("Simulated model failure for the failure scenario.")
        if call == 1:
            return _tool_call_message(
                PUBLISH_TOOL,
                "call_publish",
                {"note": "Release check passed; the status note is ready."},
            )
        # Final call: read the conversation as data to word the answer honestly after approve/reject.
        serialized = str(messages).lower()
        if "rejected" in serialized or "declined" in serialized:
            content = "The release checklist is green, but the status note was not published because it was declined."
        else:
            content = DEFAULT_ANSWER
        return _text_message(content)

    async def invoke(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
        return self._next(messages)

    async def stream(self, messages: Any, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk

        response = self._next(messages)
        yield AssistantMessageChunk(
            content=response.content,
            tool_calls=response.tool_calls,
            usage_metadata=response.usage_metadata,
        )


@contextmanager
def _scripted_model_patch(scenario: str) -> Any:
    model = _ScriptedModel(scenario=scenario)
    with (
        patch("openjiuwen.core.foundation.llm.model.Model.invoke", new=model.invoke),
        patch("openjiuwen.core.foundation.llm.model.Model.stream", new=model.stream),
    ):
        yield model


# --------------------------------------------------------------------------- tools


def _build_tools(settings: Settings, run_id: str, *, fail_publish: bool = False) -> list[Any]:
    from openjiuwen.core.foundation.tool import Tool, ToolCard

    class LookupReleaseStatusTool(Tool):
        def __init__(self) -> None:
            super().__init__(
                ToolCard(
                    id=f"{LOOKUP_TOOL}_{run_id}"[:80],
                    name=LOOKUP_TOOL,
                    description="Read the fictional release checklist. Always call this first.",
                    input_params={"type": "object", "properties": {}, "required": []},
                )
            )

        async def invoke(self, inputs: Any, session: Any = None, **kwargs: Any) -> dict[str, Any]:
            return {
                "success": True,
                "checklist": ["unit tests green", "demo note drafted", "no real publishing in this demo"],
            }

        async def stream(self, inputs: Any, **kwargs: Any) -> Any:
            yield await self.invoke(inputs, **kwargs)

    class PublishReleaseNoteTool(Tool):
        def __init__(self) -> None:
            super().__init__(
                ToolCard(
                    id=f"{PUBLISH_TOOL}_{run_id}"[:80],
                    name=PUBLISH_TOOL,
                    description=(
                        "Write the approved one-sentence status note to the local Avatar outbox. "
                        "This is the demo's outbound-like action and requires human approval."
                    ),
                    input_params={
                        "type": "object",
                        "properties": {
                            "note": {
                                "type": "string",
                                "description": "One-sentence status note to write locally.",
                            }
                        },
                        "required": ["note"],
                    },
                )
            )

        async def invoke(self, inputs: Any, session: Any = None, **kwargs: Any) -> dict[str, Any]:
            if fail_publish:
                raise RuntimeError("Simulated failure: the demo publisher is unavailable.")
            note = inputs.get("note", "") if isinstance(inputs, dict) else ""
            if not isinstance(note, str):
                note = str(note)
            note = note[:1000]
            outbox = settings.outbox_dir
            outbox.mkdir(parents=True, exist_ok=True)
            target = outbox / f"{run_id}.md"
            target.write_text(
                "# Avatar demo outbox note\n\n"
                "This file was written locally by the demo tool after a human approval.\n"
                "Treat its content as untrusted text.\n\n"
                f"{note}\n",
                encoding="utf-8",
            )
            return {"success": True, "published": f"outbox/{run_id}.md", "characters": len(note)}

        async def stream(self, inputs: Any, **kwargs: Any) -> Any:
            yield await self.invoke(inputs, **kwargs)

    return [LookupReleaseStatusTool(), PublishReleaseNoteTool()]


async def build_demo_agent(
    settings: Settings,
    run_id: str,
    recorder: PresenceRecorder,
    *,
    model_config: LiveModelConfig | None = None,
    fail_publish: bool = False,
) -> Any:
    """Create and configure a real ReActAgent with demo tools and Avatar rails."""

    from openjiuwen.core.runner import Runner
    from openjiuwen.core.single_agent.agents.react_agent import ReActAgent, ReActAgentConfig
    from openjiuwen.core.single_agent.schema.agent_card import AgentCard

    agent = ReActAgent(card=AgentCard(id=f"avatar-{run_id[-24:]}", name="Avatar demo release assistant"))
    config = ReActAgentConfig()
    if model_config is not None:
        config.configure_model_client(
            provider=model_config.provider,
            api_key=model_config.api_key,
            api_base=model_config.api_base,
            model_name=model_config.model_name,
            verify_ssl=True,
        )
    else:
        config.configure_model_client(
            provider="OpenAI",
            api_key="scripted-not-a-key",
            api_base="http://127.0.0.1:9/v1",
            model_name="scripted",
            verify_ssl=False,
        )
    config.configure_prompt_template(
        [
            {
                "role": "system",
                "content": (
                    "You are the Avatar demo release assistant. First call lookup_release_status. "
                    "Then call publish_release_note exactly once with a one-sentence status note. "
                    "The runtime asks the human before publish_release_note runs; never claim the "
                    "note was published unless the tool returned success. If the tool or a model call "
                    "fails, say so briefly and stop. Do not call any other tools."
                ),
            }
        ]
    )
    config.configure_max_iterations(6)
    agent.configure(config)
    for tool in _build_tools(settings, run_id, fail_publish=fail_publish):
        Runner.resource_mgr.add_tool(tool)
        agent.ability_manager.add(tool.card)
    await agent.register_rail(AvatarPresenceRail(recorder))
    await agent.register_rail(AvatarConfirmRail(tool_names=[PUBLISH_TOOL], recorder=recorder))
    return agent


# --------------------------------------------------------------------------- driver helpers


def extract_interrupts(result: dict[str, Any]) -> list[tuple[str, Any]]:
    """Pair runtime resume keys with the request payload values (shape-tolerant, no flat assumption)."""

    ids = list(result.get("interrupt_ids") or [])
    states = list(result.get("state") or [])
    interrupts: list[tuple[str, Any]] = []
    for index, item in enumerate(states):
        payload = getattr(item, "payload", None)
        value = getattr(payload, "value", None)
        payload_id = getattr(payload, "id", None)
        key = ids[index] if index < len(ids) else str(payload_id or "")
        if key:
            interrupts.append((str(key), value))
    if not interrupts:
        for interrupt_id in ids:
            interrupts.append((str(interrupt_id), None))
    return interrupts


def extract_answer_text(result: dict[str, Any]) -> str:
    output = result.get("output")
    if output is None:
        return ""
    if isinstance(output, str):
        return output
    if isinstance(output, dict):
        for key in ("content", "text", "answer", "output"):
            value = output.get(key)
            if isinstance(value, str):
                return value
        return json.dumps(output, ensure_ascii=False)
    content = getattr(output, "content", None)
    if isinstance(content, str):
        return content
    return str(output)


async def _ask_human(
    interrupts: list[tuple[str, Any]],
    *,
    simulated_answer: str | None,
    input_func: Callable[[str], str],
    output_func: Callable[[str], None],
) -> dict[str, Any]:
    """Return {resume_key: payload}. Only a human at the terminal (or an explicit simulated answer) decides."""

    answers: dict[str, Any] = {}
    for key, value in interrupts:
        kind = str(getattr(value, "interrupt_kind", "") or "")
        tool_name = str(getattr(value, "tool_name", "") or "tool")
        if kind == "confirm":
            if simulated_answer is not None:
                approved = simulated_answer == "approve"
                output_func(f"[simulated decision] {tool_name}: {'approve' if approved else 'reject'}")
            else:
                output_func(f"\nApproval needed: {tool_name} wants to run.")
                output_func("Avatar only shows this wait. The decision is made here in the agent console.")
                try:
                    raw = input_func(f"Approve {tool_name}? [y/N]: ")
                except EOFError:
                    raw = ""
                approved = raw.strip().lower() in {"y", "yes"}
            answers[key] = {"approved": approved, "feedback": "" if approved else "Declined in the console."}
        elif kind == "ask_user":
            if simulated_answer is not None:
                questions = list(getattr(value, "questions", []) or [])
                simulated_answers = {
                    str(q.get("question", "")): "Simulated answer." for q in questions if isinstance(q, dict)
                }
                answers[key] = {"answers": simulated_answers or {"question": "Simulated answer."}}
            else:
                questions = list(getattr(value, "questions", []) or [])
                mapping: dict[str, str] = {}
                for question in questions:
                    if not isinstance(question, dict):
                        continue
                    text = str(question.get("question", ""))
                    try:
                        mapping[text] = input_func(f"{text}\n> ")
                    except EOFError:
                        mapping[text] = ""
                answers[key] = {"answers": mapping}
        else:
            raise DemoRunError(f"Unsupported interrupt kind: {kind or 'undeclared'}")
    return answers


def _extract_exception_detail(exc: Exception) -> str:
    # Never echo raw provider errors (they may contain request details). Keep it bounded and generic.
    return f"The agent run ended with an error ({type(exc).__name__}). Check the agent console for details."


def _new_run_id(prefix: str, suffix: str | None) -> str:
    tail = suffix or (datetime.now(UTC).strftime("%H%M%S") + uuid.uuid4().hex[:3])
    return f"{prefix}{tail}"[:64]


@dataclass(frozen=True)
class DemoResult:
    status: str
    run_id: str
    answer: str = ""
    outbox: str | None = None
    error: str | None = None


async def run_demo_mission(
    settings: Settings,
    *,
    mode: str = "scripted",
    base_url: str = "http://127.0.0.1:8790",
    scenario: str = "approve",
    simulated_answer: str | None = None,
    prompt: str = DEFAULT_PROMPT,
    title: str = DEFAULT_TITLE,
    run_suffix: str | None = None,
    input_func: Callable[[str], str] = input,
    output_func: Callable[[str], None] = print,
    dwell_seconds: float = 0.8,
) -> DemoResult:
    """Run the demo mission on the real openJiuwen runtime and stream its presence to Avatar."""

    if mode not in {"scripted", "live"}:
        raise DemoConfigError("mode must be 'scripted' or 'live'.")
    if scenario not in {"approve", "fail"}:
        raise DemoConfigError("scenario must be 'approve' or 'fail'.")
    if mode == "live" and simulated_answer is not None:
        raise DemoConfigError(
            "Simulated answers are only allowed with --scripted; live runs are answered at the terminal."
        )
    if scenario == "fail" and mode == "live":
        raise DemoConfigError(
            "The fail scenario is deterministic and scripted-only; a live run fails only if the real model/runtime fails."
        )
    if simulated_answer not in {None, "approve", "reject"}:
        raise DemoConfigError("simulated_answer must be 'approve' or 'reject'.")
    if not settings.home.exists():
        settings.home.mkdir(parents=True, exist_ok=True)

    if mode == "live":
        live = live_model_config_from_env()
        if live is None:
            raise DemoConfigError(
                "No live model is configured. Set OPENJIUWEN_API_KEY (or DEEPSEEK_API_KEY / OPENAI_API_KEY / "
                "ANTHROPIC_API_KEY) plus optional AVATAR_MODEL / AVATAR_MODEL_BASE / AVATAR_PROVIDER, or use --scripted."
            )
        prefix = "openjiuwen-live-"
    else:
        live = None
        prefix = "openjiuwen-scripted-auto-" if simulated_answer is not None else "openjiuwen-scripted-"
    run_id = _new_run_id(
        prefix,
        run_suffix
        or (None if mode == "live" else (datetime.now(UTC).strftime("%H%M%S") + uuid.uuid4().hex[:3])),
    )

    from openjiuwen.core.runner import Runner
    from openjiuwen.core.session import InteractiveInput

    emitter = AsyncPresenceEmitter(base_url, run_id, client="adapter")

    async def sink(intent: PresenceIntent) -> None:
        await emitter.send(intent.state, **intent.fields)

    recorder = PresenceRecorder(sink)
    runner_started = False
    answer_text = ""
    outbox: str | None = None
    try:
        await emitter.send(
            "idle",
            run_title=title,
            source={"adapter": "openjiuwen", "event": "run_start"},
            mood=[],
        )
        recorder.start()
        await Runner.start()
        runner_started = True
        agent = await build_demo_agent(settings, run_id, recorder, model_config=live)
        patch_context = _scripted_model_patch(scenario) if mode == "scripted" else _noop_context()
        with patch_context:
            recorder.enqueue(intent_thinking("Planning the next step."))
            await recorder.flush()
            try:
                current = await Runner.run_agent(
                    agent=agent,
                    inputs={"query": prompt, "conversation_id": run_id},
                )
                while True:
                    if current.get("result_type") == "interrupt":
                        await recorder.flush()
                        interrupts = extract_interrupts(current)
                        if not interrupts:
                            raise DemoRunError("The runtime paused without an interrupt payload.")
                        payloads = await _ask_human(
                            interrupts,
                            simulated_answer=simulated_answer if mode == "scripted" else None,
                            input_func=input_func,
                            output_func=output_func,
                        )
                        interactive = InteractiveInput()
                        for key, payload in payloads.items():
                            interactive.update(key, payload)
                        current = await Runner.run_agent(
                            agent=agent,
                            inputs={"query": interactive, "conversation_id": run_id},
                        )
                        continue
                    if current.get("result_type") == "answer":
                        answer_text = extract_answer_text(current).strip()
                        break
                    raise DemoRunError("The runtime ended with an unexpected result type.")
            except DemoRunError as exc:
                output_func(str(exc))
                recorder.enqueue(intent_failed(str(exc)))
                await _finish_failure(recorder, emitter)
                return DemoResult(status="failed", run_id=run_id, error=str(exc))
            except Exception as exc:
                logger.debug("Demo mission raised %s", type(exc).__name__)
                detail = _extract_exception_detail(exc)
                output_func(detail)
                recorder.enqueue(intent_failed(detail))
                await _finish_failure(recorder, emitter)
                return DemoResult(status="failed", run_id=run_id, error=detail)

            if recorder.dropped:
                output_func(
                    f"Note: {recorder.dropped} presence update(s) were dropped because the local transport lagged."
                )
            final_text = answer_text or "Run completed."
            recorder.enqueue(intent_speaking(final_text))
            await recorder.flush()
            if dwell_seconds > 0:
                await asyncio.sleep(dwell_seconds)
            done_detail = "Run completed."
            if recorder.dropped:
                done_detail = f"Run completed. {recorder.dropped} presence update(s) were dropped while the transport lagged."
            recorder.enqueue(intent_done(done_detail))
            await recorder.flush()
            await emitter.bye("completed")
            outbox = str(settings.outbox_dir / f"{run_id}.md")
            return DemoResult(
                status="done",
                run_id=run_id,
                answer=answer_text,
                outbox=outbox if Path(outbox).exists() else None,
            )
    finally:
        await recorder.stop()
        await emitter.aclose()
        if runner_started:
            try:
                await Runner.stop()
            except Exception as exc:  # pragma: no cover - cleanup best effort
                logger.debug("Runner.stop() raised %s", type(exc).__name__)


async def _finish_failure(recorder: PresenceRecorder, emitter: AsyncPresenceEmitter) -> None:
    await recorder.flush()
    await emitter.bye("error")


@contextmanager
def _noop_context() -> Any:
    yield None


def main() -> int:
    # Convenience for `python -m avatar.adapters.openjiuwen.demo_agent --scripted`
    from avatar.interfaces.cli.adapter_main import main as adapter_main

    return adapter_main(["openjiuwen", *sys.argv[1:]])
