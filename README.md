<div align="center">
  <img src="docs/assets/banner.svg" alt="Avatar — runtime presence for openJiuwen agents. A light technical console beside a dark presence viewport showing Orbit waiting for approval." width="100%" />
</div>

# Avatar

**Runtime presence for openJiuwen agents.** Avatar turns real runtime state into an at-a-glance
operations console: what the agent last reported, when a person is needed, and exactly how the run
reached its current state. A small versioned protocol and drop-in component let any agent surface
show the same presence.

<p align="center">
  <a href="https://github.com/michaelatamuk/avatar/actions/workflows/ci.yml"><img alt="ci" src="https://github.com/michaelatamuk/avatar/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12 | 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776AB.svg">
  <img alt="Protocol v1" src="https://img.shields.io/badge/protocol-Avatar%20Presence%20v1-c9f56b.svg">
  <img alt="Local first" src="https://img.shields.io/badge/local--first-loopback%20only-111827.svg">
  <img alt="License Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-ff8a65.svg">
</p>

<p align="center"><sub>v0.1.0 · local-first · deterministic presence kernel · real openJiuwen + JiuwenSwarm adapters</sub></p>

> An agent should not be an invisible text stream. Avatar shows what the runtime last reported — and
> how long ago — and makes it obvious when a person is needed, without ever taking the decision itself.

## One screen, the whole state

<div align="center">
  <img src="docs/assets/screens/stage-waiting-orbit.png" alt="Avatar Stage: a light blueprint-style runtime presence console with a dark viewport where Orbit waits for approval, beside runtime steps, run context, state trail and a corner widget." width="100%" />
</div>

<p align="center"><sub><strong>Stage — waiting for approval.</strong> Real capture of the built app and committed fixtures; the fixture run is deterministic and needs no model or key.</sub></p>

Avatar is a **presence layer**, not an agent framework and not an approval console:

- It **shows** `idle`, `thinking`, `working`, `waiting_for_approval`, `waiting_for_input`, `speaking`,
  `done`, `failed` and `cancelled` with a status character, state text, speech bubble, detail line,
  runtime step chips and a state trail.
- It **never approves, answers, executes tools or changes a run**. Waiting states name where the
  human decision is made — the agent's own interface.
- It **contains no model**. The observed openJiuwen agent decides; Avatar maps and renders what the
  runtime actually reports.
- It **stays local**: one server on `127.0.0.1`, one home (`~/.avatar`), no accounts, no cloud, no
  analytics, no external fonts/scripts/images.

## Try it in two minutes

**You need:** Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/). Node is **not** needed to run
Avatar — the built UI and embed widget are committed and served by the Python server.

```powershell
git clone https://github.com/michaelatamuk/avatar.git
cd avatar
uv sync --extra dev
uv run avatar demo --serve
```

Open **http://127.0.0.1:8790**. The demo streams four deterministic fixture runs — a failing tool, a
cancelled run waiting for input, untrusted text that must stay text, and a release note that waits for
approval — then keeps serving. The release check is streamed last so the Stage lands on it. Press
`Ctrl+C` to stop. No model, API key or external network is used.

Prefer separate terminals?

```powershell
uv run avatar serve
# second terminal
uv run avatar demo
```

Check the environment any time:

```powershell
uv run avatar doctor
```

It prints Python, the resolved `openjiuwen` version and module path (when the extra is installed),
schema and web-build presence, archive counts and whether a model credential is configured — never the
credential itself.

## Drive it from a real openJiuwen agent

```powershell
uv sync --extra dev --extra openjiuwen
uv run avatar serve          # terminal 1
```

In terminal 2, run the real `ReActAgent`, rails, tools and interrupt handler with the deterministic
scripted model (no key, no network):

