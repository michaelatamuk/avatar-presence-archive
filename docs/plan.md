# Avatar — v0.1 plan

> Status: proposed for approval · Date: 2026-12-17
> Companion: [`docs/decisions/project-sheet.md`](decisions/project-sheet.md)
> Build doctrine: read first, then spike, then build the vertical slice.

## 1. What Avatar is

**Avatar is the presence layer for openJiuwen agents.** An agent's runtime already knows whether it
is thinking, calling a tool, waiting for a person, speaking, finished, or failed. Avatar turns that
knowledge into an expressive, readable face — a large stage character, a corner companion, and a
short replay — and gives any developer a small protocol to drive their own character.

It is three things that fit together:

1. **A local web app** with a Stage, a corner widget, and History/replay.
2. **A versioned wire protocol**, the *Avatar Presence Protocol*, carried as JSON over WebSocket
   and SSE, with a tiny HTTP ingest path for producers.
3. **Adapters and SDKs**: a real openJiuwen adapter, a JiuwenSwarm session bridge, a Python SDK,
   and a framework-agnostic `<avatar-presence>` web component.

**What Avatar is not:** a model host, an agent framework, an approval console, a chat product, or
a telemetry service. It cannot approve, answer, execute tools, or change an agent run. It shows
what the agent runtime is doing, and it says so in text as well as in motion.

The product is deterministic by design. The only agent in the picture is the openJiuwen agent the
user runs; Avatar contains no language model and makes no task decisions.

### Positioning sentence

> Avatar gives any openJiuwen agent a face: it shows what the runtime last reported — thinking,
> working, waiting for your call, speaking, done, failed, or cancelled — and a small versioned JSON
> protocol lets any agent surface show the same presence.

---

## 2. Users and jobs

**Primary v0.1 user:** the developer or designer building an openJiuwen agent experience who needs
to see, demo, and embed what the agent is doing without reading a wall of logs. Their job: *"Show
the agent's state honestly, make it obvious when a person is needed, and let me drive the same
character from my own stack."* Secondary users are an operator watching a JiuwenSwarm session and an
embedding developer using the protocol/SDK. If Avatar vanished tomorrow, the primary user would lose
the ready-made character, state model, protocol and embeddable surface — not their agent runtime.

| User | Job to be done | What they already trust |
|---|---|---|
| **Agent developer / designer (primary)** | "Show me what my agent is doing, make 'needs me' obvious, and give me a character I can reuse in my own surface." | openJiuwen runtime, rails, their own model key, local Python, small documented JSON. |
| **JiuwenSwarm operator (secondary)** | "Let me watch a running agent or team session from a presence view without changing Swarm." | JiuwenSwarm's own session data and UI. |
| **Embedding app developer (secondary)** | "Drop a corner character into my page and feed it presence events." | One script tag / web component, or the Python SDK. |

### Product principles

- **Words first, face second.** Every view names the state in text and exposes it to assistive tech.
- **Truthful presence.** A state is what the runtime last reported, shown with how long ago it was
  reported. The face never invents progress; a silent producer is shown as quiet/disconnected, not
  as a happy looping animation.
- **Calm by default.** Motion is purposeful, reduced-motion is honoured, calm mode removes it.
  Consequential states (waiting, rejected, failed, cancelled) do not get editorial emotions from the
  adapters unless a producer explicitly asks for a mood or reaction.
- **Local and quiet.** Loopback only, no external assets, no accounts, no telemetry.
- **Small surface.** One schema, one reducer semantics, two read transports over one hub, two skins,
  one embed tag.
- **Honest about limits.** What is deterministic, scripted, simulated, approximated, or not verified
  is labelled in the UI and README.

---

## 3. Scope

### 3.1 In scope for v0.1

- **Web app** (served by the local Python server):
  - **Stage** — large character, current state, speech bubble, detail line, live tool/step chips,
    mood tags, approval-pending and input-pending appearance, run selector.
  - **Corner widget** — small always-available character that shows state and expands on click to
    a compact panel with state, speech and chips. Also available as an embeddable custom element.
  - **History / replay** — recent runs with state, event count, last update, and a replay player
    with scrubber, step, play/pause, and speed; every state and reaction is visible.
  - **Embed page** — live embed preview, copyable snippet, skin picker, attributes reference.
  - **Display settings** — skin (`Orbit`, `Mira`), calm mode, voice off by default, reduced-motion
    indicator. Persisted in `localStorage` only.
- **Expressive state model**:
  - States (9): `idle`, `thinking`, `working`, `waiting_for_approval`, `waiting_for_input`,
    `speaking`, `done`, `failed`, `cancelled`. The first seven named in the brief are required;
    `waiting_for_input` keeps ask-user interrupts honest instead of mislabelling them as approvals,
    and `cancelled` keeps stopped/budget-ended runs from being mislabelled as `failed`.
  - Mood tags (6): `calm`, `focused`, `curious`, `concerned`, `pleased`, `playful`. (No `tired`: a
    slow agent is slow, not sleepy.)
  - Reactions: `nod`, `wave`, `shrug`, `cheer`, `concern`.
  - Optional speech channel with `replace`, `append`, and `final` modes.
  - Live chips for tools, steps, approvals, inputs, team items, and model calls.
- **Avatar Presence Protocol v1**: JSON Schema, prose reference, SSE + WebSocket read paths,
  validated HTTP ingest, examples, Python codec and TypeScript parser/reducer.
- **openJiuwen adapter**:
  - `AvatarPresenceRail` (observes model/tool lifecycle), `AvatarConfirmRail` and
    `AvatarAskUserRail` (emit waiting states from real interrupt rails), and a small session driver.
  - Live CLI example that runs a real openJiuwen agent mission against Avatar, including a local
    outbound-like tool gated by the real confirm rail, and a failure path.
  - Fixtures demo that works with no model, no key, and no network beyond localhost.
- **JiuwenSwarm bridge**: polls a running session's persisted `history.jsonl` (about 250–500 ms) and
  maps the event types that are actually persisted (`chat.llm_call_*`, `chat.tool_call`,
  `chat.tool_result`, `chat.ask_user_question`, `chat.final`, `chat.request_completed`,
  `chat.subagent_activity`, `chat.subtask_update`, `team.task`, `team.message`, `team.error`,
  `chat.error`) to presence. It handles log rewrite/truncation/archive identity changes. Read-only
  observation; no gateway protocol changes.
- **Skins**:
  - `Orbit` — neutral original character (default).
  - `Mira` — the openJiuwen Works magpie courier, adapted as a skin with new poses/expressions.
    Attribution and provenance are recorded in `docs/assets/CREDITS.md`; Avatar remains a standalone
    project and does not use Works marks as its identity.
  - Static SVG + CSS 2D poses; no third-party avatar service, no remote skins.
- **Voice (optional, off by default)**: browser `speechSynthesis`; mouth animation timed to browser
  speech events with a fallback timer. No service of our own. Disclosed limitation: browsers do not
  expose synthesis audio, so this is a timed envelope approximation, not audio-level analysis; some
  browser/OS voices may be network-backed, so the UI prefers local voices and warns when it cannot.
- **Embeddable SDK**:
  - `<avatar-presence mode="stage|corner|inline" run-id="..." skin="orbit|mira">` web component
    with Shadow DOM, escaped text, and its own SSE subscription. The server origin is taken from the
    widget script's own URL; it is not an arbitrary `src`.
  - v0.1 embedding works on pages served by Avatar, or on origins the operator explicitly lists in
    `AVATAR_EMBED_ORIGINS` (exact origins, read-only CORS + SSE + widget script only, default empty).
    Mutation endpoints never get CORS.
  - Python `PresenceEmitter` / `AsyncPresenceEmitter` for ingestion with automatic sequencing.
- **Data controls**: local archive, run list/show/delete/export/clear CLI, delete in History, docs
  on retention and deletion.
- **Docs**: README at presentation bar, protocol reference, adapters guide, integration guide,
  security/threat model, contributing, ADR log, changelog, screenshots, architecture diagram.

### 3.2 Explicitly out of scope for v0.1

- Native desktop overlay, OS tray, Tauri/Electron packaging. (The web app is designed as a
  self-contained local web surface so a wrapper can load it later.)
- Model hosting, model routing, API key storage, or any LLM call inside Avatar.
- Cloud, accounts, multi-user sync, remote/LAN binding, bearer-token remote mode.
- 3D engines, video/Lottie authoring tools, user-uploaded skins, skin marketplace.
- Voice cloning, external TTS, audio streaming.
- Analytics, telemetry, crash reporting.
- Approval or answer controls in Avatar.
- Mobile native apps.

---

## 4. Journeys

| # | Journey | Default owner | Agent decision | Deterministic piece | Artifact | Human gate | Built in v0.1 |
|---|---|---|---|---|---|---|---|
| 1 | Fixture demo (no key) | Deterministic harness | none | fixture script → SDK → hub → UI/replay | archived fixture runs | none | Yes |
| 2 | Live openJiuwen mission | **openJiuwen agent** | picks read tool, then gated publish tool, writes final answer | rail → translator → hub → UI | local demo note + archived run | real openJiuwen confirm rail (human answers in CLI) | Yes |
| 3 | JiuwenSwarm running session | **JiuwenSwarm agent/team** | all task decisions happen in Swarm | session-log poll → translator → hub → UI | archived presence run | stays in Swarm | Yes |
| 4 | Embed in another app | Integrator | depends on integrator's agent | web component + SSE (same origin or exact `AVATAR_EMBED_ORIGINS` allowlist) | none | none | Yes |
| 5 | History & replay | UI | none | event log → reducer | replay view | none | Yes |
| 6 | Skins, calm, voice | UI | none | skin registry, local prefs, browser speech | none | user toggle for voice | Yes |

