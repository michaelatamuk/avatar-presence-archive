# JiuwenSwarm session bridge

The bridge lets a **running JiuwenSwarm agent or team session** appear in Avatar without changing
JiuwenSwarm. It is a read-only observer of the session's persisted `history.jsonl`.

It does **not** write to JiuwenSwarm, answer questions, approve plans, or duplicate gateway control
logic. The decision remains in JiuwenSwarm's own interface.

## How it works

JiuwenSwarm persists session records shaped like:

```json
{ "event_type": "chat.tool_call", "role": "assistant", "timestamp": 1780000002.0,
  "tool_call": { "id": "call_1", "name": "fetch_webpage", "arguments": "..." } }
```

The bridge:

1. Locates `history.jsonl` for the session.
2. Polls it every 250–500 ms (`--poll-interval`, default 0.35 s).
3. Translates **persisted** event types into presence intents and sends them to Avatar.
4. Tracks file identity/size/first bytes and re-reads from the start when the log is truncated,
   rewritten, forked/rewound, or moved to the archive directory.
5. Keeps the Avatar run open if the session pauses on a human question.

`chat.delta` is streamed by JiuwenSwarm and is **not persisted**, so this bridge never claims token
streaming; it observes the session log. `--once` replays the current file and exits; the default
follows until a terminal turn event plus `--idle-timeout` seconds without changes.

## Run it

```powershell
uv run avatar serve
# in another terminal: watch a session (read-only)
uv run avatar-adapter swarm --session <session_id>
# replay the current file and exit
uv run avatar-adapter swarm --session <session_id> --once
# explicit file for tests or unusual layouts
uv run avatar-adapter swarm --history-file C:\path\to\history.jsonl --once
```

Finding the log:

| Source | Resolution |
|---|---|
| `--data-dir` | Used directly as the Swarm data root. |
| `JIUWENSWARM_DATA_DIR` | Swarm data root. |
| `JIUWENSWARM_HOME` | `<home>/.jiuwenswarm` unless the path already ends with `.jiuwenswarm` or contains `profile/`. |
| Default | `~/.jiuwenswarm`. |

Candidates under the data root:
`profile/agent/sessions/<id>/history.jsonl`, `profile/agent/sessions_archived/<id>/history.jsonl`,
`agent/sessions/<id>/history.jsonl`, `sessions/<id>/history.jsonl`, `<id>/history.jsonl`.
Session ids are validated (letters, digits, `.`, `_`, `-`; no `..` or separators).

Each bridge invocation creates a run like `swarm-<session>-<time><rand>` with title
`JiuwenSwarm · <session>` and provenance `JiuwenSwarm · session log`. Open
`http://127.0.0.1:8790/history?run=<run_id>` (the CLI prints the exact link).

## Mapping (persisted events only)

| Record `event_type` | Presence |
|---|---|
| `chat.llm_call_start` / `chat.llm_call_end` | `thinking` |
| `chat.tool_call` | `working` + running tool chip (name only; arguments/reasoning are never emitted) |
| `chat.tool_result` (success) | tool chip done + `nod` |
| `chat.tool_result` (error result/rendered text starting with `Error:` / `[ERROR]`) | tool chip failed; no reaction or mood |
| `chat.ask_user_question` with `kind: "confirm"` or a `plan_approval_kind` | `waiting_for_approval` + approval chip waiting |
| `chat.ask_user_question` otherwise | `waiting_for_input` + input chip waiting |
| `chat.subtask_update` | `working` + team chip from display name/type; status mapped from Swarm status |
| `chat.subagent_activity` | `working` + one stable team chip (collapsed to avoid chip churn) |
| `team.task` / `team.message` | `working` + team chip from bounded id/title/status |
| `chat.final` (non-empty content) | `speaking` with final speech text (≤ 2,000 chars) |
| `chat.request_completed` `status: success` | `done` + `wave`; closes the run unless a human question is pending |
| `chat.request_completed` `status: error/failed/timeout` | `failed`; closes the run with reason `error` |
| `chat.request_completed` `status: cancelled/aborted` | `cancelled`; closes with reason `cancelled` |
| `chat.error` / `team.error` / `execution.error` | `failed` + generic bounded detail (never raw error text); closes |
| `chat.delta`, `chat.reasoning`, usage/context records, unknown types | Ignored (counted in diagnostics) |

If a `chat.ask_user_question` is followed by `chat.request_completed: success` in the log, the bridge
treats the session as still waiting on a human and does **not** flip it to `done`.

## Known limits

- This is session-log observation, not a live gateway subscription. Latency is bounded by the poll
  interval.
- Log formats can vary by JiuwenSwarm version; the translator is tolerant of missing fields and
  unknown records but only claims the shapes verified against local 0.2.x session logs and the fixture
  in `tests/fixtures/jiuwenswarm/sample_session.jsonl`.
- The bridge does not resume a paused session. Answer/approve in JiuwenSwarm's own UI/CLI; subsequent
  records appear in Avatar.
- A fork/rewind/truncate causes the file to be re-read, which replays its records into the same Avatar
  run (new sequences). That is intentional: the snapshot catches up with the rewritten log.