```powershell
# simulated approval  -> run id openjiuwen-scripted-auto-...
uv run avatar-adapter openjiuwen --scripted --simulated-answer approve

# simulated decline   -> tool is skipped, run still finishes as done
uv run avatar-adapter openjiuwen --scripted --simulated-answer reject

# scripted model failure after the lookup tool -> failed, no publish side effect
uv run avatar-adapter openjiuwen --scripted --scenario fail

# interactive scripted run: you answer y/N at the terminal
uv run avatar-adapter openjiuwen --scripted
```

Real model — approval is always answered at the terminal, never simulated:

```powershell
$env:OPENJIUWEN_API_KEY = "your-key"       # or DEEPSEEK_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY
uv run avatar-adapter openjiuwen --live
```

The mission: the agent reads a fictional release checklist, then calls `publish_release_note`, which
is registered with the real `ConfirmInterruptRail`. That local demo tool writes only
`~/.avatar/outbox/<run_id>.md` after a human approves. Avatar shows:

```text
idle → thinking → working (lookup) → working (lookup done) → waiting_for_approval
     → working (approved / skipped) → speaking (final answer) → done
```

Scripted runs are labelled `openJiuwen · scripted` and simulated decisions add `· simulated decision`;
live runs use `openJiuwen · live`. A failure shows `failed` with no editorial mood or reaction. See the
[openJiuwen integration guide](docs/integrations/openjiuwen.md) and the recorded
[runtime spike facts](docs/decisions/0001-runtime-spike.md).

### Watch a JiuwenSwarm session

Already running an agent or team in JiuwenSwarm? Observe its persisted session log read-only:

```powershell
uv run avatar-adapter swarm --session <session_id>
# replay the current file and exit
uv run avatar-adapter swarm --session <session_id> --once
```

The bridge polls `history.jsonl` (~250–500 ms), maps persisted `chat.*` and `team.*` events, handles
log rewrites/truncation/archival, and keeps the Avatar run waiting when Swarm is waiting on a human.
It never answers, approves or writes to JiuwenSwarm. Details:
[JiuwenSwarm guide](docs/integrations/jiuwenswarm.md).

## A look inside

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/screens/history-replay-mira.png" alt="History replay with the Mira skin at the waiting-for-approval step, with a replay banner, state-change list, scrubber and steps chips" width="100%" />
      <p><strong>Replay, exact.</strong> Every state, reaction, chip and speech bubble comes from stored protocol messages. The replay banner is always visible, voice is off and reactions only play as you step. Mira is the openJiuwen Works magpie courier, used as the second skin with attribution.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/screens/embed-orbit.png" alt="Embed page with a live preview of the avatar-presence web component, a copyable snippet, attributes table and read-only origin note" width="100%" />
      <p><strong>One tag, any page you control.</strong> <code>&lt;avatar-presence&gt;</code> is a framework-agnostic web component with Shadow DOM, constructed stylesheets, escaped text and its own SSE subscription. Same-origin by default; cross-origin only through an exact read-only allowlist.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/screens/stage-failed-orbit.png" alt="Avatar Stage showing Failed with a red-accented Orbit, a plain-text detail and a next-step hint pointing to the agent console" width="100%" />
      <p><strong>Failure is not decoration.</strong> <code>failed</code> and <code>cancelled</code> have their own states, plain-text details and next steps. Official adapters add no mood or reaction to waiting, rejection, failure or cancellation.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/screens/mobile-stage-orbit.png" alt="Mobile view of the Avatar Stage in a narrow window with the character, state, speech bubble and corner widget" width="100%" />
      <p><strong>Small screen, same honesty.</strong> The Stage, corner widget, state text and freshness indicator work at 390 px with no horizontal overflow. The corner widget is always available and expands on click.</p>
    </td>
  </tr>
</table>

## The presence model