### 4.1 UI shape

```text
+----------------------------------------------------------------------------------+
|  Avatar        Stage   History   Embed          [run selector]   [settings]     |
+----------------------------------------------+-----------------------------------+
|  WHAT THE AGENT IS DOING                     |  STEPS                            |
|                                              |  [tool] lookup_release  done      |
|             ( large character )              |  [approval] publish_note waiting  |
|                                              |                                   |
|  "A short status note is ready..."           |  Updated 2s ago · live            |
|  Waiting for your approval                   |  Next: decide in the agent console|
|  Where the decision is made                  |  Details: source, mood, reactions |
|                                              |  recent states timeline           |
|  state rail: idle thinking working waiting … |                                   |
+----------------------------------------------+-----------------------------------+
|  corner widget preview (bottom-right, expands on click)                         |
+----------------------------------------------------------------------------------+
```

- The **Stage** is the default route (`/`). Empty state explains the two demo commands and shows
  the character idle with a state label. It answers three user questions: what is it doing, what
  just happened, who must act next. Moods, reactions and source are secondary details, not the main
  headings. The browser tab title carries the state while a run is live (for example
  "Waiting for approval · Avatar").
- **Freshness and connection** are always visible: "Live · updated 2s ago" while the SSE stream is
  connected; after 20 seconds without a message the label becomes "No update for 20s — last state:
  thinking", the visual loop pauses (no forever-spinning thinking face), and a stream error shows
  "Connection lost — reconnecting". This is derived presentation, not a protocol state.
- **Provenance** is shown as a small badge derived by the server from the run-id prefix
  (`fixture-`, `openjiuwen-scripted-`, `openjiuwen-live-`, `swarm-`, otherwise `local`). Official
  demo commands use those prefixes; replay always carries the banner "Replay — historical run".
- The **corner widget** is always present in the app (bottom-right). Collapsed it is a small
  character with a state dot and accessible label; clicked it expands to a card with state, speech,
  detail, freshness, and top chips. Escape closes; focus stays usable. The embed page shows the same
  component on its own. It contains no controls for approving, answering, or executing.
- **History** (`/history`) lists runs newest first with title/ID, last state, updated time, event
  count, provenance badge, and delete (button requires a confirm step). Selecting a run opens the
  replay: character (chosen skin), state at the selected step, speech, chips, reactions, a
  state-change segment list (highlights), and a scrubber over publisher messages. Playback steps at
  1×/2×/4× using reduced events through the same reducer. Replay never opens a live SSE stream,
  never triggers voice and never fires reaction animations on initial load; reactions play only
  when playback steps onto them. A persistent "Replay — historical run" banner covers the stage.
- **Embed** (`/embed`) renders an `<avatar-presence>` preview attached to the selected live run,
  the copyable snippet, attributes, and protocol notes.
- **Settings** is a popover/dialog: skin, calm mode, voice toggle (off by default) with the voice
  disclosure, reduced-motion status. No account, no telemetry toggles.

**Presentation checkpoint:** the hero banner, architecture diagram and a real one-screen capture
are built alongside the Stage in slice 3 (first screenshot) and finalised in slice 8, not left to
the last moment. Mira's attribution is written before her skin is drawn.

### 4.2 State model and appearance

| State | Meaning | Face / pose (both skins) | Default behaviour | Typical source events |
|---|---|---|---|---|
| `idle` | No active work; ready. | Relaxed, soft blink (calm: still). | Neutral; no chips required. | `hello`/start, explicit reset. |
| `thinking` | Model is reasoning or planning; no tool running yet. | Eyes up / hand to chin / slow dots. | Slow pulse; pauses if no update for 20 s. | before model call, `chat.llm_call_start`. |
| `working` | A tool or step is executing. | Determined eyes, animated tool/gear prop, focused stance. | Chips show running item; progress appears as text. | tool start / step start. |
| `waiting_for_approval` | Runtime is paused on a confirm interrupt. | Attentive look, amber badge, raised card. | Distinct amber border + "Waiting for your approval"; text names where the decision is made. Adapter adds no mood/reaction by default. Avatar offers no approve button. | confirm rail interrupt, plan approval question. |
| `waiting_for_input` | Runtime is paused on an ask-user interrupt. | Curious tilt, question mark badge. | Distinct sky/violet treatment + "Needs your answer"; text names where to answer. Adapter adds no mood/reaction by default. | ask-user rail / Swarm question. |
| `speaking` | Answer delivery is underway: streaming deltas were observed, or a final answer is being delivered to the viewer. | Mouth moves with speech timing; open posture. | Bubble shows speech; optional voice. Adapters with no token stream enter `speaking` once at final-answer delivery before `done`; docs say so. | final answer delivery / streaming delta. |
| `done` | Run completed successfully. | Pleased eyes, small wave, settled. | Emerald accent; speech final remains until cleared; adapter may send `wave`. | after invoke success / Swarm request completed. |
| `failed` | Run ended in error. | Concerned brows, drooped shoulders, still. | Red accent; failure detail in plain text; no joke in error text; adapter sends no reaction/mood by default. | invoke exception / `chat.error`. |
| `cancelled` | Run was stopped or ended without success (cancel, budget stop, abort). | Neutral, settled, hand lowered. | Slate accent; detail says it was stopped; not shown as failure unless the producer says so. | cancellation / budget terminal / abort. |

**Reactions** are one-shot visual cues attached to a message: `nod`, `wave`, `shrug`, `cheer`,
`concern`. They play once when a live message advances the snapshot's reaction sequence. They never
animate on initial history load or reconnect. Under reduced motion or calm mode they never animate;
the reaction name appears as text in the details list. Adapters must not attach emotions to waiting,
rejection, failure or cancellation by default; a user's "no" is neutral, not a shrug, and a pending
approval is not anxiety.

**Moods** are descriptive tags (up to 4) shown as secondary chips and used only for subtle pose
accent and colour, never as a replacement for state. The protocol supports them; the official
adapters use `[]` unless an opt-in flag asks for a mood.

**Speech** is optional. The bubble shows speech text if present; otherwise the state label and
detail line carry meaning. Speech text is always plain text.

**Reduced motion / calm mode:** `prefers-reduced-motion: reduce` disables transitions, loops, and
reactions automatically; calm mode does the same even when the OS has no preference and keeps the
character in static pose art. State text and chip updates are never animated or delayed. Voice is
disabled during replay and cancelled on run switch, delete, hide, and close.

---

## 5. Avatar Presence Protocol v1

### 5.1 Design rules

- **Language-agnostic JSON**, no Python/JS-specific types, no executable content.
- **Versioned and strict**: `protocol: "avatar.presence"`, `version: 1`; unknown fields, duplicate
  JSON keys, `NaN`/`Infinity`, nesting deeper than 8, lone surrogates, C0 controls (except `\n` and
  `\t`), DEL, and bidi formatting controls are rejected before or during validation. Breaking
  changes require a new version.
- **Self-describing state on every update**: every `presence` message carries `state`. Optional
  fields describe changes to mood, speech, chips, reaction, detail, source, or title.
- **Ordered and idempotent per run**: publisher messages (`presence`, `bye`) carry `seq` starting
  at 0 and increasing by 1. Idempotency precedence is specified in §5.5; identical re-delivery is a
  no-op, conflicts are explicit errors.
- **Bounded**: byte, string, array, depth, and event-count limits are part of the schema and server.
- **Read paths**: SSE and WebSocket deliver the same messages with the same replay semantics.
- **Ingest path**: validated HTTP `POST`; only local producers. There is no approval/command message.

### 5.2 Envelope

Every message:

```json
{
  "protocol": "avatar.presence",
  "version": 1,
  "type": "presence",
  "id": "msg_01J...",
  "run_id": "run_release_check",
  "seq": 4,
  "ts": "2026-12-17T10:15:30.123Z"
}
```

`type` is one of `presence`, `bye` (publisher → server → subscribers) or `hello`, `ping`, `pong`,
`error` (control). `presence` and `bye` require `seq`; control messages may omit it. `id` matches
`^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$`; `ts` is an RFC 3339 timestamp with a timezone offset (stored
as sent, compared as an instant). `ping` may be sent by a WebSocket client with an optional `nonce`
(`^[A-Za-z0-9._:-]{0,64}$`); the server answers with `pong`.

### 5.3 `presence` message

```json
{
  "protocol": "avatar.presence",
  "version": 1,
  "type": "presence",
  "id": "msg_...",
  "run_id": "run_release_check",
  "seq": 4,
  "ts": "2026-12-17T10:15:30.123Z",
  "run_title": "Release status note",
  "state": "waiting_for_approval",
  "mood": [],
  "speech": { "text": "The note is ready for your decision.", "mode": "replace", "lang": "en" },
  "detail": "Your decision is made in the agent console: approve or decline publish_release_note.",
  "chips": [
    { "id": "tool_lookup", "kind": "tool", "label": "lookup_release_status", "status": "done" },
    { "id": "approval_publish", "kind": "approval", "label": "publish_release_note", "status": "waiting" }
  ],
  "chips_remove": [],
  "source": { "adapter": "openjiuwen", "event": "confirm_interrupt" }
}
```

