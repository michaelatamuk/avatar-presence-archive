# Security and privacy

> Status: v0.1 threat model · Applies to the local server, web app, embed widget, SDK and adapters.
> This file follows the same shape as a local-first app security note: assets → trust boundaries → controls → residual risks → verification.

## 1. Assets

- Agent/tool output shown as presence text: speech, detail, chip labels/details, run titles, tool
  names, state labels. It may contain anything the observed agent chooses to say, including personal
  data.
- The local run archive (`~/.avatar/runs/<run_id>.jsonl`) and demo outbox notes.
- The browser origin serving the Stage/History/Embed views, and the `<avatar-presence>` Shadow DOM.
- The integrity of the user's agent run. Avatar must never change how an agent decides, executes, or
  approves.

Avatar holds **no** model API keys, cloud accounts, analytics identifiers or cookies.

## 2. Trust boundaries

| Boundary | Rule |
|---|---|
| Default deployment | Loopback only (`127.0.0.1:<port>`), single user, single Avatar server holding `~/.avatar/.lock`. |
| Local processes | Any process on the same OS account can talk to loopback. This is the local trust boundary; shared OS accounts are **not** isolated in v0.1. |
| Browser | Pages served by Avatar's canonical origin are trusted UI. Other origins are rejected by default. A cross-origin page may read runs **only** if its exact origin is explicitly listed in `AVATAR_EMBED_ORIGINS`. |
| Agent output | Always untrusted data, never markup, script, CSS, or a URL that is fetched or linked automatically. |
| Embedding | Same-origin by default; optional exact read-only cross-origin allowlist (no credentials, no mutations, no WS). |
| Replay | Historical only: never opens a live stream, never speaks, and shows a persistent replay banner. |

Canonical origin: `http://127.0.0.1:<port>`. Page requests using `Host: localhost:<port>` are redirected
to the canonical origin so that `Origin` checks and CSP `connect-src` are exact.

## 3. Implemented controls

### 3.1 Host, origin and mutation checks

Enforced by a pure-ASGI middleware ([`security.py`](../src/avatar/interfaces/server/security.py)) on
HTTP, static files, SSE and WebSocket handshakes:

| Check | Behaviour |
|---|---|
| Client address | Must be loopback (`127.0.0.0/8`, `::1`). Non-loopback → `403 loopback_only`. |
| `Host` | Exact allowlist: `127.0.0.1:<port>` or `localhost:<port>`. Wrong host/port → `403 host_rejected` on `/`, API and WS. `X-Forwarded-*` is ignored (`proxy_headers=False`), so DNS-rebinding hostnames fail. |
| `localhost` | GET/HEAD requests redirect `307` to the canonical origin. WS with `Host: localhost` is rejected. |
| `Origin` | If present, must be the canonical origin or an exact `AVATAR_EMBED_ORIGINS` entry. `Origin: null` is always rejected. Applies to GET, POST, DELETE, SSE and WS (WS checked **before** `accept()`). |
| Embed origins | Exact `scheme://host[:port]` list only; paths, queries, credentials, wildcards and `null` are rejected at startup. Cross-origin access is limited to read-only GET/SSE for `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/events/stream` and the widget script. Root HTML, export, messages and mutations are rejected. No `Access-Control-Allow-Credentials`. |
| Mutations | `POST`/`DELETE` (and future mutating verbs) require `X-Avatar-Client` and, for POST, `Content-Type: application/json`. CORS preflight for mutations is never granted. |
| WebSocket | Cross-origin WS is rejected before accept. Client frames: 16 KiB max, JSON `ping` only, 5 per second; anything else sends an error frame and closes `1008`. |

### 3.2 Response headers

Every HTTP response receives:

```text
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self';
  font-src 'self'; connect-src 'self' ws://127.0.0.1:<port>; media-src 'self'; object-src 'none';
  base-uri 'none'; frame-ancestors 'none'; form-action 'self'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin  (cross-origin for /avatar-widget.js when an embed origin is allowed)
Cache-Control: no-store on /api/*, SSE, WS handshake and export; no-cache for HTML/widget;
  public, max-age=31536000, immutable for hashed /assets/*
```