| State | What it means | What you see |
|---|---|---|
| `idle` | No active work; ready. | Relaxed pose, neutral halo. |
| `thinking` | Model is reasoning/planning; no tool running yet. | Periwinkle focus expression, thought dots. |
| `working` | A tool or step is executing. | Mint focus expression, working prop, running chips. |
| `waiting_for_approval` | Runtime paused on a confirm/approval interrupt. | Amber attentive pose, approval badge, explicit "decision is made in the agent console" guidance. |
| `waiting_for_input` | Runtime paused waiting for an answer. | Sky pose, question badge, "Needs your answer". |
| `speaking` | Answer delivery is underway (streaming deltas where available, or final answer delivery). | Moving mouth/beak, speech bubble. |
| `done` | Run completed. | Mint pleased face, check badge, `wave`. |
| `failed` | Run ended with an error. | Red still pose, alert badge, plain-text detail and next step. |
| `cancelled` | Run was stopped or ended without success. | Slate settled pose, stop badge, no failure theatre. |

- **6 moods** (`calm`, `focused`, `curious`, `concerned`, `pleased`, `playful`) are optional secondary
  tags; official adapters send none by default.
- **5 reactions** (`nod`, `wave`, `shrug`, `cheer`, `concern`) are one-shot cues. Adapters emit only
  `nod` after a successful tool and `wave` on completion; they never attach emotion to waiting,
  rejection, failure or cancellation.
- **Freshness is part of the contract.** If a live run sends nothing for 20 s, the UI says
  "No update for 20s — last state: …" and pauses looping animation. A lost stream says
  "Connection lost — reconnecting". A closed run says "Run complete". A stale run never looks live.
- **Provenance is always labelled.** Run-id prefixes (`fixture-`, `openjiuwen-scripted-`,
  `openjiuwen-scripted-auto-`, `openjiuwen-live-`, `swarm-`) become visible badges; local producers
  are labelled `Local producer`.
- **Calm and reduced motion.** `prefers-reduced-motion: reduce` or the Calm setting disables every
  animation and transition and keeps static pose art; the state remains in words, ARIA labels and
  document title. A11y is checked with axe in Chromium.

## How it works

<div align="center">
  <img src="docs/assets/architecture.svg" alt="Architecture: browser app and embed widget connect to the local Avatar server; RunHub validates, reduces, archives and fans out; local producers feed messages; adapters observe real openJiuwen and JiuwenSwarm runtimes read-only" width="100%" />
</div>

Avatar is one local Python process around a deterministic kernel:

- **Protocol + kernel** (`src/avatar/protocol`, `src/avatar/domain`): strict JSON parser, JSON Schema
  v1, limits, pure reducer, typed errors. The same reducer is mirrored in TypeScript.
- **Hub + archive** (`src/avatar/application`, `src/avatar/store`): one `Runtime` composition root,
  single-owner home lock, append-only JSONL per run, atomic ingest ordering, replay/live gap-free
  fan-out, corrupt-tail repair, bounded subscribers.
- **Server** (`src/avatar/interfaces/server`): FastAPI, pure-ASGI Host/Origin/CSP middleware, SSE,
  WebSocket, static UI, no CORS by default.
- **SDKs** (`src/avatar/sdk`, `web/src/widget`): `PresenceEmitter` / `AsyncPresenceEmitter` and the
  `<avatar-presence>` web component.
- **Adapters** (`src/avatar/adapters`): openJiuwen translator + rails + recorder + driver; JiuwenSwarm
  read-only session-log translator + poller.
- **Frontend** (`web/`): vanilla TypeScript + Vite, no UI framework, committed build. The light
  "field instrument" console has a dark presence viewport, Stage, History/replay, Embed, corner
  widget and settings; static SVG skins are posed with CSS 2D.

See [docs/architecture.md](docs/architecture.md) for layer rules, data flow and adapter details.

## Avatar Presence Protocol v1

A small versioned JSON protocol over local HTTP ingest, SSE and WebSocket:

```json
{
  "protocol": "avatar.presence",
  "version": 1,
  "type": "presence",
  "id": "msg_5",
  "run_id": "openjiuwen-scripted-demo",
  "seq": 5,
  "ts": "2026-12-18T00:00:05.000Z",
  "state": "waiting_for_approval",
  "speech": { "text": "The note is ready for your decision.", "mode": "replace", "lang": "en" },
  "detail": "Your decision is made in the agent console: approve or decline publish_release_note.",
  "chips": [
    { "id": "approval_call_publish", "kind": "approval", "label": "publish_release_note", "status": "waiting" }
  ]
}
```