Field semantics:

| Field | Type | Required | Semantics |
|---|---|---|---|
| `state` | enum (9 states) | yes on every `presence` | Replaces current state. |
| `mood` | array of enum, ≤ 4, unique | no | Replaces mood list when present. Empty array clears. |
| `reaction` | `{ "name": "nod" \| "wave" \| "shrug" \| "cheer" \| "concern" }` | no | Appends a one-shot reaction record; snapshot keeps the latest `{name, seq}` and the bounded reaction list. |
| `speech` | object or `null` | no | `null` clears speech. Object: `text` (0–2000 chars), `mode` (`replace`, `append`, `final`), optional `lang` (`^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$`). `replace`: set text, set `lang` to the supplied value or `null`, set `final: false`. `append`: append to existing text (or empty speech), keep the **first** 2000 characters, preserve the existing `final` flag, keep existing `lang` unless it was null and a lang is supplied. `final`: if text is non-empty, set text and `final: true`; if text is empty and speech exists, only set `final: true`; if speech is null and text is empty, no speech is created. Lang is set/kept as for `replace`. |
| `chips` | array of Chip, ≤ 12 | no | Upsert by `id`, moving the chip to most-recent position; snapshot retains the 20 most recent. Chip: `id` (`^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$`), `kind` (`tool`, `step`, `approval`, `input`, `team`, `model`), `label` (1–80 chars), `status` (`pending`, `running`, `done`, `failed`, `waiting`, `skipped`), optional `detail` (≤ 160 chars). |
| `chips_remove` | array of chip ids, ≤ 20 | no | Removes matching chips. Applied before `chips` upserts. |
| `detail` | string (≤ 280) or `null` | no | Short plain-text context; `null` clears. |
| `run_title` | string (1–120) | no | Human-friendly run label; latest non-null wins. |
| `source` | `{ "adapter": slug, "event": slug? }` | no | Optional producer-reported provenance; slugs `^[a-z0-9][a-z0-9_.-]{0,39}$`. UI treats it as reported metadata, not proof. |

`detail` and speech text are untrusted plain text. Bidi formatting characters are rejected so text
cannot visually spoof state labels; rendering also isolates dynamic text (CSS `unicode-bidi:
isolate`) and uses `<bdi>`/text nodes.

### 5.4 Other messages

- **`hello`** (server → subscriber): `{type: "hello", ..., "server": "0.1.0", "last_seq": 5, "closed": false}`.
  `last_seq` includes a stored `bye`; `-1` means empty. Sent before replay on every SSE/WS connection.
- **`bye`** (publisher → server → subscribers): requires `seq`; optional `reason` (≤ 80 chars).
  Marks the run closed after the message is stored. No further new publisher messages are accepted.
- **`ping` / `pong`**: `nonce` string ≤ 64 chars. WebSocket only; SSE uses comments.
- **`error`** (server → WS client): `{type: "error", "error": {"code": "...", "message": "...", "ref": "..."}}`.
  HTTP errors use `{"error": {"code", "message", "details"}}`; validation details contain JSON
  paths and codes only, never the submitted text.

### 5.5 Transport, idempotency, and endpoints

| Path | Method | Purpose |
|---|---|---|
| `/api/runs/{run_id}/events/stream?after_seq=N` | GET (SSE) | `event: hello`, then stored messages with `seq > N` (`id: <run_id>:<seq>`), then live messages, then close after a `bye` was delivered. Heartbeat comment every 15 s. Without `after_seq`, a valid `Last-Event-ID: <run_id>:<seq>` is honoured; otherwise `after_seq=-1`. `after_seq` outside `-1..last_seq` is `400` before the stream starts. |
| `/ws/presence/{run_id}?after_seq=N` | WebSocket | Same order and frames as SSE. Client frames are limited to 16 KiB and to `ping` JSON (rate-limited); anything else closes with `1008`. Close codes: `1000` after delivering `bye`, `1001` on server shutdown/delete, `1008` for policy/origin/unknown run, `1011` internal error. |
| `/api/runs/{run_id}/messages` | POST | Ingest one publisher message (`presence` or `bye`). Requires `X-Avatar-Client` (`^[a-z0-9][a-z0-9_.-]{0,31}$`) and `Content-Type: application/json`. |
| `/api/runs` | GET | List runs newest first (≤ 200). |
| `/api/runs/{run_id}` | GET | Archived messages, reduced snapshot, closed flag, metadata/provenance. |
| `/api/runs/{run_id}` | DELETE | Delete archive + in-memory state; active subscribers are closed (`1001`/stream end). Requires `X-Avatar-Client`. |
| `/api/runs/{run_id}/export` | GET | JSON export (`Content-Disposition: attachment`, `Cache-Control: no-store`). |
| `/api/health`, `/api/ready` | GET | Health and readiness (schema/protocol/build presence). No secrets. |

**Ingest order and error precedence** (checked atomically under the per-run lock):

1. Transport/parse checks: body streamed and counted; more than 16 KiB → `413 body_too_large`
   (regardless of `Content-Length` or chunking); `Content-Encoding` present and not `identity` →
   `415 unsupported_content_encoding`; duplicate keys/NaN/depth/encoding/schema errors → `422
   validation_error` (no payload echo); `run_id` path/body mismatch → `422`.
2. Look up the run under the home lock. If a stored message has the same `seq`: identical `id` and
   canonical JSON payload → `200 {duplicate: true}` (even after `bye`); otherwise → `409 seq_conflict`.
3. If the `id` was already stored with another `seq` → `409 id_conflict`.
4. If the run is closed → `423 run_closed`.
5. If `seq != last_seq + 1` → `409 seq_conflict`.
6. If the run already has 1,000 messages → `429 run_full`.
7. If this is a new run and 200 runs exist → `507 archive_full` (no hidden runs; delete something).
8. Otherwise append, reduce, and fan out to subscribers before releasing the lock.

**Replay/live ordering:** the hub registers a new subscriber and snapshots the replay list under the
same per-run lock, then releases the lock and sends replay followed by queued live messages; there
is no gap and no duplicate. Reducers also ignore any message with `seq <= snapshot.seq` (and treat
only an identical last `(id, seq)` as valid duplicate; a different message at the same seq is an
error).

**Origin / Host / CORS:** the canonical origin is `http://127.0.0.1:<port>`. `Host` must be
`127.0.0.1:<port>` or `localhost:<port>` on every request including static files and WS handshakes;
`localhost` page requests are redirected to the canonical origin, and `X-Forwarded-*` is ignored
(proxy headers disabled). `Origin`, when present, must be the canonical origin or an exact entry in
`AVATAR_EMBED_ORIGINS`; `Origin: null` is always rejected. WS and SSE apply this check (WS before
`accept()`); WebSocket clients without an `Origin` header are local non-browser clients under the
loopback trust boundary. No CORS by default. When `AVATAR_EMBED_ORIGINS` is set, only read-only
GET/SSE/widget-script responses for those exact origins receive `Access-Control-Allow-Origin` (no
credentials, no mutation methods); preflight for mutations is never granted. All `/api/*`, SSE, WS
handshake, and export responses send `Cache-Control: no-store`.

### 5.6 Reducer semantics (normative)

1. Start from snapshot `{state: "idle", seq: -1, last_message_id: null, mood: [], speech: null,
   chips: [], detail: null, run_title: null, reaction: null, reactions: [], source: null, closed:
   false, bye_reason: null, messages: 0, updated_at: null}`.
2. For a `presence` message: require `seq == snapshot.seq + 1`; set `state`; replace mood if present;
   update speech per §5.3; remove chips listed in `chips_remove`; upsert chips (move to end, trim
   oldest to 20); set or clear detail; set title/source if given; if reaction present, set
   `reaction = {name, seq}` and append `{seq, ts, name}` to `reactions`; set `seq`,
   `last_message_id`, `updated_at`, increment `messages`.
3. For `bye`: require next `seq`; mark `closed: true`, set `bye_reason`, `updated_at`, `seq`,
   `last_message_id`, increment `messages`. State is unchanged (a well-behaved producer sets
   `done`/`failed`/`cancelled` first).
4. A subscriber-facing reducer sees only ordered, deduplicated messages; `seq <= snapshot.seq` is
   ignored except that a different message at the last seq is an error. Replay stepping uses the
   same rules from the initial snapshot.
5. Reducers MUST be pure and produce identical snapshots in Python and TypeScript for the shared
   golden fixtures. Initial snapshot load and reconnect do not trigger reaction animations; only a
   newly applied live message or replay step does.

### 5.7 Limits

| Limit | Value |
|---|---|
| Run id | `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`; no path separators or `..` |
| Message id | `^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$` |
| HTTP ingest body | 16 KiB counted bytes; 16 KiB exactly accepted, +1 rejected |
| JSON nesting depth | 8 |
| Speech text | 2,000 characters |
| Detail | 280 characters |
| Chip label / detail | 80 / 160 characters |
| Moods / chips per message / chips retained | 4 / 12 / 20 |
| Messages per run | 1,000 (further ingests rejected `429 run_full`; archive remains replayable) |
| Runs retained | 200 (new-run ingest rejected `507 archive_full`; no hidden runs) |
| Subscribers per run | 16; subscriber queue 100 messages; slow subscriber is disconnected |
| WebSocket client frames | 16 KiB max; `ping` only, 5 per second per connection |
| Archives | `~/.avatar/runs/<run_id>.jsonl`, one JSON message per line, UTF-8, no BOM, file mode 0600 (best effort on Windows), home directory 0700 |

