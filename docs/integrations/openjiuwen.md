# openJiuwen adapter guide

The adapter turns real openJiuwen `ReActAgent` callbacks and interrupt rails into Avatar presence.
It is read-only toward the agent: it never changes arguments, results, tool execution, or approval
decisions.

> Verified against openJiuwen **0.1.22** (Python 3.13.5). Runtime facts and callback ordering are
> recorded in [`docs/decisions/0001-runtime-spike.md`](../decisions/0001-runtime-spike.md).

## Install

```powershell
uv sync --extra dev --extra openjiuwen
uv run avatar doctor --strict
```

`doctor` prints the Python version, openJiuwen version, resolved module path, rail import status,
packaged web build and whether a model credential is present (boolean only). If the import fails,
fix the environment; Avatar never falls back to a hand-written agent loop.

## The demo mission

The CLI example is an agent-owned "release status note" mission:

1. The openJiuwen agent calls `lookup_release_status` (read-only local tool).
2. It calls `publish_release_note`, which always interrupts through `ConfirmInterruptRail`. The tool
   only writes a local file under `~/.avatar/outbox/<run_id>.md` (no network, no real publishing).
3. The human approves or declines **at the terminal** (the agent console for this demo).
4. On approval the tool runs once; on decline it is skipped. The agent then answers and Avatar shows
   `speaking` → `done`. A runtime/model failure shows `failed`.

Avatar only displays the wait. It has no approval controls and never sends an approval itself.

### Run it

Terminal 1:

```powershell
uv run avatar serve
```

Terminal 2 — scripted model through the **real** `ReActAgent`, rails, tools and interrupt handler
(no key, no network):

```powershell
# simulated human approval (run id: openjiuwen-scripted-auto-...)
uv run avatar-adapter openjiuwen --scripted --simulated-answer approve

# simulated decline
uv run avatar-adapter openjiuwen --scripted --simulated-answer reject

# scripted model failure after the lookup tool
uv run avatar-adapter openjiuwen --scripted --scenario fail
```

Interactive scripted run (you answer `y/N` at the terminal; run id `openjiuwen-scripted-...`):

```powershell
uv run avatar-adapter openjiuwen --scripted
```

Real model (approval is always answered at the terminal; no simulated answers allowed):

```powershell
$env:OPENJIUWEN_API_KEY = "your-key"           # or DEEPSEEK_API_KEY
# optional: $env:AVATAR_MODEL = "deepseek-chat"; $env:AVATAR_MODEL_BASE = "https://api.deepseek.com/v1"
uv run avatar-adapter openjiuwen --live
```

Anthropic:

```powershell
$env:ANTHROPIC_API_KEY = "your-key"
$env:AVATAR_PROVIDER = "Anthropic"
uv run avatar-adapter openjiuwen --live
```

Credentials are read from the environment only. Avatar never stores, prints or archives them.

## What maps to what

| openJiuwen event / decision | Avatar presence |
|---|---|
| Driver start / `before_model_call` | `thinking`, detail "Planning the next step." |
| `before_tool_call` (not paused) | `working` + running tool chip |
| `after_tool_call` success | `working` + done tool chip + reaction `nod` |
| `after_tool_call` error / `on_tool_exception` | `working` + failed tool chip; no reaction or mood |
| `AvatarConfirmRail` sees `InterruptResult` | `waiting_for_approval` + approval chip waiting + neutral detail naming the agent console |
| Confirm resumed with `ApproveResult` | `working` + approval chip running; no automatic reaction |
| Confirm resumed with `RejectResult` | `working` + approval chip skipped + neutral detail; no reaction or mood |
| `AvatarAskUserRail` sees `InterruptResult` | `waiting_for_input` + input chip waiting |
| Ask-user resumed (`RejectResult` carrying answers) | `working` + input chip done; never marked skipped |
| Driver gets `result_type == "answer"` | `speaking` with final speech, then `done` + `wave` |
| Driver catches a run error / unexpected result | `failed`, generic bounded detail, no reaction |
| `bye` | `closed` with `completed` or `error` |

No mood is sent by default. The only automatic reactions are `nod` after a successful tool and `wave`
on `done`.

## Rail registration

```python
from avatar.adapters.openjiuwen.rail import (
    AvatarAskUserRail,
    AvatarConfirmRail,
    AvatarPresenceRail,
    PresenceRecorder,
)

recorder = PresenceRecorder(sink)          # sink: async (PresenceIntent) -> None
recorder.start()
await agent.register_rail(AvatarPresenceRail(recorder))            # priority 95
await agent.register_rail(AvatarConfirmRail(["publish_release_note"], recorder))
await agent.register_rail(AvatarAskUserRail(recorder))             # optional, adds ask_user tool
```

- `PresenceRecorder` owns a bounded ordered queue (256), a background drain task and per-call state.
  Hook bodies only enqueue; a slow or broken sink never affects the agent. Overflow is counted and
  reported once at completion.
- Rails are registered per agent/run. Import `rail` only where the `openjiuwen` extra is installed;
  the core package and fixture demo do not import openJiuwen.
- **Ordering:** presence rail priority 95 runs before interrupt rails at 90, so it sees
  `before_tool_call` even when an interrupt rail then aborts the chain. The interrupt wrappers mark
  the call `waiting` / `skipped` / `answered` so the later `after_tool_call` for a paused call does not
  overwrite the chip with `done`.
- **Decision-based:** wrappers inspect the returned `InterruptResult` / `ApproveResult` /
  `RejectResult`, not `user_input is None`. An auto-confirmed call (no user input) therefore never
  produces a false waiting state.
- Terminal `speaking` / `done` / `failed` are owned by the driver, because `after_invoke` also fires
  on interrupt turns.

## Using the adapter with your own agent

`build_demo_agent` in [`demo_agent.py`](../../src/avatar/adapters/openjiuwen/demo_agent.py) is a
complete working reference: tool registration, `ReActAgentConfig`, rail registration, scripted model
patching and the invoke/resume loop with `InteractiveInput().update(resume_key, payload)`.

For your own agent, reuse `PresenceRecorder`, `AvatarPresenceRail`, `AvatarConfirmRail` and
`AvatarAskUserRail`, then emit `intent_thinking`, `intent_speaking`, `intent_done` from your own
driver. Do not register `AvatarConfirmRail` without also ensuring a human-facing console collects the
approval; hide or replace the default rail only if you keep an equivalent gate.

### Scripted vs live

- `--scripted` patches `openjiuwen.core.foundation.llm.model.Model.invoke`/`.stream` in-process with
  deterministic responses while running the real `ReActAgent`, rails, tools and interrupt handler.
  It is clearly labelled in the run id and UI badge.
- `--live` configures the real provider and never simulates a human decision.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `doctor` says `openJiuwen: not available` | `uv sync --extra openjiuwen`; make sure you run the project venv, not a global Python. |
| `ModuleNotFoundError: opentelemetry.exporter` | The adapter's `openjiuwen` extra pins `opentelemetry-exporter-otlp-proto-common`; re-run `uv sync --extra openjiuwen`. |
| `avatar-adapter: Avatar is not reachable` | Start `uv run avatar serve` first. |
| Live mode exits with "No live model is configured" | Set `OPENJIUWEN_API_KEY`, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` (optionally `AVATAR_PROVIDER`, `AVATAR_MODEL`, `AVATAR_MODEL_BASE`). |
| Run says `Avatar is not reachable` after failures | Check `avatar serve` is still running and port 8790 is free. |