- **Strict and bounded:** unknown fields, duplicate JSON keys, non-finite numbers, depth > 8, lone
  surrogates, bidi/C0 controls and > 16 KiB bodies are rejected. Details never echo payload text.
- **Ordered and idempotent:** `seq` starts at 0 and increments by 1; identical re-delivery returns
  `{duplicate: true}` even after close; conflicts are `409`; closed runs are `423`.
- **Two read transports, one hub:** SSE (`/api/runs/{id}/events/stream`) and WebSocket
  (`/ws/presence/{id}`) deliver the same `hello` → replay → live frames, with `Last-Event-ID` / after-seq
  resume and no gap. WS accepts only bounded ping frames.
- **No control plane:** no approve, answer, execute or mutation message exists.
- **Parity tested:** shared golden fixtures in `tests/fixtures/golden/` must produce identical
  snapshots from the Python and TypeScript reducers.

Full reference, limits, ingestion precedence and examples: **[docs/protocol.md](docs/protocol.md)**.

## Skins, voice and embedding

- **Orbit** (default): an original porcelain presence robot with a dark visor whose expressions, props
  and halo take the state accent. Flat static SVG posed with CSS; no gradients or art are fetched.
- **Mira**: the openJiuwen Works magpie courier as an optional second skin, adapted with new
  expressions, props, reactions and a portrait halo. Attribution is in
  [docs/assets/CREDITS.md](docs/assets/CREDITS.md); Avatar remains a standalone project with its own
  identity.
- **Voice (optional, off by default):** uses browser `speechSynthesis`, prefers local voices, warns
  when only non-local voices exist, speaks only final text from the live Stage run when enabled, and is
  cancelled on replay/navigation/hide/delete/run switch. Mouth movement is **timed to speech events**,
  not analysed audio — browsers do not expose synthesized audio; the UI says so.
- **Embed:**

  ```html
  <script type="module" src="http://127.0.0.1:8790/avatar-widget.js"></script>
  <avatar-presence run-id="fixture-release-check" mode="corner" skin="orbit"></avatar-presence>
  ```

  Attributes: `run-id`, `mode` (`corner` · `stage` · `inline`), `skin` (`orbit` · `mira`), `calm`.
  The component takes its server origin from the script URL — never an arbitrary `src`. See
  [docs/embedding.md](docs/embedding.md), including the exact read-only `AVATAR_EMBED_ORIGINS`
  allowlist for cross-origin pages.

## Local-first and safe by design

- **Loopback only** (`127.0.0.1`), canonical origin, exact `Host` allowlist, proxy headers disabled,
  no CORS by default. `localhost` page loads redirect to `127.0.0.1`.
- **Origin checked everywhere**: POST, DELETE, SSE and WebSocket (before `accept()`); `Origin: null`
  rejected. Mutations require `X-Avatar-Client` + JSON content type.
- **Untrusted output is data**: dynamic text only via `textContent`/text nodes, no dynamic
  `innerHTML`, no inline styles/scripts, static SVG only, strict CSP without `unsafe-inline` or
  `unsafe-eval`, Shadow DOM widget styles via constructed stylesheets. XSS and CSP are tested in real
  Chromium.
- **No approval controls**, no auto-approval helper for live runs; scripted simulated decisions are
  visibly labelled. The presence recorder cannot raise into the agent loop.
- **Local archive controls**: `uv run avatar runs list|show|export|delete|clear --yes`, plus History
  delete/clear. Files are owner-only where POSIX modes apply; symlinks and path escapes are refused.
- **Threat model and residual limits**: [docs/security.md](docs/security.md).

## Built on openJiuwen