---

## 6. Architecture

### 6.1 System view

```mermaid
flowchart LR
    subgraph browser [Browser]
        app[Avatar web app<br/>Stage / Corner / History / Embed]
        widget[&lt;avatar-presence&gt;<br/>Shadow DOM embed]
    end
    subgraph avatar [Avatar local server — 127.0.0.1]
        api[FastAPI<br/>static UI, /api, SSE, WS]
        hub[RunHub<br/>validation · sequencing · fan-out]
        reducer[Presence reducer<br/>Python kernel]
        archive[(~/.avatar/runs/*.jsonl)]
    end
    subgraph producers [Local producers]
        fixture[Fixture demo]
        adapter[openJiuwen adapter<br/>rails + driver]
        swarm[JiuwenSwarm session bridge]
        sdk[Python SDK emitters]
    end
    subgraph runtime [User's agent runtime]
        oj[openJiuwen ReActAgent + rails]
        js[JiuwenSwarm running session<br/>history.jsonl]
        model[User's model provider]
    end
    app -->|HTTP + SSE/WS| api
    widget -->|HTTP + SSE| api
    api --> hub --> reducer
    hub <--> archive
    fixture --> sdk
    adapter --> sdk
    swarm --> sdk
    sdk -->|POST /api/runs/:id/messages| api
    adapter -->|AgentRail callbacks; confirm/ask rails| oj
    oj --> model
    swarm -.->|read-only polling| js
```

### 6.2 Dependency rule and package layout

Dependencies point inward: interfaces → application/hub → domain kernel; adapters → domain/SDK; the
domain imports nothing from server, adapters, or UI. No module-level runtime singletons; one
composition root (`Runtime`) created by the CLI/server and passed explicitly.

```text
src/avatar/
  __init__.py                 version, protocol constants
  config.py                   home resolution, settings, limits, no secrets
  domain/
    model.py                  protocol/dataclass models and snapshot types
    states.py                 states, moods, reactions, chips, defaults
    limits.py                 shared constants
    reducer.py                pure snapshot reducer
    errors.py                 typed error hierarchy
  protocol/
    codec.py                  JSON Schema validation, parse/serialize, message construction
    avatar-presence-v1.schema.json
  store/
    archive.py                append-only JSONL runs, recovery, list/show/delete/export, home lock
  application/
    hub.py                    RunHub: ingest, replay, subscribers, lifecycle
    runtime.py                composition root (settings + archive + hub)
  adapters/
    openjiuwen/
      __init__.py             lazy imports; doctor probe
      rail.py                 AvatarPresenceRail, AvatarConfirmRail, AvatarAskUserRail
      translator.py           normalized runtime events -> presence intents
      driver.py               invoke/resume loop helpers, interrupt extraction
      demo_agent.py           real-agent demo mission, tools, live/scripted modes
    jiuwenswarm/
      translator.py           Swarm history records -> presence intents
      bridge.py               read-only session log poller (identity/size tracking)
  sdk/
    emitter.py                PresenceEmitter / AsyncPresenceEmitter
  interfaces/
    server/
      app.py                  FastAPI app factory, middleware, routes
      routes.py               API/SSE/WS
      security.py             host/origin/headers/client-header checks
      static.py               serving committed web build + SPA fallback
    cli/
      main.py                 commands and exit codes
      doctor.py               environment/runtime/build checks
      demo.py                 fixture demo + commands
  static/                     committed built UI + embed widget (package data)
web/                          TypeScript source, Vite configs, Vitest tests
  src/                        main app, reducer, protocol, skins, widget, styles
  tests/                      UI/unit tests
tests/                        Python unit/integration/browser tests
  fixtures/                   shared golden protocol fixtures used by Python and TS
docs/                         plan, decisions, protocol, integrations, security, assets
scripts/                      demo, screenshots, checks
```

### 6.3 Technology choices

- **Backend:** Python 3.12/3.13, FastAPI, Uvicorn (`proxy_headers=False`), Pydantic v2,
  `jsonschema` for schema validation, `httpx` for SDK/tests, `websockets` for JiuwenSwarm/WS tests,
  `filelock` for the single-owner home lock. SSE is a small `StreamingResponse`; no extra SSE
  dependency. `openjiuwen>=0.1.21,<0.2` is an optional extra pinned in `pyproject.toml` and
  installed in the project venv for live adapter work; `uv.lock` is committed.
- **Frontend:** TypeScript + Vite, no UI framework. Shared pure `reducePresence` and protocol types
  in `web/src/presence/`, compiled into the app bundle and a self-contained embed bundle
  (`avatar-widget.js`) that registers `<avatar-presence>`. Shadow-DOM styles use constructed
  stylesheets (`adoptedStyleSheets`) or a same-origin linked stylesheet, never inline `<style>`
  (verified by a real-browser CSP test). Vitest + jsdom for unit/UI; Playwright for browser smoke
  and screenshots. Built assets committed under `src/avatar/static/` so a source install needs no
  Node to view the UI; hatchling package data includes the build and schema, tested from the built
  wheel.
- **Persistence and locking:** append-only JSONL per run under the Avatar home; no database.
  Snapshot is rebuilt by reducing messages; archive is the event log and replay source. The server
  holds a single-owner home lock (`~/.avatar/.lock`) for its lifetime. One per-run asyncio lock
  covers sequence check → append → reduce → subscriber registration/fan-out atomically. CLI
  archive mutations (`delete`, `clear`) go through the running server's HTTP API when the lock is
  held, otherwise they take the lock offline; `list/show/export` are read-only. On startup the hub
  rebuilds state from JSONL, truncating a corrupt trailing fragment to the last complete newline
  before any append. Each append flushes; `fsync` is optional. `DELETE` under the run lock removes
  archive + in-memory state and closes subscribers. Limits bound growth; deletion removes the file.
  Files are created 0600 and the home 0700 where the OS supports it.
- **Configuration:** `AVATAR_HOME` (default `~/.avatar`), `AVATAR_HOST` (loopback only), `AVATAR_PORT`
  (default `8790`), `AVATAR_EMBED_ORIGINS` (comma-separated exact read-only embed origins, default
  empty), model settings only for the live adapter via `AVATAR_MODEL_*` or the standard
  openJiuwen/provider variables. Secrets are read from env only and never stored, returned, or
  logged.
- **CLI commands:**
  `avatar serve`, `avatar demo` (fixtures against a running server, or `--serve` to host one),
  `avatar doctor`, `avatar version`, `avatar runs list|show|delete|export|clear`,
  `avatar-adapter openjiuwen` (live/scripted mission), `avatar-adapter swarm` (session bridge), and
  `avatar-adapter fixtures`. `avatar --help` and `avatar-adapter --help` document options.

### 6.4 Request and run flow

1. Producer builds a message via SDK → `POST /api/runs/{run_id}/messages` with `X-Avatar-Client`.
2. Middleware checks Host, Origin (if present), content type, `X-Avatar-Client`, loopback client,
   and streams the body with a 16 KiB byte counter before parsing.
3. The strict parser rejects duplicate keys, NaN/Infinity, deep nesting, lone surrogates and banned
   characters; the codec validates against the JSON Schema.
4. The hub takes the per-run lock, applies the idempotency/error precedence, appends the canonical
   line to `runs/<run_id>.jsonl`, reduces, and enqueues the message to all subscribers.
5. New subscribers register under the same lock, take the replay list, then receive queued live
   messages in `seq` order. A `bye` is stored, broadcast, closes the run, and ends streams once
   delivered.
6. UI reducer produces the same snapshot; timeline entries come from reduced messages; freshness
   and connection state are derived in the browser.

---

## 7. openJiuwen integration

### 7.1 Verified runtime facts and spike exit

**The runtime spike runs before slice 1**, not after the UI. It is throwaway code until the facts
are proven, and its findings go into `docs/decisions/0001-runtime-spike.md`.

Spike exit criteria (all must be observed in the project venv with `PYTHONPATH` cleared):

- Resolve and record `openjiuwen` version and module path; prove `ReActAgent`, `AgentRail`, the
  confirm rail and the ask-user rail import from the project venv.
- Prove a minimal `ReActAgent` run with a scripted model drives `before_model_call`,
  `after_model_call`, `before_tool_call`, `after_tool_call`, `on_tool_exception`, `after_invoke`;
  record exact `ctx.inputs` shapes and the order callbacks fire.
- **Rail ordering/failure facts:** check how `AbortError` from an interrupt rail affects remaining
  callbacks at priority 90; prove the presence rail's chosen priority sees the needed events, and
  that an emitter exception inside any presence hook does not fail the agent run.
- Prove a confirm interrupt pauses a tool call, returns an interrupt payload whose shape is
  recorded, and resumes on the same agent instance with `InteractiveInput` (interrupt id or call
  id) so the tool executes only after an approving payload. Prove a rejecting payload does not
  execute the tool and still lets the run finish. Prove auto-confirm config does not produce a
  false waiting state in the wrapped rail.
- Prove one ask-user interrupt/resume and whether the resumed path yields `RejectResult` (meaning
  *answered*, not declined).
