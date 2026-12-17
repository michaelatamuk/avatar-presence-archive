# Avatar Presence Protocol v1

> Status: stable v1 · JSON Schema: [`avatar-presence-v1.schema.json`](../src/avatar/protocol/avatar-presence-v1.schema.json)
> Transport: local HTTP ingest, SSE and WebSocket reads · Codec: Python + mirrored TypeScript reducer

The Avatar Presence Protocol is a small, versioned JSON protocol that tells a character what an
agent runtime is doing, how it feels (optionally), when a one-shot reaction should play, and what
text to show or speak. It is **read-only presence**: there is no approval, answer, tool or shell
message in the protocol.

## Envelope

Every message has:

```json
{
  "protocol": "avatar.presence",
  "version": 1,
  "type": "presence",
  "id": "msg_01J...",
  "run_id": "fixture-release-check",
  "seq": 4,
  "ts": "2026-12-18T00:00:04.000Z"
}
```

- `id`: `^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$`
- `run_id`: `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` (no `..`, no separators)
- `seq`: publisher messages (`presence`, `bye`) start at `0` and increase by exactly 1
- `ts`: RFC 3339 with a timezone offset
- `type`: `presence`, `bye` (publisher → server → subscribers) or `hello`, `ping`, `pong`, `error`
  (control).

Unknown fields, duplicate JSON keys, `NaN`/`Infinity`, nesting deeper than 8, lone surrogates, C0
controls (except `\n` and `\t`), DEL, and bidi formatting controls are rejected.

## `presence`

Every `presence` message carries `state`. Optional fields update the rest of the snapshot.

```json
{
  "protocol": "avatar.presence",
  "version": 1,
  "type": "presence",
  "id": "msg_5",
  "run_id": "openjiuwen-scripted-demo",
  "seq": 5,
  "ts": "2026-12-18T00:00:05.000Z",
  "run_title": "Release status note",
  "state": "waiting_for_approval",
  "mood": [],
  "speech": { "text": "The note is ready for your decision.", "mode": "replace", "lang": "en" },
  "detail": "Your decision is made in the agent console: approve or decline publish_release_note.",
  "chips": [
    { "id": "approval_call_publish", "kind": "approval", "label": "publish_release_note", "status": "waiting" }
  ],
  "source": { "adapter": "openjiuwen", "event": "confirm_interrupt" }
}
```

| Field | Type | Semantics |
|---|---|---|
| `state` | one of 9 states (required) | Replaces the current state. |
| `mood` | array of ≤ 4 unique moods | Replaces the mood list; `[]` clears it. Omitted = unchanged. |
| `reaction` | `{ "name": "nod" \| "wave" \| "shrug" \| "cheer" \| "concern" }` | Records a one-shot reaction with this message's `seq` and `ts`. |
| `speech` | object or `null` | `null` clears speech. `{ "text": string, "mode": "replace" \| "append" \| "final", "lang"?: BCP47 }` (text ≤ 2000). `replace` sets text, sets/clears lang, `final=false`. `append` appends, keeps the **first** 2000 characters, preserves `final`, keeps an existing lang. `final` sets non-empty text and `final=true`; empty text on existing speech only marks it final; empty text on null speech does nothing. |
| `chips` | array of ≤ 12 chips | Upsert by `id`, moving the chip to the most-recent position; snapshot keeps the 20 most recent. |
| `chips_remove` | array of ≤ 20 chip ids | Removed before upserts. |
| `detail` | string ≤ 280 or `null` | Short plain-text context; `null` clears. |
| `run_title` | string 1–120 | Latest value wins. |
| `source` | `{ "adapter": slug, "event"?: slug }` | Producer-reported provenance. UI treats it as reported metadata. |

Chip: `{ "id": chip-id, "kind": "tool"|"step"|"approval"|"input"|"team"|"model", "label": 1–80 chars,
"status": "pending"|"running"|"done"|"failed"|"waiting"|"skipped", "detail"?: ≤ 160 chars }`.

