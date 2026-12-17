# 0001 — openJiuwen runtime spike

> Date: 2026-12-17 (verified again 2026-12-18) · Status: verified in the project venv
> Script: [`scripts/spike_runtime.py`](../../scripts/spike_runtime.py) · Adapter: [`src/avatar/adapters/openjiuwen/`](../../src/avatar/adapters/openjiuwen/)

## Environment

| Fact | Value |
|---|---|
| Python | 3.13.5 (project `.venv`) |
| `openjiuwen` | 0.1.22, resolved from PyPI into the project venv |
| Resolved module | `<repo>/.venv/Lib/site-packages/openjiuwen/__init__.py` |
| Public imports used | `openjiuwen.core.single_agent.ReActAgent`, `openjiuwen.core.single_agent.rail.base.AgentRail`, `openjiuwen.harness.rails.interrupt.ConfirmInterruptRail`, `AskUserRail` |
| Extra needed for clean import | `opentelemetry-exporter-otlp-proto-common>=1.27` (0.1.22 imports `opentelemetry.exporter` from the rails package without declaring the distribution) |

Proof command (with `PYTHONPATH` cleared):

```powershell
.\.venv\Scripts\python.exe -c "import openjiuwen; from openjiuwen.core.single_agent import ReActAgent; from openjiuwen.harness.rails.interrupt import ConfirmInterruptRail, AskUserRail; print(openjiuwen.__version__, openjiuwen.__file__)"
```

## Observed callback order

With `AvatarPresenceRail` at priority **95**, `ConfirmInterruptRail` at its default **90**, and another observer at **50**:

```text
before_invoke(95), before_invoke(50)
before_model_call(95), before_model_call(50) -> model call
after_model_call(95), after_model_call(50)
before_tool_call(95, lookup_release_status), before_tool_call(50, ...)
after_tool_call(95, lookup_release_status), after_tool_call(50, ...)
before_model_call(95..) -> model call (publish_release_note)
before_tool_call(95, publish_release_note)
    [confirm rail at 90 raises AbortError; lower-priority before_tool_call is skipped]
after_tool_call(95, publish_release_note), after_tool_call(50, ...)   <-- fires for the paused call
after_invoke(95), after_invoke(50)                                    <-- fires on the interrupt turn too
```

Consequences encoded in the adapter:

1. The presence rail runs at **95**, so it observes `before_tool_call` before an interrupt rail aborts the remaining chain.
2. `after_tool_call` still fires for a paused/skipped tool, so the shared `PresenceRecorder` marks the call as `waiting` / `waiting_input` / `skipped` / `answered` before `after_tool_call`; the presence rail never overwrites that chip with `done`.
3. `after_invoke` fires on interrupt turns as well as terminal turns. Terminal `speaking`/`done`/`failed` are therefore emitted by the driver from `result_type`, never by `after_invoke`.
4. Hook bodies only enqueue intents. A bounded queue + background drain task isolates network failures and slow sinks from the agent loop; exceptions in hooks are caught and counted.

## Interrupt and resume facts

- First result shape observed: `result_type == "interrupt"`, `interrupt_ids == ["call_publish"]`, `state` is a list of `OutputSchema`; `state[0].payload.value` is a `ToolCallInterruptRequest` with `tool_name="publish_release_note"` and `interrupt_kind="confirm"`.
- `InterruptResult`, `ApproveResult`, `RejectResult` are the three decision classes returned by `ConfirmInterruptRail.resolve_interrupt` / `AskUserRail.resolve_interrupt`. The wrapper rails inspect the returned decision, not `user_input is None`, so auto-confirm config (`ApproveResult` with no user input) emits no false waiting state.
- Resume uses the same agent instance and the same asyncio loop: `InteractiveInput().update(resume_key, payload)` then `Runner.run_agent(agent=agent, inputs={"query": interactive, "conversation_id": run_id})`.
  - confirm approve: `{"approved": true, "feedback": ""}`
  - confirm decline: `{"approved": false, "feedback": "Declined in the console."}`
  - ask-user: `{"answers": {"<exact question text>": "<answer>"}}`
- After approval, the tool executes on resume and the next result is `result_type == "answer"` with the final text in `output`.
- After rejection, the tool does not execute; the run still reaches `answer`. The transcript contains the word `rejected`, which the scripted model reads as data to word its final reply honestly.
- Ask-user resume returns a `RejectResult` from `AskUserRail` carrying the formatted answers as a tool result. That is an **answered** question, not a declined action; `AvatarAskUserRail` marks it `answered` and emits the input chip as `done`.

## Scripted model

`ReActAgentConfig` has no simple public injection hook for a fake model client. For `--scripted` mode and tests only, the adapter patches `openjiuwen.core.foundation.llm.model.Model.invoke` and `.stream` in-process with a deterministic response sequence through a context manager (`_scripted_model_patch`). The real `ReActAgent`, rails, tools, interrupt handler and checkpoint loop run unchanged. Live mode never uses this patch; it configures the real provider and model.

## Scripted real-runtime runs (repeatable in CI)

All of the following were observed through the real runtime, with Avatar live over HTTP/SSE:

| Scenario | Observed states | Tool side effect |
|---|---|---|
| approve | idle → thinking → working (lookup) → thinking → working (publish, paused) → waiting_for_approval → working (approval running) → working (publish done) → thinking → speaking → done → bye | Local outbox note written only after approval |
| reject | same until waiting_for_approval → working (approval skipped) → thinking → speaking → done → bye | No file written; no tool-done chip for publish; no `shrug` reaction |
| fail | idle → thinking → working (lookup running) → working (lookup done, nod) → failed → bye (`error`) | No publish approval or side effect; failed has no reaction/mood |
| ask-user (test) | thinking → waiting_for_input → working (input answered) → thinking → … | Answer routed; never marked skipped |

Waiting and failure messages carry no default mood or reaction. Successful tool completion carries one `nod`; `done` carries `wave`.

## Live model

A live-model run is attempted only when a provider credential is present. On the development host
`ANTHROPIC_API_KEY` exists; `OPENJIUWEN_API_KEY`/`DEEPSEEK_API_KEY` do not.

On 2026-12-18 a live run was attempted against the Anthropic provider (`AVATAR_PROVIDER=Anthropic`,
model `claude-sonnet-4-5`). The provider rejected the host key with **401 authentication_error**.
The adapter handled it correctly: the run emitted `idle → thinking → failed` with a generic bounded
detail, closed with `error`, did not echo the provider error or key, and wrote no outbox file. A
successful live-model completion is therefore **not verified** in this environment; the repeatable
evidence for the adapter is the scripted real-runtime path above. A valid provider key is the only
missing prerequisite to run the same command live.
