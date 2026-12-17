"""Deterministic fixture runs used by `avatar demo` (no model, key, or network)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FixtureRun:
    base_id: str
    title: str
    reason: str
    steps: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


def _chip(cid: str, kind: str, label: str, status: str, detail: str | None = None) -> dict[str, Any]:
    chip: dict[str, Any] = {"id": cid, "kind": kind, "label": label, "status": status}
    if detail is not None:
        chip["detail"] = detail
    return chip


FIXTURE_RUNS: list[FixtureRun] = [
    FixtureRun(
        base_id="fixture-failing-tool",
        title="Failing demo tool",
        reason="error",
        steps=[
            ("idle", {"detail": "A deterministic fixture with no model."}),
            ("thinking", {"detail": "Planning a call to the demo publisher."}),
            (
                "working",
                {
                    "detail": "Calling publish_release_note in the fixture harness.",
                    "chips": [_chip("tool_publish", "tool", "publish_release_note", "running")],
                },
            ),
            (
                "failed",
                {
                    "detail": "Simulated failure: nothing was published.",
                    "chips": [
                        _chip(
                            "tool_publish",
                            "tool",
                            "publish_release_note",
                            "failed",
                            "The fixture tool raised an error.",
                        )
                    ],
                },
            ),
        ],
    ),
    FixtureRun(
        base_id="fixture-audience-check",
        title="Clarify the audience",
        reason="cancelled",
        steps=[
            ("idle", {"detail": "The agent needs one missing detail."}),
            (
                "waiting_for_input",
                {
                    "speech": {"text": "Who is this note for?", "mode": "replace", "lang": "en"},
                    "detail": "Needs your answer in the agent console. Avatar never answers for you.",
                    "chips": [_chip("input_audience", "input", "audience", "waiting")],
                },
            ),
            (
                "working",
                {
                    "detail": "Answer received; continuing.",
                    "chips": [_chip("input_audience", "input", "audience", "done")],
                },
            ),
            (
                "cancelled",
                {
                    "detail": "The run was cancelled before completion.",
                    "speech": None,
                },
            ),
        ],
    ),
    FixtureRun(
        base_id="fixture-untrusted-text",
        title="Untrusted output stays text",
        reason="completed",
        steps=[
            (
                "idle",
                {
                    "detail": "<script>alert('never runs')</script> is shown as plain text, never markup.",
                    "speech": {
                        "text": "<b>Not bold</b> & <img src=x onerror=alert(1)> are data.",
                        "mode": "replace",
                        "lang": "en",
                    },
                },
            ),
            (
                "working",
                {
                    "chips": [
                        _chip(
                            "tool_x",
                            "tool",
                            "<img src=x onerror=alert(2)>",
                            "done",
                            "javascript:alert(1)",
                        )
                    ],
                    "reaction": {"name": "nod"},
                },
            ),
            ("done", {"detail": "Text stayed text; no script ran.", "reaction": {"name": "wave"}}),
        ],
    ),
    FixtureRun(
        base_id="fixture-release-check",
        title="Release status note",
        reason="completed",
        steps=[
            ("idle", {"detail": "Deterministic fixture: no model, key, or network."}),
            ("thinking", {"detail": "Reading the request and planning the steps."}),
            (
                "working",
                {
                    "detail": "Checking the release checklist.",
                    "chips": [_chip("tool_lookup", "tool", "lookup_release_status", "running")],
                },
            ),
            (
                "working",
                {
                    "detail": "Checklist is green; preparing the note.",
                    "chips": [
                        _chip("tool_lookup", "tool", "lookup_release_status", "done", "Checklist is green.")
                    ],
                    "reaction": {"name": "nod"},
                },
            ),
            (
                "waiting_for_approval",
                {
                    "speech": {
                        "text": "The note is ready for your decision.",
                        "mode": "replace",
                        "lang": "en",
                    },
                    "detail": "Your decision is made in the agent console: approve or decline publish_release_note.",
                    "chips": [_chip("approval_publish", "approval", "publish_release_note", "waiting")],
                    "source": {"adapter": "fixture", "event": "approval_waiting"},
                },
            ),
            (
                "working",
                {
                    "detail": "Approved in the agent console; publishing the local note.",
                    "chips": [_chip("approval_publish", "approval", "publish_release_note", "running")],
                },
            ),
            (
                "speaking",
                {
                    "speech": {
                        "text": "Release check passed. A short status note is ready.",
                        "mode": "final",
                        "lang": "en",
                    },
                    "chips": [_chip("approval_publish", "approval", "publish_release_note", "done")],
                },
            ),
            (
                "done",
                {
                    "detail": "Run completed. The preview was approved and written locally.",
                    "reaction": {"name": "wave"},
                },
            ),
        ],
    ),
]