Avatar pins `openjiuwen>=0.1.21,<0.2` in the project metadata and resolves it in the project venv
(verified 0.1.22 on Python 3.13.5). The adapter uses the public `ReActAgent`, `AgentRail`,
`ConfirmInterruptRail` and `AskUserRail`. The runtime spike recorded callback order, the abort
behaviour of interrupt rails, interrupt result shapes, resume keys and the auto-confirm edge; the
findings drive the rail design. `uv run avatar doctor --strict` proves the imports and prints the
resolved module path. If the runtime cannot be imported, Avatar stops — it never substitutes a
hand-written agent loop.

## Tests and verification

```powershell
uv sync --extra dev --extra openjiuwen
uv run pytest -q                         # unit + integration, including scripted real-runtime runs
uv run ruff check src tests
uv run mypy

cd web
npm ci
npm run typecheck
npm test                                 # Vitest: reducer parity, faces, voice, settings, asset safety
npm run e2e                              # Playwright + axe against a real local server
npm run build                            # rebuilds committed app + embed widget
```

Tested in CI: Python 3.12/3.13, Windows unit tests, openJiuwen contract tests, web unit/build,
Chromium E2E + axe, security/dependency audits, wheel smoke. Live model calls are **not** in CI; the
repeatable evidence is the scripted real-runtime path. `npm run e2e` starts its own throwaway server
and home.

## Limitations (v0.1)

- **No audio-level lip-sync.** Browser `speechSynthesis` does not expose synthesized audio; mouth
  movement is a disclosed timed approximation from speech events.
- **No native overlay or tray yet.** The UI is a local web surface designed to be wrapped later; the
  corner widget lives inside the page, not above the OS desktop.
- **Loopback trust is the OS account.** There is no per-user auth; shared OS accounts are out of scope.
- **Plaintext local archive.** It may contain sensitive text emitted by the observed agent; use OS
  account hygiene/disk encryption and the delete/export controls.
- **JiuwenSwarm integration is session-log observation**, not a gateway subscription or token stream;
  `chat.delta` is not persisted by Swarm.
- **`speaking` for openJiuwen** means final-answer delivery, not token-by-token streaming; the runtime
  callbacks used here expose the final answer.
- **Provenance badges are labels**, derived from run-id prefixes chosen by local producers, not
  cryptographic attestations.
- **No remote/multi-user mode.** Binding is refused outside loopback in v0.1.
- **Embedding is read-only and exact-origin allowlisted** for cross-origin pages; no remote skin URLs.

## Roadmap

- **v0.2 — richer presence:** local audio pack with real analyser-driven mouth animation, document
  Picture-in-Picture / tray companion, optional local notifications when an approval is needed,
  JiuwenSwarm gateway streaming bridge, search across history, more accessibility verbosity options.
- **v0.3 — native shell:** Tauri/Electron wrapper around the same local server and web UI, with a
  system-tray presence and deep links (`avatar://run/...`).
- **v0.4 — protocol ecosystem:** local/community skin manifests (no remote loading by default),
  multi-run group presence and protocol v2 only if real integrations require breaking changes.

## Documentation

- [Plan and critique record](docs/plan.md) · [Decision sheet](docs/decisions/project-sheet.md) ·
  [Runtime spike](docs/decisions/0001-runtime-spike.md)
- [Protocol reference](docs/protocol.md) · [Embedding](docs/embedding.md) · [Architecture](docs/architecture.md)
- [openJiuwen adapter](docs/integrations/openjiuwen.md) · [JiuwenSwarm bridge](docs/integrations/jiuwenswarm.md)
- [Security and privacy](docs/security.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) ·
  [Credits](docs/assets/CREDITS.md)

## Credits and license

Orbit is original to Avatar. Mira is the openJiuwen Works mascot, used with attribution as an
optional skin (see [docs/assets/CREDITS.md](docs/assets/CREDITS.md)). Avatar is a standalone project.

Apache-2.0. See [LICENSE](LICENSE).