- No `data:` images, no inline scripts, no inline style attributes, no inline `<style>` in Shadow DOM.
  The `<avatar-presence>` widget installs its styles with a constructed `CSSStyleSheet`
  (`adoptedStyleSheets`); the app loads external CSS from `/assets/`.
- SVG skins are static constants with no `<script>`, `<image>`, `<foreignObject>`, `<use>` or `href`.
- CSP is enforced in real Chromium tests (app and widget), including a `securitypolicyviolation`
  listener; a CSP relaxation to make a feature work is a stop signal in the kill criteria.

### 3.3 Untrusted text is data

- No dynamic `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write` and no `.style.*` writes in
  the app, widget, face renderer or reducer. UI tests grep for these tokens.
- All protocol strings are rendered with `textContent` / text nodes; dynamic text uses
  `unicode-bidi: isolate` and `<bdi>`-equivalent isolation. No autolinking, no Markdown rendering.
- Protocol validation rejects lone surrogates, C0 controls except `\n`/`\t`, DEL, and bidi formatting
  controls (`U+061C`, `U+200E/F`, `U+202A–E`, `U+2066–9`).
- Skin ids are allowlisted (`orbit`, `mira`); chip ids/kind/status come from enums and are used only as
  data attributes or text, never interpolated into selectors, URLs or HTML.
- `run_id` is validated and URL-encoded before use in requests.

### 3.4 Input hardening and ingest ordering

- Body bytes are counted while streaming; more than 16 KiB is rejected (`413`) regardless of
  `Content-Length`; exactly 16 KiB is accepted. `Content-Encoding` other than identity → `415`.
- Strict JSON parser rejects duplicate keys, `NaN`/`Infinity`, depth > 8 and encoding/character
  problems before JSON Schema validation. Schema is Draft 2020-12 with
  `additionalProperties: false` at every object.
- Validation error details contain only JSON paths and validator codes; submitted values are never
  echoed in errors or logs.