### States

| State | Meaning |
|---|---|
| `idle` | No active work; ready. |
| `thinking` | Model is reasoning or planning; no tool is running yet. |
| `working` | A tool or step is executing. |
| `waiting_for_approval` | Runtime is paused on a confirm/approval interrupt. |
| `waiting_for_input` | Runtime is paused waiting for an answer. |
| `speaking` | Answer delivery is underway (streaming deltas where available, or final answer being delivered). |
| `done` | Run completed. |
| `failed` | Run ended with an error. |
| `cancelled` | Run was stopped or ended without success. |

Moods: `calm`, `focused`, `curious`, `concerned`, `pleased`, `playful`. Official adapters send no
mood or reaction by default on waiting, rejection, error or cancellation; `nod` follows a successful
tool result and `wave` follows `done`.

## Control messages

- **`hello`** (server → subscriber): `{type:"hello", server, last_seq, closed}`. `last_seq` includes a
  stored `bye`; `-1` means empty. Sent before replay.
- **`bye`** (publisher): requires `seq`; optional `reason` ≤ 80. Closes the run after storage.
- **`ping` / `pong`**: optional `nonce` (≤ 64, `[A-Za-z0-9._:-]`). WebSocket only, ping rate-limited.
- **`error`** (server → WS): `{type:"error", error:{code, message, ref?}}`.

## Transports and endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/runs/{run_id}/messages` | POST | Ingest one `presence` or `bye` message. Requires `X-Avatar-Client` (`^[a-z0-9][a-z0-9_.-]{0,31}$`) and `Content-Type: application/json`; body ≤ 16 KiB. |
| `/api/runs/{run_id}/events/stream?after_seq=N` | GET (SSE) | `hello`, replay of messages with `seq > N` (`id: <run_id>:<seq>`), then live messages; closes after `bye`; heartbeat comment every 15 s. Without `after_seq`, a valid `Last-Event-ID` is honoured, else `-1`. Out-of-range `after_seq` → `400` before streaming. |
| `/ws/presence/{run_id}?after_seq=N` | WebSocket | Same frames/order as SSE. Client frames are text JSON `ping` only (≤ 16 KiB, 5/s); anything else → error frame + close `1008`. Close codes: `1000` after `bye`, `1001` delete/shutdown without bye, `1008` policy/origin/unknown run/bad frame, `1011` internal/overflow. |
| `/api/runs` | GET / DELETE | List runs (≤ 200) / delete all (header required). |
| `/api/runs/{run_id}` | GET / DELETE | Messages + reduced snapshot + summary / delete one. |
| `/api/runs/{run_id}/export` | GET | JSON export with `Content-Disposition: attachment`, `Cache-Control: no-store`. |
| `/api/config`, `/api/health`, `/api/ready` | GET | Public UI config, liveness, readiness (schema + committed build). |
| `/avatar-widget.js` | GET | Self-contained `<avatar-presence>` web component. |

### Ingest error precedence

Checked atomically under the hub lock:

1. Host / Origin / client header / loopback / content-type / body checks (see [security](security.md)).
2. Streaming byte counter > 16 KiB → `413 body_too_large`; non-identity `Content-Encoding` → `415`.
3. Strict JSON parse + schema validation → `422 validation_error` (details contain paths/codes
   only, never submitted text). `run_id` URL/body mismatch → `422`.
4. Same `seq` already stored: identical `id` and canonical payload → `200 {duplicate:true}` even
   after close; otherwise → `409 seq_conflict`.
5. `id` reused with a different `seq` → `409 id_conflict`.
6. Run closed → `423 run_closed`.
7. `seq != last_seq + 1` (or first message not `seq 0`) → `409 seq_conflict`.
8. Run already has 1,000 messages → `429 run_full`.
9. This would be run 201 → `507 archive_full`.

Subscriber registration and the replay snapshot are taken under the same lock, so replay → live has
no gap or duplicate. Client reducers also ignore `seq <= snapshot.seq` (identical last message) and
reject a different message at the same seq.