- Prove whether a scripted model can be supplied through openJiuwen's public model interface
  without monkey-patching; if not, record the least invasive gated approach or adjust the test
  plan.
- Prove `ConfirmInterruptRail(tool_names=[...])` needs no extra `init` or tool registration, and
  record how skipped/interrupted tool calls appear to `after_tool_call`.
- Record exact facts in `docs/decisions/` and `docs/architecture.md`; `avatar doctor` prints the
  Python version, openjiuwen version, resolved module path, protocol version, web build presence,
  and whether a live model is configured (boolean only). A live-model smoke is attempted when a
  provider key is available; otherwise that is recorded as not run, never as passed.

If the spike fails, stop and resolve the environment or record a human-approved limitation. Do not
hand-roll an agent loop.

### 7.2 Rail design

- **Shared `PresenceRecorder`** — holds the async emit callback, a bounded ordered queue (256), a
  background drain task, and per-tool-call state (`running`, `skipped`, `answered`, `done`,
  `failed`). Hooks only enqueue; they never await network I/O. If the queue is full the newest
  update is dropped, a counter increments (logged as a count, never payload), and one summary
  detail is emitted at terminal state. Every hook body is wrapped so an emitter/recorder exception
  is logged with an error code and never propagates into the agent.
- **`AvatarPresenceRail(AgentRail)`** — observer only. Priority is chosen from the spike (at least
  above the interrupt rails' 90, e.g. 95) so it sees `before_tool_call` even when an interrupt rail
  afterwards raises `AbortError`; it never modifies context, arguments, or results. Mapping:
  - `before_model_call` / `after_model_call` → `thinking` (unless a tool is about to run)
  - `before_tool_call` → `working` + chip running (id from tool call id, or a stable counter)
  - `after_tool_call` → if the recorder marked the call `skipped`/`answered`, do not overwrite that
    chip; otherwise chip done and reaction `nod` on success
  - `on_tool_exception` / `on_model_exception` → chip failed + bounded generic detail; no automatic
    mood or reaction
  - It never emits waiting states; only the interrupt rails know whether a real interrupt occurred.
- **`AvatarConfirmRail(ConfirmInterruptRail)`** — overrides `resolve_interrupt` to call
  `decision = await super().resolve_interrupt(...)`, then inspect the **returned decision** (and
  whether `user_input` was supplied), never just `user_input is None`:
  - `InterruptResult` → `waiting_for_approval`, approval chip waiting, detail naming the tool and
    that the decision is made in the agent console; no reaction or mood by default;
  - resumed with approval → `working`, chip running; no automatic reaction;
  - resumed with rejection → `working`, chip `skipped`, neutral detail saying it was declined in
    the console; no reaction or mood by default.
  An auto-confirm approval returns approval without a waiting emission. The rail never approves or
  rejects on its own; it delegates unchanged.
- **`AvatarAskUserRail(AskUserRail)`** — same wrapper pattern, emitting `waiting_for_input` only
  on a real `InterruptResult`; on resume it marks the call `answered` (a resumed `RejectResult` is
  not a rejection) and emits `working`.
- **Session driver** — wraps `agent.invoke` / resume on the same persistent event loop. It emits
  `thinking` before the first invoke, inspects the result for pending interrupts (via a recursive
  finder, not a flat shape assumption), leaves waiting states untouched, and emits `speaking` with
  `speech.mode: final` then `done`, or `failed`/`cancelled`, at the terminal result. `speaking`
  here means "final answer being delivered", not token streaming; docs say so. It extracts tool
  names only for chip labels; arguments and model prose are not emitted by default.

The adapter receives an async `emit(intent)` callable; it knows nothing about HTTP. CLI/demo code
wires it to `AsyncPresenceEmitter`. This keeps mapping testable without a server and lets other
hosts reuse the rail with their own transport.

### 7.3 Live demo mission

- Mission prompt: "Check the release checklist, then publish a one-sentence status note. If the
  check fails, report that and stop." The openJiuwen agent decides tool order and wording.
- Tools:
  - `lookup_release_status` — read-only; returns a small fictional checklist from a repository
    fixture.
  - `publish_release_note` — local demo outbound-like tool; writes the approved note to
    `$AVATAR_HOME/outbox/<run_id>.md` (untrusted Markdown; never opened rendered in the UI).
    Registered with `AvatarConfirmRail(tool_names=[...])` so it always interrupts. No network, no
    real publishing.
- CLI flow: `avatar-adapter openjiuwen --prompt ... --url http://127.0.0.1:8790` runs the agent,
  prints the pending approval in the terminal, waits for `y/N` input (only a human at the terminal
  answers), resumes the same agent on the same loop, prints the result. There is **no**
  `--auto-approve` for live-model runs.
- Modes:
  - **Live model** (`--live` / default when a model key is configured): uses `AVATAR_MODEL_*` or the
    provider's standard env variables. `--provider`, `--model`, `--api-base` optional. Always
    interactive at the terminal. Run ID prefix `openjiuwen-live-`.
  - **Scripted model** (`--scripted`): a deterministic model client (if the spike confirms it fits
    the public model interface) driving the real `ReActAgent`, rails, tool execution, and
    interrupt/resume. No key. Run ID prefix `openjiuwen-scripted-`. For automated tests/docs, the
    human decision can be simulated explicitly with `--simulated-answer approve|reject`; the run ID
    then uses `openjiuwen-scripted-auto-` and the UI badge says "Scripted · simulated decision".
    This is never available for live-model runs.
  - **Failure scenario** (`--scenario fail`): forces the demo tool to fail and the runtime to end
    in `failed`, so the failure state is exercised by the real rail path, not only fixtures.
- `--url` accepts the local Avatar server; `--print-script` shows the presence sequence for docs.

### 7.4 JiuwenSwarm session bridge

- `avatar-adapter swarm --session <session_id> [--data-dir <path>] [--history-file <path>] [--url http://127.0.0.1:8790] [--once]`
- Locates `history.jsonl` for the session under JiuwenSwarm's data root (honouring
  `JIUWENSWARM_DATA_DIR` / `JIUWENSWARM_HOME` / `--data-dir`, covering
  `profile/agent/sessions/<id>/history.jsonl` and the archived sessions directory), or accepts an
  explicit `--history-file` for tests. It never writes to JiuwenSwarm.
- **Honest mechanism:** JiuwenSwarm persists records shaped like `{event_type, role, content,
  request_id, timestamp, ...}` with tool calls in `tool_call` (or provider extras), not live wire
  frames. `chat.delta` is streamed and not persisted, so the bridge does not claim token streaming.
  It polls the log every 250–500 ms, tracks `(device, inode, size)` plus an offset, and handles
  truncation, rewrite, fork/rewind, and archive moves by resetting/re-reading from the start when
  identity changes or size shrinks. Call it "observed from the Swarm session log", not "live
  stream".
