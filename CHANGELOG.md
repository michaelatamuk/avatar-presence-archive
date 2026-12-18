# Changelog

## 0.1.0 — 2026-12-18

First public release of Avatar, the presence layer for openJiuwen agents.

### Added

- **Avatar Presence Protocol v1**: versioned JSON Schema, strict parser/codec, limits, idempotent
  sequencing, HTTP ingest, SSE and WebSocket reads, replay/resume semantics and shared golden
  fixtures with Python/TypeScript reducer parity.
- **Local web app** ("runtime presence console"): light field-instrument shell around a dark
  presence viewport — Stage with state text, speech bubble, next-step guidance, runtime steps, run
  context, details and state trail; always-available corner widget; History with exact replay
  (segments, scrubber, step, play/pause, speed); Embed page; settings.
- **Presence model**: 9 states, 6 moods, 5 one-shot reactions, speech `replace`/`append`/`final`,
  9 chip kinds/statuses, freshness/staleness, provenance badges.
- **Skins**: original **Orbit** (default) and attributed **Mira** (openJiuwen Works mascot) as static
  SVG + CSS 2D poses; props per state; reactions; `prefers-reduced-motion` and calm mode.
- **Optional voice**: browser `speechSynthesis`, off by default, local-voice preference + warning,
  disclosed speech-event-timed mouth envelope, muted during replay, cancelled on navigation/hide.
- **openJiuwen adapter**: `PresenceRecorder`, `AvatarPresenceRail` (priority 95),
  `AvatarConfirmRail`, `AvatarAskUserRail`, demo agent/driver using the real `ReActAgent`, rails,
  tools and interrupt/resume; scripted and live modes; approve/reject/fail scenarios; runtime spike
  evidence for openJiuwen 0.1.22.
- **JiuwenSwarm bridge**: read-only session-log observer with rewrite/truncation-safe polling and
  persisted event translation (chat/tool/team/question/final/completion/error).
- **SDK and embedding**: `PresenceEmitter` / `AsyncPresenceEmitter` and the framework-agnostic
  `<avatar-presence>` web component (corner/stage/inline, allowlisted skins, Shadow DOM, constructed
  stylesheets, same-origin default + exact read-only cross-origin allowlist).
- **Security**: loopback-only server, canonical origin, Host/Origin checks on every transport,
  `X-Avatar-Client` mutations, strict body/character/depth limits, CSP without inline/eval, no
  dynamic `innerHTML`, archive path/symlink safety, single-owner home lock, corrupt-tail repair,
  no payload logging, no approval controls.
- **Tooling**: `avatar` CLI (`serve`, `demo`, `doctor`, `runs`), `avatar-adapter` CLI, fixture demo,
  real wheel/package data, CI (Python 3.12/3.13, Windows, openJiuwen contract, web, E2E + axe,
  security/audits, docs links, wheel), docs, screenshots and release script.

### Known limits

See the README "Limitations (v0.1)" section.