## Reducer

The Python kernel is [`src/avatar/domain/reducer.py`](../src/avatar/domain/reducer.py); the TypeScript
port is [`web/src/presence/reducer.ts`](../web/src/presence/reducer.ts). Both consume the shared
fixtures in [`tests/fixtures/golden/`](../tests/fixtures/golden/) and must produce identical snapshots.

Snapshot shape:

```json
{
  "state": "idle",
  "seq": -1,
  "last_message_id": null,
  "mood": [],
  "speech": null,
  "chips": [],
  "detail": null,
  "run_title": null,
  "reaction": null,
  "reactions": [],
  "source": null,
  "closed": false,
  "bye_reason": null,
  "messages": 0,
  "updated_at": null
}
```

- `presence` requires `seq == snapshot.seq + 1`; sets state; applies fields; if a reaction is present,
  sets `reaction = {name, seq}` and appends `{seq, ts, name}` to `reactions`.
- `bye` requires the next `seq`; sets `closed`, `bye_reason`, `updated_at`, increments `messages`;
  state is unchanged.
- Initial snapshot load and reconnect never animate reactions; only a newly applied live message or
  replay step does.

## Limits

| Limit | Value |
|---|---|
| Run id | 1–64 chars; `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`; no `..` |
| Message id | 1–80 chars; `^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$` |
| Ingest body | 16 KiB counted bytes; 16 KiB exactly accepted, +1 → `413` |
| JSON depth | 8 |
| Speech / detail | 2,000 / 280 chars |
| Chip label / detail / id | 80 / 160 / 64 chars |
| Moods / chips per message / chips retained | 4 / 12 / 20 |
| Messages per run | 1,000 |
| Runs | 200 (new run rejected `507`; no hidden runs) |
| Subscribers per run / queue | 16 / 100 messages; slow subscriber is disconnected |
| WS client frames | 16 KiB, ping only, 5 per second |
| Archive | `~/.avatar/runs/<run_id>.jsonl`, UTF-8, no BOM, 0600 (POSIX best effort) |

## Examples

Send one presence message with curl (PowerShell):

```powershell
$body = @{
  protocol = "avatar.presence"; version = 1; type = "presence"
  id = "msg_demo_0"; run_id = "fixture-manual"; seq = 0
  ts = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss.fffZ")
  state = "working"; detail = "Hello from curl"
  chips = @(@{ id = "tool_1"; kind = "tool"; label = "demo"; status = "running" })
} | ConvertTo-Json -Depth 6 -Compress
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8790/api/runs/fixture-manual/messages" `
  -Headers @{ "X-Avatar-Client" = "curl" } -ContentType "application/json" -Body $body
```

Listen with SSE:

```powershell
curl.exe -N "http://127.0.0.1:8790/api/runs/fixture-manual/events/stream?after_seq=-1"
```

Emit from Python:

```python
from avatar.sdk import PresenceEmitter

with PresenceEmitter("http://127.0.0.1:8790", "fixture-my-agent", client="sdk") as avatar:
    avatar.send("thinking", run_title="My agent")
    avatar.chip("tool_search", "tool", "search", "running")
    avatar.chip("tool_search", "tool", "search", "done")
    avatar.speak("Done.", mode="final", lang="en")
    avatar.send("done", reaction={"name": "wave"})
    avatar.bye("completed")
```

`PresenceEmitter` (sync) and `AsyncPresenceEmitter` (async) handle sequencing, validation of local
vocabulary, and one idempotent retry on transport failure. They expose `send`, `chip`, `remove_chips`,
`react`, `speak`, `bye`.

## Versioning

`protocol: "avatar.presence"` and `version: 1` are constants. Because v1 rejects unknown fields by
design, the v1 schema is frozen to this document: a new required or optional field, renamed enum or
state, or changed reducer semantics requires protocol v2 and a new schema id. The schema `$id`
carries the major version.