- Ingest precedence and atomicity are documented in [protocol.md](protocol.md#ingest-error-precedence).
  One hub lock covers sequence check → archive append → reducer → fan-out. Re-delivery of the same
  `(id, seq, payload)` is a duplicate even after `bye`; conflicts are `409`; closed runs are `423`.
- Slow subscribers are disconnected rather than growing memory (queue 100, max 16 per run).

### 3.5 Archive and local data

- Archive files live under `AVATAR_HOME/runs/<run_id>.jsonl` (default `~/.avatar`). Home is created
  `0700` and files `0600` where POSIX modes apply; this is best-effort on Windows and documented.
- `run_id` regex plus `..` rejection plus resolved-path containment; symlinked run files/directories
  are refused. `DELETE` removes the file and closes active subscribers.
- Startup rebuilds state from JSONL; a corrupt trailing fragment (or first invalid line) is truncated
  to the last valid record before new appends. No record is ever executed.
- One server owns a home via `~/.avatar/.lock` (non-blocking file lock). CLI archive mutations go
  through the running server's HTTP API when the server holds the lock; otherwise they run offline
  under the lock. `list/show/export` are read-only.
- Caps: 1,000 messages per run; 200 runs (new run rejected `507 archive_full`; no hidden runs).
  Exported files are written 0600 where supported and served with `no-store`.
- Demo outbox files (`~/.avatar/outbox/<run_id>.md`) contain model text and are untrusted Markdown;
  the Avatar UI never renders them.
- **Logs:** request method/path/status, run ids, counts, error class names. Never bodies, prompts,
  speech, chip labels, tool arguments, or secrets. Runtime logs from openJiuwen are separate.

### 3.6 Presence cannot control the agent

- There is no approve/reject/answer/execute message type, endpoint or button. Stage, replay, corner
  widget and embed show waiting states with neutral wording that names the agent's own console.
- Waiting and failure get no editorial mood/reaction from official adapters. Avatar never calls
  openJiuwen approve/reject; the demo's terminal prompt is the only human decision path.
- Scripted demo mode is labelled `openjiuwen-scripted-auto-*` when a simulated decision is used; live
  mode never accepts a simulated answer. No `--auto-approve` exists for live runs.
- Presence hooks only enqueue intents; transport failures or a full queue never propagate into the
  agent loop.

### 3.7 Voice and privacy

- Voice is **off by default** and is enabled only by the settings checkbox. Only final speech of the
  live stage run is eligible; replay always disables voice.
- The browser's `speechSynthesis` engine is used. The UI prefers voices with `localService === true`
  and warns when no local voice is available, because browser/OS voices may send text to their
  provider. Avatar itself calls no TTS service.
- Mouth movement is a timed approximation from `start`/`boundary`/`end` events with a fallback timer,
  explicitly disclosed in the UI. Browsers do not expose synthesized audio, so this is not
  audio-level analysis; no "audio-driven lip-sync" claim is made.
- Speech is cancelled on run switch, navigation away from Stage, hidden page, deletion and close;
  utterance text is clipped to 2,000 characters; `lang` is validated before assignment.

### 3.8 Supply chain and repository hygiene

- `uv.lock`, `package-lock.json` and committed web assets; no external runtime CDN/fonts.
- CI: `ruff`, `mypy --strict`, `pytest`, Python 3.12/3.13 + Windows, openJiuwen contract tests, Vitest,
  Vite build + committed-asset check, Playwright + axe, `pip-audit` (non-blocking advisory report),
  `bandit`, full `npm audit` (non-blocking advisory report), tracked-file hygiene guard, docs-link
  check, optional env-supplied story denylist check, wheel smoke. No literal screen-out terms are
  stored in the repository.
- `.gitignore` excludes `.venv`, `node_modules`, `.env*` (except `.env.example`), archives and logs.

## 4. Residual risks and explicit limits

1. **Loopback trust is the OS account.** Another process or user on the same machine/account can read
   or inject presence for local runs. There is no per-user auth in v0.1. Do not run Avatar on a shared
   account with untrusted local software.
2. **Archive is plaintext at rest.** It may contain sensitive text the observed agent emitted. File
   modes are best-effort; full-disk encryption and OS account hygiene are the user's responsibility.
3. **Browser voice provider.** A non-local `speechSynthesis` voice may send final text to the
   browser/OS vendor. The UI warns; voice stays off unless enabled.
4. **Browser extensions** with page access can read anything on the page; outside Avatar's boundary.
5. **Loopback trust of run-id provenance.** Provenance badges derive from the run-id prefix chosen by
   the local producer. They are labels for honest tools, not cryptographic attestations.
6. **Cross-origin embed allowlist.** Adding an origin lets every page on that origin read all runs
   through the read endpoints. List only origins you control; the list is exact, read-only and has no
   credentials.
7. **No sandboxing of the observed agent.** Avatar observes; it cannot contain a misbehaving agent or
   model provider.

## 5. Verification

Security tests live mainly in:

- [`tests/unit/test_protocol.py`](../tests/unit/test_protocol.py) — invalid fields, sizes, depth,
  duplicate keys, non-finite numbers, surrogates, C0/bidi controls, details do not echo payloads.
- [`tests/integration/test_server.py`](../tests/integration/test_server.py) — Host/Origin/client-header
  matrix, `Origin: null`, embed allowlist read-only rules, non-loopback rejection, 16 KiB boundary
  (exact vs +1 and chunked), gzip rejection, duplicate/conflict/closed ordering, SSE replay/Last-Event-ID
  and live fan-out, WS origin/frame/rate/close codes, security headers, `no-store`.
- [`tests/integration/test_archive_hub.py`](../tests/integration/test_archive_hub.py) — traversal, symlink
  rejection, single-owner lock, corrupt-tail repair, caps, delete closing subscribers.
- [`web/tests/components.test.ts`](../web/tests/components.test.ts) — no dangerous DOM/style sinks,
  static SVG constraints, voice-off baseline/baseline sequencing.
- [`web/e2e/app.spec.ts`](../web/e2e/app.spec.ts) — live waiting has no approval buttons, XSS corpus
  stays text, CSP violations empty, zero non-local requests, Shadow DOM widget read-only, voice off by
  default, mobile overflow, axe scan.