- Persisted event mapping:
  - `chat.llm_call_start` / `chat.llm_call_end` → `thinking`.
  - `chat.tool_call` → `working` + running tool chip (name only, no arguments), detail "tool call".
  - `chat.tool_result` → chip done/failed (failure detected from the result's error/status data);
    `nod` on success, no editorial reaction on error.
  - `chat.subtask_update` / `chat.subagent_activity` → `working` + step/team chip from bounded
    `display_name`/`status`/`subagent_type`; not raw content.
  - `chat.ask_user_question` → `kind == "confirm"` or a non-empty `plan_approval_kind` maps to
    `waiting_for_approval` (plan approval), otherwise `waiting_for_input`; detail says the decision
    is made in JiuwenSwarm's own interface.
  - `team.task` / `team.message` → `working` + team chip; detail uses a bounded safe label.
  - `chat.final` → `speaking` with `speech.mode: final` (content bounded to 2000 chars). If the
    record shows a pending question, the waiting state is kept instead of closing.
  - `chat.request_completed` with success → `done`; error status → `failed`.
  - `chat.error` / `team.error` → `failed`, detail is a bounded generic line, no reaction.
  - Unknown records are ignored with a debug count, never interpreted dynamically.
- `--once` replays the current file and stops; default follows the session until a terminal
  (`chat.request_completed` success/error, `chat.error`) or idle timeout. Team sessions surface as
  chips/detail updates; no team control is exposed.

---

## 8. Security and privacy

### 8.1 Threat model

| Asset | Threat | Control |
|---|---|---|
| Browser DOM and local origin | Agent/tool output contains HTML/JS/CSS/URLs (stored XSS); bidi controls spoof state labels. | All dynamic text via `textContent`/DOM text nodes with CSS `unicode-bidi: isolate`; static SVG only, no external `<use>`/`<image>`/`<foreignObject>`; no dynamic `innerHTML`; strict CSP without `unsafe-inline`/`unsafe-eval`; no autolinking; bidi formatting controls rejected by validation; XSS/bidi tests across stage, widget, history, chips, speech, titles, ARIA labels. |
| Local server APIs | Malicious websites call loopback (CSRF/DNS rebinding), another local process reads data, or a cross-origin page opens WS/SSE. | Loopback bind only; `Host` allowlist on every request incl. static and WS (`127.0.0.1:<port>`, `localhost:<port>` redirect), proxy headers disabled; exact `Origin` allowlist for POST/DELETE/SSE/WS, `Origin: null` rejected; no CORS by default; optional exact read-only embed allowlist; mutations require `X-Avatar-Client` + JSON content type; WS frames bounded/ping-only; no auth because loopback single-user is the trust boundary (documented; shared-OS-account threat not solved). |
| Archive files | Path traversal via `run_id`; symlink escape; unbounded disk growth; corrupt lines; concurrent writers. | Run id regex; resolved-path containment and symlink refusal; single-owner home lock + per-run lock; 200-run and 1,000-message caps (no hidden runs); JSONL lines validated; corrupt tail truncated to last newline on recovery; file 0600/home 0700 where supported; explicit delete/clear/export. |
| Payload validation | Oversized/chunked/gzip bodies; duplicate keys; NaN/Infinity; deep nesting; lone surrogates; unknown properties; prototype pollution keys. | 16 KiB streaming byte counter independent of `Content-Length`; `Content-Encoding` rejected unless identity; duplicate-key, NaN, depth > 8, surrogate and control-character checks before schema; JSON Schema `additionalProperties: false`; safe maps (`Map`/`Object.create(null)`) in TS; Pydantic strict validation; 422 details never echo submitted text. |
| Model secrets | Key leak via logs, API, archive, error. | Avatar never reads/stores model keys; live adapter reads env directly inside openjiuwen config; doctor reports only configured/not configured; no request bodies or payload text in logs. |
| Voice | Background speech from untrusted text; voice engines that send text to a network provider. | Voice off by default; enabled only from the settings gesture; speaks only final speech when enabled; prefer `SpeechSynthesisVoice.localService === true`; if only non-local voices are available the settings UI warns that the browser/OS voice provider may receive the final text; cancel on run switch/delete/hide/replay; mouth is disclosed as a timed approximation, not audio analysis. |
| Supply chain | Malicious dependency or leaked secret in history. | Locked/pinned deps; minimal dependency set; `pip-audit`, `bandit`, full `npm audit` (including dev dependencies because their output is bundled), secret scan in CI; `.gitignore` for `.venv`, `node_modules`, `.env`, archives. |
| Repo hygiene | Accidental reference to background inspiration. | Product copy, docs, code comments, commit messages and assets are written from this plan; a CI grep checks forbidden background terms and fails on any match. |
| Screen capture / sharing | Accidental streaming of local archive. | Not solvable in v0.1; docs note local data may contain agent text; easy delete; no telemetry. |

### 8.2 Security headers

`Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self' ws://127.0.0.1:<port>; media-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`
(port substituted at request time; `localhost` pages redirect to the canonical `127.0.0.1` origin
first). Also: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`,
`Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, and
`Cache-Control: no-store` on `/api/*`, SSE, WS handshake and export. No `data:` image source, no
inline scripts, no inline styles, no inline `<style>` in Shadow DOM: widget styles use constructed
stylesheets (`adoptedStyleSheets`) or a same-origin linked stylesheet. Embedding uses an
iframe-free custom element; cross-origin pages are supported only when their exact origin is in
`AVATAR_EMBED_ORIGINS` (read-only GET/SSE/widget script CORS, never mutations, never credentials).
The widget takes its server origin from its own script URL, never an arbitrary `src` attribute,
allowlists `skin` to `orbit|mira`, and declares no `postMessage` listener. If a browser constraint
requires a CSP change, it is documented and reviewed rather than silently loosened.

### 8.3 Privacy and data lifecycle

- Data home: `AVATAR_HOME` or `~/.avatar`. Contents: `runs/<run_id>.jsonl`, `.lock`, demo `outbox/`
  notes. Home directory 0700, files 0600 where supported; documented as best-effort on Windows.
- No prompts/config/secrets in Avatar. Run archive may contain agent text; it stays on the machine.
  Demo outbox files are untrusted Markdown and are never rendered by the UI.
- Logs: startup/shutdown, request method/path/status, run ids, counts. Never request/response bodies,
  speech, chip labels, or tool arguments at INFO. Uvicorn access log is acceptable (path only) and
  can be disabled.
- Retention: bounded per run (1,000 messages) and total runs (200, no hidden runs); files persist
  until user deletes. `avatar runs delete <id>`, `avatar runs clear --yes`, History delete, and
  `avatar runs export <id>` provide control; exported files are created 0600 where supported and
  carry `Cache-Control: no-store`. Docs describe backup/delete.
- Threat model and residual risks (loopback trust includes other local processes; shared OS
  accounts are out of scope; screen sharing; browser voice prevalence) are documented in
  `docs/security.md` in the assets/boundaries/controls/residual/verification shape.

---

## 9. Testing and evaluation

### 9.1 Layers

| Layer | What is tested | Tooling |
|---|---|---|
| Protocol | JSON Schema accepts valid messages, rejects unknown fields/enums/overlong fields; encode/decode limits; protocol version; `id`/`ts`/`nonce` formats. | pytest + `jsonschema`; shared valid/invalid fixtures. |
| Input hardening | 16 KiB boundary (exact accepted, +1 rejected `413`), chunked body over limit, `Content-Encoding: gzip`, duplicate JSON keys, `NaN`/`Infinity`, nesting depth 9, lone surrogates, C0/DEL/bidi controls, overlong `id`, missing `ts` timezone. | pytest + raw HTTP client (not only schema-level). |
| Reducer (Python) | Every state (incl. `cancelled`), mood, reaction, speech mode incl. truncation side and final/clear edges, chip upsert/remove/trim, detail, title, reaction records, bye, duplicate/stale/gap errors, XSS strings preserved as data. | pytest + property-based tests (Hypothesis) for sequencing/limits. |
| Reducer parity (TS) | Shared golden fixtures produce identical snapshots in Python and TS. | Vitest reading `tests/fixtures/golden/*.json`; Python test and TS test enforce the same expected outputs. |
| Archive | create/list/show/delete/export/clear, traversal (`..`, `%2F`, encoded dots) rejected, symlinked run file rejected, corrupt tail truncation then append, 200-run/1,000-message caps, single-owner lock, POSIX mode check. | pytest against temp home. |
| Server / API | Ingest precedence: concurrent same-seq POSTs (exactly one stored), duplicate after `bye`, same seq different id, same id new seq, closed run, full run, full archive, 422 with no payload echo. Host/Origin matrix incl. `Origin: null`, wrong port, `Host: evil.test`, `X-Forwarded-Host`, DNS-rebinding-style Host on static/API/WS, cross-origin WS/SSE rejected, allowed embed origin read-only CORS. Security headers/CSP, SSE replay/live/`Last-Event-ID`/gap-free subscribe/close, WS replay/ping/frame-limit/close codes, unknown run, delete-while-streaming, slow subscriber disconnect, static routes + SPA fallback, health/ready, error shape, `Cache-Control: no-store`. | pytest + FastAPI TestClient/httpx/websockets + real browser CSP/network test. |
| SDK | Sequence generation, builder methods, duplicate retry, error surfacing, no auto-approval helpers. | pytest with fake transport/in-process server. |
| Adapters (pure) | Mapping tables for normalized openJiuwen events and JiuwenSwarm records, including unknown events, missing fields, tool errors, approvals, ask-user, final/error, skipped/answered handling, emitter failure isolation, queue overflow. | pytest golden fixtures (recorded real shapes sanitised). |
| openJiuwen integration | Real project-venv import proof and module path; scripted-model `ReActAgent` run drives thinking → working → waiting_for_approval → working → speaking → done; reject path skips tool and is neutral (no `shrug`); ask-user resume not misread as rejection; failure path ends `failed`; cancelled path; tool executes only after approval; auto-confirm config yields no false waiting; emitter exception does not fail the agent. | pytest integration (scripted, no key) and opt-in live test marker using env key. |
| JiuwenSwarm bridge | Translation of real recorded shapes (persisted types only; `chat.delta` ignored); poller replays, follows appended lines, resets on inode/size change/truncation/archive move; `--once`; no writes. | pytest integration with temp fixture session. |
| UI unit | State label, state attribute, chips, speech escaping, approval/input classes, reaction trigger only on advance, calm/reduced motion attributes, stale counter, replay banner/voice disabled, replay controls, widget expand/Escape, hostile attributes rejected, no voice by default, no `innerHTML` sinks. | Vitest + jsdom. |
| Browser E2E | Fixture demo against real server: Stage transition through all states (incl. cancelled, failed), approval card with no action buttons, tool chips, done, history replay, stale indicator, embed widget expand, mobile viewport, zero console errors, zero non-local requests in network trace, CSP clean on app and widget, axe checks. | Playwright (Chromium) in CI; screenshots committed. |
| Evals | Golden scripted runs as regression set; state fidelity 100%; visibility latency script; fixture demo from clean checkout. | pytest/scripts + JSON report in docs. |
| Docs / release | Link check, README asset presence, forbidden-background-term grep, no secrets, build committed, wheel serves UI + schema, `doctor` on clean home. | scripts + CI. |

### 9.2 Golden fixture set

`tests/fixtures/golden/` contains:
- `all_states.json` — idle → thinking → working → waiting_for_approval → working → speaking → done,
  plus ask-user waiting, failure and cancelled.
- `reactions_moods_speech.json` — all reactions/moods, replace/append/final/clear, `final` on null
  speech, append head-truncation, `replace` clearing `final`.
- `chips.json` — upsert, move-to-end, remove, trim to 20, label limits.
- `untrusted_text.json` — `<img onerror>`, `<script>`, quotes, Unicode, newlines/tabs, very long
  text, URL-looking strings: expected snapshots contain them as literal strings, never markup.
  Bidi/C0/surrogate cases live in invalid-message fixtures (rejected).
- `failure_and_bye.json` — failed, cancelled, neutral rejection, error detail, bye, closed behavior.
- `reconnect.json` — after_seq replay + live tail, duplicate last message ignored, same-seq different
  id rejected, initial snapshot/reaction not animated.
- Adapter fixtures under `tests/fixtures/openjiuwen/` and `tests/fixtures/jiuwenswarm/` recorded
  from the real runtime / real session log shapes with personal data removed.

### 9.3 Metrics and measurement

- **Fidelity** — golden snapshot equality (Python + TS) and adapter mapping eval: must be 100% on
  the committed set. Reported as `N/N`.
- **Visibility latency** — Playwright/API script timestamps adapter emit to DOM state update across
  e.g. 30 updates; report p50/p95 (target ≤ 300 ms p95 locally). If not measured, say so.
- **Time to first aha** — clean checkout/venv run of the documented fixture commands (or exact CLI
  equivalent when `uv` is bootstrapped) timed and recorded.
- **Honest coverage:** live demo mission is agent-owned (1/1); fixture demo is deterministic
  (0/1 agent-owned); Avatar itself has no agent-owned journeys.

### 9.4 CI

`.github/workflows/ci.yml` (all required jobs must be green before tagging):
- **python** (Ubuntu, matrix 3.12/3.13): `uv sync --frozen --extra dev`, ruff check/format, mypy,
  pytest unit with coverage gate on core modules.
- **windows** (Windows, 3.13): `uv sync --frozen --extra dev`, pytest unit tests (no browser).
- **openjiuwen-contract** (Ubuntu, 3.13): `uv sync --frozen --extra dev --extra openjiuwen`,
  `avatar doctor`, runtime import proof, scripted openJiuwen integration tests. The dependency must
  install and pass; it is not merged as a knowingly-red job.
- **web**: Node 22, `npm ci`, typecheck, unit tests + golden parity, build, check committed built
  assets with `git diff --ignore-cr-at-eol --exit-code`.
- **e2e** (Ubuntu): install Chromium, run Playwright against the real server + fixtures, upload
  traces/screenshots on failure.
- **security**: `pip-audit`, `bandit`, full `npm audit` (not `--omit=dev`), tracked-file hygiene guard,
  optional env-supplied story denylist check (terms are not stored in the repo), docs link check.
- **wheel** (Ubuntu): build wheel, verify static build and protocol schema are inside, install in a
  clean venv, serve the UI from the installed wheel, `avatar version`, `avatar doctor` on a temp
  home, run the fixture demo smoke.

Windows-specific behavior is exercised locally (the development host) and by the Python test suite;
CI includes a Windows unit job. Cross-platform paths are tested with `pathlib`.

---

## 10. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| openJiuwen install/version or API drift (rails, callbacks, interrupt result shapes) | Medium | High | Spike first in the project venv; pin `>=0.1.21,<0.2`; isolate openjiuwen imports behind one adapter; record resolved version/path; scripted integration tests run in CI. |
| Rail ordering/failure isolation misreports states or breaks the agent | Medium | High | Spike callback order and `AbortError` behavior before slice 1; presence rail priority chosen above interrupt rails; interrupt wrappers inspect the returned decision; shared recorder marks skipped/answered calls; emitter exceptions isolated in a bounded queue. |
| Adapter misclassifies interrupt/failed states | Medium | High | Emit waiting states from the interrupt rails themselves, based on the returned decision; driver inspects real interrupt payload; scripted real-runtime tests assert full sequence. |
| Renderer XSS or CSS selector injection through agent text/attributes | Low (by design) | High | No dynamic `innerHTML`; values never interpolated into selectors; allowlisted skin; CSP without inline/eval incl. shadow DOM; golden XSS fixtures; real-browser CSP/script-execution tests. |
| Python/TS reducer drift | Medium | Medium | One shared golden fixture directory; both test suites compare against the same snapshots; TS reducer is a direct port with comments. |
| Browser SpeechSynthesis audio not analysable + inconsistent or network-backed voices | High | Low/Medium | Voice is optional and off by default; mouth uses a disclosed timed approximation with fallback; prefer local voices and warn otherwise; cancel on navigation; no fake audio-level claim. |
| JiuwenSwarm history is rewritten/not token-streamed | Medium | Medium | Poll with identity/size tracking and reset on rewrite/truncation/archive move; map persisted event types only; `--history-file` for tests; docs call it session-log observation, not live streaming. |
| Stale or disconnected producer looks alive | Medium | Medium | Freshness/connection indicator, pause loops after 20 s without update, replay banner, voice off in replay, no approval-looking controls. |
| Vite build on Windows / npm scripts blocked by PowerShell policy | Medium | Low | Build with `cmd /c npm` or direct Node entrypoints; committed dist means runtime doesn't need Node; CI validates the build. |
| Scope too large for v0.1 | Medium | Medium | Slice order fixed; required features kept at minimum depth (bridge = session-log poller, voice = browser only, Mira = second static SVG skin); no extras beyond the brief; JiuwenSwarm WS send mode deferred. |
| Misleading "live" claims | Low | High | Labelled scripted vs live model; run-id provenance prefixes; replay banner; final report distinguishes what ran; `doctor` reports configured state only. |
| Windows path/locale issues | Medium | Low | `pathlib`, UTF-8 reconfiguration, BOM-free files, tests on Windows host, consistent UTC timestamps. |

---

## 11. Build order (small verified slices)

0. **Plan & critique (this document).** User approval gate before code.
0.5 **Runtime spike (throwaway, before product code):** project venv, uv lock, `openjiuwen`
   resolution/import proof, real `ReActAgent` + scripted model, callback order/shapes, confirm and
   ask-user interrupt/resume, rail priority/failure isolation, live-key availability check. Exit:
   `docs/decisions/0001-runtime-spike.md` with observed facts; no product code depends on guesses.
1. **Kernel + protocol:** package scaffold, config, limits, states, schema, codec, strict parser,
   reducer, golden fixtures, Python unit/property tests. Exit: `pytest` protocol/reducer green.
2. **Archive + hub + server + SDK:** JSONL archive with recovery/locks, RunHub, FastAPI security
   middleware and Host/Origin/body rules, ingest precedence, list/show/delete/export, SSE, WS,
   Python emitters, tests. Exit: `avatar serve` + SDK fixture run visible via API/SSE/WS; concurrent
   ingest, reconnect, restart, security matrix and wheel-served UI smoke pass.
3. **Web foundation + Stage + Corner + History:** TS protocol/reducer + parity tests, app shell,
   Stage with freshness/provenance, corner widget, History/replay, styles; committed build served
   by FastAPI. Exit: fixture browser smoke and first real Stage screenshot candidate.
4. **Skins + calm/reduced motion + voice envelope:** Orbit and Mira skin SVG/poses, credits,
   settings, voice off by default with disclosure, tests. Exit: all states/reactions render in both
   skins, calm/reduced-motion/CSP widget style test passes.
5. **Embed:** `<avatar-presence>` widget build, Embed page, optional `AVATAR_EMBED_ORIGINS`
   read-only CORS, CSP/shadow DOM/hostile-attribute tests, browser embed test.
6. **openJiuwen integration:** translator, rails, recorder, driver, scripted model, live CLI demo,
   failure/cancel/reject scenarios, real integration tests. Exit: scripted real runtime shows all
   required states and tool-not-executed-before-approval; live model run when credentials permit
   (otherwise recorded as not run); JiuwenSwarm bridge may follow after this slice.
7. **JiuwenSwarm bridge:** translator, session-log poller with identity/rewrite handling, CLI,
   fixture session tests; observe a recorded/available local session if present.
8. **Demo harness, docs, assets, CI, release:** fixture demo commands/scripts, README hero/badges/
   screenshots/story, protocol reference, integration guide, security notes, ADRs, changelog,
   CONTRIBUTING, LICENSE, CI, tag `v0.1.0`, push public repo, final report. Presentation assets are
   entry criteria here (hero banner, one-screen capture, architecture diagram, credits), not
   afterthoughts.

Each slice ends with tests/build and a conventional commit. No slice is claimed done from tests
alone where a browser view is involved: screenshot or browser smoke is required. If time runs
short, the cut order is: extra skin polish → extra voice features → JiuwenSwarm team detail →
roadmap extras. The required brief items stay, at minimum depth.

---

## 12. Definition of done checklist

- [ ] Public GitHub repo `michaelatamuk/avatar`, Apache-2.0, default branch, tag `v0.1.0`.
- [ ] Runtime spike evidence committed before adapter claims; `openjiuwen>=0.1.21,<0.2` resolved
      and proven in the project venv; `uv.lock` committed.
- [ ] Fresh checkout docs: fixture demo works without a key/model; live openJiuwen example works
      with a model or explicit scripted mode; `doctor` verifies imports/build; wheel serves UI.
- [ ] Avatar visibly transitions through `thinking`, `working`, `waiting_for_approval`, `speaking`,
      `done`, and `failed` for fixture runs and for a real openJiuwen run; `idle`,
      `waiting_for_input`, `cancelled`, and neutral rejection also covered.
- [ ] Protocol JSON Schema, reference, SSE + WS + ingest, Python & TS reducers, golden parity tests,
      strict input hardening, idempotency precedence, reconnect gap-freedom.
- [ ] openJiuwen adapter using real rails/runtime with priority and failure isolation; tool not
      executed before approval; auto-confirm no false wait; ask-user covered; JiuwenSwarm
      session-log bridge with rewrite/truncate tests.
- [ ] Stage, corner widget, History/replay, Embed page; Orbit + Mira skins with credits; reduced
      motion, calm mode, freshness/staleness indicator, provenance badges; optional voice off by
      default with disclosure and muted replay.
- [ ] `<avatar-presence>` web component (Shadow DOM CSP-safe styles, no arbitrary `src`/skin, no
      `postMessage`) and Python SDK; optional exact read-only embed allowlist.
- [ ] Security: canonical Host/Origin matrix incl. `Origin: null`, wrong port, WS/SSE/static,
      cross-origin attempts rejected, CSP real-browser tests, escaping/bidi tests, payload limits,
      path/symlink safety, file permissions, no external requests, `docs/security.md`.
- [ ] Tests: protocol, reducer, archive, server, SDK, adapters, reducer parity, UI unit, Playwright
      E2E + screenshots, axe/accessibility, docs links, secret scan, full dependency audits; CI
      green including Windows unit and openjiuwen contract jobs.
- [ ] README at Works/Tripwise bar: hero banner, badges, real one-screen screenshot, story,
      quickstart, architecture diagram, protocol reference, integration guide, limitations,
      roadmap, docs links; clear fixture vs scripted vs live labelling.
- [ ] All docs/repo/UI/commits contain no reference to the background inspiration; all terminology
      and copy are original; verified with an env-supplied denylist check (terms are never stored in
      the repository).
- [ ] Final report: built/tested, demo commands, screenshots, open issues, next three milestones,
      public repo URL.

---

## 13. Out-of-scope roadmap (not v0.1)

- **v0.2:** local audio voice pack + real analyser mouth animation; WebSocket/streaming JiuwenSwarm
  bridge; document Picture-in-Picture or tray companion; optional local notifications for waiting
  states; additional skins; theme tokens; run search.
- **v0.3:** Tauri/Electron tray wrapper reusing the local server + browser UI; process attach helper;
  real-time token streaming adapter where the runtime exposes it.
- **v0.4:** richer protocol v1.x (non-breaking): optional multi-run group presence, accessibility
  verbosity hints; versioned local skin manifest.

---

## 14. Critique record and dispositions

Three independent critics reviewed this plan before code was written: a product skeptic, a
security/privacy reviewer, and a pragmatic engineer. All three returned **approve with conditions**.
Every material point and its disposition:

### 14.1 Product skeptic — approve with conditions

| Point | Disposition |
|---|---|
| Cut JiuwenSwarm, voice, Mira, and WebSocket from v0.1. | **Not accepted as stated** — all are explicit v0.1 requirements from the brief. Kept at minimum depth: WebSocket reuses the same hub/replay as SSE; JiuwenSwarm is a read-only session-log poller; voice is browser-only and off by default; Mira is a second static SVG/CSS skin with credits. Scope discipline is enforced by the cut order in §11. |
| Make "waiting" reach someone outside the tab (PiP/notifications). | **Partially accepted for v0.1:** tab title carries the state, corner widget is always present, Stage shows freshness, and detail names where the decision is made. Document PiP / local notifications move to v0.2 roadmap; native overlay remains a non-goal. |
| Remove editorial emotion from waiting/reject/failure; drop `tired`; add `cancelled`; add staleness. | **Accepted.** Adapters emit no mood/reaction on waiting, rejection, failure, or cancellation by default; `tired` removed; `cancelled` added; freshness/disconnected indicator pauses loops after 20 s and never leaves a stale happy face. |
| Remove overclaims; define `speaking`. | **Accepted.** "Twenty-line protocol" removed in favour of "small versioned JSON protocol"; `speaking` defined as answer delivery (streaming deltas or final-answer delivery), and adapters without token streams say so. Product copy says "what the runtime last reported, and how long ago". |
| Make presentation/Mira entry conditions; add credits; standalone note. | **Accepted.** Presentation checkpoint at slice 3 and slice 8; `docs/assets/CREDITS.md`; standalone note; no Works marks in Avatar identity. |
| One primary user; replay highlights; remove `--auto-approve`; same-origin embed statement; repo name; Stage labels. | **Accepted where compatible:** primary user sharpened; replay segment highlights added; live runs have no auto-approve, scripted simulated answers are explicitly labelled; embed scope clarified (same-origin + optional exact allowlist); repo name stays `avatar` (verified available under `michaelatamuk`); Stage headings are user questions, not developer jargon. |
| Comprehension check and ≤30 s recording. | **Not a hard v0.1 gate.** No human-study claim will be made without a real check. A short real screen recording/GIF is produced if time permits; hero, one-screen capture and real demo are mandatory. |

### 14.2 Security & privacy reviewer — approve with conditions

| Point | Disposition |
|---|---|
| Exact Host/Origin rules on every request incl. static and WS; canonical origin; `Origin: null` rejected; enumerate `ws://127.0.0.1:<port>` in CSP; WS frame limits. | **Accepted** in §5.5, §8.1–8.2. `localhost` page requests redirect to canonical `127.0.0.1`; proxy headers disabled; WS/SSE origin checks and tests required. |
| Ingest limits, duplicate keys/NaN/depth, `id`/`ts` bounds, idempotency precedence, Unicode/bidi, atomic lock, corrupt-tail truncation. | **Accepted** in §5.1–5.7, §6.3; tests added in §9.1. |
| Embed scope contradiction; pin widget origin/skin; no `postMessage`; shadow DOM CSP; drop `data:` from images; skin SVG restrictions; real-browser CSP test. | **Accepted** in §3.1, §5.5, §8.2 and §9.1. v0.1 supports same-origin embedding plus an opt-in exact `AVATAR_EMBED_ORIGINS` read-only allowlist; no wildcard, no credentials, no mutation CORS. |
| Staleness, replay banner, provenance badge, no auto-approve, neutral waiting wording. | **Accepted** in §4.1–4.2, §7.2–7.3. Provenance badge is server-derived from the run-id prefix; local producers are trusted to choose prefixes (documented). |
| Archive privacy: modes, symlinks, no hidden runs, `no-store`, no payload echo, bidi. | **Accepted** in §5.7, §6.3, §8.3. 200-run cap rejects new runs with `507 archive_full` rather than hiding files; POSIX modes best-effort/documented for Windows. |
| Voice disclosure; prefer local voices; cancel on navigation; call mouth animation an approximation. | **Accepted** in §3.1, §4.2, §8.1; UI/README will not call it audio-driven lip-sync. |
| Audit all npm deps, subscriber/ping caps, outbox as untrusted Markdown, security doc structure, no payload echo. | **Accepted.** |

### 14.3 Pragmatic engineer — approve with conditions

| Point | Disposition |
|---|---|
| Rail ordering/failure isolation: presence rail priority > interrupt rails, bounded ordered queue, exceptions must not fail agent; inspect returned decision not `user_input is None`; skipped/answered handling. | **Accepted** in §7.2; spike must verify callback order and `AbortError` behavior before product code (slice 0.5). |
| Protocol edge cases: id length, precedence, `after_seq`, `hello.last_seq`, subscribe-before-snapshot, reactions not firing on initial load, speech truncation side/final edges, `Last-Event-ID`, WS close codes, unknown run, delete-while-streaming. | **Accepted** in §5.3–5.7. |
| Hub/archive concurrency and recovery: lock scope, single-owner home lock, startup rebuild, corrupt tail, append/reduce/fan-out, DELETE with subscribers, CLI/server access. | **Accepted** in §6.3. Server holds the home lock; CLI mutations go through the API when running, otherwise offline under the lock. |
| Run runtime spike before slice 1; verify exact shapes, return payload, resume, ask-user, scripted model interface, confirm rail init. | **Accepted** — new slice 0.5 with explicit exit criteria; adapter is slice 6. |
| JiuwenSwarm claims: persisted record shape, no `chat.delta`, no unsafe byte-offset tail; poll with `(dev, ino, size)`, rewrite reset, call it observation. | **Accepted** in §3.1, §7.4, §9.1; mapping limited to persisted event types and handles truncation/identity changes. |
| Reproducible CI/build: commit `uv.lock`, complete deps, package data tested from wheel, green required contract job, Windows unit job, CRLF asset diff, CSP/Shadow DOM resolved up front. | **Accepted** in §6.3, §8.2, §9.4. |
| Missing tests and risky slices (openJiuwen, hub, parity, Swarm). | **Accepted** in §9.1; riskiest slices are spike/openJiuwen, hub/SSE/WS, parity/build, Swarm. |

### 14.4 Remaining open questions for the user (do not block approval)

1. Voice is a browser-only mouth animation timed to speech events (browsers do not expose `speechSynthesis` audio), with a timed fallback and a visible disclosure. Is that acceptable for v0.1?
2. Embedding defaults to same-origin; cross-origin pages require an explicit exact `AVATAR_EMBED_ORIGINS` allowlist. Is that boundary acceptable?
3. Live-model verification: this machine has `ANTHROPIC_API_KEY` set but no `OPENJIUWEN_API_KEY` or `DEEPSEEK_API_KEY`. If openJiuwen's Anthropic provider works directly, one real-model run will be attempted; otherwise the delivered evidence is the scripted real-runtime run, labelled as such.
4. Mira stays as the second skin (with credits, standalone branding); Orbit remains the default.
