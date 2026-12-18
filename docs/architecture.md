# Architecture

Avatar is one local process around a deterministic presence kernel: a browser UI, a tiny HTTP/SSE/WS
server, an append-only JSONL archive, and adapters that observe real agent runtimes.

<p align="center">
  <img src="assets/architecture.svg" alt="Avatar architecture: browser app and embed widget talk to the local FastAPI server; the RunHub reduces messages and persists JSONL; fixture demo, SDK, openJiuwen adapter and JiuwenSwarm bridge are producers; the openJiuwen ReActAgent with rails runs the real demo mission" width="100%">
</p>

## Layers

```text
web/ (TypeScript + Vite, no UI framework)
  src/presence/     protocol types + pure reducer (mirrored from Python)
  src/view/         PresenceFace (static SVG + CSS poses, reactions, calm/stale)
  src/skins.ts      Orbit and Mira static SVG art
  src/widget/       <avatar-presence> Shadow DOM custom element
  src/voice.ts      optional browser speech with a disclosed timed mouth envelope
  src/app.ts        Stage, History/replay, Embed, corner widget, settings
        │ HTTP, SSE, WebSocket
        ▼
src/avatar/
  interfaces/server/   FastAPI app, pure-ASGI security middleware, SSE, WS, static serving
  interfaces/cli/      `avatar` and `avatar-adapter` commands, doctor, fixture demo
  application/         Runtime composition root, RunHub (lock, ingest precedence, replay, fan-out)
  store/               JSONL archive, lock, recovery, export
  protocol/            strict JSON parser, JSON Schema v1, validation, message factory
  domain/              states, limits, errors, snapshot model, pure reducer
  sdk/                 PresenceEmitter (sync) / AsyncPresenceEmitter (async)
  adapters/openjiuwen/ translator, PresenceRecorder, rails, demo agent/driver
  adapters/jiuwenswarm/ translator, read-only session-log observer bridge
  demo_fixtures.py     deterministic fixture scripts
  static/dist/         committed Vite app + embed widget (packaged in the wheel)
```

Dependencies point inward: interfaces → application → domain; adapters depend on domain/SDK; domain
imports no framework, server, adapter or UI code. One composition root (`Runtime`) owns settings,
archive, hub and the single-owner home lock.

## One server, one home

- `Runtime.start()` acquires `~/.avatar/.lock` (non-blocking) and rebuilds run state from JSONL,
  truncating any corrupt trailing fragment before new appends. A second server on the same home fails
  cleanly with `HomeLockedError`.
- `RunHub` owns all mutations under one `asyncio.Lock` (stronger than per-run locking). Ingest:
  validate → duplicate/conflict/closed/gap/cap precedence → append JSONL → reduce snapshot → enqueue to
  subscribers. Subscriber registration takes its replay snapshot under the same lock, so replay → live
  has no gap or duplicate.
- Subscribers have bounded queues. A slow subscriber is disconnected, never allowed to grow memory.
  `bye` closes the run after delivery; `DELETE` closes active subscribers and removes the file.

## Data flow

```text
fixture demo / SDK / openJiuwen adapter / Swarm bridge
   -> POST /api/runs/{id}/messages  (validated, sequenced)
   -> RunHub: lock -> archive.append -> reducer -> fan-out
   -> SSE /api/runs/{id}/events/stream  or  WS /ws/presence/{id}
   -> browser reducer -> PresenceFace + state text + chips + freshness + history/replay
```

The browser never trusts stored text as markup. The reducer is pure and deterministic; snapshots from
Python and TypeScript are checked against the same golden fixtures.

## Frontend

- **Vanilla TypeScript + Vite**, no UI framework or runtime dependencies. This keeps the bundle small,
  makes DOM text rendering explicit, and lets the app and embed widget share the reducer, skins, face
  renderer and styles.
- **PresenceFace** parses static SVG constants with `DOMParser` (never dynamic `innerHTML`), swaps
  skin art, sets `data-state`, `data-skin`, `data-mouth`, `data-calm` and `data-stale`, and replays
  one-shot reaction classes only for live deltas or replay steps. Calm mode / `prefers-reduced-motion`
  disable all animation and transitions; stale data pauses loops.
- **Stage** follows the newest run automatically until the user selects an archived run. It uses a
  light technical console around a dark "presence viewport": state/speech/detail, explicit next-step
  guidance for waiting/failure, a compact state path, runtime steps, run context, secondary details
  and a state trail. Freshness is derived from the SSE connection and last message time (stale after
  20 s without an update).
- **Corner widget** is always present, collapses to a character + state + dot, expands to a read-only
  panel, closes with Escape, and restores focus.
- **History/replay** lists runs and replays stored messages from the initial snapshot. Playback,
  stepping and segment jumps use the same reducer. Replay never opens SSE, never speaks, shows a
  persistent historical banner, and does not animate reactions on initial load.
- **Embed** previews the real `<avatar-presence>` element and shows the snippet/attributes.
- **Voice** is off by default, speaks only final text from the live Stage run when enabled, prefers
  local voices, warns about non-local voices, cancels on navigation/hidden/delete/switch, and
  discloses that mouth movement is timed to speech events rather than analysed audio.

## Adapters

### openJiuwen

- `PresenceRecorder`: bounded ordered queue (256), drain task, per-call state, failure isolation.
- `AvatarPresenceRail` (priority 95): observes model/tool events only.
- `AvatarConfirmRail(ConfirmInterruptRail)` / `AvatarAskUserRail(AskUserRail)`: inspect the **returned
  decision** (not just `user_input is None`) so auto-confirm never shows a false wait; mark skipped vs
  answered correctly so `after_tool_call` for a paused call does not overwrite the chip.
- Driver: starts Runner, invokes, extracts pending interrupts, asks the human at the terminal (or uses
  a scripted simulated answer clearly labelled), resumes on the same loop/agent, emits speaking → done
  or failed, closes with bye, stops Runner.

See [runtime spike facts](decisions/0001-runtime-spike.md) and [openJiuwen guide](integrations/openjiuwen.md).

### JiuwenSwarm

A pure translator maps persisted `history.jsonl` record types. The observer polls the file, tracks
device/inode/size/first bytes, resets on rewrite/truncation, and never writes to Swarm or answers an
interrupt. Pending questions are kept waiting even if a completion record follows. See
[JiuwenSwarm guide](integrations/jiuwenswarm.md).

## Storage format

`~/.avatar/runs/<run_id>.jsonl`: one canonical JSON publisher message per line, UTF-8 without BOM.
Archive is the event log and replay source; snapshots are always derived, never stored
authoritatively. Deleting a run removes its file. Export is a JSON document containing metadata,
snapshot and messages.

## Decisions

Initial decisions and rationale live in [`docs/decisions/project-sheet.md`](decisions/project-sheet.md)
and the decision log; runtime facts are in [`docs/decisions/0001-runtime-spike.md`](decisions/0001-runtime-spike.md).
